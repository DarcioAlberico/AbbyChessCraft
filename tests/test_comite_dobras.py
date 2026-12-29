"""KD-3, primeira passada (SPEC-ocr-comite): as dobras por grupo e as probabilidades fora da dobra.

Na CPU, num pacote pequeno. A dobra guarda grupos inteiros (o grupo do pacote já é o do conjunto
de duplicatas), a validação interna sai das outras dobras, e cada recorte ganha uma
probabilidade de um modelo que nunca o viu.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "ferramentas" / "comite"))

import dobras as dob  # noqa: E402

CONFIG = {"votante": "teste", "arquitetura": "simple_cnn", "receita": "r32e", "lote": 32,
          "epocas": 4, "semente": 3, "paciencia": 10, "aumento": "nenhum",
          "perda": {"nome": "entropia"}, "otimizador": {"nome": "adam", "lr": 1e-3},
          "agenda": {"nome": "step", "passo": 7, "gama": 0.5},
          "amostragem": {"modo": "sqrt", "teto_de_repeticao": 50}}


def _pacote(grupos=20, por_grupo=6, classes=3, semente=0):
    """Classes que se separam pela posição da tinta, espalhadas por `grupos` grupos."""
    gerador = np.random.default_rng(semente)
    imagens, rotulos, grupo = [], [], []
    for g in range(grupos):
        for i in range(por_grupo):
            classe = (g + i) % classes
            img = np.full((32, 32), 230, dtype=np.uint8)
            img[6:26, 4 + classe * 9:9 + classe * 9] = 30
            imagens.append(np.clip(img + gerador.normal(0, 8, img.shape), 0, 255).astype(np.uint8))
            rotulos.append(classe)
            grupo.append(g)
    n = len(rotulos)
    return {"num_classes": classes, "r32e": np.stack(imagens),
            "rotulos": np.array(rotulos, dtype=np.int16), "parte": np.zeros(n, dtype=np.uint8),
            "grupo": np.array(grupo, dtype=np.int16), "sha256_do_manifesto": "m",
            "sha256_da_particao": "p", "classes_sha256": "c", "recortes": n}


def test_a_dobra_guarda_grupos_inteiros_e_equilibra():
    grupo = np.repeat(np.arange(12), [50, 40, 30, 20, 10, 10, 10, 10, 5, 5, 5, 5])
    dobra = dob.dividir_em_dobras(grupo, 5, semente=1)
    for g in np.unique(grupo):
        assert len(set(dobra[grupo == g].tolist())) == 1
    tamanhos = np.bincount(dobra, minlength=5)
    assert set(np.unique(dobra)) == set(range(5))
    assert tamanhos.max() == 50 and tamanhos.min() >= 30
    assert np.array_equal(dobra, dob.dividir_em_dobras(grupo, 5, semente=1))


def test_as_partes_da_dobra_nao_se_cruzam():
    pacote = _pacote()
    dobra = dob.dividir_em_dobras(pacote["grupo"], 5)
    for d in range(5):
        parte = dob.partes_da_dobra(pacote["grupo"], dobra, d)
        assert np.array_equal(parte == dob.FORA, dobra == d)
        assert (parte == 1).any() and (parte == 0).any()
        grupos = [set(pacote["grupo"][parte == p].tolist()) for p in (0, 1, dob.FORA)]
        assert not (grupos[0] & grupos[1]) and not (grupos[0] & grupos[2])
        assert not (grupos[1] & grupos[2])


def test_sem_modelo_marca_a_classe_que_o_treino_da_dobra_nao_viu():
    rotulos = np.array([0, 0, 1, 1, 2, 2])
    parte = np.array([0, 2, 0, 2, 2, 1], dtype=np.uint8)
    assert dob.sem_modelo(rotulos, parte).tolist() == [False, False, False, False, True, False]


def test_validar_da_uma_probabilidade_fora_da_dobra_a_cada_recorte(tmp_path):
    pacote = _pacote()
    resumo = dob.validar(dict(CONFIG), pacote, tmp_path, "cpu", dobras=3, aviso=lambda _m: None)
    fora = np.load(tmp_path / "fora.npy")
    dobra = np.load(tmp_path / "dobra.npy")
    assert fora.shape == (pacote["recortes"], 3) and fora.dtype == np.float16
    assert np.allclose(fora.astype(np.float32).sum(1), 1.0, atol=1e-2)
    assert set(np.unique(dobra)) == {0, 1, 2}
    assert resumo["acerto_fora"] > 0.9 and len(resumo["dobras"]) == 3
    gravado = json.loads((tmp_path / "dobras.json").read_text(encoding="utf-8"))
    assert gravado["acerto_fora"] == resumo["acerto_fora"]
    # a dobra pronta é pulada: rodar de novo não treina outra vez
    antes = (tmp_path / "dobra0" / "melhor.pt").stat().st_mtime_ns
    dob.validar(dict(CONFIG), pacote, tmp_path, "cpu", dobras=3, aviso=lambda _m: None)
    assert (tmp_path / "dobra0" / "melhor.pt").stat().st_mtime_ns == antes


def test_ca_kd3_3_a_entrada_recusa_teste_selecao_e_caminho_de_fora():
    particao = {"teste": {"livro-t": {"pdf_sha256": "sha-teste"}},
                "selecao": {"gabarito": ["nunn"], "livro-s": {"pdf_sha256": "sha-selecao"}},
                "vistos": {"livro-v": {"pdf_sha256": "sha-visto"}}}
    assert dob.shas_proibidos(particao) == {"sha-teste", "sha-selecao"}
    registros = {"lower_a/1.png": {"livro_sha": "sha-teste"}, "lower_a/2.png": {"livro_sha": "sha-visto"},
                 "lower_a/3.png": {"livro_sha": None}, "lower_a/4.png": {"livro_sha": "sha-selecao"}}
    limpos = ["lower_a/2.png", "lower_a/3.png"]
    assert dob.conferir_entrada(limpos, registros, particao) == []
    sujos = ["lower_a/1.png", "lower_a/4.png", "../verdade/comite/x.png", "C:/x/lower_a/5.png",
             "verdade/comite/t0/p.png"]
    assert len(dob.conferir_entrada(limpos + sujos, registros, particao)) == len(sujos)


def test_ca_kd3_3_a_particao_versionada_tem_os_livros_do_teste():
    particao = json.loads((RAIZ / "docs" / "medidas" / "comite-particao.json").read_text(encoding="utf-8"))
    assert len(dob.shas_proibidos(particao)) >= 2
