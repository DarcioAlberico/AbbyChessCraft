"""KT-3 e KT-4 (SPEC-ocr-comite): o exportador e o cartão que ele monta.

O cartão montado passa pelo carregador do app (CA-KT3.1). A exportação ONNX e a paridade
(CA-KT4.1) pedem o onnxscript e o onnxruntime, que só o ambiente de treino tem: aqui pulam.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest
import torch

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "ferramentas" / "comite"))

import exportar as ex  # noqa: E402
import redes  # noqa: E402
from abbychess.comite import cartao as ct  # noqa: E402


def _treino_e_pacote():
    idx = {"0": "1", "1": "a", "2": "b"}
    pacote = {"pastas": ["digit_1", "lower_a", "lower_b"], "idx_to_char": idx,
              "classes_sha256": ct.impressao_das_classes(idx), "num_classes": 3,
              "sha256_do_manifesto": "m" * 64, "sha256_da_particao": "p" * 64}
    metricas = {"n": 10, "acerto": 0.9, "macro_f1": 0.8, "macro_revocacao": 0.85,
                "macro_revocacao_raras": None, "revocacao": {"0": 1.0, "1": 0.8, "2": 0.75},
                "confusoes": [[2, 1, 1]]}
    treino = {"votante": "v1", "config": {"receita": "r32e", "aumento": "core", "semente": 0,
                                          "arquitetura": "simple_cnn"},
              "contagem_treino": [10, 30, 0], "melhor": {"epoca": 2, "metricas": metricas},
              "segundos": 31.0, "gpu": "NVIDIA GeForce RTX 5060", "torch": "2.14.0"}
    return treino, pacote


def test_o_cartao_montado_passa_no_carregador(tmp_path):
    treino, pacote = _treino_e_pacote()
    onnx = tmp_path / "v1.onnx"
    onnx.write_bytes(b"onnx")
    cartao = ex.montar_cartao("v1", "teste", onnx, treino, pacote, {"epoca": 2},
                              {"ok": True}, {"mmacs_por_glifo": 10.3})
    onnx.with_suffix(".json").write_text(json.dumps(cartao), encoding="utf-8")
    votante = ct.ler_cartao(onnx)
    assert votante.receita == "r32e" and votante.cartao["classes_vistas"] == ["digit_1", "lower_a"]
    assert cartao["prior_de_treino"] == [0.25, 0.75, 0.0]
    assert cartao["validacao_interna"]["revocacao"]["lower_b"] == 0.75
    assert cartao["validacao_interna"]["confusoes"] == [["lower_b", "lower_a", 1]]
    assert cartao["aumento"]["espelho"] is False and cartao["aumento"]["giro_de_90"] is False
    assert cartao["temperatura"] is None and cartao["selecao"] is None


def test_ca_kt4_1_a_exportacao_e_a_paridade(tmp_path):
    pytest.importorskip("onnxscript")
    pytest.importorskip("onnxruntime")
    modelo = redes.criar("simple_cnn", 5).eval()
    onnx = tmp_path / "v.onnx"
    ex.exportar_onnx(modelo, onnx)
    entradas = np.random.default_rng(0).random((300, 1, 32, 32), dtype=np.float32)
    par = ex.paridade(modelo, onnx, entradas)
    assert par["ok"] and par["n"] == 300 and par["logit_max_diferenca"] <= ex.TOLERANCIA_DO_LOGIT
    gasto = ex.custo(modelo, onnx, entradas, repeticoes=1)
    assert gasto["pagina_2500_1t_s"] > 0


def test_a_paridade_acusa_o_onnx_de_outro_modelo(tmp_path):
    pytest.importorskip("onnxscript")
    pytest.importorskip("onnxruntime")
    torch.manual_seed(0)
    ex.exportar_onnx(redes.criar("simple_cnn", 5).eval(), tmp_path / "outro.onnx")
    torch.manual_seed(1)
    par = ex.paridade(redes.criar("simple_cnn", 5).eval(), tmp_path / "outro.onnx",
                      np.random.default_rng(0).random((50, 1, 32, 32), dtype=np.float32))
    assert not par["ok"]
