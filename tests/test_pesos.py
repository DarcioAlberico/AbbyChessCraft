"""CA-E4 (SPEC-pagina-perfeita, E-4; T3): um comando confere o SHA-256 dos pesos contra um
manifesto, e o backup é conferido do mesmo jeito.

Os pesos e a base global moram fora do git do core (`custom_model.pth` e `training_data/`, no
`.gitignore` dele): perdê-los é o único dano do checkup que não se desfaz. `ferramentas/pesos.py
gerar` grava o manifesto (`ferramentas/pesos.json`); `conferir --raiz <pasta>` compara o checkout
do core, ou uma cópia de backup, e lista o que falta, sobra ou mudou.

A base tem ~645 mil arquivos em ~320 pastas: o manifesto guarda, por pasta, quantos arquivos e
um SHA-256 dos nomes e do conteúdo deles, e não uma linha por arquivo.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "ferramentas"))
import pesos  # noqa: E402

sys.path.pop(0)


@pytest.fixture
def core(tmp_path):
    """Um checkout de brinquedo: a rede, um modelo de `core/dados` e a base em duas pastas."""
    raiz = tmp_path / "core"
    (raiz / "core" / "dados").mkdir(parents=True)
    (raiz / "custom_model.pth").write_bytes(b"rede" * 100)
    (raiz / "core" / "dados" / "diagrama_modelo.pth").write_bytes(b"diagrama")
    for pasta, arquivos in (("a", {"1.png": b"um", "2.png": b"dois"}), ("U+00E9", {"1.png": b"e"})):
        (raiz / "training_data" / pasta).mkdir(parents=True)
        for nome, conteudo in arquivos.items():
            (raiz / "training_data" / pasta / nome).write_bytes(conteudo)
    return raiz


def _manifesto(core, tmp_path):
    destino = tmp_path / "pesos.json"
    pesos.gerar(core, destino)
    return destino


def test_ca_e4_o_manifesto_confere_o_checkout_que_o_gerou(core, tmp_path):
    manifesto = _manifesto(core, tmp_path)
    dados = json.loads(manifesto.read_text(encoding="utf-8"))
    assert set(dados["arquivos"]) == {"custom_model.pth", "core/dados/diagrama_modelo.pth"}
    assert dados["training_data"]["arquivos"] == 3
    assert set(dados["training_data"]["pastas"]) == {"a", "U+00E9"}
    assert pesos.conferir(core, manifesto) == []


def test_ca_e4_o_backup_copiado_confere(core, tmp_path):
    manifesto = _manifesto(core, tmp_path)
    backup = tmp_path / "backup"
    shutil.copytree(core, backup)
    assert pesos.conferir(backup, manifesto) == []


def test_ca_e4_cada_diferenca_e_dita(core, tmp_path):
    manifesto = _manifesto(core, tmp_path)
    (core / "custom_model.pth").write_bytes(b"outra rede")
    (core / "training_data" / "a" / "2.png").write_bytes(b"mudou")
    shutil.rmtree(core / "training_data" / "U+00E9")
    (core / "training_data" / "b").mkdir()
    (core / "training_data" / "b" / "1.png").write_bytes(b"nova")
    (core / "core" / "dados" / "diagrama_modelo.pth").unlink()
    problemas = pesos.conferir(core, manifesto)
    assert any("custom_model.pth" in p and "mudou" in p for p in problemas)
    assert any("diagrama_modelo.pth" in p and "falta" in p for p in problemas)
    assert any("training_data/a" in p and "mudou" in p for p in problemas)
    assert any("training_data/U+00E9" in p and "falta" in p for p in problemas)
    assert any("training_data/b" in p and "sobra" in p for p in problemas)
    assert len(problemas) == 5


def test_um_arquivo_trocado_de_nome_na_pasta_muda_o_resumo(core, tmp_path):
    """O resumo da pasta leva o nome de cada arquivo: renomear também é diferença."""
    manifesto = _manifesto(core, tmp_path)
    (core / "training_data" / "a" / "2.png").rename(core / "training_data" / "a" / "3.png")
    assert any("training_data/a" in p for p in pesos.conferir(core, manifesto))


def test_o_comando_devolve_falha_com_diferenca(core, tmp_path, capsys):
    manifesto = _manifesto(core, tmp_path)
    assert pesos.main(["conferir", "--raiz", str(core), "--manifesto", str(manifesto)]) == 0
    (core / "custom_model.pth").unlink()
    assert pesos.main(["conferir", "--raiz", str(core), "--manifesto", str(manifesto)]) == 1
    assert "custom_model.pth" in capsys.readouterr().out


def test_ca_e4_o_backup_em_zip_confere_sem_desempacotar(core, tmp_path):
    manifesto = _manifesto(core, tmp_path)
    zip_ = pesos.guardar(core, tmp_path / "backup")
    assert zip_.suffix == ".zip" and zip_.parent == tmp_path / "backup"
    assert pesos.conferir(zip_, manifesto) == []


def test_ca_e4_o_zip_estragado_e_dito(core, tmp_path):
    import zipfile

    manifesto = _manifesto(core, tmp_path)
    estragado = tmp_path / "estragado.zip"
    with zipfile.ZipFile(estragado, "w") as z:
        z.writestr("custom_model.pth", b"rede" * 100)
        z.writestr("core/dados/diagrama_modelo.pth", b"diagrama")
        z.writestr("training_data/a/1.png", b"um")
        z.writestr("training_data/a/2.png", b"DOIS")             # mudou
        z.writestr("training_data/U+00E9/1.png", b"e")
    assert pesos.conferir(estragado, manifesto) == [
        "training_data/a: mudou (2 arquivos no manifesto, 2 agora)"]


def test_a_ordem_dos_arquivos_na_pasta_e_a_do_texto_do_caminho(core, tmp_path):
    """A pasta com nomes de caixa diferente dá o mesmo resumo pela árvore e pelo zip."""
    for nome in ("B.png", "a.png", "C.png"):
        (core / "training_data" / "a" / nome).write_bytes(nome.encode())
    manifesto = _manifesto(core, tmp_path)
    assert pesos.conferir(pesos.guardar(core, tmp_path / "backup"), manifesto) == []
