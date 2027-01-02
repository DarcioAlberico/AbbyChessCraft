"""O Stockfish como conselheiro (plano dos lances, etapa 6): o caminho dele, o processo, e o desempate
das sugestões."""

from __future__ import annotations

import os
import sys
from functools import partial
from pathlib import Path

import chess
import psutil
import pytest

from abbychess import motor_de_xadrez as mx
from abbychess import passos_de_lances as pl
from abbychess import sugestao_de_lances as sg
from abbychess import sugestoes_na_pagina as sp

UCI_FALSO = str(Path(__file__).with_name("uci_falso.py"))
#: As brancas tomam em g6 com o peão f ou com o h; pela letra "E", os dois empatam.
DOIS = "4k3/8/6p1/5P1P/8/8/8/4K3 w - - 0 1"


# ------------------------------------------------------------ o executável
def test_o_caminho_e_o_do_ambiente_ou_o_escolhido_e_precisa_existir(monkeypatch, tmp_path):
    monkeypatch.delenv(mx.VARIAVEL, raising=False)
    monkeypatch.setattr(mx, "_escolhido", "")
    assert mx.caminho() == ""
    escolhido, do_ambiente = tmp_path / "a.exe", tmp_path / "b.exe"
    mx.escolher(str(escolhido))
    assert mx.caminho() == ""                   # ainda não existe
    escolhido.write_bytes(b"")
    do_ambiente.write_bytes(b"")
    assert mx.caminho() == str(escolhido)
    monkeypatch.setenv(mx.VARIAVEL, str(do_ambiente))
    assert mx.caminho() == str(do_ambiente)


def test_a_avaliacao_por_extenso():
    assert [str(mx.Avaliacao(*a)) for a in ((450,), (-130,), (mx.MATE - 1, 1), (3 - mx.MATE, 3))] == [
        "+4,5", "−1,3", "mate em 1 das brancas", "mate em 3 das pretas"]


# ------------------------------------------------------------ o processo
@pytest.mark.processo
def test_o_processo_abre_na_primeira_pergunta_e_fecha_no_fim():
    with mx.Motor([sys.executable, UCI_FALSO, "cp", "34"]) as motor:
        assert motor._uci is None
        assert motor.nome() == "Falso 1" and motor._uci is not None
        assert motor.avaliar(chess.Board()) == mx.Avaliacao(34)
        pretas = chess.Board("4k3/8/8/8/8/8/8/4K2R b - - 0 1")
        assert motor.avaliar(pretas) == mx.Avaliacao(-34)       # sempre visto das brancas
        assert motor.mate_em(pretas, 2) is None
    assert motor._uci is None


@pytest.mark.processo
@pytest.mark.parametrize("placar, acha", [("2", 2), ("-2", None)])
def test_o_mate_e_so_o_de_quem_joga(placar, acha):
    with mx.Motor([sys.executable, UCI_FALSO, "mate", placar]) as motor:
        assert motor.mate_em(chess.Board(), 2) == acha
        assert motor.avaliar(chess.Board()).mate == 2


@pytest.mark.processo
def test_o_motor_que_nao_abre_ou_cai_falha_com_nome(tmp_path):
    with mx.Motor(str(tmp_path / "nenhum.exe")) as motor, pytest.raises(mx.MotorFalhou, match="não abriu"):
        motor.nome()
    with mx.Motor([sys.executable, UCI_FALSO, "cai"]) as motor, pytest.raises(mx.MotorFalhou, match="parou"):
        motor.avaliar(chess.Board())


@pytest.mark.skipif(os.name != "nt", reason="a classe de prioridade é do Windows")
@pytest.mark.processo
def test_o_motor_abre_em_prioridade_normal():
    """Na baixa, com a CPU a 100 %, ele não recebia processador e "não abria" em 10 s."""
    with mx.Motor([sys.executable, UCI_FALSO, "cp", "34"]) as motor:
        motor.nome()
        pid = motor._uci.transport.get_pid()
        assert psutil.Process(pid).nice() == psutil.NORMAL_PRIORITY_CLASS


@pytest.mark.processo
def test_o_stockfish_de_verdade():
    executavel = os.environ.get(mx.VARIAVEL, "")
    if not Path(executavel).is_file():
        pytest.skip(f"sem o Stockfish em {mx.VARIAVEL}")
    with mx.Motor(executavel) as motor:
        assert "Stockfish" in motor.nome()
        dois = chess.Board("1r4k1/5ppp/8/8/8/8/3R1PPP/3R2K1 w - - 0 1")
        assert motor.mate_em(dois, 2) == 2
        assert motor.avaliar(chess.Board("4k3/8/8/8/8/8/8/Q3K3 b - - 0 1")).centesimos > 500


# ------------------------------------------------------------ o desempate
def _sugerir(lido="1.Exg6", valores=None, seguintes=(), alternativas=None):
    passo = pl.da_palavra(0, lido, tuple(range(len(lido))), "en", ())
    perguntas = []

    def avaliar(_fen, sans):
        perguntas.append(sorted(sans))
        return {san: (valores or {}).get(san, 0) for san in sans}

    impressao = sg.Impressao.dos_passos([passo], "en")
    feita = sg.sugerir(sg.Caso(passo, DOIS, seguintes), impressao, alternativas, avaliar)
    return feita, perguntas


def test_o_motor_desfaz_o_empate_so_com_folga():
    sem, _ = _sugerir()
    com, perguntas = _sugerir(valores={"fxg6": -50, "hxg6": 50})
    assert perguntas == [["fxg6", "hxg6"]]
    assert [o.san for o in sem.opcoes[:2]] == ["fxg6", "hxg6"]
    assert [(o.san, o.pelo_motor) for o in com.opcoes[:2]] == [("hxg6", True), ("fxg6", False)]
    quase, _ = _sugerir(valores={"fxg6": -49, "hxg6": 50})
    assert quase.opcoes == sem.opcoes


def test_a_letra_e_a_continuacao_vem_antes_do_motor():
    contra = {"fxg6": 900, "hxg6": -900}
    pela_linha, perguntas = _sugerir(valores=contra, seguintes=("Kf8", "f6"))
    assert pela_linha.opcoes[0].san == "hxg6" and not perguntas
    pela_letra, perguntas = _sugerir(valores=contra, alternativas=[{"E": 0.9, "h": 0.05}, {}, {}, {}])
    assert pela_letra.opcoes[0].san == "hxg6" and not perguntas


@pytest.mark.parametrize("sinal, pergunta", [("?", False), ("??", False), ("?!", False), ("⁇", False),
                                             ("!?", True), ("!", True)])
def test_o_lance_que_o_livro_critica_nao_se_desempata(sinal, pergunta):
    feita, perguntas = _sugerir(f"1.Exg6{sinal}", {"hxg6": 500})
    assert bool(perguntas) is pergunta and feita.opcoes[0].pelo_motor is pergunta


def test_o_valor_do_lance_e_o_de_quem_joga():
    class DasBrancas:
        def avaliar(self, _board):
            return mx.Avaliacao(200)

    valor = partial(sp.valor_dos_lances, DasBrancas())
    assert valor(DOIS, ["fxg6"]) == {"fxg6": 200}
    assert valor(DOIS.replace(" w ", " b "), ["gxf5"]) == {"gxf5": -200}
