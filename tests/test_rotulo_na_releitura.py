"""Reler a página com as áreas automáticas gravadas não apaga o rótulo do diagrama.

As áreas automáticas nascem da leitura; ao reler, `zonas.filtrar` as tratava como as do
usuário. O rótulo ("Ex. 20-8", "Diagram 36"), o símbolo da vez (△, ▼) e as setas, que a
primeira leitura guardou, sumiam: o centro caía na área automática de diagrama, fora do
tabuleiro, ou numa área automática de ignorar (a "poeira" de `_Classificacao.zona`). Na cópia
do Yusupov de antes da releitura (29/12/2026) eram 7.259 glifos em 1.201 páginas.

Agora a automática de diagrama e a de ignorar não apagam o glifo de fora do tabuleiro; o de
dentro do tabuleiro com a margem sai, como na primeira leitura (`pagina.segmentar_pagina`). A
área do usuário decide como antes, e o glifo em área nenhuma também sai, como antes: apagar
uma área é como o usuário tira um texto da leitura."""

from __future__ import annotations

from dataclasses import replace

from core.box_model import BoxEntry

from abbychess import zonas as zn
from abbychess.pagina import MARGEM_DO_TABULEIRO

#: O tabuleiro de 8 casas de 50 px, e a escala do texto (a altura da letra).
TABULEIRO = (100, 100, 500, 500)
ESCALA = 20
MARGEM = ESCALA * MARGEM_DO_TABULEIRO
#: A área automática de diagrama de uma versão antiga, larga o bastante para pegar o rótulo.
DIAGRAMA = zn.Zona(zn.DIAGRAMA, 90, 90, 540, 560, automatica=True)
TEXTO = zn.Zona(zn.TEXTO, 0, 600, 600, 700, automatica=True)

ROTULO = [BoxEntry("Ex", 200, 515, 240, 535), BoxEntry(".", 242, 530, 246, 535)]
SIMBOLO = BoxEntry("△", 512, 470, 534, 492)
PROSA = BoxEntry("a", 100, 620, 112, 640)


def _chars(boxes):
    return [b.char for b in boxes]


def test_o_rotulo_sob_a_area_automatica_de_diagrama_fica():
    boxes = ROTULO + [SIMBOLO, PROSA]
    texto, tabuleiros = zn.filtrar(boxes, [TABULEIRO], [DIAGRAMA, TEXTO], margem=MARGEM)
    assert _chars(texto) == ["Ex", ".", "△", "a"]
    assert tabuleiros == [TABULEIRO]


def test_o_glifo_de_dentro_do_tabuleiro_sai():
    peca = BoxEntry("K", 300, 300, 320, 320)
    assert zn.filtrar([peca, PROSA], [TABULEIRO], [DIAGRAMA, TEXTO], margem=MARGEM)[0] == [PROSA]


def test_a_coordenada_dentro_da_margem_sai_como_na_primeira_leitura():
    coordenada = BoxEntry("a", 120, 504, 132, 522)
    texto, _ = zn.filtrar([coordenada] + ROTULO, [TABULEIRO], [DIAGRAMA, TEXTO], margem=MARGEM)
    assert _chars(texto) == ["Ex", "."]


def test_a_area_de_diagrama_do_usuario_ainda_tira_o_rotulo():
    do_usuario = replace(DIAGRAMA, automatica=False)
    texto, _ = zn.filtrar(ROTULO + [PROSA], [TABULEIRO], [do_usuario, TEXTO], margem=MARGEM)
    assert texto == [PROSA]


def test_o_simbolo_na_poeira_automatica_fica_e_na_area_ignorar_do_usuario_sai():
    poeira = zn.Zona(zn.IGNORAR, 508, 466, 538, 496, funcao="ignorar", automatica=True)
    texto, _ = zn.filtrar([SIMBOLO, PROSA], [TABULEIRO], [DIAGRAMA, poeira, TEXTO], margem=MARGEM)
    assert _chars(texto) == ["△", "a"]
    do_usuario = replace(poeira, automatica=False)
    texto, _ = zn.filtrar([SIMBOLO, PROSA], [TABULEIRO], [DIAGRAMA, do_usuario, TEXTO],
                          margem=MARGEM)
    assert texto == [PROSA]


def test_o_glifo_em_area_nenhuma_ainda_sai():
    """Apagar a área é como o usuário tira o texto dela da leitura."""
    sem_area = BoxEntry("R", 100, 800, 112, 820)
    assert zn.filtrar([sem_area, PROSA], [TABULEIRO], [DIAGRAMA, TEXTO], margem=MARGEM)[0] == [PROSA]


def test_sem_margem_o_rotulo_tambem_fica():
    texto, _ = zn.filtrar(ROTULO, [TABULEIRO], [DIAGRAMA, TEXTO])
    assert _chars(texto) == ["Ex", "."]
