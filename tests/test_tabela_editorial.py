"""A tabela do modo de edição (M7): a formatação das células e a linha de cabeçalho ficam no
modelo, voltam ao editor e saem nos quatro formatos."""
import zipfile

import fitz
import pytest
from docx import Document
from PySide6.QtGui import QTextCursor

from abbychess import epub
from abbychess import exportador_editorial as ee
from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import ElementoEditorial, abrir, novo_documento, salvar

CELULAS = {"0,1": {"alinhamento": "center"},
           "1,0": {"negrito": [[0, 3]], "formatos": [[4, 7, {"cor": "#ff0000"}]]},
           "1,1": {"italico": [[0, 4]], "alinhamento": "right"}}


def _documento(**mais):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("table", propriedades={
        "rows": [["lance", "valor"], ["1.e4 e5!", "W: 1\nB: 0"]], **mais}))
    doc.inserir(ElementoEditorial("page_break"))
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "outra página"}))
    return doc


def _area(qtbot, doc):
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    return widget


def _na_celula(widget, linha, coluna, tudo=False):
    tabela = next(q for q in widget.editor.document().rootFrame().childFrames())
    celula = tabela.cellAt(linha, coluna)
    cursor = celula.firstCursorPosition()
    if tudo:
        cursor.setPosition(celula.lastCursorPosition().position(), QTextCursor.MoveMode.KeepAnchor)
    widget.editor.setTextCursor(cursor)


def test_o_negrito_e_o_alinhamento_da_celula_nao_somem_ao_virar_a_pagina(qtbot):
    doc = _documento()
    ws = _area(qtbot, doc)
    _na_celula(ws, 1, 0, tudo=True)
    ws.acoes["negrito"].trigger()
    _na_celula(ws, 1, 1)
    ws.acoes["alinhar_centro"].trigger()
    esperado = {"1,0": {"negrito": [[0, 8]]}, "1,1": {"alinhamento": "center"}}
    assert doc.elements[0].propriedades["celulas"] == esperado
    ws.avancar_pagina()
    ws.voltar_pagina()
    ws.sincronizar_pagina()
    assert doc.elements[0].propriedades["celulas"] == esperado
    _na_celula(ws, 1, 0, tudo=True)
    assert ws.editor.textCursor().charFormat().fontWeight() >= 600
    ws.desfazer()
    ws.desfazer()
    assert "celulas" not in doc.elements[0].propriedades


@pytest.mark.parametrize("cabecalho", [False, True])
def test_a_tabela_lida_do_editor_e_a_mesma(qtbot, tmp_path, cabecalho):
    doc = _documento(celulas=CELULAS, **({"cabecalho": True} if cabecalho else {}))
    antes = dict(doc.elements[0].propriedades)
    ws = _area(qtbot, doc)
    for zoom in (100, 150):
        ws.definir_zoom_do_texto(zoom)
        ws.sincronizar_pagina()
        assert doc.elements[0].propriedades == antes
    salvar(doc, tmp_path / "d.json")
    assert abrir(tmp_path / "d.json").elements[0].propriedades == antes


def test_a_tabela_sem_formatacao_grava_o_de_sempre(qtbot):
    doc = _documento()
    _area(qtbot, doc).sincronizar_pagina()
    assert set(doc.elements[0].propriedades) == {"rows"}


def test_a_formatacao_acompanha_a_celula_quando_entra_uma_linha(qtbot):
    doc = _documento(celulas={"1,0": {"negrito": [[0, 8]]}})
    ws = _area(qtbot, doc)
    _na_celula(ws, 0, 0)
    ws.acoes["linha_abaixo"].trigger()
    assert doc.elements[0].propriedades["celulas"] == {"2,0": {"negrito": [[0, 8]]}}


def test_marcar_e_desmarcar_o_cabecalho(qtbot):
    doc = _documento()
    ws = _area(qtbot, doc)
    acao = ws.acoes["cabecalho_da_tabela"]
    _na_celula(ws, 0, 0)
    assert acao.isEnabled() and not acao.isChecked()
    acao.trigger()
    assert doc.elements[0].propriedades["cabecalho"] is True
    assert "celulas" not in doc.elements[0].propriedades      # o negrito é do cabeçalho
    _na_celula(ws, 0, 0, tudo=True)
    assert acao.isChecked() and ws.editor.textCursor().charFormat().fontWeight() >= 600
    acao.trigger()
    assert set(doc.elements[0].propriedades) == {"rows"}
    ws.desfazer()
    assert doc.elements[0].propriedades["cabecalho"] is True


def test_cabecalho_fora_da_tabela_avisa(qtbot):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "prosa"}))
    ws = _area(qtbot, doc)
    assert ws.tabelas.cabecalho(True) is False and not ws.acoes["cabecalho_da_tabela"].isEnabled()


# ---------------------------------------------------------------- as saídas

def test_o_html_leva_a_formatacao_as_duas_linhas_e_o_cabecalho():
    saida = ee.exportar_html(_documento(celulas=CELULAS, cabecalho=True), titulo="L")
    assert "<th scope='col'>lance</th><th scope='col' style=\"text-align:center\">valor</th>" in saida
    assert "<strong>1.e</strong>" in saida and "color:#ff0000" in saida
    assert "<td style=\"text-align:right\"><em>W: 1</em><br>B: 0</td>" in saida
    sem = ee.exportar_html(_documento(), titulo="L")
    assert "<th" not in sem and "<td>W: 1<br>B: 0</td>" in sem


def test_o_epub_leva_a_formatacao_e_o_cabecalho(tmp_path):
    ee.exportar_epub(_documento(celulas=CELULAS, cabecalho=True), tmp_path / "a.epub", titulo="L")
    assert ee.validar_exportacao(tmp_path / "a.epub", "epub") == []
    with zipfile.ZipFile(tmp_path / "a.epub") as z:
        texto = "".join(z.read(n).decode() for n in z.namelist() if "capitulo-" in n)
    assert texto.count('<th scope="col"') == 2 and "<thead><tr>" in texto
    assert "<strong>1.e</strong>" in texto and "<em>W: 1</em><br/>B: 0</td>" in texto


def test_a_tabela_da_leitura_sai_no_epub_como_sempre():
    from core.pagina import Tabela

    assert epub.xhtml_da_tabela(Tabela([["a", "b\nc"], ["d"]])) == (
        '<table class="tabela"><tbody><tr><td>a</td><td>b<br/>c</td></tr>'
        "<tr><td>d</td><td></td></tr></tbody></table>")
    assert epub.xhtml_da_tabela(Tabela([])) == ""


def test_o_docx_leva_a_formatacao_e_repete_o_cabecalho(tmp_path):
    ee.exportar_docx(_documento(celulas=CELULAS, cabecalho=True), tmp_path / "a.docx", titulo="L")
    assert ee.validar_exportacao(tmp_path / "a.docx", "docx") == []
    tabela = Document(str(tmp_path / "a.docx")).tables[0]
    assert all(run.bold for celula in tabela.rows[0].cells for run in celula.paragraphs[0].runs)
    assert [r.text for r in tabela.cell(1, 0).paragraphs[0].runs if r.bold] == ["1.e"]
    assert tabela.cell(1, 1).text == "W: 1\nB: 0"
    assert tabela.cell(1, 1).paragraphs[0].alignment is not None
    with zipfile.ZipFile(tmp_path / "a.docx") as z:
        assert z.read("word/document.xml").decode().count("<w:tblHeader/>") == 1


def test_a_pagina_so_de_tabela_sai_no_docx(tmp_path):
    from core.pagina import PaginaExtraida, Paragrafo, Tabela

    from abbychess import exportar

    paginas = [PaginaExtraida(numero=0, blocos=[Tabela([["a", "b"]])]),
               PaginaExtraida(numero=1, blocos=[Paragrafo(texto="prosa")])]
    exportar.exportar_docx(paginas, tmp_path / "a.docx", titulo="L")
    assert [t.cell(0, 1).text for t in Document(str(tmp_path / "a.docx")).tables] == ["b"]
    assert ee.validar_exportacao(tmp_path / "a.docx", "docx") == []


def test_o_pdf_sem_interface_leva_o_negrito_da_celula(tmp_path):
    ee.exportar_pdf(_documento(celulas={"1,0": {"negrito": [[0, 8]]}}), tmp_path / "a.pdf", titulo="L")
    with fitz.open(tmp_path / "a.pdf") as pdf:
        fontes = {s["text"].strip(): s["flags"] & fitz.TEXT_FONT_BOLD for b in pdf[0].get_text("dict")["blocks"]
                  for linha in b.get("lines", ()) for s in linha["spans"]}
    assert fontes["1.e4 e5!"] and not fontes["lance"]


def test_o_cabecalho_repete_na_folha_seguinte(qtbot, tmp_path):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("table", propriedades={
        "rows": [["CABECA", "x"]] + [[f"linha {n}", "y"] for n in range(90)], "cabecalho": True}))
    _area(qtbot, doc).impressao.gravar_pdf(str(tmp_path / "a.pdf"))
    with fitz.open(tmp_path / "a.pdf") as pdf:
        assert pdf.page_count > 1 and all("CABECA" in pagina.get_text() for pagina in pdf)
