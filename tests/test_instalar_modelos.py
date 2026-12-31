"""O instalador do leitor de linha (I2 do `plans/plano-italico.md`), com a fonte numa pasta local."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "ferramentas"))
import instalar_modelos as im  # noqa: E402

sys.path.pop(0)


@pytest.fixture
def fonte(tmp_path, monkeypatch):
    """Dois arquivos de brinquedo servidos por `file://`, com os SHA deles no lugar dos de verdade."""
    pasta = tmp_path / "fonte"
    pasta.mkdir()
    (pasta / "inference.onnx").write_bytes(b"rede")
    (pasta / "inference.yml").write_bytes(b"alfabeto")
    monkeypatch.setattr(im, "SHA_DA_LINHA", {
        a.name: hashlib.sha256(a.read_bytes()).hexdigest() for a in pasta.iterdir()})
    return pasta


def _nomes(pasta):
    return sorted(a.name for a in pasta.iterdir())


def test_baixa_o_que_falta_e_nao_baixa_de_novo(fonte, tmp_path, capsys):
    destino = tmp_path / "modelos"
    im.instalar_o_leitor_de_linha(destino, fonte.as_uri() + "/")
    assert _nomes(destino) == ["inference.onnx", "inference.yml"]
    im.instalar_o_leitor_de_linha(destino, "file:///nao-existe/")
    assert "0 arquivos baixados" in capsys.readouterr().out


def test_o_arquivo_que_nao_confere_nao_fica(fonte, tmp_path):
    (fonte / "inference.onnx").write_bytes(b"outra")
    destino = tmp_path / "modelos"
    with pytest.raises(ValueError, match="não confere"):
        im.instalar_o_leitor_de_linha(destino, fonte.as_uri() + "/")
    assert _nomes(destino) == []


def test_o_arquivo_diferente_do_usuario_fica(fonte, tmp_path):
    destino = tmp_path / "modelos"
    destino.mkdir()
    (destino / "inference.onnx").write_bytes(b"do usuario")
    with pytest.raises(ValueError, match="Guarde-o"):
        im.instalar_o_leitor_de_linha(destino, fonte.as_uri() + "/")
    assert (destino / "inference.onnx").read_bytes() == b"do usuario"


def test_a_fonte_oficial_esta_presa_num_commit():
    assert im.FONTE_DA_LINHA.startswith("https://huggingface.co/PaddlePaddle/")
    assert len(im.FONTE_DA_LINHA.rstrip("/").rsplit("/", 1)[1]) == 40
