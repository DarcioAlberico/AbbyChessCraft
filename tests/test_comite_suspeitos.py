"""KD-3 (SPEC-ocr-comite): os suspeitos pela aprendizagem confiante e a amostra cega da grade."""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "ferramentas" / "comite"))

import suspeitos as sus  # noqa: E402


def _probs(linhas):
    return np.array(linhas, dtype=np.float16)


def test_o_limiar_e_a_media_da_propria_classe():
    fora = _probs([[0.9, 0.1], [0.7, 0.3], [0.2, 0.8]])
    rotulos = np.array([0, 0, 1])
    t = sus.limiares(fora.astype(np.float32), rotulos, np.ones(3, dtype=bool))
    assert np.allclose(t, [0.8, 0.8], atol=1e-3)


def test_suspeito_e_abaixo_do_proprio_limiar_com_outra_acima_do_dela():
    # classe 0: limiar ~0,7; classe 1: limiar ~0,8
    fora = _probs([[0.95, 0.05], [0.95, 0.05], [0.2, 0.8],   # 0 bons, e um 0 que parece 1
                   [0.1, 0.9], [0.1, 0.9], [0.5, 0.5]])      # 1 bons, e um 1 em dúvida
    rotulos = np.array([0, 0, 0, 1, 1, 1])
    j = sus.julgar(fora, rotulos, np.zeros(6, dtype=bool))
    assert j["suspeito"].tolist() == [False, False, True, False, False, False]
    assert j["candidata"][2] == 1 and j["margem"][2] > 0.5
    assert j["confiante"].tolist() == [True, True, False, False, False, False]  # 0,9 só passa a 1 se ≥ 0,9


def test_sem_modelo_nao_e_julgado():
    fora = _probs([[0.95, 0.05], [0.95, 0.05], [0.1, 0.9], [0.1, 0.9]])
    rotulos = np.array([0, 0, 0, 1])
    sem_modelo = np.array([False, False, True, False])
    j = sus.julgar(fora, rotulos, sem_modelo)
    assert not j["suspeito"][2] and not j["confiante"][2]


def test_a_origem_do_rotulo():
    assert sus.origem_do_rotulo({"origem_do_rotulo": "humano"}) == "humano"
    assert sus.origem_do_rotulo({"confianca": 0.93, "padrao_do_nome": "cp"}) == "coleta"
    assert sus.origem_do_rotulo({"confianca": None, "padrao_do_nome": "uuid"}) == "uuid"
    assert sus.origem_do_rotulo(None) == "desconhecida"


def test_a_sistematica_estratifica_na_proporcao():
    indices = list(range(1000))
    estrato = lambda i: "a" if i < 700 else "b"  # noqa: E731
    escolhidos = sus.sistematica(indices, lambda i: (estrato(i), i), 100, semente=4)
    assert len(set(escolhidos)) == 100
    assert Counter(estrato(i) for i in escolhidos) == {"a": 70, "b": 30}
    assert sus.sistematica([3, 1, 2], lambda i: i, 10, 0) == [1, 2, 3]


def _cenario(n=400, classes=4, semente=0):
    gerador = np.random.default_rng(semente)
    rotulos = gerador.integers(0, classes, n)
    fora = np.full((n, classes), 0.02, dtype=np.float32)
    fora[np.arange(n), rotulos] = 0.94
    trocados = np.arange(0, n, 10)                                  # 1 em 10 com cara de outra
    outra = (rotulos[trocados] + 1) % classes
    fora[trocados] = 0.02
    fora[trocados, outra] = 0.94
    pastas = [f"lower_{c}" for c in "abcd"[:classes]]
    pacote = {"rotulos": rotulos, "pastas": pastas,
              "idx_to_char": {str(i): p[-1] for i, p in enumerate(pastas)}}
    caminhos = [f"{pastas[r]}/{i:05d}.png" for i, r in enumerate(rotulos)]
    registros = {c: {"caminho": c, "confianca": 0.9 if i % 2 else None,
                     "padrao_do_nome": "cp" if i % 2 else "uuid", "copia_de": None}
                 for i, c in enumerate(caminhos)}
    registros["copia/0.png"] = {"caminho": "copia/0.png", "copia_de": caminhos[0]}
    return pacote, caminhos, fora / fora.sum(1, keepdims=True), registros, trocados


def test_montar_acha_os_trocados_e_mistura_a_amostra_as_cegas():
    pacote, caminhos, fora, registros, trocados = _cenario()
    feito = sus.montar(pacote, caminhos, fora.astype(np.float16), np.zeros(len(caminhos), bool),
                       np.zeros(len(caminhos), np.int8), registros, n_suspeitos=20,
                       n_sem_suspeita=30)
    achados = {s["caminho"] for s in feito["suspeitos"]}
    assert achados == {caminhos[i] for i in trocados}
    margens = [s["margem"] for s in feito["suspeitos"]]
    assert margens == sorted(margens, reverse=True)
    tipos = [a["tipo"] for a in feito["amostra"]]
    assert Counter(tipos) == {"suspeito": 20, "sem_suspeita": 30}
    assert tipos != sorted(tipos) and tipos != sorted(tipos, reverse=True)
    um = feito["amostra"][0]
    assert len(um["topo"]) == 3 and um["topo"][0][2] >= um["topo"][1][2]
    assert feito["resumo"]["suspeitos"] == len(trocados)
    assert set(feito["resumo"]["por_origem"]) == {"coleta", "uuid"}
    primeiro = next(s for s in feito["suspeitos"] + feito["amostra"] if s["caminho"] == caminhos[0])
    assert primeiro["copias"] == 1


def test_classe_de_limiar_zero_nao_vira_candidata_de_todo_recorte():
    """A classe que o modelo nunca acerta tem limiar ~0; só é candidata se for mais provável."""
    fora = _probs([[0.97, 0.02, 0.01], [0.99, 0.0, 0.01], [0.9, 0.05, 0.05],   # 0, um abaixo do limiar
                   [0.05, 0.95, 0.0], [0.02, 0.98, 0.0],
                   [0.6, 0.4, 0.0]])                                       # a classe 2 nunca acerta: limiar 0
    rotulos = np.array([0, 0, 0, 1, 1, 2])
    j = sus.julgar(fora, rotulos, np.zeros(6, dtype=bool))
    assert j["limiares"][2] < 0.01
    assert not j["suspeito"][2]                     # 0,9 < limiar de 0, mas nada é mais provável
    assert np.all(j["margem"][j["suspeito"]] > 0)
