"""As listas do modo de edição nas saídas: marcadores e números no HTML, no EPUB, no DOCX e no
PDF da CLI, iguais aos que o editor mostra."""
import re
import zipfile
from xml.etree import ElementTree

import fitz
import pytest
from docx import Document
from docx.oxml.ns import qn

from abbychess import exportador_editorial as ee
from abbychess import listas_editorial as li
from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

#: (texto, estilo, nível) -> o rótulo esperado
CASO = (("um", "decimal", 1, "1."), ("dois", "decimal", 1, "2."), ("sub a", "lower-alpha", 2, "a."),
        ("sub b", "lower-alpha", 2, "b."), ("fundo", "lower-roman", 3, "i."), ("tres", "decimal", 1, "3."),
        ("prosa", "", 0, ""), ("outra", "decimal", 1, "1."), ("ponto", "disc", 1, "•"),
        ("ponto dois", "disc", 1, "•"), ("solto", "upper-roman", 2, "I."))


def _documento(caso=CASO, **mais):
    doc = novo_documento("p")
    for texto, estilo, nivel, _r in caso:
        props = {"text": texto, **({"lista": estilo, "nivel_lista": nivel} if estilo else {}), **mais}
        doc.inserir(ElementoEditorial("paragraph", propriedades=props))
    return doc


def _rotulos(doc):
    itens = li.itens(doc.elements)
    return [li.rotulo(itens[e.id]) if e.id in itens else "" for e in doc.elements]


def _equilibrado(marcacao):
    corpo = re.sub(r"<(meta|br|hr|img)[^>]*>", "", marcacao[marcacao.index("<body>"):marcacao.index("</html>")])
    return ElementTree.fromstring(corpo.replace("data-corpo ", ""))


def test_os_numeros_sao_os_do_editor(qtbot):
    doc = _documento()
    assert _rotulos(doc) == [r for *_x, r in CASO]
    ws = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(ws)
    bloco, vistos = ws.editor.document().begin(), []
    while bloco.isValid():
        lista = bloco.textList()
        vistos.append(lista.itemText(bloco).strip() if lista is not None else "")
        bloco = bloco.next()
    numerados = [(v, r) for v, (_t, estilo, _n, r) in zip(vistos, CASO) if estilo not in li.MARCADORES]
    assert all(visto == rotulo for visto, rotulo in numerados), vistos
    ws.sincronizar_pagina()
    assert [(e.propriedades.get("lista", ""), e.propriedades.get("nivel_lista", 0))
            for e in doc.elements] == [(estilo, nivel) for _t, estilo, nivel, _r in CASO]


@pytest.mark.parametrize("numero, letras, romano", [(1, "a.", "i."), (26, "z.", "xxvi."), (27, "aa.", "xxvii."),
                                                    (49, "aw.", "xlix."), (1994, "bxr.", "mcmxciv.")])
def test_letras_e_romanos(numero, letras, romano):
    assert li.rotulo(li.Item("lower-alpha", 1, numero, "g")) == letras
    assert li.rotulo(li.Item("upper-roman", 1, numero, "g")) == romano.upper()


def test_o_html_aninha_as_listas():
    saida = ee.exportar_html(_documento(), titulo="L")
    corpo = _equilibrado(saida)
    primeira = corpo.find("ol")
    assert ["".join(p.itertext()) for p in primeira.findall("li/p")] == ["um", "dois", "tres"]
    sub = primeira.findall("li")[1].find("ol")
    assert [p.text for p in sub.findall("li/p")] == ["sub a", "sub b"] and "lower-alpha" in sub.get("style")
    assert sub.findall("li")[1].find("ol/li/p").text == "fundo"
    assert len(corpo.findall("ol")) == 2 and len(corpo.findall("ul/li")) == 2
    assert corpo.findall("ul/li")[1].find("ol/li/p").text == "solto"


def test_o_epub_leva_as_listas_e_pula_o_item_vazio(tmp_path):
    caso = (("um", "decimal", 1, ""), ("", "decimal", 1, ""), ("tres", "decimal", 1, ""))
    for n, doc in enumerate((_documento(), _documento(caso))):
        ee.exportar_epub(doc, tmp_path / f"{n}.epub", titulo="L")
        assert ee.validar_exportacao(tmp_path / f"{n}.epub", "epub") == []
    textos = []
    for n in range(2):
        with zipfile.ZipFile(tmp_path / f"{n}.epub") as z:
            textos.append("".join(z.read(x).decode() for x in z.namelist() if "capitulo-" in x))
    assert textos[0].count("<li>") == 10 and textos[0].count("<ul") == 1
    assert '<li value="3">' in textos[1] and textos[1].count("<li>") == 1


def test_o_titulo_numerado_abre_o_capitulo_e_a_lista_continua(tmp_path):
    doc = _documento((("um", "decimal", 1, ""), ("Capítulo", "decimal", 1, ""), ("tres", "decimal", 1, "")))
    doc.elements[1].tipo = "heading"
    doc.elements[1].propriedades["nivel"] = 1
    assert _rotulos(doc) == ["1.", "2.", "3."]
    _equilibrado(ee.exportar_html(doc, titulo="L"))
    ee.exportar_epub(doc, tmp_path / "a.epub", titulo="L")
    assert ee.validar_exportacao(tmp_path / "a.epub", "epub") == []
    with zipfile.ZipFile(tmp_path / "a.epub") as z:
        texto = "".join(z.read(x).decode() for x in z.namelist() if "capitulo-" in x)
    assert 'start="2"' in texto and 'start="3"' in texto


def test_o_docx_usa_a_numeracao_do_word(tmp_path):
    ee.exportar_docx(_documento(), tmp_path / "a.docx", titulo="L")
    assert ee.validar_exportacao(tmp_path / "a.docx", "docx") == []
    doc = Document(str(tmp_path / "a.docx"))
    raiz = doc.part.numbering_part.element
    formatos = {a.get(qn("w:abstractNumId")): a.find(qn("w:lvl")).find(qn("w:numFmt")).get(qn("w:val"))
                for a in raiz.findall(qn("w:abstractNum"))}
    lidos = {}
    for p in doc.paragraphs:
        num = p._p.pPr.numPr if p._p.pPr is not None else None
        if num is not None:
            definicao = raiz.num_having_numId(num.numId.val).abstractNumId.val
            lidos[p.text] = (num.numId.val, num.ilvl.val, formatos[str(definicao)])
    assert "prosa" not in lidos and len(lidos) == 10
    assert lidos["um"] == lidos["dois"] == lidos["tres"] and lidos["um"][1:] == (0, "decimal")
    assert lidos["outra"][0] != lidos["um"][0]
    assert lidos["sub a"] == lidos["sub b"] and lidos["sub a"][1:] == (1, "lowerLetter")
    assert lidos["fundo"][1:] == (2, "lowerRoman") and lidos["ponto"][1:] == (0, "bullet")


def test_o_docx_sem_lista_nao_mexe_na_numeracao(tmp_path):
    ee.exportar_docx(_documento((("prosa", "", 0, ""),)), tmp_path / "a.docx", titulo="L")
    numeracao = Document(str(tmp_path / "a.docx")).part.numbering_part.element
    assert len(numeracao) == len(Document().part.numbering_part.element)


def test_o_pdf_da_cli_escreve_os_numeros(tmp_path):
    ee.exportar_pdf(_documento(), tmp_path / "a.pdf", titulo="L")
    with fitz.open(tmp_path / "a.pdf") as pdf:
        linhas = pdf[0].get_text().split("\n")
        recuos = {p[4]: p[0] for p in pdf[0].get_text("words")}
    for texto, _e, _n, rotulo in CASO:
        assert f"{rotulo} {texto}".strip() in linhas
    assert recuos["a."] > recuos["2."] and recuos["i."] > recuos["a."]


def test_a_quebra_de_pagina_recomeca_a_lista():
    doc = _documento(CASO[:2])
    doc.inserir(ElementoEditorial("page_break"))
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "x", "lista": "decimal", "nivel_lista": 1}))
    assert _rotulos(doc) == ["1.", "2.", "", "1."]
    _equilibrado(ee.exportar_html(doc, titulo="L"))
