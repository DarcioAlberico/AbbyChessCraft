"""A janela "Estilos do livro": mudar e criar estilos de parágrafo, e o que muda nas saídas."""
import zipfile

import fitz
import pytest
from docx import Document
from PySide6.QtGui import QTextDocument

from abbychess import estilos_editoriais as es
from abbychess import exportador_editorial as ee
from abbychess import previa
from abbychess.app import editor_rico as er
from abbychess.app.estilos_na_edicao import DialogoDeEstilos, problema_do_nome
from abbychess.app.workspace_edicao_texto import JanelaEdicaoTexto
from abbychess.modelo_editorial import (LINHAS_CORRIDAS, LINHAS_IMPRESSAS, ElementoEditorial,
                                        novo_documento)


def _documento(linhas=LINHAS_IMPRESSAS):
    doc = novo_documento("p", linhas=linhas)
    for e in (ElementoEditorial("heading", estilo="Título 1", propriedades={"text": "Abertura", "nivel": 1}),
              ElementoEditorial("paragraph", estilo="Corpo", propriedades={"text": "prosa comum"}),
              ElementoEditorial("note", estilo="Nota", propriedades={"text": "uma nota"}),
              ElementoEditorial("table", propriedades={"rows": [["a1", "b1"], ["a2", "b2"]], "cabecalho": True})):
        doc.inserir(e)
    return doc


@pytest.fixture
def mudado():
    doc = _documento()
    doc.styles["Título 1"].update(size=33, bold=False, color="#aa0000", font="Arial")
    doc.styles["Corpo"].update(size=22, align="center")
    doc.styles["Tabela"].update(italic=True, align="right", space_after=30)
    return doc


def _epub(doc, pasta):
    ee.exportar_epub(doc, pasta / "x.epub", titulo="T")
    assert ee.validar_exportacao(pasta / "x.epub", "epub") == []
    with zipfile.ZipFile(pasta / "x.epub") as z:
        return ("".join(z.read(n).decode() for n in z.namelist() if "capitulo-" in n),
                z.read("OEBPS/estilo.css").decode())


@pytest.mark.parametrize("linhas", [LINHAS_IMPRESSAS, LINHAS_CORRIDAS])
def test_os_de_fabrica_ficam_com_o_desenho_do_formato(linhas, tmp_path):
    doc = _documento(linhas)
    assert [es.estilo_do_elemento(e, doc.styles, linhas) and es.nome_do_estilo(e) for e in doc.elements
            ] == [None, None, "Nota", None]
    capitulos, css = _epub(doc, tmp_path)
    assert '<table class="tabela">' in capitulos and "estilo-Corpo" not in capitulos + css


def test_so_o_que_mudou_sai_por_cima_do_formato(mudado):
    titulo, corpo, nota, tabela = (es.estilo_do_elemento(e, mudado.styles) for e in mudado.elements)
    assert (titulo.proporcao, titulo.paragrafo) == (3, {})
    assert titulo.letra == {"negrito": False, "cor": "#aa0000", "fonte": "Arial"}
    assert (corpo.proporcao, corpo.letra, corpo.paragrafo) == (2, {}, {"alinhamento": "center"})
    assert nota.proporcao == pytest.approx(9.5 / 11), "a nota não cresce com o corpo"
    assert (tabela.proporcao, tabela.letra, tabela.paragrafo) == (None, {"italico": True}, {"alinhamento": "right"})


def test_docx(mudado, tmp_path):
    mudado.styles["Destaque"] = {**mudado.styles["Título 1"], "size": 44}
    mudado.inserir(ElementoEditorial("heading", estilo="Destaque", propriedades={"text": "Meu", "nivel": 1}))
    ee.exportar_docx(mudado, tmp_path / "x.docx", titulo="T")
    assert ee.validar_exportacao(tmp_path / "x.docx", "docx") == []
    doc = Document(str(tmp_path / "x.docx"))
    titulo, corpo, _nota, meu = doc.paragraphs
    assert titulo.style.name == "Heading 1" and titulo.style.font.size.pt == 33
    assert titulo.style.font.bold is False and str(titulo.style.font.color.rgb) == "AA0000"
    fontes = titulo.style.element.rPr.rFonts.attrib
    assert titulo.style.font.name == "Arial" and not [a for a in fontes if a.endswith("Theme")]
    assert corpo.style.name == "Corpo" and corpo.style.font.size.pt == 22
    assert (meu.style.name, meu.style.base_style.name, meu.style.font.size.pt) == ("Destaque", "Heading 1", 44)
    celula = doc.tables[0].cell(1, 0).paragraphs[0]
    assert celula.style.name == "Tabela" and celula.style.font.italic


def test_epub_e_html(mudado, tmp_path):
    capitulos, css = _epub(mudado, tmp_path)
    assert '<p class="estilo-Corpo">prosa comum</p>' in capitulos
    assert f'class="{es.classe("Título 1")}">Abertura</h1>' in capitulos
    assert '<table class="tabela estilo-Tabela">' in capitulos and "text-align:right\">a1</th>" in capitulos
    assert ".estilo-Corpo{font-size:2em;text-align:center}" in css
    assert ".estilo-Tabela td,.estilo-Tabela th{font-style:italic;text-align:right}" in css
    html = ee.exportar_html(mudado, titulo="T")
    assert "h1[class='editorial-style']{font-size:3em;" in html and "p[data-corpo]{font-size:2em;" in html
    assert "table td,table th{font-style:italic" in html


def test_pdf_da_cli(mudado, tmp_path):
    ee.exportar_pdf(mudado, tmp_path / "x.pdf", titulo="T")
    with fitz.open(tmp_path / "x.pdf") as pdf:
        trechos = {s["text"].strip(): s for b in pdf[0].get_text("dict")["blocks"] for linha in b["lines"]
                   for s in linha["spans"] if s["text"].strip()}
    assert trechos["Abertura"]["size"] == pytest.approx(33) and trechos["Abertura"]["color"] == 0xAA0000
    assert "Bold" not in trechos["Abertura"]["font"]
    assert trechos["prosa comum"]["size"] == pytest.approx(22)
    assert trechos["uma nota"]["size"] == pytest.approx(9.5, abs=0.05)
    assert "Italic" in trechos["a2"]["font"]


def test_previa(qtbot, mudado):
    visto = QTextDocument()
    visto.setHtml(previa.html_do_livro(ee.paginas_do_documento(mudado), [], "T"))
    formatos, bloco = {}, visto.begin()
    while bloco.isValid():
        if bloco.text():
            formatos[bloco.text()] = bloco.begin().fragment().charFormat()
        bloco = bloco.next()
    assert formatos["Abertura"].fontPointSize() == pytest.approx(27, abs=0.1)
    assert formatos["prosa comum"].fontPointSize() == pytest.approx(18, abs=0.1)
    assert formatos["a2"].fontItalic() and not formatos["prosa comum"].fontItalic()


# ---------------------------------------------------------------- a janela

@pytest.fixture
def janela(qtbot):
    j = JanelaEdicaoTexto(_documento())
    qtbot.addWidget(j)
    yield j
    j.workspace.sujo = False                        # fechar sem a pergunta de gravar


@pytest.mark.parametrize("nome, serve", [("Citação", True), ("", False), ("nota", False), ("Título 4", False),
                                         ("Título longo", True)])
def test_nomes(nome, serve):
    assert (problema_do_nome(nome, ["Corpo", "Nota"]) == "") is serve


def test_a_janela_muda_cria_apaga_e_restaura_numa_copia(qtbot):
    doc = _documento()
    antes = {n: dict(d) for n, d in doc.styles.items()}
    d = DialogoDeEstilos(doc.styles, doc.linhas, {"Nota"}, "Nota")
    qtbot.addWidget(d)
    assert d.nome == "Nota" and d.estilos == antes, "abrir não muda nada"
    assert not d.apagar.isEnabled() and not d.restaurar.isEnabled()
    d.numeros["size"].setValue(14)
    d.marcas["bold"].setChecked(True)
    d.alinhamento.setCurrentIndex(d.alinhamento.findData("right"))
    assert es.mudancas("Nota", d.estilos["Nota"], doc.linhas) == {"size": 14, "bold": True, "align": "right"}
    assert d.amostra.textCursor().charFormat().fontPointSize() == 14
    assert d.criar("  Minha   citação ") == "" and d.nome == "Minha citação" and d.apagar.isEnabled()
    assert d.criar("minha citação") != ""
    assert d.estilos["Minha citação"]["size"] == 14
    d.apagar_o_escolhido()
    assert "Minha citação" not in d.estilos and d.nome in d.estilos
    d.escolher("Nota")
    d.restaurar_o_escolhido()
    assert d.estilos == antes and d.numeros["size"].value() == 9.5
    d.escolher("Tabela")
    assert d.numeros["size"].isEnabled() and not d.numeros["space_after"].isEnabled()
    assert doc.styles == antes


def test_trocar_os_estilos_redesenha_a_pagina_e_se_desfaz(janela):
    area = janela.workspace
    estilos = {n: dict(d) for n, d in area.documento.styles.items()}
    assert not area.configurar_estilos(estilos), "iguais: nada a desfazer"
    estilos["Corpo"]["size"] = 15
    estilos["Citação"] = es.completa(estilos["Nota"])
    assert area.configurar_estilos(estilos)
    bloco = er_bloco(area, "prosa comum")
    assert bloco.begin().fragment().charFormat().fontPointSize() == pytest.approx(15 * area.escala)
    area.sincronizar_pagina()
    assert "formatos" not in area.documento.elements[1].propriedades, "o tamanho é do estilo"
    assert area.estilo.findText("Citação") >= 0
    area.desfazer()
    assert area.documento.styles["Corpo"]["size"] == 11 and area.estilo.findText("Citação") < 0
    area.refazer()
    assert area.documento.styles["Corpo"]["size"] == 15 and area.estilo.findText("Citação") >= 0


def er_bloco(area, texto):
    bloco = area.editor.document().begin()
    while bloco.isValid() and bloco.text() != texto:
        bloco = bloco.next()
    assert bloco.blockFormat().stringProperty(er.PROP_ESTILO)
    return bloco


def test_o_menu_mostra_o_estilo_novo(janela):
    area = janela.workspace
    formatar = next(a.menu() for a in janela.menuBar().actions() if a.text() == "F&ormatar")
    estilos = next(a.menu() for a in formatar.actions() if a.text() == "Estilo do parágrafo")
    area.configurar_estilos({**area.documento.styles, "Citação": es.completa({})})
    estilos.aboutToShow.emit()
    nomes = [a.text() for a in estilos.actions()]
    assert nomes.count("Citação") == 1 and nomes.count("Nota") == 1
    assert area.acoes["configurar_estilos"] in formatar.actions()


def test_recriar_o_livro_guarda_os_estilos_do_usuario(janela):
    area = janela.workspace
    area.configurar_estilos({**area.documento.styles, "Citação": es.completa({"size": 9}),
                             "Corpo": {**area.documento.styles["Corpo"], "font": "Arial"}})
    area.substituir_documento(_documento(LINHAS_CORRIDAS))
    assert area.documento.styles["Citação"]["size"] == 9
    corpo = area.documento.styles["Corpo"]
    assert (corpo["font"], corpo["align"]) == ("Arial", "justify"), "a fonte dele, no desenho do texto corrido"
