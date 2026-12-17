"""KT-3 (SPEC-ocr-comite): o cartão do votante e o carregador que o confere.

CA-KT3.1: o carregador recusa o votante cujo cartão não bate com o `sha256` do ONNX, ou cujo
`classes_sha256` difere dos outros, e diz qual.
"""

from __future__ import annotations

import json

import pytest

from abbychess.comite import cartao as ct


def _votante(pasta, nome, classes=("a", "b", "c"), conteudo=b"onnx falso", **troca):
    onnx = pasta / f"{nome}.onnx"
    onnx.write_bytes(conteudo + nome.encode())
    idx = {str(i): c for i, c in enumerate(classes)}
    dados = {"versao_do_cartao": ct.VERSAO_DO_CARTAO, "votante": nome,
             "onnx_sha256": ct.sha256_do_arquivo(onnx), "classes_sha256": ct.impressao_das_classes(idx),
             "idx_to_char": idx, "num_classes": len(idx), "classes_vistas": list(classes),
             "receita": "r32e"}
    dados.update(troca)
    onnx.with_suffix(".json").write_text(json.dumps(dados), encoding="utf-8")
    return onnx


def test_a_versao_com_cartoes_certos_carrega(tmp_path):
    _votante(tmp_path, "v1")
    _votante(tmp_path, "v2")
    votantes = ct.carregar_versao(tmp_path)
    assert [v.nome for v in votantes] == ["v1", "v2"]
    assert votantes[0].idx_to_char == {0: "a", 1: "b", 2: "c"} and votantes[0].receita == "r32e"


def test_ca_kt3_1_o_onnx_trocado_recusa_e_diz_qual(tmp_path):
    _votante(tmp_path, "v1")
    onnx = _votante(tmp_path, "v2")
    onnx.write_bytes(b"outro treino")
    with pytest.raises(ct.CartaoRecusado, match=r"^v2: o ONNX não é o do cartão"):
        ct.carregar_versao(tmp_path)


def test_ca_kt3_1_classes_diferentes_recusam_e_dizem_qual(tmp_path):
    _votante(tmp_path, "v1")
    _votante(tmp_path, "v3", classes=("a", "c", "b"))
    with pytest.raises(ct.CartaoRecusado, match=r"^v3: classes_sha256 .* difere do de v1"):
        ct.carregar_versao(tmp_path)


def test_o_cartao_incoerente_ou_incompleto_recusa(tmp_path):
    _votante(tmp_path, "v1", classes_sha256="0" * 64)
    with pytest.raises(ct.CartaoRecusado, match="não dá o classes_sha256"):
        ct.ler_cartao(tmp_path / "v1.onnx")
    onnx = _votante(tmp_path, "v2")
    dados = json.loads(onnx.with_suffix(".json").read_text(encoding="utf-8"))
    del dados["receita"]
    onnx.with_suffix(".json").write_text(json.dumps(dados), encoding="utf-8")
    with pytest.raises(ct.CartaoRecusado, match="não traz receita"):
        ct.ler_cartao(onnx)


def test_sem_cartao_ou_sem_votante_recusa(tmp_path):
    (tmp_path / "v1.onnx").write_bytes(b"x")
    with pytest.raises(ct.CartaoRecusado, match="sem cartão"):
        ct.ler_cartao(tmp_path / "v1.onnx")
    with pytest.raises(ct.CartaoRecusado, match="nenhum votante"):
        ct.carregar_versao(tmp_path / "vazia")


def test_a_impressao_das_classes_e_a_do_core():
    """A mesma forma de `core.neural_trainer.impressao_das_classes`: o cartão e o
    `model_meta.json` do core dão o mesmo número para o mesmo mapa."""
    import hashlib
    idx = {"1": "b", "0": "a"}
    assert ct.impressao_das_classes(idx) == hashlib.sha256(b"0\ta\n1\tb").hexdigest()
