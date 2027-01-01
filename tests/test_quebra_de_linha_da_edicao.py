"""A quebra de linha posta no texto corrido do modo de edição (Shift+Enter) nas saídas: ela
é do usuário, e nenhuma a troca por espaço. As do impresso continuam a se juntar."""
import zipfile

import fitz
import pytest
from docx import Document
from docx.oxml.ns import qn
from PySide6.QtGui import QTextCursor, QTextDocument

from abbychess import exportador_editorial as ee
from abbychess import formatacao_editorial as fe
from abbychess import previa
from abbychess.app import editor_rico as er
from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import LINHAS_CORRIDAS, LINHAS_IMPRESSAS, ElementoEditorial, novo_documento
from abbychess.validacao_do_epub import conferir as conferir_epub


def _documento(linhas=LINHAS_CORRIDAS, tipo="paragraph"):
    doc = novo_documento("p", linhas=linhas)
    doc.inserir(ElementoEditorial(tipo, propriedades={
        "text": "1. e4 e5\n2. Cf3", "nivel": 2, "negrito": [[0, 11]], "formatos": [[3, 12, {"cor": "#c00000"}]]}))
    return doc


def _epub(doc, caminho):
    ee.exportar_epub(doc, caminho, titulo="T")
    with zipfile.ZipFile(caminho) as z:
        return "".join(z.read(n).decode() for n in z.namelist() if "capitulo-" in n)


def _opcao_do_word(doc):
    return doc.settings.element.findall(f".//{qn('w:doNotExpandShiftReturn')}")


def test_a_quebra_digitada_no_editor_chega_as_saidas(qtbot, tmp_path):
    doc = novo_documento("p", linhas=LINHAS_CORRIDAS)
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "verso um"}))
    ws = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(ws)
    ws.editor.moveCursor(QTextCursor.MoveOperation.End)
    ws.insercao.texto(er.SEPARADOR_DE_LINHA)
    ws.insercao.texto("verso dois")
    ws.sincronizar_pagina()
    assert "verso um<br/>verso dois" in _epub(ws.documento, tmp_path / "a.epub")


@pytest.mark.parametrize("tipo", ["paragraph", "heading", "note"])
def test_docx_escreve_a_quebra_e_nao_estica_a_linha(tmp_path, tipo):
    ee.exportar_docx(_documento(tipo=tipo), tmp_path / "a.docx", titulo="T")
    doc = Document(str(tmp_path / "a.docx"))
    assert doc.paragraphs[0].text == "1. e4 e5\n2. Cf3"
    [opcao] = _opcao_do_word(doc)
    assert opcao.getparent().tag == qn("w:compat") and opcao.getparent()[0] is opcao
    assert ee.validar_exportacao(tmp_path / "a.docx", "docx") == []


def test_epub_html_e_previa_escrevem_a_quebra_com_a_formatacao(tmp_path):
    doc = _documento()
    capitulo = _epub(doc, tmp_path / "a.epub")
    assert capitulo.count("<br/>") == 1 and conferir_epub(tmp_path / "a.epub") == []
    corpo = ee.exportar_html(doc, titulo="T").split("data-corpo ")[1].split("</p>")[0]
    assert corpo.count("<br>") == 1 and "\n" not in corpo
    visto = QTextDocument()
    visto.setHtml(previa.html_do_livro(ee.paginas_do_documento(doc), [], "T"))
    assert "1. e4 e5\n2. Cf3" in visto.toPlainText()


def test_as_linhas_do_impresso_continuam_juntas(tmp_path):
    doc = _documento(LINHAS_IMPRESSAS)
    ee.exportar_docx(doc, tmp_path / "a.docx", titulo="T")
    escrito = Document(str(tmp_path / "a.docx"))
    assert escrito.paragraphs[0].text == "1. e4 e5 2. Cf3" and not _opcao_do_word(escrito)
    assert "<br" not in _epub(doc, tmp_path / "a.epub")
    assert "<br>" not in ee.exportar_html(doc, titulo="T")


def test_sem_quebra_o_docx_nao_ganha_a_opcao(tmp_path):
    doc = novo_documento("p", linhas=LINHAS_CORRIDAS)
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "uma linha só"}))
    ee.exportar_docx(doc, tmp_path / "a.docx", titulo="T")
    assert not _opcao_do_word(Document(str(tmp_path / "a.docx")))


def test_o_sobrescrito_com_tamanho_o_mantem(tmp_path):
    assert fe.css_do_trecho({"va": "super"}) == "vertical-align:super;font-size:smaller"
    assert fe.css_do_trecho({"va": "sub", "tamanho": 24}) == "vertical-align:sub;font-size:20pt"
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={
        "text": "H2O", "formatos": [[1, 2, {"va": "sub", "tamanho": 24}]]}))
    ee.exportar_pdf(doc, tmp_path / "a.pdf", titulo="T")
    with fitz.open(tmp_path / "a.pdf") as pdf:
        tamanhos = {s["text"]: s["size"] for b in pdf[0].get_text("dict")["blocks"] for linha in b["lines"]
                    for s in linha["spans"]}
    assert tamanhos["2"] == pytest.approx(20, abs=0.1)
