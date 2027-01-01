"""O que escreve um livro inteiro não pode percorrer o livro de novo a cada figura ou elemento."""
import io
import re
import zipfile

import pytest
from PIL import Image

from abbychess import epub
from abbychess import escritor_docx as ed
from abbychess.importador_editorial import importar_paginas
from abbychess.modelo_editorial import ElementoEditorial, novo_documento
from core.pagina import Figura, PaginaExtraida, Paragrafo


def _png(tom):
    saida = io.BytesIO()
    Image.new("L", (16, 16), tom).save(saida, "PNG")
    return saida.getvalue()


def _figura(tom):
    return Figura(_png(tom), 16, 16, fen="8/8/8/4k3/8/8/4K3/8 w - - 0 1")


def _paginas(*tons):
    return [PaginaExtraida(n, [Paragrafo(f"Página {n}"), _figura(tom)])
            for n, tom in enumerate(tons)]


def test_o_docx_nao_rele_o_documento_a_cada_figura(tmp_path, monkeypatch):
    from docx.blkcntnr import BlockItemContainer
    from docx.parts.story import StoryPart

    def proibido(_self):
        raise AssertionError("percorreu o documento inteiro")
    monkeypatch.setattr(StoryPart, "next_id", property(proibido))
    monkeypatch.setattr(BlockItemContainer, "paragraphs", property(proibido))
    ed.escrever(_paginas(10, 20), tmp_path / "a.docx", epub.Metadados(titulo="T"))


def test_no_docx_a_imagem_repetida_e_um_recurso_so_e_os_ids_nao_se_repetem(tmp_path):
    ed.escrever(_paginas(10, 20, 10, 30), tmp_path / "a.docx", epub.Metadados(titulo="T"))
    assert ed.conferir(tmp_path / "a.docx") == []
    with zipfile.ZipFile(tmp_path / "a.docx") as z:
        midias = sorted(n for n in z.namelist() if n.startswith("word/media/"))
        corpo = z.read("word/document.xml").decode("utf-8")
    assert midias == [f"word/media/image{n}.png" for n in (1, 2, 3)]
    assert re.findall(r'<wp:docPr id="(\d+)"', corpo) == ["1", "2", "3", "4"]
    usadas = re.findall(r'r:embed="(\w+)"', corpo)
    assert usadas[0] == usadas[2] and len(set(usadas)) == 3


def test_cada_imagem_diferente_e_otimizada_uma_vez(monkeypatch):
    vistas = []
    monkeypatch.setattr(epub, "png_otimizado", lambda dados: vistas.append(dados) or dados[::-1])
    otimizados = epub.pngs_otimizados(_paginas(10, 20, 10))
    assert sorted(vistas) == sorted({_png(10), _png(20)})
    assert otimizados == {_png(10): _png(10)[::-1], _png(20): _png(20)[::-1]}


def test_importar_nao_insere_um_a_um(monkeypatch):
    from abbychess.modelo_editorial import DocumentoEditorial

    monkeypatch.setattr(DocumentoEditorial, "inserir", lambda *_a: pytest.fail("um a um"))
    documento = importar_paginas("p", _paginas(10, 20))
    assert [e.tipo for e in documento.elements] == [
        "paragraph", "diagram", "page_break", "paragraph", "diagram"]


@pytest.mark.parametrize("ids", [("a", "b", "b"), ("velho", "a")])
def test_acrescentar_recusa_id_repetido_e_nao_poe_nada(ids):
    documento = novo_documento("p")
    documento.acrescentar([ElementoEditorial("paragraph", id="velho")])
    with pytest.raises(ValueError, match="id editorial repetido"):
        documento.acrescentar(ElementoEditorial("paragraph", id=i) for i in ids)
    assert [e.id for e in documento.elements] == ["velho"]
