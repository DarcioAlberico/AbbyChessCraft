"""Instala os modelos versionados no PyBoxEditor do ambiente atual."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from shutil import copyfileobj

RAIZ = Path(__file__).resolve().parent.parent
META = "model_meta.json"
SHA_META = "7ea79390a6525f5e70d2a29d53ef84718b66c826ef70cfbd05731a451edf9b50"


def sha256(caminho: Path) -> str:
    with caminho.open("rb") as arquivo:
        return hashlib.file_digest(arquivo, "sha256").hexdigest()


def instalar(destino: Path) -> None:
    manifesto = json.loads((RAIZ / "ferramentas" / "pesos.json").read_text(encoding="utf-8"))
    pesos = {nome: dados["sha256"] for nome, dados in manifesto["arquivos"].items()}
    pesos[META] = SHA_META
    faltantes = []
    for nome, esperado in pesos.items():
        fonte = RAIZ / "models" / Path(nome).name
        alvo = destino / nome
        if sha256(fonte) != esperado:
            raise ValueError(f"Modelo do repositório não confere: {fonte}")
        if not alvo.exists():
            faltantes.append((fonte, alvo))
        elif sha256(alvo) != esperado:
            raise ValueError(f"Arquivo diferente já existe em {alvo}. Guarde-o antes de instalar.")

    for fonte, alvo in faltantes:
        alvo.parent.mkdir(parents=True, exist_ok=True)
        with fonte.open("rb") as entrada, alvo.open("xb") as saida:
            copyfileobj(entrada, saida)
    print(f"Três modelos e metadados conferidos em {destino} ({len(faltantes)} arquivos copiados).")


def main() -> None:
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("--raiz-core", type=Path, help="Raiz alternativa do PyBoxEditor")
    args = argumentos.parse_args()
    destino = args.raiz_core
    if destino is None:
        from config.paths import projeto_dir

        destino = projeto_dir()
    try:
        instalar(destino.resolve())
    except (OSError, ValueError) as erro:
        argumentos.exit(1, f"{erro}\n")


if __name__ == "__main__":
    main()
