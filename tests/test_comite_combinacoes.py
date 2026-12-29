"""KG-3, passo 1: o leitor de linha pontua as combinações de um token (`abbychess/comite/combinacoes.py`)."""

from __future__ import annotations

import itertools
import sys
import time
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from abbychess.comite import combinacoes as cb  # noqa: E402


def aleatorio(quadros: int, classes: int, semente: int = 0) -> np.ndarray:
    x = np.random.default_rng(semente).normal(size=(quadros, classes))
    return x - np.logaddexp.reduce(x, axis=1, keepdims=True)


def com_picos(texto: str, alfabeto: str, confusoes: dict = None, semente: int = 0) -> np.ndarray:
    """Quatro quadros por caractere (branco, caractere, caractere, branco), com ruído; `confusoes`
    põe parte da massa de um caractere em outro."""
    x = np.random.default_rng(semente).normal(size=(4 * len(texto), len(alfabeto) + 1))
    for k, c in enumerate(texto):
        x[4 * k, 0] += 10
        x[4 * k + 3, 0] += 10
        for q in (1, 2):
            x[4 * k + q, alfabeto.index(c) + 1] += 10
            for outro, peso in (confusoes or {}).get(c, {}).items():
                x[4 * k + q, alfabeto.index(outro) + 1] += peso
    return x - np.logaddexp.reduce(x, axis=1, keepdims=True)


def bruta(logp: np.ndarray, rotulos) -> float:
    total = -np.inf
    for caminho in itertools.product(range(logp.shape[1]), repeat=len(logp)):
        lido, anterior = [], None
        for c in caminho:
            if c and c != anterior:
                lido.append(c)
            anterior = c
        if lido == list(rotulos):
            total = np.logaddexp(total, sum(logp[t, c] for t, c in enumerate(caminho)))
    return float(total)


@pytest.mark.parametrize("rotulos", [[1], [1, 1], [1, 2], [2, 1, 1]])
def test_a_verossimilhanca_soma_todos_os_alinhamentos(rotulos):
    logp = aleatorio(5, 3)
    assert cb.verossimilhanca(logp, rotulos) == pytest.approx(bruta(logp, rotulos), abs=1e-9)


@pytest.mark.parametrize("texto,inicio,fim,novos", [
    ("abcab", 1, 3, ["a", "bb", "cab", "aaa", "c"]),
    ("abca", 0, 2, ["a", "bb", "ccc"]),        # sem prefixo
    ("abca", 2, 4, ["a", "aa", "c"]),          # sem sufixo
    ("ab", 0, 2, ["c", "abc"]),                # a linha inteira
    ("aab", 1, 2, ["a", "b"]),                 # o miolo repete o fim do prefixo
])
def test_pontuar_e_a_verossimilhanca_da_linha_trocada(texto, inicio, fim, novos):
    logp = aleatorio(30, 4)
    linha = cb.Linha(logp, "abc", texto, margem=1e9)
    esperado = [cb.verossimilhanca(logp, cb.indices(texto[:inicio] + n + texto[fim:], "abc")) for n in novos]
    np.testing.assert_allclose(linha.pontuar(inicio, fim, novos), esperado, atol=1e-9)


def test_a_janela_nao_muda_o_escore_numa_linha_de_verdade():
    alfabeto = "abcdefghijklmnopqrstuvwxyz "
    texto = "the quick brown fox jumps over the dog"
    logp = com_picos(texto, alfabeto)
    inicio = texto.index("brown")
    novos = ["brown", "brawn", "drown", "browns"]
    com_janela = cb.Linha(logp, alfabeto, texto).pontuar(inicio, inicio + 5, novos)
    sem_janela = cb.Linha(logp, alfabeto, texto, margem=1e9).pontuar(inicio, inicio + 5, novos)
    np.testing.assert_allclose(com_janela, sem_janela, atol=1e-6)
    assert len(cb.Linha(logp, alfabeto, texto)._quadros(inicio, inicio + 5)) < len(logp) / 3


def test_fora_do_alfabeto():
    linha = cb.Linha(aleatorio(12, 4), "abc", "abc")
    assert np.isneginf(linha.pontuar(1, 2, ["z", ""])).all()
    with pytest.raises(ValueError, match="fora do alfabeto"):
        cb.Linha(aleatorio(12, 4), "abc", "abz")


def test_enumerar_em_ordem_e_com_as_duas_melhores_de_cada_glifo():
    glifos = [[("d", 0.6), ("cl", 0.3), ("a", 0.1)], [("5", 1.0)]]
    combinacoes = cb.enumerar(glifos)
    assert [c for c, _p in combinacoes] == [("d", "5"), ("cl", "5")]
    assert combinacoes[0][1] == pytest.approx(np.log(0.6))


def test_enumerar_corta_as_menos_provaveis_acima_de_64():
    sorteio = np.random.default_rng(1)
    glifos = []
    for g in range(7):
        p = float(sorteio.uniform(0.5, 0.95))
        glifos.append([(f"x{g}", p), (f"y{g}", 1 - p)])
    combinacoes = cb.enumerar(glifos)
    assert len(combinacoes) == 64
    todas = sorted((sum(np.log(p) for _t, p in e) for e in itertools.product(*glifos)), reverse=True)
    np.testing.assert_allclose([p for _c, p in combinacoes], todas[:64], atol=1e-12)


def test_cd5_com_o_d_disputado_sugere_d():
    """CA-KG3.1, a parte do leitor de linha: o `d` disputado entre `d`, `cl` e `a`."""
    alfabeto = "1Cacdl5 "
    texto = "1 Cd5"
    logp = com_picos(texto, alfabeto, confusoes={"d": {"a": 6.0}})
    linha = cb.Linha(logp, alfabeto, texto)
    glifos = [[("C", 1.0)], [("cl", 0.5), ("a", 0.3), ("d", 0.2)], [("5", 1.0)]]
    sugestao = cb.sugerir(linha, 2, 5, glifos)
    # só as 2 melhores de cada glifo entram: `cl` e `a`; o leitor fica com `a` (ele vê a mancha)
    assert sugestao.texto == "Ca5"
    glifos[1] = [("cl", 0.5), ("d", 0.3), ("a", 0.2)]
    sugestao = cb.sugerir(linha, 2, 5, glifos)
    assert sugestao.texto == "Cd5" and sugestao.combinacao == ("C", "d", "5")
    assert sugestao.folga > 5 and [t for t, _ in sugestao.ranking] == ["Cd5", "Ccl5"]


def test_sem_nada_no_alfabeto_nao_sugere():
    linha = cb.Linha(aleatorio(12, 4), "abc", "abc")
    assert cb.sugerir(linha, 1, 2, [[("z", 0.6), ("y", 0.4)]]) is None


def pior_caso() -> tuple:
    """6 glifos em disputa (64 combinações), numa linha de 60 caracteres."""
    alfabeto = "abcdefghijklmnopqrstuvwxyz "
    texto = "the quick brown fox jumps overthelazy dog and some more words"
    linha = cb.Linha(com_picos(texto, alfabeto), alfabeto, texto)
    inicio = texto.index("overthelazy")
    glifos = [[(c, 0.5), ("x", 0.5)] if i % 2 == 0 else [(c, 1.0)] for i, c in enumerate("overthelazy")]
    return linha, inicio, inicio + 11, glifos


def test_pior_caso_seis_glifos_acha_o_token():
    linha, inicio, fim, glifos = pior_caso()
    assert len(cb.enumerar(glifos)) == 64
    assert cb.sugerir(linha, inicio, fim, glifos).texto == "overthelazy"


@pytest.mark.desempenho
def test_pior_caso_seis_glifos_abaixo_de_2_ms():
    """CA-KG3.2. Fora da suíte rápida: com os outros workers do xdist, o tempo é o da carga."""
    linha, inicio, fim, glifos = pior_caso()
    tempos = []
    for _ in range(10):
        t0 = time.perf_counter()
        cb.sugerir(linha, inicio, fim, glifos)
        tempos.append(time.perf_counter() - t0)
    assert min(tempos) < 0.002
