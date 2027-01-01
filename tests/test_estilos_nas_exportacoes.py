"""Os estilos de parágrafo do modo de edição (Nota, Legenda, Cabeçalho...) nas saídas: a
aparência que o editor mostra chega ao DOCX, ao EPUB, ao HTML e ao PDF da CLI."""
import zipfile

import fitz
import pytest
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH

from abbychess import estilos_editoriais as es
from abbychess import exportador_editorial as ee
from abbychess import previa
from abbychess.app import editor_rico as er
from abbychess.modelo_editorial import ElementoEditorial, adicionar_estilo, novo_documento


def _e(tipo, texto, estilo=None, **props):
    return ElementoEditorial(tipo, estilo=estilo, propriedades={"text": texto, **props})


def _documento(*elementos):
    doc = novo_documento("p")
    for e in elementos:
        doc.inserir(e)
    return doc


@pytest.fixture
def documento():
    return _documento(_e("heading", "Abertura", "Título 1", nivel=1, alinhamento="center"),
                      _e("paragraph", "prosa comum"),
                      _e("note", "uma nota", "Nota"),
                      _e("caption", "a legenda reta", "Legenda", formatos=[[10, 14, {"italico": False}]]),
                      _e("paragraph", "no alto", "Cabeçalho", papel="header"))


def _epub(doc, tmp_path):
    ee.exportar_epub(doc, tmp_path / "x.epub", titulo="T")
    with zipfile.ZipFile(tmp_path / "x.epub") as z:
        capitulos = "".join(z.read(n).decode() for n in z.namelist() if "capitulo-" in n)
        return capitulos, z.read("OEBPS/estilo.css").decode()


def _regra(css, nome):
    return css.split(f".{es.classe(nome)}{{")[1].split("}")[0]


def test_o_estilo_das_saidas_e_o_aspecto_do_editor():
    doc = _documento()
    doc.styles["Nota"].update(font="Arial", color="#112233", spacing=1.5, first_indent=7, align="right")
    for nome in ("Nota", "Legenda", "Cabeçalho", "Rodapé", "Tabela"):
        estilo, asp = es.estilo_do_elemento(_e("paragraph", "x", nome), doc.styles), er.aspecto(doc.styles, nome)
        assert estilo.proporcao * er.aspecto(doc.styles, "Corpo").tamanho == pytest.approx(asp.tamanho)
        assert estilo.letra.get("negrito", False) == asp.negrito
        assert estilo.letra.get("italico", False) == asp.italico
        assert estilo.letra.get("fonte", "Georgia") == asp.fonte and estilo.letra.get("cor", "") == asp.cor
        assert estilo.paragrafo.get("espacamento", 1.0) == asp.espacamento
        assert [estilo.paragrafo[k] for k in ("alinhamento", "recuo_primeira", "espaco_antes", "espaco_depois")
                ] == [asp.alinhamento, asp.primeira, asp.antes, asp.depois]


@pytest.mark.parametrize("elemento", [
    _e("paragraph", "x"), _e("heading", "x", "Título 2"), _e("paragraph", "x", "Sumiu"),
    ElementoEditorial("image", estilo="Nota"), ElementoEditorial("table", propriedades={"rows": [["a"]]})])
def test_corpo_titulo_e_objeto_ficam_com_o_desenho_do_formato(elemento):
    assert es.estilo_do_elemento(elemento, novo_documento("p").styles) is None


def test_o_tipo_e_o_papel_dao_o_estilo_de_quem_nao_tem_um():
    estilos = novo_documento("p").styles
    assert es.estilo_do_elemento(_e("note", "x"), estilos).nome == "Nota"
    assert es.estilo_do_elemento(_e("paragraph", "x", papel="footer"), estilos).nome == "Rodapé"


def test_classes_de_nomes_parecidos_sao_diferentes():
    nomes = ("Nota", "Ênfase", "Enfase", "Meu estilo", "Meu-estilo", "例")
    classes = [es.classe(n) for n in nomes]
    assert len(set(classes)) == len(nomes) and classes[0] == "estilo-Nota"
    assert all(c.isascii() and " " not in c for c in classes)


def test_docx_ganha_os_estilos_do_word(documento, tmp_path):
    ee.exportar_docx(documento, tmp_path / "x.docx", titulo="T")
    titulo, prosa, nota, legenda, alto = Document(str(tmp_path / "x.docx")).paragraphs
    assert [p.style.name for p in (titulo, prosa, nota, legenda, alto)] == [
        "Heading 1", "Normal", "Nota", "Legenda", "Cabeçalho"]
    assert nota.style.font.size.pt == 9.5 and nota.style.paragraph_format.first_line_indent.pt == 0
    assert legenda.style.font.italic and legenda.style.paragraph_format.alignment == WD_ALIGN_PARAGRAPH.CENTER
    assert [(r.text, r.italic) for r in legenda.runs] == [("a legenda ", None), ("reta", False)]
    assert str(alto.style.font.color.rgb) == "777777"
    assert ee.validar_exportacao(tmp_path / "x.docx", "docx") == []


def test_docx_sem_estilo_nao_ganha_nenhum_e_o_nome_do_word_nao_se_perde(tmp_path):
    ee.exportar_docx(_documento(_e("paragraph", "só prosa")), tmp_path / "a.docx", titulo="T")
    assert "Nota" not in Document(str(tmp_path / "a.docx")).styles
    doc = _documento()
    adicionar_estilo(doc, "Quote", {"size": 22, "bold": True})
    doc.inserir(_e("paragraph", "citado", "Quote"))
    ee.exportar_docx(doc, tmp_path / "b.docx", titulo="T")
    citado = Document(str(tmp_path / "b.docx")).paragraphs[0]
    assert (citado.style.name, citado.style.font.size.pt, citado.style.font.bold) == ("Quote 2", 22, True)


def test_epub_tem_a_classe_a_regra_e_o_titulo_centralizado(documento, tmp_path):
    capitulos, css = _epub(documento, tmp_path)
    assert '<p class="estilo-Nota">uma nota</p>' in capitulos and "<p>prosa comum</p>" in capitulos
    assert '<h1 id="t1" style="text-align:center">Abertura</h1>' in capitulos
    assert "font-size:0.864em" in _regra(css, "Nota") and "text-align:left" in _regra(css, "Nota")
    assert "font-style:italic" in _regra(css, "Legenda") and "color:#777777" in _regra(css, "Cabeçalho")
    assert "estilo-Rodape" not in css
    assert ee.validar_exportacao(tmp_path / "x.epub", "epub") == []


def test_html_tem_a_classe_e_a_regra(documento):
    saida = ee.exportar_html(documento, titulo="T")
    assert "<aside class='editorial-style estilo-Nota'" in saida
    assert "<p class='editorial-style' data-corpo" in saida
    assert "text-align:center" in _regra(saida, "Legenda")


def test_a_previa_mostra_o_estilo_no_navegador_do_qt(qtbot, documento):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QTextDocument

    visto = QTextDocument()
    visto.setHtml(previa.html_do_livro(ee.paginas_do_documento(documento), [], "T"))
    blocos, bloco = {}, visto.begin()
    while bloco.isValid():
        blocos[bloco.text()] = bloco
        bloco = bloco.next()
    assert blocos["uma nota"].begin().fragment().charFormat().fontPointSize() == pytest.approx(7.77)
    assert blocos["a legenda reta"].blockFormat().alignment() & Qt.AlignmentFlag.AlignHCenter
    assert blocos["Abertura"].blockFormat().alignment() & Qt.AlignmentFlag.AlignHCenter
    assert blocos["no alto"].begin().fragment().charFormat().foreground().color().name() == "#777777"


def test_pdf_da_cli_mostra_o_estilo(documento, tmp_path):
    ee.exportar_pdf(documento, tmp_path / "x.pdf", titulo="T")
    with fitz.open(tmp_path / "x.pdf") as pdf:
        largura = pdf[0].rect.width
        trechos = {s["text"].strip(): s for b in pdf[0].get_text("dict")["blocks"] for linha in b["lines"]
                   for s in linha["spans"] if s["text"].strip()}
    assert trechos["prosa comum"]["size"] == pytest.approx(11)
    assert trechos["uma nota"]["size"] == pytest.approx(9.5, abs=0.05)
    assert trechos["no alto"]["color"] == 0x777777
    assert "Italic" in trechos["a legenda"]["font"] and "Italic" not in trechos["reta"]["font"]
    assert trechos["a legenda"]["bbox"][0] > largura / 3
