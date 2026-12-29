"""A folha do modo editorial (SPEC-modo-edicao-texto §12, Dec-ED9): margens, orientação,
cabeçalho, rodapé e número saem do documento, e a vista em folhas, a impressão e o PDF são o
mesmo desenho."""
import json

import fitz
import numpy as np
import pytest
from PySide6.QtCore import QMarginsF, QPoint, Qt
from PySide6.QtGui import QColor, QImage, QPageLayout, QPageSize, QPainter
from PySide6.QtPrintSupport import QPrinter

from abbychess import exportador_editorial as ee
from abbychess.app import pagina_editorial as pe
from abbychess.app.folhas_editorial import DialogoDaFolha
from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.layout_editorial import LayoutEditorial
from abbychess.modelo_editorial import (DocumentoEditorial, ElementoEditorial, abrir,
                                        novo_documento, salvar)

PT_POR_CM = 72 / 2.54
FOLHA = {"margem_esquerda": 4.0, "margem_direita": 3.0, "margem_superior": 3.0,
         "margem_inferior": 2.5, "cabecalho": "Finais de torre", "rodape": "Rascunho"}


def _area(qtbot, *paginas, **folha):
    """Um livro com um parágrafo por página."""
    doc = novo_documento("p")
    for n, texto in enumerate(paginas or ("um", "dois", "três")):
        if n:
            doc.inserir(ElementoEditorial("page_break"))
        doc.inserir(ElementoEditorial("paragraph", propriedades={"text": texto}))
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    widget.resize(1500, 900)
    if folha:
        widget.configurar_folha(**folha)
    return widget, doc


def _pdf(widget, tmp_path):
    caminho = tmp_path / "a.pdf"
    widget.impressao.gravar_pdf(str(caminho))
    return fitz.open(caminho)


def _palavras(pagina):
    return {p[4]: fitz.Rect(p[:4]) for p in pagina.get_text("words")}


# ---------------------------------------------------------------- no documento

def test_a_folha_vai_no_arquivo_e_volta(tmp_path):
    doc = novo_documento("p")
    doc.folha = LayoutEditorial(orientacao="paisagem", numerar=False, **FOLHA)
    salvar(doc, tmp_path / "d.json")
    assert abrir(tmp_path / "d.json").folha == doc.folha


def test_a_folha_de_sempre_nao_entra_no_arquivo():
    dados = novo_documento("p").to_dict()
    assert "page_setup" not in dados
    assert DocumentoEditorial.from_dict(dados).folha == LayoutEditorial()


@pytest.mark.parametrize("estragada", [{"margem_esquerda": "larga"}, {"orientacao": "diagonal"},
                                       {"margem_superior": float("nan")}, ["x"]])
def test_a_folha_estragada_no_arquivo_diz_o_que_e(estragada):
    dados = {**novo_documento("p").to_dict(), "page_setup": estragada}
    with pytest.raises(ValueError):
        DocumentoEditorial.from_dict(json.loads(json.dumps(dados)))


@pytest.mark.parametrize("margens", [{"margem_esquerda": 10, "margem_direita": 10},
                                     {"margem_superior": 15, "margem_inferior": 13},
                                     {"orientacao": "paisagem", "margem_superior": 9, "margem_inferior": 10}])
def test_margens_que_nao_deixam_lugar_para_o_texto_sao_recusadas(margens):
    with pytest.raises(ValueError, match="margens"):
        LayoutEditorial(**margens)


def test_o_cabecalho_do_arquivo_vira_texto():
    dados = {**novo_documento("p").to_dict(), "page_setup": {"cabecalho": 1984, "numerar": False}}
    folha = DocumentoEditorial.from_dict(dados).folha
    assert folha.cabecalho == "1984" and folha.numerar is False


def test_configurar_a_folha_e_um_passo_do_desfazer(qtbot):
    widget, doc = _area(qtbot)
    widget.configurar_folha(**FOLHA)
    assert doc.folha.cabecalho == "Finais de torre" and widget.sujo
    widget.desfazer()
    assert doc.folha == LayoutEditorial()
    widget.refazer()
    assert doc.folha.margem_esquerda == 4.0


def test_configurar_com_os_mesmos_valores_nao_suja_o_documento(qtbot):
    widget, _doc = _area(qtbot)
    widget.configurar_folha(margem_esquerda=LayoutEditorial().margem_esquerda)
    assert not widget.sujo and not widget.pode_desfazer


# ---------------------------------------------------------------- o PDF e a impressão

def test_o_pdf_leva_margens_cabecalho_rodape_e_numero(qtbot, tmp_path):
    widget, _doc = _area(qtbot, **FOLHA)
    with _pdf(widget, tmp_path) as pdf:
        assert pdf.page_count == 3
        for n, (pagina, texto) in enumerate(zip(pdf, ("um", "dois", "três"))):
            palavras = _palavras(pagina)
            assert {texto, "Finais", "Rascunho", str(n + 1)} <= set(palavras)
            assert palavras[texto].x0 == pytest.approx(4 * PT_POR_CM, abs=1.5)
            assert palavras[texto].y0 == pytest.approx(3 * PT_POR_CM, abs=6)
            assert palavras["Finais"].y1 <= 3 * PT_POR_CM
            assert palavras["Rascunho"].y0 >= pagina.rect.height - 2.5 * PT_POR_CM
            assert palavras[str(n + 1)].x1 == pytest.approx(pagina.rect.width - 3 * PT_POR_CM, abs=1.5)


def test_sem_numerar_a_folha_nao_leva_numero(qtbot, tmp_path):
    widget, _doc = _area(qtbot, numerar=False)
    with _pdf(widget, tmp_path) as pdf:
        assert [pagina.get_text().split() for pagina in pdf] == [["um"], ["dois"], ["três"]]


def test_a_paisagem_deita_o_pdf(qtbot, tmp_path):
    widget, _doc = _area(qtbot, orientacao="paisagem")
    with _pdf(widget, tmp_path) as pdf:
        assert pdf[0].rect.width == pytest.approx(842, abs=2)
        assert pdf[0].rect.height == pytest.approx(595, abs=2)


def test_o_texto_quebra_dentro_das_margens_e_nada_se_perde(qtbot, tmp_path):
    longo = " ".join(f"palavra{n}" for n in range(1500))
    widget, _doc = _area(qtbot, longo, **FOLHA)
    with _pdf(widget, tmp_path) as pdf:
        assert pdf.page_count > 1
        achadas = {}
        for pagina in pdf:
            for palavra, r in _palavras(pagina).items():
                if palavra.startswith("palavra"):
                    achadas[palavra] = r
                    assert r.x0 >= 4 * PT_POR_CM - 1.5 and r.x1 <= pagina.rect.width - 3 * PT_POR_CM + 1.5
                    assert r.y0 >= 3 * PT_POR_CM - 3 and r.y1 <= pagina.rect.height - 2.5 * PT_POR_CM + 3
    assert set(achadas) == set(longo.split())


@pytest.mark.parametrize("largura, altura", [(3000, 400), (400, 3000)])
def test_a_imagem_maior_que_a_folha_cabe_nela(qtbot, tmp_path, largura, altura):
    widget, doc = _area(qtbot, "antes", **{**FOLHA, "margem_esquerda": 8.0})
    imagem = QImage(largura, altura, QImage.Format.Format_RGB32)
    imagem.fill(QColor("#336699"))
    doc.inserir(ElementoEditorial("image", propriedades={"resource": "x.png", "largura_pt": 480.0}))
    widget.guardar_recurso("x.png", pe.png_da_imagem(imagem))
    with _pdf(widget, tmp_path) as pdf:
        caixas = [(pagina, fitz.Rect(i["bbox"])) for pagina in pdf for i in pagina.get_image_info()]
    assert len(caixas) == 1
    assert caixas[0][1].x1 <= 595 - 3 * PT_POR_CM + 1.5
    assert caixas[0][1].height <= 842 - 5.5 * PT_POR_CM + 1.5
    assert caixas[0][1].width / caixas[0][1].height == pytest.approx(largura / altura, rel=0.05)


def test_o_diagrama_que_passa_para_a_folha_seguinte_nao_deixa_risco_na_de_antes(qtbot, tmp_path):
    widget, doc = _area(qtbot, "antes")
    for _ in range(5):
        doc.inserir(ElementoEditorial("diagram", propriedades={"fen": "8/8/8/4k3/8/4K3/4P3/8 w - - 0 1"}))
    with _pdf(widget, tmp_path) as pdf:
        por_folha = [[fitz.Rect(i["bbox"]) for i in pagina.get_image_info()] for pagina in pdf]
    assert sum(map(len, por_folha)) == 5 and len(por_folha) > 1
    assert all(r.y1 <= 842 - 2 * PT_POR_CM + 1 for caixas in por_folha for r in caixas)


def _impressora(caminho, papel=QPageSize.PageSizeId.A4):
    impressora = QPrinter(QPrinter.PrinterMode.HighResolution)
    impressora.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    impressora.setOutputFileName(str(caminho))
    impressora.setPageLayout(QPageLayout(QPageSize(papel), QPageLayout.Orientation.Portrait, QMarginsF()))
    return impressora


def test_a_impressao_segue_o_papel_da_impressora(qtbot, tmp_path):
    widget, _doc = _area(qtbot, **FOLHA)
    impressora = _impressora(tmp_path / "carta.pdf", QPageSize.PageSizeId.Letter)
    assert widget.impressao.imprimir_em(impressora)
    del impressora
    with fitz.open(tmp_path / "carta.pdf") as pdf:
        numero = _palavras(pdf[0])["1"]
        assert pdf[0].rect.width == pytest.approx(612, abs=2)
        assert numero.x1 == pytest.approx(612 - 3 * PT_POR_CM, abs=1.5)


def test_a_impressao_respeita_o_intervalo_de_folhas(qtbot, tmp_path):
    widget, _doc = _area(qtbot)
    impressora = _impressora(tmp_path / "meio.pdf")
    impressora.setFromTo(2, 3)
    assert widget.impressao.imprimir_em(impressora)
    del impressora
    with fitz.open(tmp_path / "meio.pdf") as pdf:
        assert [pagina.get_text().split()[0] for pagina in pdf] == ["dois", "três"]


def test_o_pdf_sem_interface_usa_a_folha_do_documento(tmp_path):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "corpo"}))
    doc.folha = LayoutEditorial(orientacao="paisagem", numerar=False, **FOLHA)
    ee.exportar_pdf(doc, tmp_path / "a.pdf")
    with fitz.open(tmp_path / "a.pdf") as pdf:
        palavras = _palavras(pdf[0])
        assert pdf[0].rect.width > pdf[0].rect.height
    assert set(palavras) == {"corpo", "Finais", "de", "torre", "Rascunho"}
    assert palavras["corpo"].x0 == pytest.approx(4 * PT_POR_CM, abs=1.5)


# ---------------------------------------------------------------- a vista em folhas

def _tinta(imagem: QImage):
    """O retângulo do que não é papel, em pixels."""
    cinza = imagem.convertToFormat(QImage.Format.Format_Grayscale8)
    pontos = np.frombuffer(cinza.constBits(), np.uint8).reshape(cinza.height(), cinza.bytesPerLine())
    ys, xs = np.nonzero(pontos[:, :cinza.width()] < 160)
    return xs.min(), ys.min(), xs.max(), ys.max()


def test_a_folha_da_tela_e_a_do_pdf(qtbot, tmp_path):
    longo = " ".join(f"palavra{n}" for n in range(700))
    widget, _doc = _area(qtbot, longo, "fim", **FOLHA)
    folhas = widget.impressao.folhas()
    with _pdf(widget, tmp_path) as pdf:
        assert pdf.page_count == folhas.quantas
        for n in range(folhas.quantas):
            tela = QImage(folhas.papel.toSize(), QImage.Format.Format_RGB32)
            tela.fill(Qt.GlobalColor.white)
            pintor = QPainter(tela)
            folhas.desenhar(pintor, n)
            pintor.end()
            ponto = pdf[n].get_pixmap(matrix=fitz.Matrix(tela.width() / pdf[n].rect.width,
                                                         tela.height() / pdf[n].rect.height))
            do_pdf = QImage(ponto.samples, ponto.width, ponto.height, ponto.stride,
                            QImage.Format.Format_RGB888).copy()
            assert _tinta(tela) == pytest.approx(_tinta(do_pdf), abs=3)


def test_a_vista_em_folhas_troca_o_editor_e_volta(qtbot):
    widget, doc = _area(qtbot)
    antes = doc.to_dict()
    widget.show()
    widget.acoes["ver_folhas"].trigger()
    assert widget.folhas.visor.isVisible() and not widget.mesa.isVisible()
    assert widget.folhas.visor.quantas == 3
    widget.acoes["ver_folhas"].trigger()
    assert widget.mesa.isVisible() and not widget.folhas.visor.isVisible()
    assert doc.to_dict() == antes and not widget.sujo


def test_em_folhas_nao_se_edita_o_texto_escondido(qtbot):
    widget, _doc = _area(qtbot)
    widget.acoes["ver_folhas"].trigger()
    for nome in ("negrito", "colar", "recortar", "quebra_pagina", "titulo1", "substituir", "localizar"):
        assert not widget.acoes[nome].isEnabled(), nome
    for nome in ("salvar", "imprimir", "exportar_pdf", "ver_folhas", "configurar_folha", "voltar_ocr"):
        assert widget.acoes[nome].isEnabled(), nome
    widget.ir_para_pagina(1)                             # recarrega o editor e os controles
    assert not widget.acoes["negrito"].isEnabled()
    widget.acoes["ver_folhas"].trigger()
    assert widget.acoes["negrito"].isEnabled() and widget.acoes["colar"].isEnabled()
    assert not widget.acoes["apagar_linha"].isEnabled()  # fora de tabela, como antes


def test_a_barra_de_localizar_fecha_nas_folhas(qtbot):
    widget, _doc = _area(qtbot)
    widget.show()
    widget.mostrar_busca(True)
    widget.acoes["ver_folhas"].trigger()
    assert not widget.busca.isVisible()


def test_a_navegacao_leva_a_folha_da_pagina(qtbot):
    widget, _doc = _area(qtbot, *[f"página {n}" for n in range(12)])
    widget.show()
    widget.acoes["ver_folhas"].trigger()
    assert widget.folhas.visor.folha_atual == 0
    widget.ir_para_pagina(7)
    assert widget.folhas.visor.folha_atual == 7


def test_abre_na_folha_da_pagina_que_se_editava(qtbot):
    longo = " ".join(f"palavra{n}" for n in range(1500))
    widget, _doc = _area(qtbot, longo, "alvo", "fim")
    widget.show()
    widget.ir_para_pagina(1)
    widget.acoes["ver_folhas"].trigger()
    folhas = widget.folhas.visor.folhas
    assert widget.folhas.visor.folha_atual == folhas.quantas - 2 > 1


def test_o_clique_duplo_volta_a_editar_naquele_paragrafo(qtbot):
    widget, doc = _area(qtbot)
    widget.show()
    widget.acoes["ver_folhas"].trigger()
    visor = widget.folhas.visor
    widget.ir_para_pagina(2)
    canto = visor.retangulo_da_folha(2)
    folha = visor.folhas
    ponto = QPoint(int(canto.x() + folha.corpo.x() * visor.escala + 6),
                   int(canto.y() + folha.corpo.y() * visor.escala + 8))
    qtbot.mouseDClick(visor.viewport(), Qt.MouseButton.LeftButton, pos=ponto)
    assert not widget.acoes["ver_folhas"].isChecked()
    assert widget.pagina_atual == 2
    assert widget.editor.textCursor().block().text() == "três"


def test_desfazer_em_folhas_refaz_as_folhas(qtbot):
    widget, _doc = _area(qtbot)
    widget.configurar_folha(orientacao="paisagem")
    widget.acoes["ver_folhas"].trigger()
    assert widget.folhas.visor.folhas.papel.width() > widget.folhas.visor.folhas.papel.height()
    widget.desfazer()
    assert widget.folhas.visor.folhas.papel.width() < widget.folhas.visor.folhas.papel.height()


# ---------------------------------------------------------------- o modo Página e o diálogo

def test_o_modo_pagina_usa_as_margens_da_folha_e_as_guarda_ao_mudar_de_pagina(qtbot):
    widget, _doc = _area(qtbot, **FOLHA)
    widget.show()
    widget.modo_layout.setCurrentText("pagina")

    def margens():
        fmt = widget.editor.document().rootFrame().frameFormat()
        return [round(m * 2.54 / 96, 1) for m in (fmt.leftMargin(), fmt.rightMargin(), fmt.topMargin())]
    assert margens() == [4.0, 3.0, 3.0]
    widget.ir_para_pagina(1)
    assert margens() == [4.0, 3.0, 3.0]
    widget.modo_layout.setCurrentText("fluxo")
    assert margens() == [0.7, 0.7, 0.7]
    assert not widget.editor.document().isUndoRedoEnabled()


def test_o_dialogo_mostra_a_folha_e_devolve_o_que_se_escolheu(qtbot):
    folha = LayoutEditorial(orientacao="paisagem", **FOLHA)
    dialogo = DialogoDaFolha(folha)
    qtbot.addWidget(dialogo)
    assert LayoutEditorial(**dialogo.valores()) == folha
    dialogo.cabecalho.setText("  Outro  ")
    dialogo.numerar.setChecked(False)
    assert dialogo.valores()["cabecalho"] == "Outro" and dialogo.valores()["numerar"] is False


def test_o_dialogo_nao_aceita_margens_sem_lugar_para_o_texto(qtbot):
    dialogo = DialogoDaFolha(LayoutEditorial())
    qtbot.addWidget(dialogo)
    dialogo.margens["margem_esquerda"].setValue(10)
    dialogo.margens["margem_direita"].setValue(10)
    assert not dialogo.ok.isEnabled() and "margens" in dialogo.aviso.text()
    dialogo.margens["margem_direita"].setValue(2)
    assert dialogo.ok.isEnabled() and not dialogo.aviso.text()
