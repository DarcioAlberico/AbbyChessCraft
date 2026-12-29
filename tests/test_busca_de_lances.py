"""A posição certa na variante, por várias hipóteses (plano dos lances, etapa 2)."""

from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import chess
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ferramentas"))
import lances_com_volta as lv  # noqa: E402
import medir_lances as ml  # noqa: E402

from abbychess import busca_de_lances as lb  # noqa: E402
from abbychess import decodificador_de_lances as dl  # noqa: E402

LEGAL, ILEGAL, SEM = dl.LEGAL, dl.ILEGAL, dl.SEM_POSICAO


def _passos(texto: str):
    """`**e4` é negrito; `[fen]`, um diagrama; `#`, um título."""
    saida = []
    for t in texto.split():
        if t == "#":
            saida.append(lv.Passo(lv.TITULO, 0))
        elif t.startswith("[") and "/" in t:
            saida.append(lv.Passo(lv.DIAGRAMA, 0, fen=t.strip("[]")))
        else:
            saida.append(lv.Passo(lv.PALAVRA, 0, lv.classificar(t.lstrip("*"), "en"),
                                  negrito=t.startswith("**")))
    return saida


def _buscar(texto: str, **k):
    return lb.Busca(**k).estados(_passos(texto))


def _depois_de(*sans: str) -> str:
    board = chess.Board()
    for san in sans:
        board.push_san(san)
    return lv.chave_da_posicao(board)


def _fen(*sans: str) -> str:
    return f"[{_depois_de(*sans).split()[0]}]"


def test_o_que_vem_depois_decide_de_onde_a_linha_segue():
    """Onde a volta simples erra: `2...Nc6` joga-se depois de `2.Nf3` e de `2.Bc4`, e o `O-O` diz
    que era do primeiro."""
    e = _buscar("1.e4 e5 2.Nf3 2.Bc4 Nc6 3.Qh5 g6 2...Nc6 3.Bb5 a6 4.Ba4 Nf6 5.O-O Be7")
    assert e[7].posicao == _depois_de("e4", "e5", "Nf3")
    assert e[-1] == lv.Estado(LEGAL, _depois_de("e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "Ba4", "Nf6", "O-O"))


def test_sem_nada_que_decida_a_busca_se_cala():
    e = _buscar("1.e4 e5 (1...c5 2.Nc3) 1...c6 2.Nc3 prosa 2...d6", pesos=lb.Pesos(folga=4.0))
    assert e[-1].estado == SEM


def test_o_x_que_nao_captura_e_o_xeque_que_nao_e_desmentem_a_posicao():
    pos = lb.Posicao(chess.Board())
    busca = lb.Busca()
    def custo(t):
        return busca._jogados(pos, lv.classificar(t, "en"))[0][1]
    assert custo("e4") == 0 and custo("e4+") == busca.pesos.xeque_que_nao_e
    assert custo("Nxf3") == busca.pesos.x_sem_captura


def test_a_letra_errada_e_marcada_quando_a_linha_segue():
    e = _buscar("1.e4 e5 2.Nf6 Nc6 3.Bb5 a6 4.Ba4 Nf6 5.O-O Be7")
    assert (e[2].estado, e[2].sugestao) == (ILEGAL, "Nf3")
    assert [x.estado for x in e[3:]] == [LEGAL] * 7


def test_o_lance_de_outra_partida_nao_e_marcado():
    e = _buscar("1.e4 e5 2.Nf3 Nc6 como em 23.Rd8 Qxf2 24.Kh1 outra 3.Bb5 a6")
    assert [x.estado for x in e] == [LEGAL] * 4 + [SEM] * 3 + [LEGAL] * 2


def test_o_lance_no_meio_da_prosa_nao_e_marcado():
    assert [x.estado for x in _buscar("1.e4 e5 a ideia Qh8 vem 2.Nf3")] == [LEGAL, LEGAL, SEM, LEGAL]


def test_o_negrito_leva_a_partida():
    texto = "**1.e4 **e5 2.Bc4 Nc6 3.Nc3 **2.Nf3 2...d6 3.Bc4 **2...Nc6 **3.Bc4"
    e = _buscar(texto, negrito=True)
    assert e[-1].posicao == _depois_de("e4", "e5", "Nf3", "Nc6")


@pytest.mark.parametrize("quantos, usa", [(0, False), (3, True), (10, False)])
def test_quando_o_negrito_marca_a_partida(quantos, usa):
    assert lb.usa_o_negrito(_passos(" ".join(["**1.e4"] * quantos + ["1.e4"] * (10 - quantos)))) is usa


def test_o_diagrama_abre_a_posicao_e_da_o_lado():
    e = _buscar("[3k4/8/8/8/8/3K4/8/8] 40...Kd7 41.Kd4")
    assert e[0] == lv.Estado(LEGAL, "3k4/8/8/8/8/3K4/8/8 b")


def test_o_diagrama_da_linha_nao_a_interrompe():
    e = _buscar(f"1.e4 e5 2.Nf3 {_fen('e4', 'e5', 'Nf3')} 2...Nc6 3.Bb5")
    assert [x.estado for x in e] == [LEGAL] * 5


def test_o_titulo_solta_a_partida():
    assert _buscar("1.e4 e5 # e depois Nf3")[-1].estado == SEM


def test_o_parentese_devolve_a_posicao_ao_lance_sem_numero():
    assert _buscar("1.e4 (1.d4 d5) e5 2.Nf3")[3].posicao == _depois_de("e4")


def test_a_novidade_nao_esconde_o_lance():
    assert lv.classificar("18.♗c4!!N", "en").san == "Bc4"
    assert lv.classificar("MVLN", "en").classe == "prosa"


def test_as_partes_dao_o_mesmo_que_a_passada_unica():
    texto = " # ".join(["1.e4 e5 2.Nf3 Nc6 (2...d6 3.d4) 3.Bb5", "1.d4 d5 2.c4 e6 2...c6 3.Nf3"] * 4)
    passos = _passos(texto)
    with ThreadPoolExecutor(2) as linhas:
        assert lb.em_partes(passos, linhas, 3) == lb.Busca().por_passo(passos)
    assert len(lb.cortes(passos, 3)) == 3 and lb.cortes(_passos("1.e4"), 4) == [(0, 0, 1)]


def _leitura(alarme, busca, volta):
    return {"x": {ml.VALIDACAO: {ml.BUSCA: {"alarme": alarme, "posicao_errada": busca},
                                 ml.VOLTA: {"alarme": 0.2, "posicao_errada": volta}}}}


@pytest.mark.parametrize("leitura, passa", [((0.005, 0.02, 0.2), True), ((0.006, 0.02, 0.2), False),
                                            ((0.0, 0.2, 0.2), False), ((None, None, 0.2), False)])
def test_o_portao(leitura, passa):
    assert ml.portao(_leitura(*leitura))["passa"] is passa
