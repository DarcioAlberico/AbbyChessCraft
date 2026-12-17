"""KT-2 (SPEC-ocr-comite): o treinador único, num pacote pequeno e na CPU.

CA-KT2.1: duas execuções com a mesma configuração e semente dão o mesmo acerto de validação.
CA-KT2.2: matar e retomar termina na mesma época, com a mesma métrica. E as peças que repetem o
core: o sorteio `sqrt`, a `SimpleCNN` e o aumento (sem espelho, sem giro de 90°).
"""

from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

import numpy as np
import pytest
import torch

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "ferramentas" / "comite"))

import redes  # noqa: E402
import treinar as tr  # noqa: E402

CONFIG = {"votante": "teste", "arquitetura": "simple_cnn", "receita": "r32e", "lote": 32,
          "epocas": 3, "semente": 5, "paciencia": 10, "aumento": "core",
          "perda": {"nome": "entropia"}, "otimizador": {"nome": "adam", "lr": 1e-3},
          "agenda": {"nome": "step", "passo": 7, "gama": 0.5},
          "amostragem": {"modo": "sqrt", "teto_de_repeticao": 50}}


def _pacote(n_por_classe=(60, 40, 8), semente=0):
    """Classes que se separam pela posição da tinta; 1/5 de cada uma na validação."""
    gerador = np.random.default_rng(semente)
    imagens, rotulos, parte = [], [], []
    for classe, n in enumerate(n_por_classe):
        for i in range(n):
            img = np.full((32, 32), 230, dtype=np.uint8)
            x0 = 4 + classe * 9
            img[6:26, x0:x0 + 5] = 30
            img = np.clip(img + gerador.normal(0, 8, img.shape), 0, 255).astype(np.uint8)
            imagens.append(img)
            rotulos.append(classe)
            parte.append(1 if i % 5 == 0 else 0)
    return {"num_classes": len(n_por_classe), "r32e": np.stack(imagens),
            "rotulos": np.array(rotulos, dtype=np.int16), "parte": np.array(parte, dtype=np.uint8),
            "sha256_do_manifesto": "m", "sha256_da_particao": "p", "classes_sha256": "c",
            "recortes": len(rotulos)}


def test_ca_kt2_1_a_mesma_semente_da_o_mesmo_treino(tmp_path):
    a = tr.treinar(dict(CONFIG), _pacote(), tmp_path / "a", "cpu", reproduzir=True, aviso=lambda _m: None)
    b = tr.treinar(dict(CONFIG), _pacote(), tmp_path / "b", "cpu", reproduzir=True, aviso=lambda _m: None)
    assert [h["acerto"] for h in a["historico"]] == [h["acerto"] for h in b["historico"]]
    assert [h["perda"] for h in a["historico"]] == [h["perda"] for h in b["historico"]]
    assert a["melhor"]["acerto" if False else "macro_f1"] == b["melhor"]["macro_f1"]
    assert (tmp_path / "a" / "melhor.pt").is_file() and (tmp_path / "a" / "treino.json").is_file()
    torch.use_deterministic_algorithms(False)


def test_ca_kt2_2_retomar_termina_na_mesma_epoca_com_a_mesma_metrica(tmp_path):
    inteiro = tr.treinar(dict(CONFIG), _pacote(), tmp_path / "inteiro", "cpu", reproduzir=True,
                         aviso=lambda _m: None)
    tr.treinar(dict(CONFIG), _pacote(), tmp_path / "partido", "cpu", reproduzir=True, epocas=1,
               aviso=lambda _m: None)
    retomado = tr.treinar(dict(CONFIG), _pacote(), tmp_path / "partido", "cpu", retomar=True,
                          reproduzir=True, aviso=lambda _m: None)
    torch.use_deterministic_algorithms(False)
    assert [h["epoca"] for h in retomado["historico"]] == [1, 2, 3]
    assert retomado["historico"][-1]["perda"] == pytest.approx(inteiro["historico"][-1]["perda"], abs=1e-4)
    assert abs(retomado["melhor"]["macro_f1"] - inteiro["melhor"]["macro_f1"]) <= 0.002


def test_o_treino_aprende_e_grava_o_resumo(tmp_path):
    resumo = tr.treinar({**CONFIG, "epocas": 6}, _pacote(), tmp_path, "cpu", aviso=lambda _m: None)
    assert resumo["melhor"]["metricas"]["acerto"] >= 0.9
    gravado = json.loads((tmp_path / "treino.json").read_text(encoding="utf-8"))
    assert gravado["raras"] == [2] and gravado["treino"] + gravado["validacao"] == 108
    melhor = torch.load(tmp_path / "melhor.pt", weights_only=False)
    assert melhor["num_classes"] == 3 and melhor["epoca"] == resumo["melhor"]["epoca"]


def test_o_vigia_aceso_interrompe(tmp_path):
    parar = threading.Event()
    parar.set()
    resumo = tr.treinar(dict(CONFIG), _pacote(), tmp_path, "cpu", parar=parar, aviso=lambda _m: None)
    assert resumo["interrompido"] == "vigia" and resumo["historico"] == []


def test_a_paciencia_para_cedo(tmp_path):
    resumo = tr.treinar({**CONFIG, "epocas": 20, "paciencia": 1, "otimizador": {"nome": "adam", "lr": 0.0}},
                        _pacote(), tmp_path, "cpu", aviso=lambda _m: None)
    assert len(resumo["historico"]) == 2


def test_o_sorteio_sqrt_e_o_do_core():
    neural_trainer = pytest.importorskip("core.neural_trainer")
    rotulos = np.repeat(np.arange(5), [1, 3, 50, 400, 2000])
    contagens = np.bincount(rotulos)
    nosso = tr.pesos_de_amostragem(contagens, rotulos)
    do_core = neural_trainer.pesos_de_amostragem(contagens, rotulos, modo="sqrt")
    assert np.allclose(nosso, do_core)
    epoca = tr.sortear_epoca(rotulos, {"modo": "sqrt"}, np.random.default_rng(0))
    assert len(epoca) == len(rotulos)


def test_o_teto_e_o_piso_por_classe():
    rotulos = np.repeat(np.arange(3), [5000, 1000, 10])
    epoca = tr.sorteio_teto_piso(rotulos, teto=4000, piso=300, gerador=np.random.default_rng(1))
    assert np.bincount(rotulos[epoca]).tolist() == [4000, 1000, 300]
    assert len(set(epoca[rotulos[epoca] == 0].tolist())) == 4000


def test_a_simple_cnn_e_a_do_core():
    neural_model = pytest.importorskip("core.neural_model")
    do_core, nossa = neural_model.SimpleCNN(7), redes.criar("simple_cnn", 7)
    assert list(do_core.state_dict()) == list(nossa.state_dict())
    nossa.load_state_dict(do_core.state_dict())
    do_core.eval(), nossa.eval()
    x = torch.rand(4, 1, 32, 32)
    assert torch.equal(do_core(x), nossa(x))
    assert 9.0 < redes.mmacs_por_glifo(nossa) < 10.5


def test_o_aumento_core_fica_no_intervalo_e_repete_pela_semente():
    x = torch.from_numpy(_pacote()["r32e"][:64]).float().div(255).unsqueeze(1)
    a = tr.aumentar_core(x, torch.Generator().manual_seed(3))
    b = tr.aumentar_core(x, torch.Generator().manual_seed(3))
    assert a.shape == x.shape and torch.equal(a, b)
    assert float(a.min()) >= 0.0 and float(a.max()) <= 1.0
    intactos = [(a[i] == x[i]).all().item() for i in range(len(x))]
    assert 0 < sum(intactos) < len(x)


def test_ca_kv1_3_o_aumento_nao_espelha_nem_gira_90():
    """Uma barra encostada à esquerda continua à esquerda depois de qualquer aumento."""
    img = torch.ones(512, 1, 32, 32)
    img[:, :, 4:28, 2:6] = 0.0
    saida = tr.aumentar_core(img, torch.Generator().manual_seed(0))
    tinta = 1.0 - saida
    esquerda, direita = tinta[..., :16].sum((1, 2, 3)), tinta[..., 16:].sum((1, 2, 3))
    assert bool((esquerda > direita).all())


def test_a_configuracao_do_v1_e_a_receita_do_core():
    config = tr.ler_config(RAIZ / "ferramentas" / "comite" / "configs" / "v1.yaml")
    assert config["arquitetura"] == "simple_cnn" and config["receita"] == "r32e"
    assert config["otimizador"] == {"nome": "adam", "lr": 0.001} and config["lote"] == 64
    assert config["agenda"] == {"nome": "step", "passo": 7, "gama": 0.5}
    assert config["amostragem"] == {"modo": "sqrt", "teto_de_repeticao": 50}


def test_a_configuracao_incompleta_recusa(tmp_path):
    (tmp_path / "x.yaml").write_text("votante: x\n", encoding="utf-8")
    with pytest.raises(ValueError, match="arquitetura"):
        tr.ler_config(tmp_path / "x.yaml")
