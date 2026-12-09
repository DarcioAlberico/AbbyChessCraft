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
    (_DUAS_TORRES, "T(1)1D", None),                     # a fileira só não desempata aqui
    (_PEAO_NA_SETIMA, "P8T=D", "a7a8q"),
    (_PEAO_NA_SETIMA, "P8T(C)", "a7a8n"),
    (_PEAO_NA_SETIMA, "P8T", "a7a8q"),                  # sem a peça, a dama
])
def test_o_lance_descritivo_vira_o_movimento(posicao, lance, uci):
    if uci is None:
        with pytest.raises(chess.AmbiguousMoveError):
            _movimento(posicao, lance)
    else:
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


# ----------------------------------------------------------------------
# A descritiva inglesa: a coluna antes da fileira, e o hífen
# ----------------------------------------------------------------------

_TORRE_E_TORRE = "4k3/8/8/8/8/8/R3K3/7R w - - 0 1"


@pytest.mark.parametrize("posicao, lance, uci", [
    ("", "P-K4", "e2e4"),
    ("", "P-Q4", "d2d4"),
    ("", "N-KB3", "g1f3"),
    ("", "Kt-QB3", "b1c3"),                             # o "Kt" dos livros antigos
    ("", "N-QR3", "b1a3"),
    ("e4", "P-K4", "e7e5"),                             # a fileira do lado das pretas
    ("e4", "N-KB3", "g8f6"),
    ("e4 e5 Nf3 Nc6", "B-N5", "f1b5"),
    ("e4 e5 Nf3 Nc6", "B-Kt5", "f1b5"),
    ("e4 e5 Nf3 Nc6 Bb5", "P-QR3", "a7a6"),
    ("e4 e5 Nf3 Nc6 Bb5 a6", "BxN", "b5c6"),
    ("e4 e5 Nf3 Nc6 Bb5 a6", "BxKt", "b5c6"),
    ("e4 e5 Nf3 Nc6 Bb5 a6 Bxc6", "QPxB", "d7c6"),      # o peão da dama
    ("e4 e5 Nf3 Nc6 Bb5 a6 Bxc6", "NPxB", "b7c6"),
    ("e4 e5 Nf3 Nc6 Bb5 a6 Bxc6", "QNPxB", "b7c6"),
    ("e4 b5 Bc4 Nf6", "BxBP", "c4f7"),                  # o peão tomado, pela coluna
    ("e4 b5 Bc4 Nf6", "BxKBP", "c4f7"),
    ("e4 b5 Bc4 Nf6", "BxNP", "c4b5"),
    ("e4 Nf6 e5 d5", "PxP", "e5d6"),                    # en passant
    ("e4 e5", "K-K2", "e1e2"),
    ("e4 e5", "Q-R5", "d1h5"),
    ("e4 e5", "Q-KR5", "d1h5"),
    (_DAMA_E_DOIS_CAVALOS, "QxN/R3", "d3a3"),           # a casa da peça tomada
    (_DAMA_E_DOIS_CAVALOS, "QxN(R6)", "d3a6"),
    (_DAMA_ENTRE_DOIS_CAVALOS, "QxN/KR3", "d3h3"),
    (_DAMA_ENTRE_DOIS_CAVALOS, "QxQN", "d3a3"),         # o lado da peça tomada desempata
    (_DUAS_TORRES, "QR-Q1", "a1d1"),                    # o lado da peça desempata
    (_DUAS_TORRES, "KR-Q1", "h1d1"),
    (_DUAS_TORRES, "R(QR1)-Q1", "a1d1"),                # a casa de onde a peça sai
    (_DUAS_TORRES, "R(KR1)-Q1", "h1d1"),
    (_TORRE_E_TORRE, "R(2)-R1", "a2a1"),                # a fileira de onde sai
    (_TORRE_E_TORRE, "R(1)-QR1", "h1a1"),
    (_PEAO_NA_SETIMA, "P-R8=Q", "a7a8q"),
    (_PEAO_NA_SETIMA, "P-R8(N)", "a7a8n"),
    (_PEAO_NA_SETIMA, "P-R8/Kt", "a7a8n"),
    (_PEAO_NA_SETIMA, "P-QR8", "a7a8q"),                # sem a peça, a dama
])
def test_a_descritiva_inglesa_vira_o_movimento(posicao, lance, uci):
    assert dsc.jogada(_tabuleiro(posicao), lance).uci() == uci


@pytest.mark.parametrize("posicao, lance, erro", [
    ("", "N-B3", chess.AmbiguousMoveError),             # c3 e f3
    (_DUAS_TORRES, "R-Q1", chess.AmbiguousMoveError),
    ("", "P-K5", chess.IllegalMoveError),
    ("e4 d5", "BPxP", chess.IllegalMoveError),          # a coluna do peão filtra
])
def test_a_descritiva_inglesa_que_nao_vale(posicao, lance, erro):
    with pytest.raises(erro):
        dsc.jogada(_tabuleiro(posicao), lance)


@pytest.mark.parametrize("san, descritivo", [
    ("P-K4", True), ("N-KB3", True), ("Kt-KB3", True), ("QBPxP", True), ("KR-Q1", True),
    ("R(QR1)-Q1", True), ("P-R8=Q", True), ("QxN/R3", True),
    ("K4", False), ("N-K", False), ("P-K9", False), ("Nf3", False), ("e4", False),
])
def test_a_inglesa_e_descritiva(san, descritivo):
    assert dsc.e_descritivo(san) is descritivo


@pytest.mark.parametrize("san, peca", [
    ("P4K", ""), ("N3BK", "N"), ("RKxP", "R"), ("P-K4", ""), ("QBPxP", ""), ("Kt-KB3", "N"),
    ("KR-Q1", "R"), ("QN-Q2", "N"), ("K-K2", "K"), ("Q-R5", "Q"), ("B-N5", "B"),
])
def test_a_peca_que_joga(san, peca):
    assert dsc.peca(san) == peca


@pytest.mark.parametrize("lance", ["P—K4", "P--K4", "P–K4"])
def test_o_travessao_e_o_traco_duplo_da_inglesa(lance):
    """Os livros antigos imprimem o travessão ("P—K4"), e o OCR do Internet Archive o lê "--"."""
    assert dsc.jogada(chess.Board(), lance).uci() == "e2e4"


#: As torres em b5 e e1 tomam o peão de e5.
_DUAS_TORRES_E_O_PEAO = "4k3/8/8/1R2p3/8/8/8/4RK2 w - - 0 1"


@pytest.mark.parametrize("lance, uci", [
    ("TCxP", "b5e5"),           # a torre na coluna do cavalo: a coluna de agora, e filtra
    ("TRxP", "e1e5"),           # o lado do rei: só desempata
    ("TDxP", "b5e5"),
])
def test_a_peca_pela_coluna_onde_esta(lance, uci):
    """Pachman, *Táctica moderna II*: "TC×P", a torre da coluna do cavalo. O C não pode ser lado;
    é a coluna em que a torre está agora."""
    assert _movimento(_DUAS_TORRES_E_O_PEAO, lance) == uci
