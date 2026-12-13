"""O Snip na janela: o botão liga o modo, cada arraste na Imagem marca um pedaço numerado, o
Backspace tira o último, o Enter (ou o botão de novo) aplica num passo do desfazer, e o Esc
cancela sem mudar a página."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from tests.fixturas_paginas_na_janela import janela  # noqa: E402,F401,F811

ALTO, BAIXO = (40, 60, 500, 200), (40, 400, 500, 560)


def _arrastar(j, caixa):
    porta = j.visor.viewport()
    inicio = j.visor.mapFromScene(QPointF(*caixa[:2]))
    fim = j.visor.mapFromScene(QPointF(*caixa[2:]))
    QTest.mousePress(porta, Qt.MouseButton.LeftButton, pos=inicio)
    QTest.mouseMove(porta, fim)
    QTest.mouseRelease(porta, Qt.MouseButton.LeftButton, pos=fim)
    QApplication.processEvents()


def _ligar(j):
    j.acao_snip.trigger()
    QApplication.processEvents()
    assert j.acao_snip.isChecked() and j.visor.modo_snip


def _do_usuario(j):
    return sorted((z.ordem, z.caixa) for z in j.areas.zonas if not z.automatica)


def test_o_botao_liga_o_modo_com_rotulo_e_cursor(janela):  # noqa: F811
    j = janela
    assert j.acao_snip.isEnabled()
    _ligar(j)
    assert j.modo_do_arraste.rotulo.text() == "Snip · Esc sai"
    assert j.visor.viewport().cursor().shape() == Qt.CursorShape.BitmapCursor


def test_cada_arraste_marca_um_pedaco_numerado(janela):  # noqa: F811
    j = janela
    _ligar(j)
    _arrastar(j, ALTO)
    _arrastar(j, BAIXO)
    assert len(j.snip.caixas) == 2
    rotulos = [i.text() for i in j.visor._itens_do_snip if hasattr(i, "text")]
    assert rotulos == ["1", "2"]
    aviso = j.statusBar().currentMessage()
    assert aviso.startswith("Snip 2 marcado") and "Esc cancela" in aviso and "{" not in aviso
    assert j.areas.zonas == [] or all(z.automatica for z in j.areas.zonas)   # nada aplicado


def test_o_backspace_tira_o_ultimo(janela):  # noqa: F811
    j = janela
    _ligar(j)
    _arrastar(j, ALTO)
    _arrastar(j, BAIXO)
    QTest.keyClick(j.visor, Qt.Key.Key_Backspace)
    assert len(j.snip.caixas) == 1
    assert [i.text() for i in j.visor._itens_do_snip if hasattr(i, "text")] == ["1"]


def test_o_enter_aplica_na_ordem_marcada_e_o_desfazer_volta(janela):  # noqa: F811
    j = janela
    antes = list(j.areas.zonas)
    _ligar(j)
    _arrastar(j, BAIXO)                                      # o de baixo primeiro
    _arrastar(j, ALTO)
    QTest.keyClick(j.visor, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert not j.acao_snip.isChecked() and not j.visor.modo_snip
    usuario = _do_usuario(j)
    assert len(usuario) == 2
    (o1, c1), (o2, c2) = usuario
    assert o1 < o2 and c1[1] > c2[1]                         # o de baixo lê antes
    assert j.visor._itens_do_snip == []
    assert j.acao_desfazer.text().startswith("Desfazer: Snip")
    j.acao_desfazer.trigger()
    assert list(j.areas.zonas) == antes


def test_o_botao_de_novo_tambem_aplica(janela):  # noqa: F811
    j = janela
    _ligar(j)
    _arrastar(j, ALTO)
    j.acao_snip.trigger()
    assert len(_do_usuario(j)) == 1


def test_o_esc_cancela_sem_mudar_a_pagina(janela):  # noqa: F811
    j = janela
    antes = list(j.areas.zonas)
    _ligar(j)
    _arrastar(j, ALTO)
    j.fechar_sobreposicao()                                  # o Esc
    QApplication.processEvents()
    assert not j.acao_snip.isChecked()
    assert list(j.areas.zonas) == antes and j.snip.caixas == []
    assert j.visor._itens_do_snip == []


def test_trocar_de_modo_aplica_o_que_foi_marcado(janela):  # noqa: F811
    j = janela
    _ligar(j)
    _arrastar(j, ALTO)
    j.acao_borracha.trigger()
    QApplication.processEvents()
    assert not j.acao_snip.isChecked() and j.acao_borracha.isChecked()
    assert len(_do_usuario(j)) == 1


def test_trocar_de_pagina_esquece_o_que_nao_foi_aplicado(janela):  # noqa: F811
    j = janela
    _ligar(j)
    _arrastar(j, ALTO)
    j.acao_seguinte.trigger()
    QApplication.processEvents()
    assert j.snip.caixas == [] and j.visor._itens_do_snip == []
