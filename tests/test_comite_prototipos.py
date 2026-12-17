"""KV-2 (SPEC-ocr-comite): o banco de protótipos do V5 e o k-NN em `numpy`.

O k-NN em blocos dá o mesmo que a conta inteira; o voto é a classe do vizinho mais parecido; o
banco vai e volta do disco; o k-means acha os grupos; a abstenção segue o limiar. E a ferramenta
que monta o banco: as classes retidas ficam de fora, os conjuntos fora da distribuição não são
glifo, e os livros do teste e da Seleção não entram nas casas de diagrama.
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "ferramentas" / "comite"))

import banco as bc  # noqa: E402

from abbychess.comite import prototipos as pt  # noqa: E402


def _nuvens(n_por_classe=40, classes=4, dimensao=16, semente=0):
    gerador = np.random.default_rng(semente)
    centros = pt.normalizar_linhas(gerador.normal(size=(classes, dimensao)))
    x = np.concatenate([centros[c] + 0.15 * gerador.normal(size=(n_por_classe, dimensao)) for c in range(classes)])
    return pt.normalizar_linhas(x), np.repeat(np.arange(classes), n_por_classe), centros


def test_os_vizinhos_em_blocos_sao_os_da_conta_inteira():
    x, _r, _c = _nuvens()
    consultas = pt.normalizar_linhas(np.random.default_rng(1).normal(size=(37, 16)))
    indices, cossenos = pt.vizinhos(consultas, x, k=5, bloco=8)
    inteira = consultas @ x.T
    esperado = np.argsort(-inteira, axis=1)[:, :5]
    assert np.allclose(cossenos, np.take_along_axis(inteira, esperado, axis=1), atol=1e-6)
    assert np.allclose(np.take_along_axis(inteira, indices, axis=1), cossenos, atol=1e-6)
    assert (np.diff(cossenos, axis=1) <= 1e-7).all()


def test_k_maior_que_o_banco_devolve_o_banco_inteiro():
    x, _r, _c = _nuvens(n_por_classe=1, classes=3)
    indices, cossenos = pt.vizinhos(x, x, k=10)
    assert indices.shape == (3, 3) and (indices[:, 0] == np.arange(3)).all()


def test_o_voto_e_a_classe_mais_proxima_e_soma_um():
    x, r, centros = _nuvens()
    banco = pt.Banco(x.astype(np.float16), r.astype(np.int16), num_classes=6)
    prob, proximo = pt.escores(centros, banco, k=7)
    assert prob.shape == (4, 6)
    assert np.allclose(prob.sum(1), 1.0, atol=1e-5)
    assert (prob.argmax(1) == np.arange(4)).all()
    assert (prob[:, 4:] == 0).all()                 # classes sem protótipo não ganham massa
    assert (proximo > 0.8).all()


def test_a_abstencao_segue_o_limiar():
    assert pt.abstem(np.array([0.2, 0.5, 0.9]), 0.5).tolist() == [True, False, False]
    assert not pt.abstem(np.array([0.0]), None).any()


def test_o_banco_vai_e_volta_do_disco(tmp_path):
    x, r, _c = _nuvens()
    banco = pt.Banco(x.astype(np.float16), r.astype(np.int16), 4, limiar=0.42)
    banco.salvar(tmp_path / "v5", {"votante": "v5"})
    lido = pt.carregar(tmp_path / "v5")
    assert lido.limiar == 0.42 and lido.num_classes == 4
    assert lido.prototipos.dtype == np.float16 and np.array_equal(lido.prototipos, banco.prototipos)
    assert np.array_equal(lido.classes, banco.classes)


def test_o_kmeans_esferico_acha_os_grupos_e_guarda_as_classes_pequenas():
    x, _r, centros = _nuvens(n_por_classe=60, classes=3)
    achados = bc.kmeans_esferico(x, 3, np.random.default_rng(0))
    assert achados.shape == (3, 16)
    assert np.allclose(np.linalg.norm(achados, axis=1), 1.0, atol=1e-5)
    assert sorted(np.argmax(achados @ centros.T, axis=1).tolist()) == [0, 1, 2]
    poucos = x[:5]
    assert np.allclose(bc.kmeans_esferico(poucos, 64, np.random.default_rng(0)), poucos, atol=1e-6)


def test_o_banco_tem_ate_k_por_classe_e_deixa_as_retidas_de_fora():
    x, r, _c = _nuvens(n_por_classe=50, classes=4)
    banco = bc.montar_banco(x, r, num_classes=4, por_classe=8, sem=[2])
    assert np.bincount(banco.classes, minlength=4).tolist() == [8, 8, 0, 8]
    assert banco.prototipos.dtype == np.float16


def test_as_manchas_nao_sao_glifo_e_repetem_pela_semente():
    a, b = bc.manchas_e_ruido(25, semente=3), bc.manchas_e_ruido(25, semente=3)
    assert a.shape == (25, 32, 32) and a.dtype == np.uint8 and np.array_equal(a, b)
    assert len({int(img.mean()) for img in a}) > 5


def test_as_casas_de_diagrama_pulam_os_livros_do_teste_e_da_selecao(tmp_path):
    pasta = tmp_path / "training_data_ocupacao" / "vazia"
    pasta.mkdir(parents=True)
    casa = np.full((40, 40), 200, dtype=np.uint8)
    for nome in ("Yusupov_Artur_Complete_pg3_a1.png", "AAGAARD_pg1_b2.png", "Kasparov_pg9_c3.png"):
        cv2.imwrite(str(pasta / nome), casa)
    conjuntos = bc.casas_de_diagrama(tmp_path, maximo=10)
    assert list(conjuntos) == ["casa_vazia"] and conjuntos["casa_vazia"].shape == (1, 32, 32)


def test_a_validacao_mede_o_limiar_e_a_abstencao():
    x, r, _c = _nuvens(n_por_classe=80, classes=4)
    banco = bc.montar_banco(x[::2], r[::2], 4, por_classe=6)
    medida = bc.medir_validacao(banco, x[1::2], r[1::2])
    assert medida["acerto_knn"] >= 0.95
    assert 0 < medida["limiar_provisorio"] < 1
    assert medida["abstencao_nos_certos"] <= 0.05


@pytest.mark.parametrize("grupo", [3, 7, 64])
def test_a_poda_por_grupo_da_o_mesmo_topo(grupo):
    gerador = np.random.default_rng(grupo)
    banco = pt.normalizar_linhas(gerador.normal(size=(205, 16)))
    consultas = pt.normalizar_linhas(gerador.normal(size=(50, 16)))
    _i, podado = pt.vizinhos(consultas, banco, k=10, grupo=grupo)
    inteira = -np.sort(-(consultas @ banco.T), axis=1)[:, :10]
    assert np.allclose(podado, inteira, atol=1e-6)
