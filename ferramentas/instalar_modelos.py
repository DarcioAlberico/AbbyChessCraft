"""Instala os modelos versionados no PyBoxEditor do ambiente atual, e baixa o leitor de linha.

O leitor de linha (PP-OCRv6 small, Apache 2.0, 21 MB) lê as palavras em itálico. Ele não está no
repositório: vem do Hugging Face, do commit preso aqui, para `leitor_de_linha.pasta_do_modelo()`.
Sem rede, `--sem-o-leitor-de-linha` instala só o resto, e o programa avisa da falta em Avisos.
Com `--russo`, baixa também o que lê o cirílico (PP-OCRv5 eslavo, Apache 2.0, 8 MB) e o
dicionário russo do LibreOffice (Alexander I. Lebedev, licença do tipo BSD, no LEIAME que vem junto;
3,5 MB), para `lexicos.pasta_do_dicionario("ru")`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path
from shutil import copyfileobj
from typing import Optional

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

META = "model_meta.json"
SHA_META = "7ea79390a6525f5e70d2a29d53ef84718b66c826ef70cfbd05731a451edf9b50"
#: O leitor de linha: o commit do modelo oficial e o SHA-256 de cada arquivo.
FONTE_DA_LINHA = ("https://huggingface.co/PaddlePaddle/PP-OCRv6_small_rec_onnx/resolve/"
                  "b8f84f0b80c529de40b4fbb3544b84fa7233a513/")
SHA_DA_LINHA = {
    "inference.onnx": "5435fd747c9e0efe15a96d0b378d5bd157e9492ed8fd80edf08f30d02fa24634",
    "inference.yml": "ab078671bb49f06228eadccd34f1bb501e157f7a047095ffb943ba81512c77d1",
}
#: O do russo, do mesmo jeito (`leitor_de_linha.MODELOS`).
FONTE_DO_RUSSO = ("https://huggingface.co/PaddlePaddle/eslav_PP-OCRv5_mobile_rec_onnx/resolve/"
                  "9a32171fc5718746875e1a261818884517975013/")
SHA_DO_RUSSO = {
    "inference.onnx": "b3018ef2b09a0250b6e0c8e871c927098363e5fd4df890cc68e8358eb0aaf1bd",
    "inference.yml": "025039bac23eb4a308efcefa4d58eab3af440767815c6ba6938468bf6353ee5a",
}
#: O dicionário russo (`lexicos.BAIXADOS`), como o LibreOffice o publica.
FONTE_DO_DICIONARIO = ("https://raw.githubusercontent.com/LibreOffice/dictionaries/"
                       "30dd499a102c930b6386d9b0b44ed13e9d4cf8d2/ru_RU/")
SHA_DO_DICIONARIO = {
    "README_ru_RU.txt": "262af2f6ad70a61e5ee1332ff44fa8ee50edca819cf33207d8ad6ba6a0c9be52",
    "ru_RU.aff": "38ce7d4af78e211e9bafe4bf7e3d6a2c420591136cb738ec6648f8fdf6524cd7",
    "ru_RU.dic": "f6047416a0204adbecf3a451b874ec8a97ee37e2cbc714466ef04d8dbcc0d6fc",
}
ESPERA = 60                       # segundos sem resposta do servidor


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


def instalar_o_leitor_de_linha(destino: Path, fonte: str = FONTE_DA_LINHA,
                              esperados: Optional[dict] = None,
                              o_que: str = "Leitor de linha") -> None:
    """Baixa o que falta do leitor de linha, ou do dicionário (`o_que`); o arquivo só leva o nome dele com o SHA certo (os
    `esperados`, ou os do modelo de sempre)."""
    baixados = 0
    for nome, esperado in (esperados or SHA_DA_LINHA).items():
        alvo = destino / nome
        if alvo.exists():
            if sha256(alvo) != esperado:
                raise ValueError(f"Arquivo diferente já existe em {alvo}. "
                                 "Guarde-o antes de instalar.")
            continue
        destino.mkdir(parents=True, exist_ok=True)
        parcial = alvo.with_name(f"{nome}.{os.getpid()}.parcial")
        try:
            with urllib.request.urlopen(fonte + nome, timeout=ESPERA) as entrada, \
                    parcial.open("wb") as saida:
                copyfileobj(entrada, saida)
            if sha256(parcial) != esperado:
                raise ValueError(f"O {nome} baixado não confere com o SHA-256 esperado.")
            os.replace(parcial, alvo)
        finally:
            parcial.unlink(missing_ok=True)
        baixados += 1
    print(f"{o_que} conferido em {destino} ({baixados} arquivos baixados).")


def main() -> None:
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("--raiz-core", type=Path, help="Raiz alternativa do PyBoxEditor")
    argumentos.add_argument("--sem-o-leitor-de-linha", action="store_true",
                            help="Não baixa o modelo que lê o itálico (21 MB)")
    argumentos.add_argument("--russo", action="store_true",
                            help="Baixa também o leitor de linha (8 MB) e o dicionário (3,5 MB) do russo")
    args = argumentos.parse_args()
    destino = args.raiz_core
    if destino is None:
        from config.paths import projeto_dir

        destino = projeto_dir()
    try:
        instalar(destino.resolve())
        if not args.sem_o_leitor_de_linha:
            from abbychess.leitor_de_linha import pasta_do_modelo

            instalar_o_leitor_de_linha(pasta_do_modelo())
        if args.russo:
            from abbychess.leitor_de_linha import pasta_do_modelo
            from abbychess.lexicos import pasta_do_dicionario

            instalar_o_leitor_de_linha(pasta_do_modelo("ru"), FONTE_DO_RUSSO, SHA_DO_RUSSO)
            instalar_o_leitor_de_linha(pasta_do_dicionario("ru"), FONTE_DO_DICIONARIO,
                                       SHA_DO_DICIONARIO, "Dicionário")
    except (OSError, ValueError) as erro:
        argumentos.exit(1, f"{erro}\n")


if __name__ == "__main__":
    main()
