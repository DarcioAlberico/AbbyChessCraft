"""Os sinais de avaliação do livro (`+–`, `±`, `=`) contra o motor (plano dos lances, etapa 6). Sem Qt.

O motor não corrige o autor: só conta a discordância grosseira, o sinal que dá vantagem a um lado numa
posição em que o outro está claramente melhor. Medido em três volumes do Berg e num Informador, onde os
sinais são do autor: abaixo de `CONTRARIA` eles discordam por gosto; acima, a posição é que não é a do
livro. Ou o sinal foi lido errado, ou um lance de antes.
"""

from __future__ import annotations

import re
from typing import Iterator, Mapping, NamedTuple, Optional, Sequence

import chess

from abbychess import decodificador_de_lances as dl
from abbychess import lances as lc
from abbychess import passos_de_lances as pl
from abbychess.motor_de_xadrez import Avaliacao

#: O quanto o outro lado está melhor (centésimos de peão) para contradizer o sinal, e o quanto um lado
#: qualquer está melhor para contradizer o `=`.
CONTRARIA, DESIGUAL = 150, 300
BRANCAS, PRETAS, IGUAL = 1, -1, 0
_QUEM = {"⩲": BRANCAS, "±": BRANCAS, "+-": BRANCAS, "⩱": PRETAS, "∓": PRETAS, "-+": PRETAS, "=": IGUAL}
_AVALIACAO = re.compile(r"\+[-–—]|[-–—]\+|[±∓⩱⩲=∞⯹]")


class Avaliado(NamedTuple):
    """Um lance da página com um sinal de avaliação, e a posição depois dele."""

    passo: pl.Passo
    sinal: str
    board: chess.Board


def sinal_de(impresso: str) -> Optional[str]:
    """O sinal de avaliação do lance, com o hífen; None sem um, ou com dois (`=∞`)."""
    achados = _AVALIACAO.findall(impresso)
    sinal = achados[0].replace("–", "-").replace("—", "-") if len(achados) == 1 else ""
    return sinal if sinal in _QUEM else None


def da_pagina(indice: int, passos: Sequence[pl.Passo], estados: Mapping[int, pl.Estado]
              ) -> Iterator[Avaliado]:
    """Os lances da página com sinal e posição afirmada."""
    for k, estado in sorted(estados.items()):
        passo = passos[k]
        if passo.pagina != indice or estado.estado != dl.LEGAL or not estado.fen:
            continue
        sinal = sinal_de(passo.token.sinal)
        board = chess.Board(estado.fen)
        if sinal is None:
            continue
        try:
            board.push(lc.jogada(board, passo.token.san))
        except ValueError:                      # o ambíguo
            continue
        yield Avaliado(passo, sinal, board)


def tem_sinal(passos: Sequence[pl.Passo]) -> bool:
    return any(p.e_lance and sinal_de(p.token.sinal) is not None for p in passos)


def contradiz(sinal: str, avaliacao: Avaliacao) -> bool:
    """Se o motor vê claramente o contrário do que o sinal diz."""
    quem, centesimos = _QUEM[sinal], avaliacao.centesimos
    if quem == IGUAL:
        return abs(centesimos) >= DESIGUAL
    return -quem * centesimos >= CONTRARIA
