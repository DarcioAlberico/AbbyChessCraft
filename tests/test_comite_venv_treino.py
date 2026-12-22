"""O venv de treino do comitê é preso num arquivo próprio (spec do comitê, KT-1).

O torch dele é o mesmo do app, mas da linha CUDA que tem `sm_120` (cu128 ou cu130; a cu126
não tem); o `numpy` é o mesmo do app, para a receita de entrada dar os mesmos bytes nos dois
lados (CA-KD5.2). O `.venv-treino/` não entra no git.
"""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def _versoes(arquivo: str) -> dict:
    texto = (RAIZ / arquivo).read_text(encoding="utf-8")
    return dict(re.findall(r"^([A-Za-z0-9_.\-]+)==(\S+)$", texto, re.M))


def test_o_torch_do_treino_e_o_do_app_na_linha_cuda_com_sm_120():
    treino, app = _versoes("requirements-treino.lock"), _versoes("requirements.lock")
    versao, _, linha = treino["torch"].partition("+")
    assert linha in ("cu128", "cu130"), treino["torch"]
    assert versao == app["torch"].partition("+")[0]


def test_o_numpy_do_treino_e_o_do_app():
    assert _versoes("requirements-treino.lock")["numpy"] == _versoes("requirements.lock")["numpy"]


def test_o_treino_tem_onnx_e_onnxruntime_presos():
    treino = _versoes("requirements-treino.lock")
    assert {"onnx", "onnxruntime", "onnxscript"} <= set(treino)


def test_o_venv_de_treino_fica_fora_do_git():
    ignorados = (RAIZ / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".venv-treino/" in ignorados
