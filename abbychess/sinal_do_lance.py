"""O `!` e a vírgula lidos como haste depois do lance ("♗c8l", "♖f7I"), pela forma (CA-6.19).

No negrito do *Panchenko* o ponto do `!` gruda na haste, e a rede vê um "l" ou um "I"; a vírgula,
grossa, também sai "I" ou "!". Depois da casa de um lance não vem letra dessas: a haste da altura
do algarismo é o `!`, e a que começa abaixo do meio dele, a vírgula. O "1" fica de fora, porque
pode ser o número do lance seguinte, colado.
"""
from __future__ import annotations

import re
from itertools import takewhile
from typing import Dict, Mapping, Sequence

#: O lance até a casa, com a figurina ou com o número: sem nenhum dos dois, "a1l" pode ser "all".
_ATE_A_CASA = re.compile(r"[(\[]*(?:(?:\d+\.+)?[♔-♟][a-h]?[1-8]?x?|\d+\.+(?:[a-h]x?)?)[a-h][1-8]")
_HASTES = frozenset("lI|!")
#: A altura do `!`, em alturas do algarismo da casa.
ALTURA_DO_SINAL = 0.8


def trocas(palavra: Sequence[int], char: Mapping[int, str], entry: Mapping[int, object]
           ) -> Dict[int, str]:
    """{gid: `!` ou `,`} das hastes que fecham o lance da palavra."""
    fim = _fim_do_lance(palavra, char)
    if not fim:
        return {}
    hastes = _hastes_que_fecham(palavra[fim:], char)
    casa = entry.get(palavra[fim - 1])
    lidas = {g: _sinal(entry.get(g), casa, char[g]) for g in hastes}
    return {g: sinal for g, sinal in lidas.items() if sinal != char[g]}


def _hastes_que_fecham(resto: Sequence[int], char: Mapping[int, str]) -> Sequence[int]:
    """As hastes do começo do resto da palavra; nenhuma, se depois delas vem letra ou número."""
    hastes = list(takewhile(lambda g: char[g] in _HASTES, resto))
    depois = "".join(char[g] for g in resto[len(hastes):])
    return [] if any(c.isalnum() for c in depois) else hastes


def _fim_do_lance(palavra: Sequence[int], char: Mapping[int, str]) -> int:
    """Quantos glifos da palavra fazem o lance até a casa; 0 sem lance."""
    texto = ""
    for k, g in enumerate(palavra, start=1):
        texto += char[g]
        if _ATE_A_CASA.fullmatch(texto):
            return k
    return 0


def _sinal(haste, casa, lido: str) -> str:
    """O que a haste é, pela caixa dela ao lado da do algarismo; o lido, se ela não diz."""
    if haste is None or casa is None:            # o glifo virtual, sem caixa
        return lido
    if haste.y1 > (casa.y1 + casa.y2) / 2:
        return ","
    return "!" if haste.y2 - haste.y1 >= ALTURA_DO_SINAL * (casa.y2 - casa.y1) else lido
