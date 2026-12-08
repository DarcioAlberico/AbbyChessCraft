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
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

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


def _rodar_o_gancho(repo, linhas, ambiente):
    """O gancho, como o git o chama: o remoto e a URL nos argumentos, as refs no stdin."""
    return subprocess.run([BASH, str(GANCHO), "origin", "https://exemplo/repo.git"],
                          cwd=repo, input="".join(linha + "\n" for linha in linhas),
                          capture_output=True, text=True, encoding="utf-8", env=ambiente)


def _empurrar(repo, linhas, suite_sai_com: int = 0, **env):
    """O gancho com a suíte trocada por um comando que passa ou reprova."""
    return _rodar_o_gancho(repo, linhas, dict(os.environ, ABBY_PRE_PUSH_SUITE=(
        f'"{sys.executable}" -c "import sys; print(\'SUITE RODOU\'); sys.exit({suite_sai_com})"'),
        **env))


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


def _python_falso(repo):
    """O `.venv` do projeto, falso: anota os argumentos e o teto de tempo que recebe, e passa.
    O gancho o acha pela pasta do `.git` comum, como acha o de verdade."""
    falso = repo / ".venv" / "bin" / "python"
    falso.parent.mkdir(parents=True)
    falso.write_text('#!/usr/bin/env bash\n'
                     'echo "ARGS $*" > "$(dirname "$0")/chamada.txt"\n'
                     'echo "TETO ${ABBY_TETO_DA_RAPIDA_S-}" >> "$(dirname "$0")/chamada.txt"\n'
                     'echo "GIT ${GIT_DIR-}${GIT_WORK_TREE-}${GIT_INDEX_FILE-}${GIT_COMMON_DIR-}"'
                     ' >> "$(dirname "$0")/chamada.txt"\n',
                     encoding="utf-8", newline="\n")
    falso.chmod(0o755)
    return falso.parent / "chamada.txt"


def _empurrar_pelo_venv(repo, linhas, **env):
    """O gancho com a suíte dele mesmo (sem `ABBY_PRE_PUSH_SUITE`), pelo python do `.venv`."""
    ambiente = {k: v for k, v in os.environ.items()
                if k not in ("ABBY_PRE_PUSH_SUITE", "ABBY_PRE_PUSH_TRABALHADORES",
                             "ABBY_TETO_DA_RAPIDA_S") and not k.startswith("GIT_")}
    return _rodar_o_gancho(repo, linhas, {**ambiente, **env})


def test_a_suite_do_push_nao_herda_o_repositorio_do_git(repo):
    """O git exporta para o gancho o `GIT_DIR` e as outras variáveis do repositório. Em 07/12 a
    suíte as herdou, e o `git init` e o `git config` dos repositórios de brinquedo dos testes
    escreveram no `.git/config` de verdade: `core.bare = true`, que quebrou as worktrees, e um
    `[user]` "Teste" para os commits. A suíte do gancho roda sem elas."""
    chamada = _python_falso(repo)
    git = repo / ".git"
    r = _empurrar_pelo_venv(repo, [_ref(repo)], GIT_DIR=str(git), GIT_WORK_TREE=str(repo),
                            GIT_INDEX_FILE=str(git / "index"), GIT_COMMON_DIR=str(git))
    assert r.returncode == 0, r.stderr
    assert re.search(r"^GIT $", chamada.read_text(encoding="utf-8"), re.M), \
        chamada.read_text(encoding="utf-8")


def test_os_trabalhadores_do_push_vem_da_ram_livre(repo):
    """O gancho pede `-n auto`, e o conftest abre até 4 workers e menos com pouca RAM livre
    (`pytest_xdist_auto_num_workers`). O `-n 4` fixo pesava ~3,4 GB a cada push, e em 07/12 a
    máquina tinha 1,3 GB livres com o VS Code e o PyCharm abertos."""
    chamada = _python_falso(repo)
    r = _empurrar_pelo_venv(repo, [_ref(repo)])
    assert r.returncode == 0, r.stderr
    assert re.search(r"-n auto\b", chamada.read_text(encoding="utf-8"))


def test_abby_pre_push_trabalhadores_continua_trocando_os_workers(repo):
    chamada = _python_falso(repo)
    r = _empurrar_pelo_venv(repo, [_ref(repo)], ABBY_PRE_PUSH_TRABALHADORES="2")
    assert r.returncode == 0, r.stderr
    assert re.search(r"-n 2\b", chamada.read_text(encoding="utf-8"))


def test_o_teto_de_tempo_da_rapida_nao_recusa_o_push(repo):
    """O teto de 90 s (CA-Q-T4) mede a suíte com -n 4 e a máquina livre. No push, com menos
    workers ou a máquina carregada, ele recusaria por tempo, e não por teste vermelho."""
    chamada = _python_falso(repo)
    r = _empurrar_pelo_venv(repo, [_ref(repo)])
    assert r.returncode == 0, r.stderr
    teto = re.search(r"^TETO (.*)$", chamada.read_text(encoding="utf-8"), re.M).group(1)
    assert teto and float(teto) > 24 * 3600, teto


@pytest.mark.parametrize("livre_gb, esperado", [(1.3, 1), (3.2, 2), (16.0, 4)])
def test_o_auto_abre_os_workers_que_a_ram_livre_comporta(monkeypatch, livre_gb, esperado):
    """O contrato de que o gancho depende: 1,5 GB livres por worker, no máximo 4, e pelo
    menos 1 (conftest: `MAX_WORKERS`, `GB_POR_WORKER`)."""
    import psutil

    from tests.conftest import pytest_xdist_auto_num_workers

    monkeypatch.delenv("PYTEST_XDIST_AUTO_NUM_WORKERS", raising=False)
    monkeypatch.setattr(psutil, "virtual_memory",
                        lambda: SimpleNamespace(available=livre_gb * 2**30))
    monkeypatch.setattr(psutil, "cpu_count", lambda logical=True: 6)
    assert pytest_xdist_auto_num_workers(None) == esperado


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
