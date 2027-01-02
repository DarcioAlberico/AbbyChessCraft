"""Os lances do livro russo (R3 do `plans/plano-russo.md`): os dois pontos da captura, o conserto
do lance pela linha e a captura só com as colunas."""

from __future__ import annotations

import sys
from pathlib import Path

import chess
import numpy as np
import pytest
from PIL import Image

from core.box_model import BoxEntry

from abbychess import captura_curta as curta
from abbychess import escrita as es
from abbychess import italico_pela_linha as il
from abbychess import lances as lc
from abbychess import lances_russos as lr
from abbychess.leitor import FONTE_MANUAL
from abbychess.leitor_de_linha import Letra
from abbychess.tokens import LANCE, classificar_token
from tests.test_prosa_russa import LARGURA, _boxes, _ler, _letras, _texto

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ferramentas"))
import medir_lances_russos as ml  # noqa: E402


# ------------------------------------------------------------------ os dois pontos

def _ponto(x, y, char=".", largura=5, altura=5, source="neural"):
    return BoxEntry(char, x, y, x + largura, y + altura, 0.9, source)


def _juntar(boxes, livre=lambda b: True):
    listas = [list(range(len(boxes))), list("abcdefgh"[:len(boxes)])]
    lr.juntar_os_dois_pontos(boxes, listas, livre)
    return listas


def test_os_pontos_empilhados_viram_dois_pontos_e_as_listas_acompanham():
    boxes = [_ponto(0, 0, "♘", 34, 34), _ponto(38, 13), _ponto(38, 30), _ponto(47, 5, "d", 20, 29)]
    numeros, letras = _juntar(boxes)
    assert _texto(boxes) == "♘:d" and numeros == [0, 1, 3] and letras == list("abd")
    assert (boxes[1].y1, boxes[1].y2) == (13, 35)


@pytest.mark.parametrize("boxes", [
    [_ponto(0, 30), _ponto(9, 30), _ponto(18, 30)],         # as reticências
    [_ponto(0, 0), _ponto(0, 60)],                          # de duas linhas
    [_ponto(0, 13), _ponto(0, 20)]])                        # quase encostados: sujeira
def test_os_outros_pontos_ficam(boxes):
    antes = _texto(boxes)
    _juntar(boxes)
    assert _texto(boxes) == antes


def test_o_igual_em_pe_sao_dois_pontos_e_o_deitado_nao():
    boxes = [_ponto(0, 13, "=", 8, 21), _ponto(30, 13, "=", 26, 10)]
    _juntar(boxes)
    assert _texto(boxes) == ":="


def test_os_pontos_do_usuario_ficam():
    boxes = [_ponto(38, 13, source=FONTE_MANUAL), _ponto(38, 30), _ponto(60, 13, "=", 8, 21)]
    _juntar(boxes, lambda b: False)
    assert _texto(boxes) == "..="


# ------------------------------------------------------------------ o conserto

@pytest.mark.parametrize("texto", ["♘:e5", "17.♗c1!!", "22...♘:d5,", "(12.♔b1?", "0-0-0", "7.ed",
                                   "♖fc1", "♘ba2+", "e4", "17.", "♕h6!+-", "9.♘e2=)"])
def test_e_lance(texto):
    assert lr.e_lance(texto)


@pytest.mark.parametrize("texto", ["♖□2", "♘f61", "2o.♗c4", "ed", "ход", "1916", "0-о-0", "♘..d5"])
def test_nao_e_lance(texto):
    assert not lr.e_lance(texto)


@pytest.mark.parametrize(("da_rede", "da_linha", "certo"), [
    ("♖□2", " g2", "♖g2"), ("♔c□", " с8", "♔c8"), ("♖:□7", " :б7", "♖:b7"),
    ("2o.♗c4", "20. c4", "20.♗c4"), ("7.o-o-o", "7.о-о-о", "7.0-0-0"), ("♖□2", " ж2", "♖□2"),
    ("♕d5", " g5", "♕d5")])
def test_a_linha_conserta_so_o_que_passa_a_ser_lance(da_rede, da_linha, certo):
    assert _texto(_ler(da_rede, da_linha)) == certo


def test_o_um_baixo_depois_do_lance_e_a_virgula():
    boxes = _ler("♗c51", " с5", altura={3: 7})
    assert _texto(boxes) == "♗c5,"
    assert _texto(_ler("♗c51", " с5")) == "♗c51"            # o "1" da altura dos outros


def test_o_lance_do_usuario_nao_e_consertado():
    assert _texto(_ler("♖□2", " g2", fora=[0])) == "♖□2"


def test_o_livro_latino_nao_conserta_lance():
    assert _texto(_ler("♖□2", " g2", es.LATINA)) == "♖□2"


def test_a_captura_curta_junto_de_lance_fica_latina_e_sozinha_e_palavra():
    assert _texto(_ler("75.♖a1 ba", "75. a1 ба")) == "75.♖a1ba"
    assert _texto(_ler("□o□ ba □o□", "год ба год")) == "годбагод"


def _colada(char="♗x"):
    """"3.♘c4" com o cavalo e o "c" num box só; a coluna clara entre eles é a 62."""
    boxes = [*_boxes("3."), BoxEntry(char, 40, 40, 76, 60, 0.5, "neural"),
             BoxEntry("4", 78, 40, 90, 60, 0.9, "neural")]
    tons = np.full((90, 130), 255, np.uint8)
    tons[40:60, 40:76] = 0
    tons[40:60, 65] = 255
    return Image.fromarray(tons), boxes


def _encaixar_a_colada(imagem, boxes):
    comeco = boxes[0].x1 - round(il.MARGEM * LARGURA)
    letras = [*_letras("3.", comeco), Letra("с", 0.99, 70 - comeco), Letra("4", 0.99, 84 - comeco)]
    return il.encaixar(imagem, boxes, [False] * len(boxes), [], lambda tira: letras,
                       lambda linhas: lambda p: None, (), es.do_idioma("ru"))


@pytest.mark.parametrize("char", ["♗x", ""])
def test_a_figurina_colada_se_separa_da_coluna(char):
    imagem, boxes = _colada(char)
    encaixe = _encaixar_a_colada(imagem, boxes)
    assert _texto(boxes) == "3.□c4"
    assert [id(b) for b in encaixe.figurinas] == [id(boxes[2])]
    assert abs(boxes[2].x2 - 65) <= 1 and boxes[3].x2 == 76


@pytest.mark.parametrize(("lida", "fica"), [("♘", "♘"), ("m", "")])
def test_a_rede_le_a_figurina_separada(monkeypatch, lida, fica):
    boxes = [*_boxes("3."), BoxEntry("", 40, 40, 60, 60, 0.0, "neural")]

    def ler(_imagem, todos, _leitor, *, so_pendentes, pendentes):
        assert so_pendentes and pendentes == [False, False, True]
        todos[2].char = lida
    monkeypatch.setattr(lr.pg, "ler_boxes", ler)
    lr.ler_as_figurinas(None, boxes, [boxes[2]], None)
    assert [b.char for b in boxes] == ["3", ".", fica]


# ------------------------------------------------------------------ as letras gêmeas do lance

@pytest.mark.parametrize(("lida", "certa"), [
    ("о-о-о", "0-0-0"), ("7.O-O", "7.0-0"), ("74.ьа", "74.ba"), ("6о", "бо"), ("60", "60"),
    ("а-о", "а-о"), ("7.год", "7.год")])
def test_o_lance_em_letras_russas(lida, certa):
    assert es.sem_gemeas_trocadas(lida) == certa


# ------------------------------------------------------------------ a gramática e o tabuleiro

def test_a_captura_russa_e_lance_so_no_livro_russo():
    linha = "1.e4 e5 2.d4 ed 3.♕:d4 ♘c6"
    assert [x.san for x in lc.primeira_linha(linha, "ru")] == [
        "e4", "e5", "d4", "exd", "Qxd4", "Nc6"]
    assert [x.san for x in lc.primeira_linha(linha, "pt")] == ["e4", "e5", "d4"]
    assert classificar_token("ed", "ru").classe == LANCE != classificar_token("ed", "pt").classe


def test_a_marca_da_captura_curta():
    lance = lc.primeira_linha("23.hg+! f5", "ru")[0]
    assert (lance.san, lance.marca, lance.juizo, lance.impresso) == ("hxg", "+", "!", "hg+")
    assert lc.primeira_linha("23.hg# f5", "ru")[0].marca == "#"
    assert not lc.primeira_linha("23.ha f5", "pt") and not lc.primeira_linha("23.ac", "ru")


def test_o_tabuleiro_diz_a_casa_da_captura_curta():
    validacao = lc.validar(chess.STARTING_FEN, lc.primeira_linha("1.e4 d5 2.ed ♕:d5", "ru"))
    assert validacao.confiavel and validacao.lances == ("e4", "d5", "exd5", "Qxd5")


@pytest.mark.parametrize(("fen", "erro"), [
    ("4k3/8/8/8/4P3/8/8/4K3 w - - 0 1", chess.IllegalMoveError),
    ("4k3/8/3p4/3pP3/4P3/8/8/4K3 w - - 0 1", chess.AmbiguousMoveError)])
def test_a_captura_impossivel_e_a_de_dois_peoes(fen, erro):
    with pytest.raises(erro):
        curta.jogada(chess.Board(fen), "exd")


def test_a_captura_curta_que_promove_faz_dama():
    board = chess.Board("3n2k1/4P3/8/8/8/8/8/4K3 w - - 0 1")
    assert curta.jogada(board, "exd") == chess.Move.from_uci("e7d8q")


# ------------------------------------------------------------------ a medida

def test_os_lances_legais_na_sequencia_da_partida(tmp_path):
    pgn = tmp_path / "livro.pgn"
    pgn.write_text('[White "?"]\n\n1. e4 e5 2. Nf3 (2. d4 exd4 3. Qxd4) 2... Nc6 3. Bb5 *\n',
                   encoding="utf-8")
    partidas = ml.posicoes_do_pgn(pgn)

    def conta(texto):
        linhas = ml.linhas_de_lances(texto)
        return dict(ml.conta(linhas, ml.partidas_da_pagina(linhas, partidas)))
    assert conta("2.♘f3 (2.d4 ed 3.♕:d4) 2...♘c6 3.♗b5") == {"lances": 6, "legais": 5}
    assert conta("2.♘f3 ♘c6 3.♗b6 a6") == {"lances": 4, "legais": 2}
