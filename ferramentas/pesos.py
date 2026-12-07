"""Os pesos e a base global do PyBoxEditor, conferidos por SHA-256 (SPEC-pagina-perfeita, E-4).

`custom_model.pth` e `training_data/` moram fora do git do core (o `.gitignore` dele): perdê-los
é o único dano que não se desfaz. Este comando grava um manifesto deles e confere contra ele o
checkout do core, ou uma cópia de backup:

    .venv\\Scripts\\python.exe ferramentas\\pesos.py gerar
    .venv\\Scripts\\python.exe ferramentas\\pesos.py conferir
    .venv\\Scripts\\python.exe ferramentas\\pesos.py conferir --raiz D:\\backup\\PyBoxEditor_Tkinter

A raiz padrão é a do core instalado (`import core`). O manifesto (`ferramentas/pesos.json`) traz o
SHA-256 e o tamanho de cada arquivo de pesos, e, da base (~645 mil arquivos em ~320 pastas), por
pasta, quantos arquivos e um SHA-256 dos nomes e do conteúdo deles. Ler a base inteira leva
alguns minutos. Depois de treinar o core de propósito, gere o manifesto de novo.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional

MANIFESTO = Path(__file__).resolve().parent / "pesos.json"
#: Os arquivos de pesos, relativos à raiz do core. Os de `core/dados` estão no git do core; os
#: outros, não.
ARQUIVOS = ("custom_model.pth", "core/dados/diagrama_modelo.pth", "core/dados/ocupacao_modelo.pth")
BASE = "training_data"
BLOCO = 1 << 20


def raiz_do_core() -> Path:
    import core

    return Path(core.__file__).resolve().parent.parent


def _sha_do_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        while bloco := f.read(BLOCO):
            h.update(bloco)
    return h.hexdigest()


def _resumo_da_pasta(pasta: Path) -> dict:
    """Quantos arquivos e um SHA-256 dos caminhos (relativos, com /) e do conteúdo deles."""
    h = hashlib.sha256()
    arquivos = sorted(p for p in pasta.rglob("*") if p.is_file())
    for arquivo in arquivos:
        h.update(arquivo.relative_to(pasta).as_posix().encode("utf-8") + b"\0")
        h.update(_sha_do_arquivo(arquivo).encode("ascii") + b"\n")
    return {"arquivos": len(arquivos), "sha256": h.hexdigest()}


def calcular(raiz: Path, progresso=None) -> dict:
    """O manifesto do que está em `raiz` agora."""
    arquivos = {}
    for nome in ARQUIVOS:
        caminho = raiz / nome
        if caminho.is_file():
            arquivos[nome] = {"bytes": caminho.stat().st_size, "sha256": _sha_do_arquivo(caminho)}
    pastas: Dict[str, dict] = {}
    base = raiz / BASE
    subpastas = sorted(p for p in base.iterdir() if p.is_dir()) if base.is_dir() else []
    for k, pasta in enumerate(subpastas, 1):
        pastas[pasta.name] = _resumo_da_pasta(pasta)
        if progresso is not None:
            progresso(k, len(subpastas))
    return {"versao": 1, "arquivos": arquivos,
            BASE: {"arquivos": sum(p["arquivos"] for p in pastas.values()), "pastas": pastas}}


def gerar(raiz: Path, destino: Path = MANIFESTO, progresso=None) -> dict:
    manifesto = calcular(raiz, progresso)
    destino.write_text(json.dumps(manifesto, indent=1, ensure_ascii=False, sort_keys=True) + "\n",
                       encoding="utf-8", newline="\n")
    return manifesto


def comparar(esperado: dict, achado: dict) -> List[str]:
    """As diferenças, uma por linha: o que falta, o que sobra e o que mudou."""
    problemas = []
    for nome, dados in esperado["arquivos"].items():
        if nome not in achado["arquivos"]:
            problemas.append(f"{nome}: falta")
        elif achado["arquivos"][nome]["sha256"] != dados["sha256"]:
            problemas.append(f"{nome}: mudou")
    for nome in sorted(set(achado["arquivos"]) - set(esperado["arquivos"])):
        problemas.append(f"{nome}: sobra (não está no manifesto)")
    pastas, outras = esperado[BASE]["pastas"], achado[BASE]["pastas"]
    for nome in sorted(pastas):
        if nome not in outras:
            problemas.append(f"{BASE}/{nome}: falta ({pastas[nome]['arquivos']} arquivos)")
        elif outras[nome]["sha256"] != pastas[nome]["sha256"]:
            problemas.append(f"{BASE}/{nome}: mudou ({pastas[nome]['arquivos']} arquivos no "
                             f"manifesto, {outras[nome]['arquivos']} agora)")
    for nome in sorted(set(outras) - set(pastas)):
        problemas.append(f"{BASE}/{nome}: sobra ({outras[nome]['arquivos']} arquivos)")
    return problemas


def conferir(raiz: Path, manifesto: Path = MANIFESTO, progresso=None) -> List[str]:
    esperado = json.loads(manifesto.read_text(encoding="utf-8"))
    return comparar(esperado, calcular(raiz, progresso))


def _progresso(k: int, total: int) -> None:
    if k == total or k % 20 == 0:
        print(f"  {k} de {total} pastas", file=sys.stderr, flush=True)


def main(argv: Optional[List[str]] = None) -> int:
    partes = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    partes.add_argument("acao", choices=("gerar", "conferir"))
    partes.add_argument("--raiz", type=Path, help="o checkout do core, ou a cópia de backup")
    partes.add_argument("--manifesto", type=Path, default=MANIFESTO)
    args = partes.parse_args(argv)
    raiz = args.raiz or raiz_do_core()
    if args.acao == "gerar":
        manifesto = gerar(raiz, args.manifesto, _progresso)
        print(f"{args.manifesto}: {len(manifesto['arquivos'])} arquivos de pesos e "
              f"{manifesto[BASE]['arquivos']} da base em {len(manifesto[BASE]['pastas'])} pastas")
        return 0
    problemas = conferir(raiz, args.manifesto, _progresso)
    for problema in problemas:
        print(problema)
    print(f"{raiz}: {'confere' if not problemas else f'{len(problemas)} diferença(s)'} com "
          f"{args.manifesto}")
    return 1 if problemas else 0


if __name__ == "__main__":
    sys.exit(main())
