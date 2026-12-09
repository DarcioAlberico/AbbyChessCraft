"""A notação descritiva na linha de lances, na validação, no PGN e no token (PPD, parte 2)."""

from __future__ import annotations

import io
from dataclasses import replace

import chess
import chess.pgn
import pytest

from abbychess import lances as lc
from abbychess import texto as tx
from abbychess import tokens as tk

from tests.ajudantes import _lido  # noqa: E402,F401,F811

INICIAL = chess.STARTING_BOARD_FEN
#: A variante das trocas da Ruy Lopez, como a escreve um livro brasileiro em descritiva.
RUY = "1.P4R P4R 2.C3BR C3BD 3.B5C P3TD 4.BxC PDxB"
RUY_EM_SAN = ("e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "Bxc6", "dxc6")


def test_a_linha_descritiva_valida_o_diagrama():
    v = lc.validar(INICIAL, lc.primeira_linha(RUY, "pt"))
    assert v.confiavel and v.legais == 8
    assert v.lances == RUY_EM_SAN


def test_a_descritiva_espanhola_tem_o_alfil():
    texto = "1.P4R P4R 2.C3AR C3AD 3.A5C P3TD 4.AxC PDxA"
    v = lc.validar(INICIAL, lc.primeira_linha(texto, "es"))
    assert v.confiavel and v.lances == RUY_EM_SAN


def test_o_livro_em_ingles_nao_le_descritiva():
    """A descritiva inglesa põe a coluna antes da fileira ("P-K4"), e fica de fora."""
    assert lc.primeira_linha("1.P4K P4K", "en") == []


@pytest.mark.parametrize("texto, aviso", [
    ("1.P4R P5R", "1...P5R do texto não é legal aqui"),
    ("1.C3B", "1.C3B do texto é ambíguo aqui"),
    ("1.P4R+", "1.P4R+ do texto não dá xeque aqui"),
])
def test_o_lance_descritivo_que_nao_vale_diz_por_que(texto, aviso):
    v = lc.validar(INICIAL, lc.primeira_linha(texto, "pt"))
    assert v.estado == lc.ILEGAL and v.aviso == aviso


@pytest.mark.parametrize("texto, impresso, marca, juizo", [
    ("1.C6R+!desc.", "C6R+", "+", "!"),                  # o xeque descoberto do livro
    ("1.R3R+desc.", "R3R+", "+", ""),
    ("1.BxPB!", "BxPB", "", "!"),
])
def test_o_xeque_o_juizo_e_o_descoberto(texto, impresso, marca, juizo):
    [lance] = lc.primeira_linha(texto, "pt")
    assert (lance.impresso, lance.marca, lance.juizo) == (impresso, marca, juizo)


def test_o_pgn_da_linha_descritiva_sai_em_algebrico():
    d = _lido(INICIAL)
    d = replace(d, validacao=lc.validar(d.fen, lc.primeira_linha(RUY, "pt")))
    jogo = chess.pgn.read_game(io.StringIO(lc.pgn_do_diagrama(d)))
    assert tuple(n.san() for n in jogo.mainline()) == RUY_EM_SAN


@pytest.mark.parametrize("palavra, nucleo, xeque, sinal, peca", [
    ("BxPB", "BxPB", "", "", "B"),
    ("4.T4B+!", "T4B", "+", "!", "R"),
    ("C6R+!desc.", "C6R", "+", "!desc", "N"),
    ("P4R", "P4R", "", "", ""),
])
def test_a_fila_e_a_medida_veem_o_lance_descritivo(palavra, nucleo, xeque, sinal, peca):
    t = tk.classificar_token(palavra, "pt")
    assert (t.classe, t.nucleo, t.xeque, t.sinal, t.peca) == (tk.LANCE, nucleo, xeque, sinal, peca)


# ----------------------------------------------------------------------
# O lance das pretas com os pontos soltos, e a peça pela casa de onde sai
# ----------------------------------------------------------------------

@pytest.mark.parametrize("texto, rotulos", [
    ("1. . . . D6T+!! 2. RxD C6R+desc. 3. R4T", ["1...D6T+", "2.RxD", "2...C6R+", "3.R4T"]),
    ("Se 1. . . .,T2R; segue", ["1...T2R"]),
    ("1. P8B! . . . Ameaçando mate. 1. . . . TxB 2. R7B", ["1.P8B", "1...TxB", "2.R7B"]),
    ("1. .. . TxB 2. R7B", ["1...TxB", "2.R7B"]),       # o OCR juntou dois pontos
    ("1. ... e5 2.Cf3", ["1...e5", "2.Cf3"]),             # o algébrico também
    ("1. … e5 2.Cf3", ["1...e5", "2.Cf3"]),
])
def test_o_numero_com_os_pontos_soltos_e_o_lance_das_pretas(texto, rotulos):
    """Xadrez Básico: as pretas jogam depois de "1. . . .", também para voltar à linha depois de
    um comentário. Sem isso, o lance ia para as brancas e a linha acabava no número seguinte."""
    assert [lance.rotulo() for lance in lc.primeira_linha(texto, "pt")] == rotulos


def test_a_peca_pela_casa_de_onde_sai():
    """Xadrez Básico, p. 251: "T(7C)7TR+!", a torre de 7C."""
    fen = "6nk/1R6/4PpP1/8/8/1p6/r5r1/4KR2"
    v = lc.validar(fen, lc.primeira_linha("1.T1T+ T7T 2. T(7C)7TR+! TxT 3. P7C mate.", "pt"))
    assert v.confiavel and v.lances == ("Rh1+", "Rh2", "Rh7+", "Rxh7", "g7+")


def _documento(diagrama_id: str, texto: str) -> tx.Documento:
    """O diagrama e uma linha de texto depois dele; cada caractere é um gid."""
    chars, palavras, gid = {}, [], 0
    for palavra in texto.split():
        gids = []
        for c in palavra:
            chars[gid] = c
            gids.append(gid)
            gid += 1
        palavras.append(tx.Palavra(tuple(gids)))
    blocos = (tx.Bloco("b0", None, "diagrama", (), diagrama_id),
              tx.Bloco("b1", None, "texto", (tx.Linha(tuple(palavras)),)))
    return tx.Documento(blocos, chars)


def test_os_glifos_do_lance_rejeitado_depois_dos_pontos_soltos():
    """O F-3 acha o lance rejeitado palavra a palavra: os pontos soltos contam lá também."""
    documento = _documento("d", "1. . . . D6T+!! 2. RxD C6R+desc.")
    diagrama = type("D", (), {"id": "d", "validacao": lc.Validacao(lc.ILEGAL, 3, 2, "x")})()
    gids = lc.gids_do_rejeitado(documento, diagrama, "pt")
    assert "".join(documento.chars[g] for g in gids) == "C6R+"
