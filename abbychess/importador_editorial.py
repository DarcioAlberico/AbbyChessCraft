"""Importação determinística de páginas OCR para o modelo editorial."""
from __future__ import annotations
from typing import Sequence
from uuid import NAMESPACE_URL, uuid5
from core.pagina import Figura, PaginaExtraida, Paragrafo, Tabela
from abbychess.edicao_fase_zero import revisoes_das_paginas, texto_da_pagina
from abbychess.modelo_editorial import DocumentoEditorial, ElementoEditorial, novo_documento
from abbychess.modelo_editorial import salvar

def importar_paginas(project_id: str, paginas: Sequence[PaginaExtraida]) -> DocumentoEditorial:
    paginas = list(paginas)
    documento = novo_documento(project_id, revisoes_das_paginas(paginas))
    for pagina in paginas:
        pagina_pendente = not pagina_revisada(pagina)
        for indice, bloco in enumerate(pagina.blocos):
            _inserir_bloco(documento, project_id, pagina, indice, bloco, pagina_pendente)
        if pagina is not paginas[-1]:
            documento.inserir(ElementoEditorial("page_break", id=_id(project_id, pagina.numero, "break")))
    return documento

def _inserir_bloco(documento, project_id, pagina, indice, bloco, pagina_pendente):
    if isinstance(bloco, Paragrafo) and bloco.titulo and bloco.nivel == 1:
        metadados = {"source_pid": pagina.numero}
        if pagina_pendente:
            metadados["nao_revisada"] = True
        documento.inserir(ElementoEditorial("section", id=_id(project_id, pagina.numero, f"section-{indice}"),
                                                   propriedades={"title": bloco.texto, "nivel": 1},
                                                   origem={"pid": pagina.numero, "line": indice, "kind": "ocr"},
                                                   metadados=metadados))
    elemento = _elemento(project_id, pagina, indice, bloco)
    if "text" in elemento.propriedades:
        elemento.metadados["texto_origem"] = elemento.propriedades["text"]
    if pagina_pendente:
        elemento.metadados["nao_revisada"] = True
    documento.inserir(elemento)

def pagina_revisada(pagina: PaginaExtraida) -> bool:
    return not any(getattr(bloco, "revisao_pendente", False) for bloco in pagina.blocos)

def criar_edicao(project_id: str, paginas: Sequence[PaginaExtraida], caminho) -> DocumentoEditorial:
    """Importa OCR e grava o primeiro documento editorial sem tocar nos JSON OCR."""
    documento = importar_paginas(project_id, paginas)
    salvar(documento, caminho, backup=False)
    return documento

def _elemento(project_id, pagina, indice, bloco):
    eid = _id(project_id, pagina.numero, indice)
    if isinstance(bloco, Paragrafo):
        papel = bloco.papel or "corpo"
        tipo = "heading" if bloco.titulo else {"nota": "note", "legenda": "caption"}.get(papel, "paragraph")
        origem = {"pid": pagina.numero, "line": indice, "kind": "ocr"}
        gids = [*bloco.inicios, *bloco.registros]
        if gids:
            origem.update(gid_inicio=min(gids), gid_fim=max(gids))
        props = {"text": bloco.texto, "nivel": bloco.nivel, "papel": papel,
                 "inicios": list(bloco.inicios), "registros": list(bloco.registros)}
        return ElementoEditorial(tipo, eid, props, origem=origem)
    if isinstance(bloco, Figura):
        tipo = "diagram" if bloco.fen else "image"
        props = {"fen": bloco.fen, "lado_a_jogar": bloco.lado_a_jogar,
                 "origem_imagem": bloco.origem, "largura": bloco.largura, "altura": bloco.altura}
        return ElementoEditorial(tipo, eid, props, origem={"pid": pagina.numero, "kind": "ocr"})
    if isinstance(bloco, Tabela):
        return ElementoEditorial("table", eid, {"rows": [list(row) for row in bloco.linhas]},
                                 origem={"pid": pagina.numero, "kind": "ocr"})
    raise TypeError(f"bloco não suportado: {type(bloco).__name__}")

def _id(project_id, pagina, indice):
    return str(uuid5(NAMESPACE_URL, f"abbychess:{project_id}:pagina:{pagina}:bloco:{indice}"))
