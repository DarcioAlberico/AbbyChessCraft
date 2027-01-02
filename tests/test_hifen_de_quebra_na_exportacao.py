"""A edição com as linhas do impresso, nas saídas que as juntam: a palavra que o hífen partia
volta inteira, como na leitura em texto corrido, e a formatação acompanha o texto."""
import zipfile
from copy import deepcopy

import fitz
import pytest
from core.pagina import PaginaExtraida
from docx import Document

from abbychess import exportador_editorial as ee
from abbychess import exportar as ex
from abbychess.importador_editorial import importar_paginas
from abbychess.modelo_editorial import LINHAS_CORRIDAS, ElementoEditorial, novo_documento, salvar
from abbychess.montagem import ParagrafoExportado
from abbychess.paragrafos_da_edicao import com_linhas_juntas

IMPRESSO = "O texto com hi-\nfen segue em\nCaro-\nKann e bem-\nvindo"
JUNTO = "O texto com hifen segue em Caro- Kann e bemvindo"


def _documento(texto=IMPRESSO, **props):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": texto, **props}))
    return doc


def test_docx_epub_e_html_juntam_a_palavra(tmp_path):
    doc = _documento(negrito=[[12, 19]], formatos=[[16, 19, {"cor": "#c00000"}]])
    antes = deepcopy(doc.to_dict())
    ee.exportar_docx(doc, tmp_path / "a.docx", titulo="T")
    [paragrafo] = Document(str(tmp_path / "a.docx")).paragraphs
    assert paragrafo.text == JUNTO
    assert "".join(r.text for r in paragrafo.runs if r.bold) == "hifen"
    assert [r.text for r in paragrafo.runs if r.font.color.rgb is not None] == ["fen"]
    ee.exportar_epub(doc, tmp_path / "a.epub", titulo="T")
    with zipfile.ZipFile(tmp_path / "a.epub") as z:
        capitulo = z.read("OEBPS/texto/capitulo-001.xhtml").decode()
    assert '<strong>hi</strong><span style="color:#c00000"><strong>fen</strong></span>' in capitulo
    assert "Caro- Kann e bemvindo" in ee.exportar_html(doc, titulo="T")
    assert doc.to_dict() == antes, "exportar não muda a edição"


def test_o_pdf_continua_com_as_linhas_do_impresso(tmp_path):
    ee.exportar_pdf(_documento(), tmp_path / "a.pdf", titulo="T")
    with fitz.open(tmp_path / "a.pdf") as pdf:
        assert "hi-\nfen segue em\nCaro-\nKann" in pdf[0].get_text()


@pytest.mark.parametrize("manter", [False, True])
def test_a_exportacao_do_livro_segue_a_opcao(tmp_path, manter):
    caminho = tmp_path / "edicao" / "documento-editorial.json"
    salvar(_documento(), caminho, backup=False)
    paginas = ee.paginas_da_edicao(caminho, manter_quebras=manter)
    assert ex.texto_do_livro(paginas).strip() == (IMPRESSO if manter else JUNTO)


def test_os_duvidosos_da_leitura_ficam_no_lugar_e_o_sumario_segue_o_titulo():
    lidos = [ParagrafoExportado("Par-\ntidas", titulo=True, nivel=1),
             ParagrafoExportado(IMPRESSO, duvidosos=[(12, 19), (28, 30)])]
    doc = com_linhas_juntas(importar_paginas("p", [PaginaExtraida(0, lidos)]))
    titulo, corpo = ee.paginas_do_documento(doc)[0].blocos
    assert [corpo.texto[a:b] for a, b in corpo.duvidosos] == ["hifen", IMPRESSO[28:30].replace("\n", " ")]
    assert titulo.texto == "Partidas"
    assert [e.propriedades["title"] for e in doc.elements if e.tipo == "section"] == ["Partidas"]


def test_o_texto_corrido_fica_com_as_quebras_do_usuario():
    doc = novo_documento("p", linhas=LINHAS_CORRIDAS)
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "verso-\num"}))
    assert com_linhas_juntas(doc) is doc
