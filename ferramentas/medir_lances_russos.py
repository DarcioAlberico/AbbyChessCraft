r"""Quantos lances de um livro russo são legais na sequência da partida (R3 do
`plans/plano-russo.md`), nas páginas guardadas pelo `medir_russo.py ler`.

    .venv\Scripts\python.exe ferramentas\medir_lances_russos.py --pgn "<livro.pgn>" --modelo PASTA
        [--filtro "*-0146"] [--gravar]

O texto da página vira linhas de lances, com a gramática do programa (`lances`). As partidas da
página são as do PGN que explicam mais lances do **gabarito**; cada linha é jogada a partir de uma
posição delas com o mesmo número e o mesmo lado, e conta até o primeiro lance ilegal. Vale a melhor
posição, e só com dois lances legais ou mais: um lance sozinho cabe em muita posição. O gabarito
diz até onde dá para chegar: nem toda variante do livro está no PGN.
"""

from __future__ import annotations

import argparse
import datetime
import json
import pickle
import sys
from collections import Counter, defaultdict
from pathlib import Path

import chess.pgn

RAIZ = Path(__file__).resolve().parent.parent
sys.path.append(str(RAIZ))
sys.path.append(str(RAIZ / "ferramentas"))

import medir_russo as mr  # noqa: E402
from comum import destino_da_medida, estado_do_git  # noqa: E402

from abbychess import lances as lc  # noqa: E402

#: Os lances legais que uma linha precisa ter para contar, e as partidas do PGN por página.
MINIMO, PARTIDAS = 2, 4


def linhas_de_lances(texto: str, idioma: str = "ru") -> list:
    """Todas as linhas de lances do texto: onde uma acaba, começa a outra."""
    linhas, atual = [], lc._Linha()
    for tipo, valor in lc._tokens(texto, idioma):
        if _acaba(atual, tipo, valor):
            linhas.append(atual.lances)
            atual = lc._Linha()
            _acaba(atual, tipo, valor)
    return [x for x in [*linhas, atual.lances] if x]


def _acaba(linha, tipo: str, valor) -> bool:
    return linha.lance(valor) if tipo == "lance" else linha.outro(tipo, valor)


def posicoes_do_pgn(caminho) -> list:
    """De cada partida, as posições (com as variantes) pelo número do lance e por quem joga."""
    partidas = []
    with open(caminho, encoding="utf-8-sig") as arquivo:
        while (jogo := chess.pgn.read_game(arquivo)) is not None:
            posicoes, nos = defaultdict(dict), [jogo]
            while nos:
                no = nos.pop()
                board = no.board()
                posicoes[board.fullmove_number, board.turn][board.epd()] = board
                nos.extend(no.variations)
            partidas.append({k: list(v.values()) for k, v in posicoes.items()})
    return partidas


def legais(linha: list, partida: dict) -> int:
    """Quantos lances da linha são legais em seguida, da melhor posição da partida."""
    primeiro = linha[0]
    return max((_jogados(board.copy(stack=False), linha)
                for board in partida.get((primeiro.numero, not primeiro.pretas), ())), default=0)


def _jogados(board, linha: list) -> int:
    for k, lance in enumerate(linha):
        try:
            board.push(lc.jogada(board, lance.san))
        except ValueError:
            return k
    return len(linha)


def conta(linhas: list, partidas: list) -> Counter:
    """Os lances das linhas e, deles, os legais em alguma das partidas."""
    melhores = [max((legais(x, p) for p in partidas), default=0) for x in linhas]
    return Counter(lances=sum(map(len, linhas)), legais=sum(n for n in melhores if n >= MINIMO))


def partidas_da_pagina(linhas: list, partidas: list) -> list:
    """As partidas do PGN que mais explicam o gabarito da página."""
    return sorted(partidas, key=lambda p: -conta(linhas, [p])["legais"])[:PARTIDAS]


def main(argv=None) -> int:
    from abbychess.leitor_de_linha import LeitorDeLinha

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--pgn", required=True)
    parser.add_argument("--modelo", required=True, type=Path)
    parser.add_argument("--filtro", default="*")
    parser.add_argument("--gravar", action="store_true")
    parser.add_argument("--nome", default="lances-legais-do-russo")
    args = parser.parse_args(argv)
    partidas, leitor = posicoes_do_pgn(args.pgn), LeitorDeLinha(args.modelo)
    grupos = defaultdict(Counter)
    for arquivo in sorted(mr.CACHE.glob(f"{args.filtro}.pkl")):
        dados = pickle.loads(arquivo.read_bytes())
        dados["linhas"] = [mr.Linha(*x) for x in dados["linhas"]]
        textos = {"gabarito": [x.texto.replace(mr.SINAL, "") for x in dados["linhas"]],
                  "programa": mr.texto_das_linhas(mr.encaixada(dados, leitor))}
        linhas = {k: linhas_de_lances(mr.normal(" ".join(v))) for k, v in textos.items()}
        dela = partidas_da_pagina(linhas["gabarito"], partidas)
        for quem, achadas in linhas.items():
            grupos[dados["conjunto"], dados["perfil"], quem] += conta(achadas, dela)
    saida = {" ".join(k): dict(v) for k, v in sorted(grupos.items())}
    print(json.dumps(saida, ensure_ascii=False, indent=1))
    if args.gravar:
        hoje = datetime.date.today().isoformat()
        destino_da_medida(hoje, args.nome).write_text(json.dumps(
            {"data": hoje, "git": estado_do_git(),
             "filtro": args.filtro, "grupos": saida}, ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
