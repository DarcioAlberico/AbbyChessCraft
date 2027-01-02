"""O vigia distingue o filho travado do que está sem a vez (SPEC §11, CA-C3): o relógio e o
processador são falsos, e a volta é a de 0,3 s do ouvinte."""

from __future__ import annotations

import os

import pytest

from abbychess import vigia_da_leitura as vl

PRAZO, LIMITE, VOLTA = 60.0, 600.0, 0.3


def _morto_em(cpu_em, sinais=()):
    """Aos quantos segundos o vigia dá o filho por travado; `None` se em 700 s não deu.
    `cpu_em(t)`: o processador gasto até `t`. `sinais`: quando o filho falou."""
    hora = [0.0]
    vigia = vl.Vigia(PRAZO, LIMITE, cpu=lambda _pid: cpu_em(hora[0]),
                     socorrer=lambda _pid: None, relogio=lambda: hora[0])
    sinais = list(sinais)
    while hora[0] < 700:
        hora[0] += VOLTA
        if sinais and hora[0] >= sinais[0]:
            sinais.pop(0)
            vigia.sinal()
        if vigia.travado(1):
            return hora[0]
    return None


@pytest.mark.parametrize("cpu_em", [
    lambda t: 20.0,                             # parado desde o começo
    lambda t: min(t, 5.0),                      # trabalhou 5 s e parou
    lambda t: t,                                # um laço sem fim
    lambda t: None,                             # não dá para saber: vale o relógio
], ids=["parado", "parou", "laço", "sem medida"])
def test_o_travado_morre_em_ate_70_s(cpu_em):
    assert PRAZO < _morto_em(cpu_em) <= 70


def test_o_filho_sem_a_vez_continua():
    """Os 3,16 s de processador em 25,1 s medidos com a máquina lotada: a página, que pede uns 6 s,
    tem até os 60 s de processador; o mais lento ainda, até o limite do relógio."""
    assert _morto_em(lambda t: t * 3.16 / 25.1) == pytest.approx(PRAZO * 25.1 / 3.16, abs=3)
    assert _morto_em(lambda t: t * 0.005) == pytest.approx(LIMITE, abs=1)


def test_o_calado_e_socorrido_uma_vez_na_metade_do_prazo():
    hora, socorros = [0.0], []
    vigia = vl.Vigia(PRAZO, LIMITE, cpu=lambda _pid: hora[0] * 0.005, relogio=lambda: hora[0],
                     socorrer=lambda pid: socorros.append((pid, hora[0])))
    for hora[0] in (10.0, 29.0, 31.0, 40.0, 59.0):
        assert not vigia.travado(7)
    assert socorros == [(7, 31.0)]
    vigia.sinal()                                # falou: a conta do socorro também recomeça
    for hora[0] in (80.0, 90.0):
        assert not vigia.travado(7)
    assert socorros == [(7, 31.0), (7, 90.0)]


def test_o_sinal_recomeca_a_conta():
    assert _morto_em(lambda t: 0.0, sinais=[50.0]) == pytest.approx(110, abs=1)


def test_o_processador_do_processo():
    assert vl.cpu_do_processo(os.getpid()) > 0
    assert vl.cpu_do_processo(2 ** 30) is None
