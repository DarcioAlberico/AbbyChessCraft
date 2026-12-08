"""CA-E5 (SPEC-pagina-perfeita, E-5; T3): o lock prende o core num commit, e
`ferramentas/conferir_core.py` compara o checkout editável com ele; o portão avisa.

O core não tinha pino: uma mudança nele mudava o resultado do AbbyChessCraft sem aviso (em
09/11, o `97e3d98` do core mudou o Ctrl+D, e `test_editar_boxes` passou a reprovar na `main`).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "ferramentas"))
import conferir_core  # noqa: E402

sys.path.pop(0)

URL = "https://github.com/DarcioAlberico/PyBoxEditor_Tkinter"


def _git(pasta, *args):
    return subprocess.run(["git", *args], cwd=pasta, capture_output=True, text=True,
                          check=True).stdout.strip()


@pytest.fixture
def core(tmp_path):
    pasta = tmp_path / "core"
    pasta.mkdir()
    _git(pasta, "init", "-q")
    _git(pasta, "config", "user.email", "teste@exemplo")
    _git(pasta, "config", "user.name", "Teste")
    (pasta / "a.py").write_text("x = 1\n", encoding="utf-8")
    _git(pasta, "add", ".")
    _git(pasta, "commit", "-q", "-m", "a")
    return pasta


def _lock(tmp_path, sha):
    lock = tmp_path / "requirements.lock"
    lock.write_text(f"numpy==2.2.6\npyboxeditor @ git+{URL}@{sha}\nregex==2026.9.10\n",
                    encoding="utf-8")
    return lock


def test_ca_e5_o_lock_diz_o_commit_do_core(tmp_path):
    assert conferir_core.commit_do_lock(_lock(tmp_path, "7c1e9ca" + "0" * 33)) == "7c1e9ca" + "0" * 33


def test_ca_e5_o_core_no_commit_do_lock_confere(core, tmp_path):
    lock = _lock(tmp_path, _git(core, "rev-parse", "HEAD"))
    assert conferir_core.conferir(lock, core) == []


def test_ca_e5_o_core_noutro_commit_e_dito(core, tmp_path):
    lock = _lock(tmp_path, _git(core, "rev-parse", "HEAD"))
    (core / "a.py").write_text("x = 2\n", encoding="utf-8")
    _git(core, "commit", "-q", "-am", "b")
    [problema] = conferir_core.conferir(lock, core)
    assert "o lock pede" in problema and _git(core, "rev-parse", "--short=10", "HEAD") in problema


def test_ca_e5_o_core_com_mudanca_nao_commitada_e_dito(core, tmp_path):
    lock = _lock(tmp_path, _git(core, "rev-parse", "HEAD"))
    (core / "a.py").write_text("x = 3\n", encoding="utf-8")
    [problema] = conferir_core.conferir(lock, core)
    assert "não commitadas" in problema and "a.py" in problema


def test_ca_e5_sem_o_pino_no_lock_e_dito(core, tmp_path):
    lock = tmp_path / "requirements.lock"
    lock.write_text("numpy==2.2.6\n", encoding="utf-8")
    assert any("não prende o core" in p for p in conferir_core.conferir(lock, core))


def test_ca_e5_o_lock_do_repositorio_prende_o_core_num_commit_publicado():
    """O `requirements.lock` do repositório traz o core por git, num commit de 40 dígitos."""
    sha = conferir_core.commit_do_lock()
    assert sha is not None and len(sha) == 40
    assert URL in (RAIZ / "requirements.lock").read_text(encoding="utf-8")


def test_ca_e5_o_portao_avisa_e_nao_reprova(core, tmp_path, monkeypatch, capsys):
    sys.path.insert(0, str(RAIZ / "ferramentas"))
    try:
        import portao
    finally:
        sys.path.pop(0)
    monkeypatch.setattr(conferir_core, "conferir", lambda *a, **k: ["o core está em x"])
    portao.avisar_do_core()
    assert "o core está em x" in capsys.readouterr().out
