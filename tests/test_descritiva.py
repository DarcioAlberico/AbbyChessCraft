"""A notação descritiva (`abbychess.descritiva`): o lance como o livro o imprime vira o movimento."""

from __future__ import annotations

import chess
import pytest

from abbychess import descritiva as dsc

#: As letras do português trocadas pelas inglesas, como `lances._em_san` entrega o lance.
_EM_INGLES = str.maketrans("RDTBC", "KQRBN")
#: Os reis longe, para nenhum lance de peça ter outro igual.
_DAMA_E_DOIS_CAVALOS = "4k3/8/n7/8/8/n2Q4/8/4K3 w - - 0 1"
_DAMA_ENTRE_DOIS_CAVALOS = "4k3/8/8/8/8/n2Q3n/8/4K3 w - - 0 1"
_DUAS_TORRES = "4k3/8/8/8/8/8/4K3/R6R w - - 0 1"
_PEAO_NA_SETIMA = "4k3/P7/8/8/8/8/8/4K3 w - - 0 1"


def _tabuleiro(posicao: str) -> chess.Board:
    """O FEN, ou os lances em SAN a partir da posição inicial."""
    if "/" in posicao:
        return chess.Board(posicao)
    board = chess.Board()
    for san in posicao.split():
        board.push_san(san)
    return board


def _movimento(posicao: str, lance: str) -> str:
    return dsc.jogada(_tabuleiro(posicao), lance.translate(_EM_INGLES)).uci()


@pytest.mark.parametrize("posicao, lance, uci", [
    ("", "P4R", "e2e4"),                                # a fileira conta do lado das brancas
    ("", "P-4D", "d2d4"),
    ("", "C3BR", "g1f3"),                               # a coluna com o lado
    ("", "C3BD", "b1c3"),
    ("e4", "P4R", "e7e5"),                              # e do lado das pretas
    ("e4", "C3BR", "g8f6"),
    ("e4 e5", "B4B", "f1c4"),                           # o B sem lado: só um bispo chega
    ("e4 e5", "R2R", "e1e2"),
    ("e4 e5", "D5TR", "d1h5"),
    ("e4 d5", "PxP", "e4d5"),
    ("e4 d5", "PRxP", "e4d5"),                          # o peão do rei
    ("e4 e5 Nf3 Nc6 Bb5 a6", "BxC", "b5c6"),
    ("e4 e5 Nf3 Nc6 Bb5 a6 Bxc6", "PDxB", "d7c6"),      # o peão da dama
    ("e4 e5 Nf3 Nc6 Bb5 a6 Bxc6", "PCxB", "b7c6"),      # o do cavalo
    ("e4 b5 Bc4 Nf6", "BxPB", "c4f7"),                  # o peão tomado, pela coluna
    ("e4 b5 Bc4 Nf6", "BxPC", "c4b5"),
    ("e4 Nf6 e5 d5", "PxP", "e5d6"),                    # en passant
    (_DAMA_E_DOIS_CAVALOS, "DxC3T", "d3a3"),            # a casa da peça tomada
    (_DAMA_ENTRE_DOIS_CAVALOS, "DxC3TR", "d3h3"),
    (_DAMA_ENTRE_DOIS_CAVALOS, "DxC3TD", "d3a3"),
    (_DUAS_TORRES, "TD1D", "a1d1"),                     # o lado da peça desempata
    (_DUAS_TORRES, "TR1D", "h1d1"),
    (_DUAS_TORRES, "T(1TD)1D", "a1d1"),                 # a casa de onde a peça sai
    (_DUAS_TORRES, "T(1TR)1D", "h1d1"),
    (_PEAO_NA_SETIMA, "P8T=D", "a7a8q"),
    (_PEAO_NA_SETIMA, "P8T(C)", "a7a8n"),
    (_PEAO_NA_SETIMA, "P8T", "a7a8q"),                  # sem a peça, a dama
])
def test_o_lance_descritivo_vira_o_movimento(posicao, lance, uci):
    assert _movimento(posicao, lance) == uci


@pytest.mark.parametrize("posicao, lance", [
    ("", "C3B"),                                        # c3 e f3
    ("e4 b5 Bc4 Nf6", "BxP"),                           # b5 e f7
    (_DAMA_ENTRE_DOIS_CAVALOS, "DxC3T"),                # a3 e h3
    (_DUAS_TORRES, "T1D"),
])
def test_o_que_da_dois_movimentos_e_ambiguo(posicao, lance):
    with pytest.raises(chess.AmbiguousMoveError):
        _movimento(posicao, lance)


@pytest.mark.parametrize("posicao, lance", [
    ("", "P5R"),                                        # o peão não anda três
    ("", "CxP"),                                        # nada a tomar
    ("e4 d5", "PBxP"),                                  # a coluna do peão filtra
    ("e4 e5", "B4C"),                                   # b4 e g4: nenhum bispo chega
])
def test_o_que_nao_da_movimento_nao_e_legal(posicao, lance):
    with pytest.raises(chess.IllegalMoveError):
        _movimento(posicao, lance)


@pytest.mark.parametrize("san, descritivo", [
    ("P4K", True), ("N3BK", True), ("BxPB", True), ("QxN3R", True), ("RKxP", True),
    ("P8R=Q", True), ("Nf3", False), ("e4", False), ("O-O", False), ("Bxc6", False),
    ("exd5", False), ("e8=Q", False),
])
def test_o_san_nao_e_descritivo(san, descritivo):
    assert dsc.e_descritivo(san) is descritivo
