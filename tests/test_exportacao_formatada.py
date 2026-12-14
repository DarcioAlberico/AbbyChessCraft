"""A formatação feita no editor do modo editorial chega ao DOCX, ao EPUB e ao HTML."""
import zipfile

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

from abbychess import exportador_editorial as ee
from abbychess import formatacao_editorial as fe
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

TEXTO = "Rei forte e bispo fraco"


def _documento():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("heading", propriedades={"text": "Capítulo", "nivel": 1}))
    doc.inserir(ElementoEditorial("paragraph", propriedades={
        "text": TEXTO, "negrito": [[0, 3]], "sublinhado": [[4, 9]],
        "formatos": [[12, 17, {"cor": "#c00000", "tamanho": 14, "fonte": "Arial", "tachado": True,
                               "fundo": "#ffff00"}],
                     [18, 23, {"cor": "red;}body{x:1", "va": "super"}]],
        "alinhamento": "center", "recuo": 18, "espacamento": 1.5, "espaco_depois": 12}))
    return doc


def test_os_trechos_sao_cortados_nos_limites_dos_formatos():
    formatos = [(2, 5, {"cor": "#112233"})]
    pedacos = list(fe.com_formatos([("abcdefg", "m")], formatos))
    assert [(p, a) for p, _m, a in pedacos] == [("ab", {}), ("cde", {"cor": "#112233"}), ("fg", {})]
    assert fe.css_do_trecho({"cor": "red;}x", "fonte": "Ar'ial", "tamanho": "x"}) == ""
    assert fe.css_do_paragrafo({"alinhamento": "center", "recuo": 18}) == "text-align:center;margin-left:18pt"


def test_html_leva_negrito_sublinhado_cor_e_alinhamento():
    html = ee.exportar_html(_documento(), titulo="Livro")
    assert "<strong>Rei</strong>" in html and "<u>forte</u>" in html
    assert ('<span style="font-family:\'Arial\';font-size:14pt;color:#c00000;background-color:#ffff00;'
            'text-decoration:line-through">bispo</span>') in html
    assert "text-align:center;margin-left:18pt;margin-bottom:12pt;line-height:1.5" in html
    assert "red;}" not in html
    assert '<span style="vertical-align:super;font-size:smaller">fraco</span>' in html


def test_docx_leva_a_formatacao_direta_e_a_do_paragrafo(tmp_path):
    caminho = tmp_path / "livro.docx"
    ee.exportar_docx(_documento(), caminho, titulo="Livro")
    paragrafo = next(p for p in docx.Document(str(caminho)).paragraphs if p.text == TEXTO)
    runs = {r.text: r for r in paragrafo.runs}
    assert runs["Rei"].bold and runs["forte"].underline
    bispo = runs["bispo"]
    assert bispo.font.name == "Arial" and bispo.font.size == Pt(14) and bispo.font.strike
    assert bispo.font.color.rgb == RGBColor(0xC0, 0x00, 0x00)
    assert 'w:fill="FFFF00"' in bispo.element.xml
    assert runs["fraco"].font.superscript and runs["fraco"].font.color.rgb is None
    formato = paragrafo.paragraph_format
    assert formato.alignment == WD_ALIGN_PARAGRAPH.CENTER
    assert formato.left_indent == Pt(18) and formato.space_after == Pt(12)
    assert formato.line_spacing == 1.5


def test_epub_leva_a_formatacao_em_css(tmp_path):
    caminho = tmp_path / "livro.epub"
    ee.exportar_epub(_documento(), caminho, titulo="Livro")
    with zipfile.ZipFile(caminho) as z:
        xhtml = "".join(z.read(n).decode("utf-8") for n in z.namelist() if n.endswith(".xhtml"))
    assert '<p style="text-align:center;margin-left:18pt;margin-bottom:12pt;line-height:1.5">' in xhtml
    assert "color:#c00000" in xhtml and "<strong>Rei</strong>" in xhtml and "<u>forte</u>" in xhtml
    assert "red;}" not in xhtml
