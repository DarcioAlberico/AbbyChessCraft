"""KT-1 (SPEC-ocr-comite): o ambiente de treino do comitê, conferido e separado do app.

CA-KT1.1: `ferramentas/comite/conferir_gpu.py` exige os kernels `sm_120`, roda um `conv2d` e um
treino curto em precisão mista, e recusa dizendo por quê. CA-KT1.2: o app não depende do
`.venv-treino` (esta suíte roda sem ele).
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "ferramentas" / "comite"))

import conferir_gpu  # noqa: E402


def _cuda(disponivel=True, arquiteturas=("sm_120",)):
    return SimpleNamespace(is_available=lambda: disponivel,
                           get_arch_list=lambda: list(arquiteturas),
                           get_device_name=lambda i: "NVIDIA GeForce RTX 5060")


def test_ca_kt1_1_sem_gpu_recusa_e_diz_o_que_instalar(monkeypatch, capsys):
    monkeypatch.setattr(conferir_gpu.torch, "cuda", _cuda(disponivel=False))
    assert conferir_gpu.main(["--segundos", "0.1"]) == 1
    erro = capsys.readouterr().err
    assert "Recusada" in erro and "cu128" in erro and "--cpu" in erro


def test_ca_kt1_1_a_capacidade_nao_basta_sem_os_kernels_sm_120(monkeypatch, capsys):
    """A linha cu126 vê a RTX 5060 (capacidade 12.0), mas não tem os kernels dela."""
    monkeypatch.setattr(conferir_gpu.torch, "cuda", _cuda(arquiteturas=("sm_50", "sm_90")))
    assert conferir_gpu.main([]) == 1
    erro = capsys.readouterr().err
    assert "sm_120" in erro and "sm_50, sm_90" in erro and "cu126" in erro


def test_ca_kt1_1_com_os_kernels_devolve_o_nome_da_gpu():
    assert conferir_gpu.conferir_arquitetura(_cuda()) == "NVIDIA GeForce RTX 5060"


def test_ca_kt1_1_na_cpu_roda_o_conv2d_e_o_treino_em_precisao_mista(capsys):
    assert conferir_gpu.main(["--cpu", "--segundos", "0.2"]) == 0
    saida = capsys.readouterr().out
    assert "CPU (--cpu)" in saida and "precisão mista" in saida and "disco livre" in saida


def test_ca_kt1_1_o_treino_conta_passos_e_perda_finita():
    treino = conferir_gpu.treinar("cpu", 0.0)
    assert treino["passos"] >= 1 and treino["perda"] == treino["perda"]


def test_ca_kt1_2_o_app_nao_depende_do_venv_de_treino():
    """O venv do app não ganha torch CUDA (KT-1): nada do pacote olha o `.venv-treino` nem as
    ferramentas do comitê, e o `.venv-treino` não vai ao git."""
    ignorados = (RAIZ / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".venv-treino/" in ignorados and "training_data_*/" in ignorados
    for arquivo in sorted((RAIZ / "abbychess").rglob("*.py")):
        texto = arquivo.read_text(encoding="utf-8")
        assert "venv-treino" not in texto and "conferir_gpu" not in texto, arquivo
        assert "ferramentas.comite" not in texto and "ferramentas/comite" not in texto, arquivo
