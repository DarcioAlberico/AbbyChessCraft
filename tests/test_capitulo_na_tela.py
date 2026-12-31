"""Marcar capítulo e título do diagrama na tela (Fase 3): as letras K e G no modo Áreas, o
Inspetor com o diagrama a que a legenda pertence e o Snip com a função de cada pedaço (as
letras com ele ligado e o menu do botão)."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from core.box_model import BoxEntry  # noqa: E402
from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QToolBar, QToolButton  # noqa: E402

from abbychess import snip  # noqa: E402
from abbychess import texto as tx  # noqa: E402
from abbychess import zonas as zn  # noqa: E402
from abbychess.diagramas import DiagramaLido  # noqa: E402
from abbychess.app import visor as vs  # noqa: E402

from tests.ajudantes import _ler_a_mao  # noqa: E402,F401,F811
from tests.fixturas_janela import janela as janela_lida  # noqa: E402,F401,F811
from tests.fixturas_paginas_na_janela import janela  # noqa: E402,F401,F811

ALTO, BAIXO = (40, 60, 500, 200), (40, 400, 500, 560)


# ----------------------------------------------------------------------
# O Snip sem tela
# ----------------------------------------------------------------------

def _linha(texto: str, x: int, y: int) -> list:
    return [BoxEntry(c, x + 22 * k, y, x + 20 + 22 * k, y + 30, 0.9, "net")
            for k, c in enumerate(texto) if c != " "]


def test_a_funcao_escolhida_vale_sobre_a_da_area_coberta():
    entries = _linha("Capitulo 3", 100, 100) + _linha("corpo", 100, 400)
    zonas = [zn.Zona(zn.TEXTO, 50, 50, 950, 200, id="z0", funcao="titulo", automatica=True),
             zn.Zona(zn.TEXTO, 50, 350, 950, 500, id="z1", automatica=True)]
    numeros = tx.numeros_das_areas(tx.pagina_avulsa(entries, [], zonas))
    novas = snip.aplicar(zonas, [(60, 90, 400, 180), (60, 380, 400, 480)], entries, 1000, 1200,
                         numeros, ["capitulo", None])
    assert [z.funcao for z in novas] == ["capitulo", "texto"]


def test_o_snip_nao_aceita_funcao_que_nao_e_de_texto():
    with pytest.raises(ValueError):
        snip.aplicar([], [(60, 90, 400, 180)], [], 1000, 1200, {}, ["diagrama"])
    assert "diagrama" not in snip.FUNCOES_DO_SNIP
    assert {"capitulo", "titulo_do_diagrama", "legenda"} <= set(snip.FUNCOES_DO_SNIP)


# ----------------------------------------------------------------------
# O Snip na janela
# ----------------------------------------------------------------------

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


def _rotulos(j):
    return [i.text() for i in j.visor._itens_do_snip if hasattr(i, "text")]


def test_a_letra_escolhe_a_funcao_dos_proximos_pedacos(janela):  # noqa: F811
    j = janela
    _ligar(j)
    QTest.keyClick(j.visor, Qt.Key.Key_K)
    _arrastar(j, ALTO)
    QTest.keyClick(j.visor, Qt.Key.Key_A)                  # de volta à automática
    _arrastar(j, BAIXO)
    assert j.snip.funcoes == ["capitulo", None]
    assert _rotulos(j) == ["1 · Cap.", "2"]
    assert j.acoes_do_menu_do_snip[""].isChecked()
    QTest.keyClick(j.visor, Qt.Key.Key_Backspace)
    assert j.snip.funcoes == ["capitulo"]


def test_o_enter_aplica_a_funcao_escolhida_e_a_proxima_vez_comeca_automatica(janela):  # noqa: F811
    j = janela
    _ligar(j)
    QTest.keyClick(j.visor, Qt.Key.Key_G)
    assert j.statusBar().currentMessage() == "Snip: os próximos pedaços como título do diagrama."
    _arrastar(j, ALTO)
    assert j.statusBar().currentMessage().startswith("Snip 1 marcado como título do diagrama")
    QTest.keyClick(j.visor, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert [z.funcao for z in j.areas.zonas if not z.automatica] == ["titulo_do_diagrama"]
    assert j.snip.funcao_seguinte is None
    assert j.acoes_do_menu_do_snip[""].isChecked()


def test_o_menu_do_botao_escolhe_a_funcao_e_liga_o_snip(janela):  # noqa: F811
    j = janela
    barra = j.findChild(QToolBar, "barra_principal")
    botao = barra.widgetForAction(j.acao_snip)
    assert isinstance(botao, QToolButton)
    assert botao.popupMode() == QToolButton.ToolButtonPopupMode.MenuButtonPopup
    nomes = [a.text().split("\t")[0] for a in j.acao_snip.menu().actions()]
    assert nomes[:3] == ["Automática (a da área)", "Texto", "Capítulo"]
    assert "Título do diagrama" in nomes and "Diagrama" not in nomes
    assert not j.acao_snip.isChecked()
    j.acoes_do_menu_do_snip["capitulo"].trigger()
    QApplication.processEvents()
    assert j.acao_snip.isChecked() and j.snip.funcao_seguinte == "capitulo"
    _arrastar(j, ALTO)
    assert j.snip.funcoes == ["capitulo"]


def test_a_letra_s_marca_o_pedaco_e_o_enter_grava_o_subtitulo(janela):  # noqa: F811
    j = janela
    _ligar(j)
    QTest.keyClick(j.visor, Qt.Key.Key_S)
    assert j.acoes_do_menu_do_snip["subtitulo"].isChecked()
    _arrastar(j, ALTO)
    assert _rotulos(j) == ["1 · Subtít."]
    QTest.keyClick(j.visor, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert [z.funcao for z in j.areas.zonas if not z.automatica] == ["subtitulo"]


def test_o_menu_tem_o_subtitulo_depois_do_titulo(janela):  # noqa: F811
    nomes = [a.text() for a in janela.acao_snip.menu().actions()]
    assert nomes[nomes.index("Título\tH") + 1] == "Subtítulo\tS"
    assert vs.TECLAS_DA_FUNCAO[Qt.Key.Key_S] == "subtitulo"


def test_a_letra_sem_o_snip_ligado_nao_e_dele(janela):  # noqa: F811
    j = janela
    QTest.keyClick(j.visor, Qt.Key.Key_K)
    assert j.snip.funcao_seguinte is None


# ----------------------------------------------------------------------
# O modo Áreas e o Inspetor
# ----------------------------------------------------------------------

def test_k_e_g_dao_as_funcoes_novas_no_modo_areas():
    assert vs.TECLAS_DA_FUNCAO[Qt.Key.Key_K] == "capitulo"
    assert vs.TECLAS_DA_FUNCAO[Qt.Key.Key_G] == "titulo_do_diagrama"
    assert set(vs.TECLAS_DA_FUNCAO.values()) == set(zn.FUNCOES)


def _pagina_com_dois_diagramas(app, janela):  # noqa: F811
    _ler_a_mao(app, janela)
    largura, altura = janela.pagina.imagem.size
    modelo = janela.pagina.modelo
    modelo.tabuleiros = [(10, 10, 200, 200), (10, 300, 200, 490)]
    modelo.diagramas = [DiagramaLido(c, id=f"d{k}") for k, c in enumerate(modelo.tabuleiros)]
    modelo.zonas = [zn.Zona(zn.TEXTO, 0, 205, largura, 240, id="z0"),
                    zn.Zona(zn.TEXTO, 0, 600, largura, altura, id="z1")]
    janela.acao_areas.setChecked(True)
    janela.modo_areas(True)
    app.processEvents()


def test_o_menu_da_area_tem_as_funcoes_novas_com_a_letra(app, janela_lida):  # noqa: F811
    _pagina_com_dois_diagramas(app, janela_lida)
    textos = [a.text() for a in janela_lida.visor.menu_da_zona(0).actions() if a.text()]
    assert "Capítulo\tK" in textos and "Título do diagrama\tG" in textos


def test_o_inspetor_mostra_e_troca_o_diagrama_da_legenda(app, janela_lida):  # noqa: F811
    j = janela_lida
    _pagina_com_dois_diagramas(app, j)
    j.visor.zona_escolhida.emit(0)
    editor = j.inspetor.editores["area"]
    linha = editor._campos.isRowVisible
    assert not linha(editor.diagrama)                       # texto: sem a linha
    j.areas.trocar_funcao_atual("titulo_do_diagrama")
    app.processEvents()
    assert linha(editor.diagrama)
    assert [editor.diagrama.itemText(k) for k in range(editor.diagrama.count())] == [
        "1º da página", "2º da página"]
    assert editor.diagrama.currentData() == j.areas.zonas[0].diagrama_id == "d0"   # o vizinho
    indice = editor.diagrama.findData("d1")
    editor.diagrama.setCurrentIndex(indice)
    editor.diagrama.activated.emit(indice)
    assert j.areas.zonas[0].diagrama_id == "d1"             # a ligação à mão fica
    assert editor.diagrama.currentData() == "d1"
    j.pagina.desfazedor.desfazer()
    assert j.areas.zonas[0].diagrama_id == "d0"
