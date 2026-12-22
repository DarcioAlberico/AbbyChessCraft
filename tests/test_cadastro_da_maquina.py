"""O cadastro da máquina (`docs/medidas/maquina.json`) diz a placa de vídeo, e o código não cita outra.

O comitê de OCR treina na GPU (spec do comitê, KT-1), e o cadastro é o que as metas de
desempenho conferem (`tests/desempenho/conftest.py`): uma placa velha citada no código (a
GTX 750 de `gemma.py`) engana quem lê a conta do tempo.
"""

import json
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
CADASTRO = RAIZ / "docs" / "medidas" / "maquina.json"
PLACA = re.compile(r"\b(?:GTX|RTX)\s*\d{3,4}\b")


def _cadastro() -> dict:
    return json.loads(CADASTRO.read_text(encoding="utf-8"))


def test_o_cadastro_traz_a_placa_de_video_e_a_memoria_dela():
    cadastro = _cadastro()
    assert cadastro.get("gpu"), "maquina.json sem `gpu`"
    assert cadastro.get("vram_gb", 0) > 0, "maquina.json sem `vram_gb`"


def test_o_codigo_so_cita_a_placa_cadastrada():
    placa = _cadastro().get("gpu", "")
    citadas = {}
    for arquivo in (RAIZ / "abbychess").rglob("*.py"):
        for nome in PLACA.findall(arquivo.read_text(encoding="utf-8")):
            if nome not in placa:
                citadas.setdefault(nome, []).append(arquivo.relative_to(RAIZ).as_posix())
    assert not citadas, f"placas fora do cadastro ({placa!r}): {citadas}"
