"""Importação determinística de páginas OCR para o modelo editorial.

O que o Documento mostra entra no editorial: o texto corrigido, as **quebras de linha
impressas** (``\\n`` dentro do parágrafo, quando a exportação as manteve; com ``linhas``
corridas, o parágrafo vem refluído e o "Corpo" justificado), o **negrito**, o
**itálico** e o **sublinhado** (os trechos ``(início, fim)`` do ``Paragrafo``), a função de
cada área (título, nota, legenda, cabeçalho, rodapé) e os diagramas e imagens (o PNG vai para
``recursos``, que quem chama grava em ``edicao/recursos``).
"""
from __future__ import annotations
from typing import MutableMapping, Sequence
from uuid import NAMESPACE_URL, uuid5
from core.pagina import Figura, PaginaExtraida, Paragrafo, Tabela
from abbychess import formatacao_editorial as fe
from abbychess.campos_editoriais import campos_de, classe_de
from abbychess.edicao_fase_zero import revisoes_das_paginas, texto_da_pagina  # noqa: F401
from abbychess.modelo_editorial import (LINHAS_IMPRESSAS, DocumentoEditorial,
                                        ElementoEditorial, novo_documento)
from abbychess.modelo_editorial import salvar
from abbychess.montagem import FUNCOES_DE_TITULO

#: A versão do importador gravada em cada elemento importado. A 1 não trazia formatação
#: nem quebras de linha: um documento dela, nunca editado, é reimportado ao abrir.
VERSAO_DO_IMPORTADOR = 2

#: A função da área no Documento (`ParagrafoExportado.funcao`) -> (tipo, estilo, papel).
_DA_FUNCAO = {
    "cabecalho": ("paragraph", "Cabeçalho", "header"),
    "rodape": ("paragraph", "Rodapé", "footer"),
    "numero_de_pagina": ("paragraph", "Rodapé", "footer"),
    "nota": ("note", "Nota", "nota"),
    "legenda": ("caption", "Legenda", "legenda"),
}
#: O papel vindo de um IR (`Paragrafo.papel`) -> (tipo, estilo, papel).
_DO_PAPEL = {
    "header": ("paragraph", "Cabeçalho", "header"),
    "footer": ("paragraph", "Rodapé", "footer"),
    "caption": ("caption", "Legenda", "legenda"),
    "nota": ("note", "Nota", "nota"),
    "legenda": ("caption", "Legenda", "legenda"),
}


def importar_paginas(project_id: str, paginas: Sequence[PaginaExtraida],
                     recursos: MutableMapping[str, bytes] | None = None,
                     linhas: str = LINHAS_IMPRESSAS) -> DocumentoEditorial:
    """A árvore editorial das ``paginas``. Com ``recursos``, o PNG de cada diagrama e imagem
    entra nele com o nome do recurso (``<id>.png``), e o elemento o referencia. ``linhas`` diz
    como as ``paginas`` foram lidas (``DocumentoEditorial.linhas``)."""
    paginas = list(paginas)
    documento = novo_documento(project_id, revisoes_das_paginas(paginas), linhas)
    elementos: list[ElementoEditorial] = []
    for pagina in paginas:
        documento.paginas_de_origem[pagina.numero] = dados_da_pagina(pagina)
        elementos.extend(elementos_da_pagina(project_id, pagina, recursos))
        if pagina is not paginas[-1]:
            elementos.append(ElementoEditorial(
                "page_break", id=_id(project_id, pagina.numero, "break"),
                metadados={"source_pid": pagina.numero}))
    documento.acrescentar(elementos)
    return documento


def dados_da_pagina(pagina: PaginaExtraida) -> dict:
    """O que a leitura sabe da página além dos blocos (as colunas, a folha), para a exportação."""
    return campos_de(pagina, sem={"blocos"})


def elementos_da_pagina(project_id: str, pagina: PaginaExtraida,
                        recursos: MutableMapping[str, bytes] | None = None
                        ) -> list[ElementoEditorial]:
    """Os elementos de uma página, sem a quebra: é o que "recriar esta página" troca."""
    pendente = not pagina_revisada(pagina)
    saida: list[ElementoEditorial] = []
    for indice, bloco in enumerate(pagina.blocos):
        saida.extend(_elementos_do_bloco(project_id, pagina, indice, bloco, pendente, recursos))
    return saida


def _elementos_do_bloco(project_id, pagina, indice, bloco, pendente, recursos):
    saida = []
    if isinstance(bloco, Paragrafo) and bloco.titulo and bloco.nivel == 1:
        metadados = {"source_pid": pagina.numero}
        if pendente:
            metadados["nao_revisada"] = True
        saida.append(ElementoEditorial(
            "section", id=_id(project_id, pagina.numero, f"section-{indice}"),
            propriedades={"title": bloco.texto, "nivel": 1},
            origem={"pid": pagina.numero, "line": indice, "kind": "ocr"}, metadados=metadados))
    elemento = _elemento(project_id, pagina, indice, bloco, recursos)
    if "text" in elemento.propriedades:
        elemento.metadados["texto_origem"] = elemento.propriedades["text"]
    elemento.metadados["importador"] = VERSAO_DO_IMPORTADOR
    if pendente:
        elemento.metadados["nao_revisada"] = True
    saida.append(elemento)
    return saida


def pagina_revisada(pagina: PaginaExtraida) -> bool:
    return not any(getattr(bloco, "revisao_pendente", False) for bloco in pagina.blocos)


def criar_edicao(project_id: str, paginas: Sequence[PaginaExtraida], caminho) -> DocumentoEditorial:
    """Importa OCR e grava o primeiro documento editorial sem tocar nos JSON OCR."""
    documento = importar_paginas(project_id, paginas)
    salvar(documento, caminho, backup=False)
    return documento


def _trechos(valor) -> list[list[int]]:
    return [[int(a), int(b)] for a, b in (valor or []) if int(b) > int(a)]


def _funcao_do_paragrafo(bloco: Paragrafo):
    """(tipo, estilo, papel, nivel) do parágrafo, pela função da área ou pelo papel."""
    funcao = getattr(bloco, "funcao", "") or ""
    if bloco.titulo or funcao in FUNCOES_DE_TITULO:
        nivel = 1 if funcao == "capitulo" else fe.nivel_do_titulo(bloco.nivel)
        return "heading", f"Título {nivel}", "titulo", nivel
    if funcao in _DA_FUNCAO:
        tipo, estilo, papel = _DA_FUNCAO[funcao]
        return tipo, estilo, papel, bloco.nivel
    if bloco.papel in _DO_PAPEL:
        tipo, estilo, papel = _DO_PAPEL[bloco.papel]
        return tipo, estilo, papel, bloco.nivel
    return "paragraph", None, bloco.papel or "corpo", bloco.nivel


def _paragrafo(eid, pagina, indice, bloco: Paragrafo, _recursos=None) -> ElementoEditorial:
    tipo, estilo, papel, nivel = _funcao_do_paragrafo(bloco)
    origem = {"pid": pagina.numero, "line": indice, "kind": "ocr"}
    gids = [*bloco.inicios, *bloco.registros]
    if gids:
        origem.update(gid_inicio=min(gids), gid_fim=max(gids))
    props = {"text": bloco.texto, "nivel": nivel, "papel": papel,
             "inicios": list(bloco.inicios), "registros": list(bloco.registros)}
    for chave, valor in (("negrito", bloco.negrito), ("italico", bloco.italico),
                         ("sublinhado", getattr(bloco, "sublinhado", None))):
        trechos = _trechos(valor)
        if trechos:
            props[chave] = trechos
    return ElementoEditorial(tipo, eid, props, estilo=estilo, origem=origem,
                             metadados=_campos(bloco))


def _figura(eid, pagina, _indice, bloco: Figura, recursos=None) -> ElementoEditorial:
    props = {"fen": bloco.fen, "lado_a_jogar": bloco.lado_a_jogar,
             "origem_imagem": bloco.origem, "largura": bloco.largura, "altura": bloco.altura}
    if recursos is not None and bloco.png:
        nome = f"{eid}.png"
        recursos[nome] = bloco.png
        props["resource"] = nome
    return ElementoEditorial("diagram" if bloco.fen else "image", eid, props,
                             origem={"pid": pagina.numero, "kind": "ocr"},
                             metadados=_campos(bloco))


def _tabela(eid, pagina, _indice, bloco: Tabela, _recursos=None) -> ElementoEditorial:
    return ElementoEditorial("table", eid, {"rows": [list(row) for row in bloco.linhas]},
                             origem={"pid": pagina.numero, "kind": "ocr"})


def _campos(bloco) -> dict:
    """O bloco inteiro, para a exportação pela árvore devolvê-lo como a leitura o deu."""
    return {"campos": campos_de(bloco), "classe": classe_de(bloco)}


_CONVERSORES = ((Paragrafo, _paragrafo), (Figura, _figura), (Tabela, _tabela))


def _elemento(project_id, pagina, indice, bloco, recursos=None):
    eid = _id(project_id, pagina.numero, indice)
    for classe, converter in _CONVERSORES:
        if isinstance(bloco, classe):
            return converter(eid, pagina, indice, bloco, recursos)
    raise TypeError(f"bloco não suportado: {type(bloco).__name__}")


def _id(project_id, pagina, indice):
    return str(uuid5(NAMESPACE_URL, f"abbychess:{project_id}:pagina:{pagina}:bloco:{indice}"))
