"""Mede a leitura das tarjas pretas (`abbychess.tarja`) nos livros do Yusupov.

    python -m ferramentas.medir_tarjas [--gravar]

O gabarito, transcrito à vista, fica fora do git (`VERDADE/yusupov/tarjas.json`): `livros` (o
nome de cada PDF) e `tarjas` (`livro`, `pagina`, `caixa`, `gt`, `conjunto`). Os conjuntos `ajuste`
e `ajuste-2` serviram para acertar as regras; o `cego` foi sorteado depois. Os PDFs vêm de
`ABBY_PASTA_DO_YUSUPOV`. Só as tarjas são lidas, e não a página toda: leva um minuto.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from ferramentas.comum import VERDADE, destino_da_medida, estado_do_git

GABARITO = VERDADE / "yusupov" / "tarjas.json"
PASTA = Path(os.environ.get("ABBY_PASTA_DO_YUSUPOV", "F:/Professor Nutty Library"))
PROCESSOS = 4                                            # a máquina trava com mais
_LIGADURAS = str.maketrans({"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl", " ": ""})
_rede = None


def _abrir_a_rede() -> None:
    global _rede
    import torch

    from abbychess.leitor import rede_global

    torch.set_num_threads(1)                             # chamadas de um glifo: threads atrapalham
    _rede = rede_global()


def distancia(a: str, b: str) -> int:
    """A distância de edição entre as duas."""
    anterior = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        atual = [i]
        for j, y in enumerate(b, 1):
            atual.append(min(anterior[j] + 1, atual[-1] + 1, anterior[j - 1] + (x != y)))
        anterior = atual
    return anterior[-1]


def _ler_a_pagina(pedido) -> list:
    """`[(livro, conjunto, gabarito, lido)]` das tarjas de uma página; a que ninguém achou vem
    vazia."""
    import fitz
    import numpy as np

    from abbychess import tarja

    pdf, pagina, esperadas = pedido
    with fitz.open(pdf) as livro:
        pix = livro[pagina].get_pixmap(dpi=300, colorspace=fitz.csGRAY, alpha=False)
    cinza = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.stride)[:, :pix.w]
    achadas = [(t, "".join(x.char for x in tarja.ler_positiva(
        tarja.positiva(cinza, t), lambda r: dict(_rede.predict_topk(r, k=60)))))
        for t in tarja.achar(cinza)]
    saida = []
    for e in esperadas:
        x, y, _w, h = e["caixa"]
        lido = next((texto for t, texto in achadas
                     if abs(t.x1 - x) < 30
                     and y - 5 <= (t.topo[0] + t.base[0]) / 2 <= y + h + 5), "")
        saida.append((e["livro"], e["conjunto"], e["gt"].translate(_LIGADURAS),
                      lido.translate(_LIGADURAS)))
    return saida


def medir() -> dict:
    gabarito = json.loads(GABARITO.read_text(encoding="utf-8"))
    por_pagina = defaultdict(list)
    for t in gabarito["tarjas"]:
        por_pagina[t["livro"], t["pagina"]].append(t)
    pedidos = [(str(PASTA / gabarito["livros"][livro]), pagina, tarjas)
               for (livro, pagina), tarjas in por_pagina.items()]
    with ProcessPoolExecutor(PROCESSOS, initializer=_abrir_a_rede) as processos:
        lidas = [t for pagina in processos.map(_ler_a_pagina, pedidos) for t in pagina]
    contas = defaultdict(lambda: {"tarjas": 0, "certas": 0, "letras": 0, "erros": 0})
    for livro, conjunto, certo, lido in lidas:
        erros = distancia(certo, lido)
        if erros:
            print(f"{gabarito['livros'][livro][16:40]:26}{certo}  |  {lido}")
        for chave in (conjunto, gabarito["livros"][livro].split(" - ")[1]):
            conta = contas[chave]
            conta["tarjas"] += 1
            conta["certas"] += not erros
            conta["letras"] += len(certo)
            conta["erros"] += erros
    return {chave: {**c, "cer": round(c["erros"] / c["letras"], 4)}
            for chave, c in sorted(contas.items())}


def main() -> None:
    opcoes = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    opcoes.add_argument("--gravar", action="store_true", help="grava em docs/medidas")
    gravar = opcoes.parse_args().gravar
    inicio = time.time()
    resultado = medir()
    for chave, conta in resultado.items():
        print(f"{chave[:40]:42}{conta['certas']:4}/{conta['tarjas']:<4} "
              f"CER {100 * conta['cer']:.2f} %")
    print(f"{time.time() - inicio:.0f} s")
    if gravar:
        data = time.strftime("%Y-%m-%d")
        destino = destino_da_medida(data, "tarja-preta")
        destino.write_text(json.dumps({"data": data, **estado_do_git(), "leitura": resultado},
                                      ensure_ascii=False, indent=1) + "\n",
                           encoding="utf-8", newline="\n")
        print(destino)


if __name__ == "__main__":
    main()
