"""Instala os ganchos do git do projeto (SPEC-pagina-perfeita, E-2): `ferramentas/ganchos/*`
vão para `.git/hooks`, que todas as worktrees dividem.

    .venv\\Scripts\\python.exe ferramentas\\instalar_ganchos.py

Um gancho diferente que já estava lá é guardado ao lado (`<nome>.antes`) antes de ser trocado;
rodar de novo, sem mudança, não guarda nada. Depois de mudar um gancho em `ferramentas/ganchos`,
instale de novo.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ORIGEM = Path(__file__).resolve().parent / "ganchos"


def pasta_dos_ganchos() -> Path:
    """O `.git/hooks` do repositório (o comum, não o da worktree)."""
    comum = subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=ORIGEM,
                           capture_output=True, text=True, check=True).stdout.strip()
    return (ORIGEM / comum).resolve() / "hooks"


def instalar(destino: Path) -> list:
    """Copia cada gancho de `ferramentas/ganchos` para `destino`; devolve os nomes."""
    destino.mkdir(parents=True, exist_ok=True)
    instalados = []
    for gancho in sorted(ORIGEM.iterdir()):
        if not gancho.is_file():
            continue
        alvo = destino / gancho.name
        if alvo.exists() and alvo.read_bytes() != gancho.read_bytes():
            shutil.copy2(alvo, destino / f"{gancho.name}.antes")
        shutil.copy2(gancho, alvo)
        alvo.chmod(0o755)
        instalados.append(gancho.name)
    return instalados


def main() -> int:
    destino = pasta_dos_ganchos()
    for nome in instalar(destino):
        print(f"instalado: {destino / nome}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
