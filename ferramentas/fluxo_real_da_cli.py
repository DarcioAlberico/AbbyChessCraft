"""O fluxo real da CLI (§8 do plano da CLI) numa CÓPIA de um projeto de livro.

    .venv\\Scripts\\python.exe ferramentas\\fluxo_real_da_cli.py "C:\\Livros\\Meu Livro" "C:\\Temp\\fluxo"

Copia o projeto inteiro (com o `projeto.lock`, que a edição exige) para a pasta de trabalho e,
só na cópia: consulta, prévia e aplicação de uma correção de uma letra, comparação antes/depois,
repetição idempotente, restauração e exportação em txt, docx, epub e pgn. No fim confere, hash
a hash, que o original não mudou. Não imprime o texto do livro: só contagens e códigos de saída.
A pasta de trabalho é apagada e recriada; não aponte para nada que precise ficar.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

FORMATOS = ("txt", "docx", "epub", "pgn")


def arvore(pasta: Path) -> dict:
    return {str(p.relative_to(pasta)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(pasta.rglob("*")) if p.is_file()}


class Cli:
    def __init__(self, projeto: Path):
        self.projeto = projeto

    def __call__(self, *args, ok: bool = True) -> dict:
        inicio = time.perf_counter()
        r = subprocess.run([sys.executable, "-m", "abbychess.cli", "--projeto", str(self.projeto), "--json",
                            *map(str, args)], capture_output=True, text=True, encoding="utf-8",
                           env={**os.environ, "PYTHONUTF8": "1"})
        envelope = json.loads(r.stdout)
        print(f"  {' '.join(map(str, args[:2])):28} código {r.returncode} em {time.perf_counter() - inicio:5.2f} s")
        if ok and r.returncode != 0:
            raise SystemExit(f"falhou: {args[:2]} -> {envelope['erro']}")
        return envelope


def pagina_com_texto(cli: Cli) -> dict:
    """A primeira página com mais de 200 letras, a partir da 61ª (a capa e o sumário têm pouco)."""
    paginas = cli("projeto", "paginas", "--limite", "1000")["dados"]["itens"]
    print(f"  {len(paginas)} páginas")
    for item in paginas[60:] + paginas[:60]:
        dados = cli("texto", "mostrar", "--pagina", item["pagina"])["dados"]
        if sum(c.isalpha() for c in dados["texto"]) > 200:
            return dados
    raise SystemExit("nenhuma página com texto")


def corrigir(cli: Cli, pagina: dict, trabalho: Path) -> tuple[dict, int]:
    texto = pagina["texto"]
    k = next(i for i, c in enumerate(texto) if c.isalpha() and c.islower())
    proposta = {"versao_contrato": "1.0", "operacao_id": "fluxo-real-1", "revisao_base": pagina["revisao"],
                "alteracoes": [{"pid": pagina["pid"], "inicio": k, "fim": k + 1, "antes": texto[k],
                                "depois": "x" if texto[k] != "x" else "y", "contexto": texto}]}
    arquivo = trabalho / "proposta.json"
    arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
    cli("texto", "aplicar", "--arquivo", arquivo, "--previa")
    assert cli("texto", "mostrar", "--pid", pagina["pid"])["dados"]["revisao"] == pagina["revisao"], \
        "a prévia gravou"
    aplicada = cli("texto", "aplicar", "--arquivo", arquivo, "--aplicar")["dados"]
    assert cli("texto", "aplicar", "--arquivo", arquivo, "--aplicar")["dados"] == aplicada, \
        "a repetição não foi idempotente"
    return aplicada, k


def comparar(cli: Cli, pagina: dict, aplicada: dict, k: int) -> dict:
    depois = cli("texto", "mostrar", "--pid", pagina["pid"])["dados"]
    diferentes = [i for i, (a, b) in enumerate(zip(pagina["texto"], depois["texto"])) if a != b]
    assert len(depois["texto"]) == len(pagina["texto"]) and diferentes == [k], diferentes
    assert depois["revisao"] == aplicada["revisao"] != pagina["revisao"]
    print(f"  só o ponto {k} mudou, com revisão nova")
    return depois


def restaurar(cli: Cli, pagina: dict, depois: dict) -> None:
    cli("historico", "restaurar", "--operacao-id", "fluxo-real-1", "--id-restauracao", "fluxo-real-volta",
        "--revisao", depois["revisao"], "--aplicar")
    voltou = cli("texto", "mostrar", "--pid", pagina["pid"])["dados"]
    assert voltou["texto"] == pagina["texto"], "o texto não voltou"
    assert voltou["revisao"] == pagina["revisao"], "a revisão não voltou"
    assert cli("historico", "listar")["dados"]["total"] == 2
    print("  texto e revisão iguais aos de antes")


def exportar(cli: Cli, saida: Path) -> None:
    for formato in FORMATOS:
        destino = saida / f"livro.{formato}"
        r = cli("exportar", "--origem", "ocr", "--formato", formato, "--saida", destino, ok=False)
        print(f"    {formato}: " + (f"{destino.stat().st_size} bytes" if r["ok"] else r["erro"]["mensagem"]))


def main(argv=None) -> int:
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("original", type=Path)
    args.add_argument("trabalho", type=Path)
    a = args.parse_args(argv)
    if a.trabalho.resolve().is_relative_to(a.original.resolve()):
        raise SystemExit("a pasta de trabalho não pode ficar dentro do projeto")
    antes = arvore(a.original)
    shutil.rmtree(a.trabalho, ignore_errors=True)
    copia, saida = a.trabalho / "copia", a.trabalho / "saida"
    shutil.copytree(a.original, copia)
    saida.mkdir()
    cli = Cli(copia)

    print("1. consulta")
    cli("projeto", "info")
    pagina = pagina_com_texto(cli)
    print(f"  página {pagina['pagina']} (pid {pagina['pid']}): {len(pagina['texto'])} pontos de código")
    cli("pagina", "imagem", "--pagina", pagina["pagina"], "--saida", saida / "pagina.png")
    cli("ia", "contexto", "--pagina", pagina["pagina"], "--limite", "500")
    print("2. correção: prévia, aplicação e repetição")
    aplicada, k = corrigir(cli, pagina, a.trabalho)
    print("3. comparação antes/depois")
    depois = comparar(cli, pagina, aplicada, k)
    cli("historico", "listar")
    print("4. restauração")
    restaurar(cli, pagina, depois)
    print("5. exportação")
    exportar(cli, saida)
    validar = cli("projeto", "validar", ok=False)["dados"]
    print(f"  validar: {validar and {c: validar[c] for c in ('valido', 'total_paginas', 'paginas_gravadas')}}")
    assert arvore(a.original) == antes, "O ORIGINAL MUDOU"
    print("original intacto")
    return 0


if __name__ == "__main__":
    sys.exit(main())
