"""CA-E1, a parte do pacote (SPEC-pagina-perfeita, E-1; T3): o que o programa importa está
declarado, com um OpenCV só, e os atalhos vão dentro do pacote.

Numa máquina limpa, o programa não abria: `chess` não estava declarado, `regex` só no `[dev]`, e
`docs/atalhos.yaml` ficava fora do pacote (`pip install .` sem `-e` não o achava). Este venv tinha
três OpenCV no mesmo `cv2` (`opencv-python`, `-contrib` e `-headless`).
"""

from __future__ import annotations

import ast
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

import pytest

from tests.fixturas_espaco import janela  # noqa: E402,F401,F811

RAIZ = Path(__file__).resolve().parent.parent

#: O nome do import -> a distribuição que o traz. `core` e `config` são do PyBoxEditor, que vem
#: do lock (pinado num commit, E-5); `shiboken6` vem com o PySide6.
DISTRIBUICAO = {"PIL": "Pillow", "PySide6": "PySide6", "shiboken6": "PySide6", "chess": "chess",
                "cv2": "opencv-python-headless", "docx": "python-docx", "fitz": "PyMuPDF",
                "numpy": "numpy", "psutil": "psutil", "regex": "regex", "yaml": "PyYAML",
                "mcp": "mcp", "onnxruntime": "onnxruntime", "core": None, "config": None}


def _dependencias() -> dict:
    """{nome normalizado: especificação} das dependências do `pyproject.toml`."""
    dados = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    saida = {}
    for dep in dados["project"]["dependencies"]:
        nome = dep.split(";")[0]
        for corte in "<>=!~ [":
            nome = nome.split(corte)[0]
        saida[nome.strip().lower().replace("_", "-")] = dep
    return saida


def _imports_de_terceiros() -> set:
    externos = set()
    for arquivo in (RAIZ / "abbychess").rglob("*.py"):
        for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
            if isinstance(no, ast.Import):
                nomes = [a.name for a in no.names]
            elif isinstance(no, ast.ImportFrom) and no.level == 0 and no.module:
                nomes = [no.module]
            else:
                continue
            for nome in nomes:
                topo = nome.split(".")[0]
                if topo not in sys.stdlib_module_names and topo != "abbychess":
                    externos.add(topo)
    return externos


def test_ca_e1_todo_import_de_terceiro_esta_declarado():
    dependencias = _dependencias()
    dados = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    for modulo in sorted(_imports_de_terceiros()):
        assert modulo in DISTRIBUICAO, f"o import {modulo!r} é novo: declare-o e mapeie-o aqui"
        distribuicao = DISTRIBUICAO[modulo]
        if modulo == "mcp":
            assert "mcp>=1.30,<2" in dados["project"]["optional-dependencies"]["mcp"]
        elif distribuicao is not None:
            assert distribuicao.lower() in dependencias, f"{distribuicao} não está declarada"


def test_ca_e1_um_opencv_so_o_headless_e_abaixo_do_5():
    opencv = [nome for nome in _dependencias() if nome.startswith("opencv")]
    assert opencv == ["opencv-python-headless"]
    assert "<5" in _dependencias()["opencv-python-headless"]   # o 5 muda os limiares medidos


def test_ca_e1_os_atalhos_moram_no_pacote():
    from abbychess import atalhos

    assert atalhos.ARQUIVO == RAIZ / "abbychess" / "atalhos.yaml"
    assert atalhos.ARQUIVO.is_file() and not (RAIZ / "docs" / "atalhos.yaml").exists()


@pytest.mark.timeout(180)
def test_ca_e1_o_pacote_construido_leva_os_atalhos_e_os_icones(tmp_path):
    subprocess.run([sys.executable, "-m", "pip", "wheel", str(RAIZ), "--no-deps",
                    "--no-build-isolation", "-q", "-w", str(tmp_path)], check=True,
                   capture_output=True)
    [roda] = tmp_path.glob("abbychesscraft-*.whl")
    with zipfile.ZipFile(roda) as pacote:
        nomes = set(pacote.namelist())
        entradas = pacote.read(next(n for n in nomes if n.endswith(".dist-info/entry_points.txt"))).decode("utf-8")
        metadados = pacote.read(next(n for n in nomes if n.endswith(".dist-info/METADATA"))).decode("utf-8")
    assert "abbychess/atalhos.yaml" in nomes
    assert "abbychess/app/icones/search.svg" in nomes
    assert {"abbychess/ia/contexto.py", "abbychess/ia/ollama.py", "abbychess/ia/mcp.py"} <= nomes
    assert "abbychess-cli = abbychess.cli.parser:main" in entradas
    assert "Provides-Extra: mcp" in metadados and "Requires-Dist: mcp" in metadados


def test_ca_e1_sem_pesos_a_janela_diz_isso_em_avisos(app, janela, sem_dialogos):  # noqa: F811
    """A rede ausente e a base vazia vão a Avisos, com o lugar onde os pesos são esperados."""
    from abbychess.app import dialogos

    j = janela
    antes = len(j.avisos.itens)
    dialogos.avisos_dos_modelos(j, {"rede": True, "base": 120}, 3)
    assert len(j.avisos.itens) == antes                      # com os pesos, nada
    dialogos.avisos_dos_modelos(j, {"rede": False, "base": 0}, 0)
    novos = j.avisos.itens[antes:]
    assert [a.titulo for a in novos] == ["Modelos", "Modelos"]
    assert "custom_model.pth" in novos[0].texto and "training_data" in novos[1].texto
    assert all("pesos.py conferir" in a.texto for a in novos)
