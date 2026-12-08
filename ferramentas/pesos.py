"""Os pesos e a base global do PyBoxEditor, conferidos por SHA-256 (SPEC-pagina-perfeita, E-4).

`custom_model.pth` e `training_data/` moram fora do git do core (o `.gitignore` dele): perdê-los
é o único dano que não se desfaz. Este comando grava um manifesto deles, guarda uma cópia num zip
e confere contra o manifesto o checkout do core, uma cópia em pasta ou o zip:

    .venv\\Scripts\\python.exe ferramentas\\pesos.py gerar
    .venv\\Scripts\\python.exe ferramentas\\pesos.py conferir
    .venv\\Scripts\\python.exe ferramentas\\pesos.py guardar --destino D:\\backup-pesos-pyboxeditor
    .venv\\Scripts\\python.exe ferramentas\\pesos.py conferir --raiz D:\\backup-pesos-pyboxeditor\\pesos-2026-12-07.zip

A raiz padrão é a do core instalado (`import core`). O manifesto (`ferramentas/pesos.json`) traz o
SHA-256 e o tamanho de cada arquivo de pesos, e, da base (~645 mil arquivos em ~320 pastas), por
pasta, quantos arquivos e um SHA-256 dos caminhos e do conteúdo deles, na ordem do texto do
caminho. Ler a base inteira leva alguns minutos. Depois de treinar o core de propósito, gere o
manifesto e guarde de novo.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import sys
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Callable, Dict, IO, List, Optional, Tuple

MANIFESTO = Path(__file__).resolve().parent / "pesos.json"
#: Os arquivos de pesos, relativos à raiz do core. Os de `core/dados` estão no git do core; os
#: outros, não.
ARQUIVOS = ("custom_model.pth", "core/dados/diagrama_modelo.pth", "core/dados/ocupacao_modelo.pth")
BASE = "training_data"
BLOCO = 1 << 20


def raiz_do_core() -> Path:
    import core

    return Path(core.__file__).resolve().parent.parent


# ----------------------------------------------------------------------
# A fonte: o checkout (uma pasta) ou o backup (uma pasta ou um zip)
# ----------------------------------------------------------------------

def _da_pasta(raiz: Path) -> Tuple[List[str], Callable[[str], IO[bytes]]]:
    nomes = [nome for nome in ARQUIVOS if (raiz / nome).is_file()]
    base = raiz / BASE
    if base.is_dir():
        for pasta in base.iterdir():
            if pasta.is_dir():
                nomes += [p.relative_to(raiz).as_posix() for p in pasta.rglob("*") if p.is_file()]
    return nomes, lambda nome: open(raiz / nome, "rb")


def _do_zip(caminho: Path) -> Tuple[List[str], Callable[[str], IO[bytes]]]:
    arquivo = zipfile.ZipFile(caminho)
    nomes = [n for n in arquivo.namelist() if not n.endswith("/")
             and (n in ARQUIVOS or n.startswith(f"{BASE}/") and n.count("/") >= 2)]
    return nomes, arquivo.open


def _fonte(raiz: Path):
    return _do_zip(raiz) if raiz.suffix.lower() == ".zip" else _da_pasta(raiz)


def _sha(abrir: Callable[[str], IO[bytes]], nome: str) -> Tuple[str, int]:
    h, tamanho = hashlib.sha256(), 0
    with abrir(nome) as f:
        while bloco := f.read(BLOCO):
            h.update(bloco)
            tamanho += len(bloco)
    return h.hexdigest(), tamanho


def calcular(raiz: Path, progresso=None) -> dict:
    """O manifesto do que está em `raiz` (uma pasta ou um zip) agora."""
    nomes, abrir = _fonte(raiz)
    arquivos = {}
    for nome in ARQUIVOS:
        if nome in nomes:
            sha, tamanho = _sha(abrir, nome)
            arquivos[nome] = {"bytes": tamanho, "sha256": sha}
    por_pasta: Dict[str, List[str]] = defaultdict(list)
    for nome in nomes:
        if nome.startswith(f"{BASE}/"):
            _base, pasta, resto = nome.split("/", 2)
            por_pasta[pasta].append(resto)
    pastas = {}
    for k, pasta in enumerate(sorted(por_pasta), 1):
        h = hashlib.sha256()
        for resto in sorted(por_pasta[pasta]):            # a ordem do texto do caminho
            h.update(resto.encode("utf-8") + b"\0")
            h.update(_sha(abrir, f"{BASE}/{pasta}/{resto}")[0].encode("ascii") + b"\n")
        pastas[pasta] = {"arquivos": len(por_pasta[pasta]), "sha256": h.hexdigest()}
        if progresso is not None:
            progresso(k, len(por_pasta))
    return {"versao": 2, "arquivos": arquivos,
            BASE: {"arquivos": sum(p["arquivos"] for p in pastas.values()), "pastas": pastas}}


def gerar(raiz: Path, destino: Path = MANIFESTO, progresso=None) -> dict:
    manifesto = calcular(raiz, progresso)
    destino.write_text(json.dumps(manifesto, indent=1, ensure_ascii=False, sort_keys=True) + "\n",
                       encoding="utf-8", newline="\n")
    return manifesto


def guardar(raiz: Path, destino: Path, progresso=None) -> Path:
    """Um zip com os pesos e a base de `raiz` em `destino` (`pesos-AAAA-MM-DD.zip`), sem
    comprimir (os PNG já vêm comprimidos). Devolve o caminho; confira-o com `conferir`."""
    destino.mkdir(parents=True, exist_ok=True)
    zip_ = destino / f"pesos-{datetime.date.today().isoformat()}.zip"
    temporario = zip_.with_suffix(".zip.tmp")
    nomes, _abrir = _fonte(raiz)
    with zipfile.ZipFile(temporario, "w", zipfile.ZIP_STORED, allowZip64=True) as arquivo:
        for k, nome in enumerate(sorted(nomes), 1):
            arquivo.write(raiz / nome, nome)
            if progresso is not None and k % 20000 == 0:
                progresso(k, len(nomes))
    temporario.replace(zip_)                       # o zip inteiro, ou nenhum
    return zip_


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
        print(f"  {k} de {total}", file=sys.stderr, flush=True)


def main(argv: Optional[List[str]] = None) -> int:
    partes = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    partes.add_argument("acao", choices=("gerar", "conferir", "guardar"))
    partes.add_argument("--raiz", type=Path, help="o checkout do core, uma cópia em pasta ou o zip")
    partes.add_argument("--manifesto", type=Path, default=MANIFESTO)
    partes.add_argument("--destino", type=Path, help="a pasta do zip (guardar)")
    args = partes.parse_args(argv)
    raiz = args.raiz or raiz_do_core()
    if args.acao == "gerar":
        manifesto = gerar(raiz, args.manifesto, _progresso)
        print(f"{args.manifesto}: {len(manifesto['arquivos'])} arquivos de pesos e "
              f"{manifesto[BASE]['arquivos']} da base em {len(manifesto[BASE]['pastas'])} pastas")
        return 0
    if args.acao == "guardar":
        if args.destino is None:
            partes.error("guardar pede --destino")
        print(guardar(raiz, args.destino, _progresso))
        return 0
    problemas = conferir(raiz, args.manifesto, _progresso)
    for problema in problemas:
        print(problema)
    print(f"{raiz}: {'confere' if not problemas else f'{len(problemas)} diferença(s)'} com "
          f"{args.manifesto}")
    return 1 if problemas else 0


if __name__ == "__main__":
    sys.exit(main())
