"""Comparação de renderizações e medidas do ciclo editorial (M10)."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Iterable, Mapping

from abbychess.exportador_editorial import exportar_todos
from abbychess.exportador_editorial import paginas_do_projeto_editorial
from abbychess.layout_editorial import LayoutEditorial, renderizar
from abbychess.modelo_editorial import DocumentoEditorial, abrir, salvar

# Metas deliberadamente escritas antes das medições: p95 em milissegundos.
METAS_DESEMPENHO_MS = {
    "abertura": 250.0,
    "edicao": 50.0,
    "gravacao": 500.0,
    "exportacao": 1500.0,
}


def assinatura_renderizacao(documento: DocumentoEditorial,
                            layout: LayoutEditorial | None = None) -> tuple:
    """Extrai a estrutura comparável, ignorando bytes e detalhes do escritor."""
    apresentacao = renderizar(documento, layout or LayoutEditorial("pagina"))
    return tuple((item["pagina"], item["id"], item["tipo"], item["estilo"], item["modo"])
                 for item in apresentacao)


def comparar_renderizacoes(documento: DocumentoEditorial,
                           referencia: Iterable[Mapping],
                           layout: LayoutEditorial | None = None) -> dict:
    """Compara a árvore renderizada com uma referência serializável."""
    atual = assinatura_renderizacao(documento, layout)
    esperado = tuple(_assinatura_item(item) for item in referencia)
    diferencas = _diferencas(atual, esperado)
    return {"igual": not diferencas, "atual": atual, "referencia": esperado,
            "diferencas": diferencas}


def _assinatura_item(item: Mapping) -> tuple:
    chaves = ("pagina", "id", "tipo", "estilo", "modo")
    return tuple(item.get(chave) for chave in chaves)


def _diferencas(atual: tuple, esperado: tuple) -> list[dict]:
    saida = []
    for indice in range(max(len(atual), len(esperado))):
        esquerda = atual[indice] if indice < len(atual) else None
        direita = esperado[indice] if indice < len(esperado) else None
        if esquerda != direita:
            saida.append({"indice": indice, "atual": esquerda, "referencia": direita})
    return saida


def comparar_paginas_editoriais(atual, referencia) -> dict:
    """Compara páginas materializadas sem considerar bytes de imagens."""
    esquerda = tuple(_assinatura_paginas(atual))
    direita = tuple(_assinatura_paginas(referencia))
    diferencas = _diferencas(esquerda, direita)
    return {"igual": not diferencas, "atual": esquerda, "referencia": direita,
            "diferencas": diferencas}


def comparar_caminhos_editoriais(projeto, fonte, caminho) -> dict:
    """Compara o caminho de importação em memória com o documento salvo."""
    em_memoria = paginas_do_projeto_editorial(projeto, fonte)
    salvo = paginas_do_projeto_editorial(projeto, fonte, caminho=caminho)
    return comparar_paginas_editoriais(em_memoria, salvo)


def _assinatura_paginas(paginas) -> list[tuple]:
    return [(pagina.numero, tuple(_assinatura_bloco(bloco) for bloco in pagina.blocos))
            for pagina in paginas]


def _assinatura_bloco(bloco) -> tuple:
    texto = getattr(bloco, "texto", None)
    linhas = getattr(bloco, "linhas", None)
    return (type(bloco).__name__, texto, getattr(bloco, "titulo", False),
            getattr(bloco, "nivel", None), getattr(bloco, "papel", ""),
            tuple(tuple(linha) for linha in linhas) if linhas is not None else None,
            getattr(bloco, "fen", None))


def medir_desempenho(documento: DocumentoEditorial, pasta: str | Path) -> dict:
    """Mede abertura, edição, gravação e exportação de um livro editorial."""
    raiz = Path(pasta)
    raiz.mkdir(parents=True, exist_ok=True)
    caminho = raiz / "medicao.json"
    salvar(documento.clonar(), caminho, backup=False)
    abertura = _medir(lambda: abrir(caminho))
    editavel = abrir(caminho)
    elemento = next((e for e in editavel.elements if e.tem_texto), None)
    edicao = _medir(lambda: _editar(elemento))
    gravacao = _medir(lambda: salvar(editavel, caminho, backup=False))
    exportacao = _medir(lambda: exportar_todos(editavel, raiz / "exportados",
                                                titulo="Medição"))
    tempos = {"abertura": abertura, "edicao": edicao, "gravacao": gravacao,
              "exportacao": exportacao}
    return {"tempos_ms": tempos, "metas_ms": dict(METAS_DESEMPENHO_MS),
            "passou": {nome: valor <= METAS_DESEMPENHO_MS[nome]
                       for nome, valor in tempos.items()}}


def _editar(elemento) -> None:
    if elemento is not None:
        elemento.definir_texto(elemento.texto + " ")


def _medir(acao) -> float:
    inicio = time.perf_counter()
    acao()
    return round((time.perf_counter() - inicio) * 1000, 3)
