"""O core do PyBoxEditor é o do lock? (SPEC-pagina-perfeita, E-5)

    .venv\\Scripts\\python.exe ferramentas\\conferir_core.py

O `requirements.lock` prende o core num commit (`pyboxeditor @ git+<url>@<sha>`). Num checkout
editável do core (o desta máquina), este comando compara o commit dele com o do lock e diz se há
mudança não commitada; o portão (`ferramentas/portao.py`) avisa antes de começar, sem reprovar.
Uma mudança no core muda o que o AbbyChessCraft lê e mede: um resultado vale com o core dele.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

RAIZ = Path(__file__).resolve().parent.parent
LOCK = RAIZ / "requirements.lock"
_PINO = re.compile(r"^pyboxeditor\s*@\s*git\+(?P<url>\S+?)@(?P<sha>[0-9a-f]{7,40})\s*$", re.M)


def commit_do_lock(lock: Path = LOCK) -> Optional[str]:
    """O commit do core no lock, ou None (sem lock, ou sem o core por git nele)."""
    try:
        texto = lock.read_text(encoding="utf-8")
    except OSError:
        return None
    achado = _PINO.search(texto)
    return achado["sha"] if achado else None


def raiz_do_core() -> Path:
    import core

    return Path(core.__file__).resolve().parent.parent


def _git(raiz: Path, *args) -> str:
    """A saída do git, sem o fim de linha (o começo fica: o `status --porcelain` tem colunas)."""
    return subprocess.run(["git", *args], cwd=raiz, capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout.rstrip()


def conferir(lock: Path = LOCK, raiz: Optional[Path] = None) -> List[str]:
    """O que difere entre o core desta máquina e o do lock; vazio se nada."""
    pedido = commit_do_lock(lock)
    if pedido is None:
        return [f"{lock.name}: o lock não prende o core (falta a linha pyboxeditor @ git+…@<sha>)"]
    raiz = raiz or raiz_do_core()
    atual = _git(raiz, "rev-parse", "HEAD")
    if not atual:
        return [f"{raiz}: o core não é um checkout git; não há commit a comparar"]
    problemas = []
    if not atual.startswith(pedido) and not pedido.startswith(atual):
        problemas.append(f"o core está em {atual[:10]} ({raiz}); o lock pede {pedido[:10]}")
    sujos = [linha[3:] for linha in _git(raiz, "status", "--porcelain",
                                         "--untracked-files=no").splitlines() if linha]
    if sujos:
        mostrados = ", ".join(sujos[:5]) + (f" e mais {len(sujos) - 5}" if len(sujos) > 5 else "")
        problemas.append(f"o core tem mudanças não commitadas ({mostrados})")
    return problemas


def main() -> int:
    problemas = conferir()
    for problema in problemas:
        print(f"conferir_core: {problema}")
    if not problemas:
        print(f"conferir_core: o core é o do lock ({commit_do_lock()[:10]})")
    return 1 if problemas else 0


if __name__ == "__main__":
    sys.exit(main())
