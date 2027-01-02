r"""Os segundos da leitura de uma página de um livro contra os de outro (R4 do
`plans/plano-russo.md`).

    .venv\Scripts\python.exe ferramentas\medir_tempo_da_pagina.py --livro ru "<a.pdf>" 146,430
        --livro en "<b.pdf>" 60,62 [--perfil limpo] [--voltas 5] [--gravar]

As páginas dos livros se alternam, para a carga da máquina pesar igual nos dois, e a primeira de
cada livro é lida antes, sem contar (abre os modelos). A razão é a dos segundos por mil glifos do
primeiro livro sobre o segundo. Com a máquina ocupada os segundos sobem: meça com ela livre, ou
com várias `--voltas` pelas páginas, em que fica o menor tempo de cada uma."""

from __future__ import annotations

import argparse
import datetime
import itertools
import json
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "ferramentas"))

from comum import destino_da_medida, estado_do_git  # noqa: E402


def medir(livros: list, perfil: str, voltas: int = 1) -> list:
    """`{idioma, pagina, glifos, segundos}` de cada leitura, na ordem em que foram feitas."""
    from abbychess import pagina as pg, servidor_de_leitura as sl
    from abbychess.leitor import LeitorDoLivro
    from medir_efeitos import PERFIS, degradar

    leitor = LeitorDoLivro.com_modelos_globais(tempfile.mkdtemp())
    sl.uma_thread_na_rede()
    filas = [[(idioma, pg.FonteDePaginas(pdf), int(n)) for n in paginas.split(",")]
             for idioma, pdf, paginas in livros]
    saida = []
    alternadas = [x for volta in itertools.zip_longest(*filas) for x in volta if x]
    for k, (idioma, fonte, numero) in enumerate([f[0] for f in filas] + voltas * alternadas):
        imagem, _inversa = degradar(fonte.pagina(numero - 1), PERFIS[perfil], semente=numero)
        t0 = time.perf_counter()
        lida = sl.ler_pagina(imagem.convert("L"), [], [], leitor, idioma=idioma)
        if k >= len(filas):
            saida.append({"idioma": idioma, "pagina": numero, "glifos": len(lida.boxes),
                          "segundos": round(time.perf_counter() - t0, 1)})
            print(saida[-1], flush=True)
    return saida


def menores(leituras: list) -> list:
    """De cada página, a leitura mais rápida, com os segundos de todas em `voltas`."""
    paginas: dict = {}
    for lida in leituras:
        paginas.setdefault((lida["idioma"], lida["pagina"]), []).append(lida)
    return [{**min(dela, key=lambda p: p["segundos"]), "voltas": [p["segundos"] for p in dela]}
            for dela in paginas.values()]


def por_mil(paginas: list, idioma: str) -> float:
    """Os segundos por mil glifos das páginas do idioma."""
    dele = [p for p in paginas if p["idioma"] == idioma]
    return 1000 * sum(p["segundos"] for p in dele) / max(1, sum(p["glifos"] for p in dele))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--livro", nargs=3, action="append", required=True,
                        metavar=("IDIOMA", "PDF", "PAGINAS"))
    parser.add_argument("--perfil", default="limpo")
    parser.add_argument("--voltas", type=int, default=1)
    parser.add_argument("--gravar", action="store_true")
    args = parser.parse_args(argv)
    paginas = menores(medir(args.livro, args.perfil, args.voltas))
    taxas = [round(por_mil(paginas, idioma), 2) for idioma, _pdf, _p in args.livro]
    saida = {"data": datetime.date.today().isoformat(), "git": estado_do_git(),
             "perfil": args.perfil, "paginas": paginas, "segundos_por_mil_glifos": taxas,
             "razao": round(taxas[0] / taxas[-1], 2)}
    print("por mil glifos", taxas, "razão", saida["razao"])
    if args.gravar:
        destino_da_medida(saida["data"], f"tempo-da-pagina-{args.perfil}").write_text(
            json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
