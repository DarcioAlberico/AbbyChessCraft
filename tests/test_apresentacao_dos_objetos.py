"""O diagrama e a imagem do modo editorial com alinhamento, largura, legenda e texto
alternativo (SPEC-modo-edicao-texto, M7), no editor e em cada formato exportado."""
import zipfile

import fitz
import pytest
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor

from abbychess import exportador_editorial as ee
from abbychess import previa
from abbychess.app import editor_rico as er
from abbychess.app.objetos_editorial import DialogoDoObjeto
from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import DocumentoEditorial, ElementoEditorial, novo_documento

FEN = "8/8/8/4k3/8/4K3/4P3/8 w - - 0 1"
LARGURA_PT = 144.0                                     # 2 polegadas
APRESENTACAO = {"alinhamento": "right", "largura_pt": LARGURA_PT,
                "caption": "A oposição decide", "alt": "Rei branco em e3"}


def _area(qtbot, **props):
    """Um parágrafo, um diagrama (inserido como a tela o insere) e outro parágrafo."""
    doc = novo_documento("p")
    for texto in ("antes", "depois"):
        doc.inserir(ElementoEditorial("paragraph", propriedades={"text": texto}))
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    _cursor_em(widget, doc.elements[0].id)
    eid = widget.insercao.diagrama(FEN)
    doc.elemento(eid).propriedades.update(props)
    widget.recarregar()
    _cursor_em(widget, eid)
    return widget, doc, doc.elemento(eid)


def _bloco(widget, eid):
    bloco = widget.editor.document().begin()
    while bloco.isValid():
        if bloco.blockFormat().stringProperty(er.PROP_ID) == eid:
            return bloco
        bloco = bloco.next()
    raise AssertionError("o elemento não está no editor")


def _cursor_em(widget, eid):
    widget.editor.setTextCursor(QTextCursor(_bloco(widget, eid)))


def _recursos(widget, elemento):
    return {elemento.id: widget.recursos_novos[elemento.propriedades["resource"]]}


# ---------------------------------------------------------------- no editor

@pytest.mark.parametrize("acao, esperado", [("alinhar_esquerda", "left"), ("alinhar_direita", "right")])
def test_o_botao_de_alinhar_vale_para_o_diagrama(qtbot, acao, esperado):
    widget, doc, diagrama = _area(qtbot)
    widget.acoes[acao].trigger()
    assert diagrama.propriedades["alinhamento"] == esperado
    widget.recarregar()
    assert er.nome_do_alinhamento(_bloco(widget, diagrama.id).blockFormat().alignment()) == esperado
    widget.desfazer()
    assert "alinhamento" not in doc.elemento(diagrama.id).propriedades


def test_centralizar_tira_o_alinhamento_e_justificar_nao_mexe_no_diagrama(qtbot):
    widget, _doc, diagrama = _area(qtbot, alinhamento="right")
    widget.acoes["alinhar_justificar"].trigger()
    assert diagrama.propriedades["alinhamento"] == "right"
    widget.acoes["alinhar_centro"].trigger()
    assert "alinhamento" not in diagrama.propriedades


def test_digitar_na_pagina_nao_muda_a_apresentacao_do_diagrama(qtbot):
    widget, doc, diagrama = _area(qtbot, **APRESENTACAO)
    _cursor_em(widget, doc.elements[0].id)
    widget.editor.insertPlainText("mais ")
    assert doc.elements[0].texto == "mais antes"
    for chave, valor in APRESENTACAO.items():
        assert diagrama.propriedades[chave] == valor


def test_as_propriedades_do_objeto_do_cursor_mudam_num_passo_do_desfazer(qtbot):
    widget, doc, diagrama = _area(qtbot)
    assert widget.objetos.do_cursor() is diagrama
    assert widget.objetos.mudar(**APRESENTACAO)
    assert {k: diagrama.propriedades[k] for k in APRESENTACAO} == APRESENTACAO
    widget.desfazer()
    de_novo = doc.elemento(diagrama.id).propriedades
    assert not {"alinhamento", "largura_pt", "caption"} & set(de_novo)


def test_sem_objeto_no_cursor_a_acao_fica_desligada(qtbot):
    widget, doc, diagrama = _area(qtbot)
    assert widget.acoes["objeto"].isEnabled()
    _cursor_em(widget, doc.elements[0].id)
    assert not widget.acoes["objeto"].isEnabled()
    assert not widget.objetos.mudar(caption="x")


def test_a_apresentacao_sobrevive_a_gravar_e_reabrir(qtbot):
    _widget, doc, diagrama = _area(qtbot, **APRESENTACAO)
    volta = DocumentoEditorial.from_dict(doc.to_dict()).elemento(diagrama.id)
    assert {k: volta.propriedades[k] for k in APRESENTACAO} == APRESENTACAO


def test_o_dialogo_mostra_e_devolve_as_propriedades(qtbot):
    _widget, _doc, diagrama = _area(qtbot, **APRESENTACAO)
    dialogo = DialogoDoObjeto(diagrama)
    qtbot.addWidget(dialogo)
    assert dialogo.valores() == APRESENTACAO
    dialogo.alternativo.clear()
    dialogo.largura.setValue(0)
    assert dialogo.valores()["alt"] == f"Diagrama de xadrez: {FEN}"
    assert dialogo.valores()["largura_pt"] == 0


# ---------------------------------------------------------------- nos formatos

def test_o_docx_leva_alinhamento_largura_legenda_e_alternativo(qtbot, tmp_path):
    widget, doc, diagrama = _area(qtbot, **APRESENTACAO)
    ee.exportar_docx(doc, tmp_path / "a.docx", titulo="L", recursos=_recursos(widget, diagrama))
    escrito = Document(str(tmp_path / "a.docx"))
    imagem = next(p for p in escrito.paragraphs if p._p.xpath(".//wp:docPr"))
    assert imagem.alignment == WD_ALIGN_PARAGRAPH.RIGHT
    assert escrito.inline_shapes[0].width.pt == pytest.approx(LARGURA_PT, abs=0.5)
    assert imagem._p.xpath(".//wp:docPr")[0].get("descr") == APRESENTACAO["alt"]
    legenda = next(p for p in escrito.paragraphs if p.text == APRESENTACAO["caption"])
    assert legenda.alignment == WD_ALIGN_PARAGRAPH.RIGHT


def test_o_epub_leva_alinhamento_largura_legenda_e_alternativo(qtbot, tmp_path):
    widget, doc, diagrama = _area(qtbot, **APRESENTACAO)
    destino = tmp_path / "a.epub"
    ee.exportar_epub(doc, destino, titulo="L", recursos=_recursos(widget, diagrama))
    with zipfile.ZipFile(destino) as pacote:
        texto = "".join(pacote.read(n).decode("utf-8") for n in pacote.namelist() if n.endswith(".xhtml"))
    figura = texto[texto.index("<figure"):texto.index("</figure>")]
    assert "text-align:right" in figura and "width:144pt" in figura
    assert f'alt="{APRESENTACAO["alt"]}"' in figura and APRESENTACAO["caption"] in figura
    assert ee.validar_exportacao(destino, "epub") == []


def test_o_html_e_a_previa_levam_a_apresentacao(qtbot):
    widget, doc, diagrama = _area(qtbot, **APRESENTACAO)
    recursos = _recursos(widget, diagrama)
    html = ee.exportar_html(doc, titulo="L", recursos=recursos)
    visto = previa.html_do_livro(ee.paginas_do_documento(doc, recursos), [], "L")
    for texto in (html, visto):
        assert "text-align:right" in texto and "144pt" in texto
        assert APRESENTACAO["caption"] in texto and APRESENTACAO["alt"] in texto


def test_a_imagem_de_arquivo_leva_a_legenda_ao_html(qtbot):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("image", "i1", {"resource": "i1.png", "caption": "Foto <1>",
                                                  "alinhamento": "left"}))
    html = ee.exportar_html(doc, titulo="L", recursos={"i1": b"png"})
    assert "<figcaption>Foto &lt;1&gt;</figcaption>" in html and "text-align:left" in html


def _medida_no_pdf(caminho):
    with fitz.open(caminho) as pdf:
        pagina = pdf[0]
        caixa = fitz.Rect(pagina.get_image_info()[0]["bbox"])
        return caixa, pagina.rect, pagina.get_text()


def test_o_pdf_da_tela_leva_a_largura_o_alinhamento_e_a_legenda(qtbot, tmp_path):
    widget, _doc, _diagrama = _area(qtbot, **APRESENTACAO)
    widget.impressao.gravar_pdf(str(tmp_path / "a.pdf"))
    caixa, folha, texto = _medida_no_pdf(tmp_path / "a.pdf")
    assert caixa.width == pytest.approx(LARGURA_PT, rel=0.03)
    assert caixa.x0 > folha.width / 2
    assert APRESENTACAO["caption"] in texto


def test_o_pdf_da_cli_leva_a_largura_o_alinhamento_e_a_legenda(qtbot, tmp_path):
    widget, doc, diagrama = _area(qtbot, **APRESENTACAO)
    ee.exportar_pdf(doc, tmp_path / "a.pdf", recursos=_recursos(widget, diagrama))
    caixa, folha, texto = _medida_no_pdf(tmp_path / "a.pdf")
    assert caixa.width == pytest.approx(LARGURA_PT, rel=0.03)
    assert caixa.x0 > folha.width / 2
    assert APRESENTACAO["caption"] in texto


def test_sem_apresentacao_o_diagrama_sai_como_antes(qtbot, tmp_path):
    widget, doc, diagrama = _area(qtbot)
    pagina = ee.paginas_do_documento(doc, _recursos(widget, diagrama))[0]
    figura = next(b for b in pagina.blocos if hasattr(b, "png"))
    assert getattr(figura, "apresentacao", {}) == {}
    assert _bloco(widget, diagrama.id).blockFormat().alignment() & Qt.AlignmentFlag.AlignHCenter


def test_a_largura_absurda_fica_na_folha(qtbot, tmp_path):
    widget, _doc, _diagrama = _area(qtbot, largura_pt=5000)
    widget.impressao.gravar_pdf(str(tmp_path / "a.pdf"))
    caixa, folha, _texto = _medida_no_pdf(tmp_path / "a.pdf")
    assert caixa.width < folha.width and caixa.height < folha.height
