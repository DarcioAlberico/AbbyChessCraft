"""O sumário da edição no PDF e no HTML (SPEC-modo-edicao-texto, CA-ED10), pelos títulos do
documento: os marcadores do PDF, que o leitor mostra ao lado, e a lista com links do HTML. O
EPUB e o DOCX tiram o deles dos mesmos títulos, cada um pelo seu escritor."""
from __future__ import annotations

import hashlib
import html
from typing import Iterable, List, Mapping, NamedTuple, Sequence, Tuple

import fitz

from abbychess import epub
from abbychess import formatacao_editorial as fe
from abbychess.modelo_editorial import DocumentoEditorial

#: Com menos títulos que isto, a lista do HTML não ajuda ninguém a achar nada.
MINIMO_NO_HTML = 2


class Titulo(NamedTuple):
    id: str
    nivel: int
    texto: str


def titulos(documento: DocumentoEditorial) -> List[Titulo]:
    """Os títulos com texto, na ordem do documento, cada um numa linha só."""
    return [Titulo(e.id, fe.nivel_do_titulo(e.propriedades.get("nivel", 1)), texto)
            for e in documento.elementos_do_tipo("heading") if (texto := " ".join(e.texto.split()))]


def ancora(elemento_id: str) -> str:
    """O `id` do título no HTML. O do elemento leva o nome do projeto, que pode ter espaço."""
    return "t-" + hashlib.sha1(elemento_id.encode("utf-8")).hexdigest()[:12]


def pelas_ancoras(lista: Iterable[Titulo]) -> List[Titulo]:
    """Os títulos com a âncora do HTML no lugar do id do elemento."""
    return [Titulo(ancora(t.id), t.nivel, t.texto) for t in lista]


def profundidades(niveis: Iterable[int]) -> List[int]:
    """A profundidade de cada título na árvore, de 1 em diante: a do PDF começa em 1 e não
    pula nível, e o livro pode começar numa seção ou ir do capítulo ao subtítulo."""
    abertos: List[int] = []
    saida = []
    for nivel in niveis:
        while abertos and nivel <= abertos[-1]:
            abertos.pop()
        abertos.append(nivel)
        saida.append(len(abertos))
    return saida


def marcar_pdf(pdf: fitz.Document, lista: Sequence[Titulo],
               lugares: Mapping[str, Tuple[int, float]]) -> None:
    """Os marcadores do PDF. `lugares`: id do título -> (folha, de 0; altura nela, em pontos)."""
    achados = [t for t in lista if t.id in lugares]
    marcas = []
    for titulo, fundo in zip(achados, profundidades(t.nivel for t in achados)):
        folha, altura = lugares[titulo.id]
        marcas.append([fundo, titulo.texto, folha + 1,
                       {"kind": fitz.LINK_GOTO, "to": fitz.Point(0, max(0.0, altura))}])
    if marcas:
        pdf.set_toc(marcas)
        pdf.set_pagemode("UseOutlines")          # o leitor já abre com os marcadores à vista


def lista_html(documento: DocumentoEditorial, idioma: str) -> str:
    """O sumário do HTML, que se recolhe; vazio se o livro não tem títulos que o peçam."""
    lista = titulos(documento)
    if len(lista) < MINIMO_NO_HTML:
        return ""
    nome = html.escape(epub.mensagens(idioma)["sumario"], quote=True)
    itens = epub.lista_do_sumario([("", t.nivel, t.id, t.texto) for t in pelas_ancoras(lista)], pasta="")
    return (f"<nav class='sumario' aria-label='{nome}'><details open><summary>{nome}</summary>"
            f"<ol>{itens}</ol></details></nav>")
