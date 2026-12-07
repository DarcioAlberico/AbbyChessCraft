"""CA-E2 (SPEC-pagina-perfeita, E-2; T3): o `pre-push` local roda a suíte rápida.

O portão era por honra (o PR #16 do repositório antigo entrou na `main` com 4 testes
reprovando). Sem CI (o core e os pesos ficam fora do GitHub, e há um só usuário), o gancho local
é a guarda: o push só sai com a suíte rápida verde, e continua recusando texto de livro
(`tests/verdade`, `tests/dados/fatia`, desde 07/11). O gancho mora em `ferramentas/ganchos/`, sob
controle de versão, e `ferramentas/instalar_ganchos.py` o põe em `.git/hooks`, que as worktrees
dividem.

Os testes rodam o gancho de verdade, pelo bash do Git, num repositório de brinquedo; a suíte é
trocada por um comando que passa ou reprova (`ABBY_PRE_PUSH_SUITE`).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
GANCHO = RAIZ / "ferramentas" / "ganchos" / "pre-push"
ZERO = "0" * 40


def _bash():
    candidatos = [shutil.which("bash"), r"C:\Program Files\Git\bin\bash.exe"]
    return next((c for c in candidatos if c and Path(c).exists()), None)


BASH = _bash()
pytestmark = pytest.mark.skipif(BASH is None, reason="sem o bash do Git nesta máquina")


def _git(pasta, *args):
    return subprocess.run(["git", *args], cwd=pasta, capture_output=True, text=True,
                          check=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    pasta = tmp_path / "repo"
    pasta.mkdir()
    _git(pasta, "init", "-q", "-b", "main")
    _git(pasta, "config", "user.email", "teste@exemplo")
    _git(pasta, "config", "user.name", "Teste")
    (pasta / "a.txt").write_text("a", encoding="utf-8")
    _git(pasta, "add", ".")
    _git(pasta, "commit", "-q", "-m", "a")
    return pasta


def _empurrar(repo, linhas, suite_sai_com: int = 0, **env):
    """O gancho, como o git o chama: o remoto e a URL nos argumentos, as refs no stdin."""
    ambiente = dict(os.environ, ABBY_PRE_PUSH_SUITE=(
        f'"{sys.executable}" -c "import sys; print(\'SUITE RODOU\'); sys.exit({suite_sai_com})"'),
        **env)
    return subprocess.run([BASH, str(GANCHO), "origin", "https://exemplo/repo.git"],
                          cwd=repo, input="".join(l + "\n" for l in linhas),
                          capture_output=True, text=True, encoding="utf-8", env=ambiente)


def _ref(repo, ramo="main"):
    sha = _git(repo, "rev-parse", "HEAD")
    return f"refs/heads/{ramo} {sha} refs/heads/{ramo} {ZERO}"


def test_ca_e2_a_suite_verde_deixa_o_push_sair(repo):
    r = _empurrar(repo, [_ref(repo)])
    assert r.returncode == 0, r.stderr
    assert "SUITE RODOU" in r.stdout + r.stderr


def test_ca_e2_a_suite_vermelha_recusa_o_push(repo):
    r = _empurrar(repo, [_ref(repo)], suite_sai_com=1)
    assert r.returncode != 0
    assert "suíte rápida" in r.stderr and "--no-verify" in r.stderr


def test_a_suite_roda_uma_vez_por_push(repo):
    _git(repo, "branch", "outro")
    r = _empurrar(repo, [_ref(repo), _ref(repo, "outro")])
    assert r.returncode == 0 and (r.stdout + r.stderr).count("SUITE RODOU") == 1


def test_apagar_um_ramo_no_remoto_nao_roda_a_suite(repo):
    r = _empurrar(repo, [f"(delete) {ZERO} refs/heads/velho {_git(repo, 'rev-parse', 'HEAD')}"],
                  suite_sai_com=1)
    assert r.returncode == 0 and "SUITE RODOU" not in r.stdout + r.stderr


def test_texto_de_livro_continua_recusado_antes_da_suite(repo):
    (repo / "tests" / "verdade").mkdir(parents=True)
    (repo / "tests" / "verdade" / "i001.json").write_text("{}", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "livro")
    r = _empurrar(repo, [_ref(repo)])
    assert r.returncode != 0 and "texto de livro" in r.stderr
    assert "SUITE RODOU" not in r.stdout + r.stderr


def test_o_instalador_copia_o_gancho_e_guarda_o_que_havia(tmp_path):
    sys.path.insert(0, str(RAIZ / "ferramentas"))
    try:
        import instalar_ganchos
    finally:
        sys.path.pop(0)
    ganchos = tmp_path / "hooks"
    ganchos.mkdir()
    (ganchos / "pre-push").write_text("#!/bin/sh\necho antigo\n", encoding="utf-8")
    instalar_ganchos.instalar(ganchos)
    assert (ganchos / "pre-push").read_bytes() == GANCHO.read_bytes()
    assert (ganchos / "pre-push.antes").read_text(encoding="utf-8") == "#!/bin/sh\necho antigo\n"
    instalar_ganchos.instalar(ganchos)                     # de novo: nada a guardar
    assert (ganchos / "pre-push.antes").read_text(encoding="utf-8") == "#!/bin/sh\necho antigo\n"
