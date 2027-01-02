"""O número, a casa e a captura de peão colados que a rede não leu ("□." é "29."), cortados e
lidos em duas partes (CA-6.18).

A rede não tem classe para a maioria dos pares de algarismos e de casas; o box fica sem leitura, e
o dicionário, que completa as palavras (`letra_pela_palavra.completar_os_nao_lidos`), não ajuda
num número. Aqui decide só a rede: as duas metades precisam ser um par de notação, cada uma com
`CONFIANCA_DA_METADE`. Na prosa itálica de outros livros a letra sozinha também se parte em coisa
plausível ("a" lido "f7"), mas nunca com essa confiança.
"""
from __future__ import annotations

from typing import Collection

import numpy as np

from abbychess import procedencia
from abbychess.figurina_colada import Ver, cortes

#: A largura do par, em alturas do box: dois algarismos do negrito do Panchenko medem 1,35.
LARGURA_DO_PAR = (0.85, 1.6)
#: Onde o corte é procurado, em frações da largura.
CORTE_DO_PAR = (0.25, 0.75)
#: A probabilidade mínima de cada metade. Em sete livros, os pares errados iam até 0,87.
CONFIANCA_DA_METADE = 0.9

_ALGARISMOS, _COLUNAS, _LINHAS = "0123456789", "abcdefgh", "12345678"


def separar(cinza: np.ndarray, boxes: list, ver: Ver, fora: Collection[int] = ()) -> int:
    """Troca no lugar, em `boxes`, cada par sem leitura pelas duas metades lidas, e devolve
    quantos separou. `cinza`: a página. `fora`: os `id` dos boxes que ficam."""
    separados = 0
    for i in reversed(range(len(boxes))):
        if id(boxes[i]) in fora or not _pode_ser_par(boxes[i]):
            continue
        if metades := _as_metades(cinza, boxes[i], ver):
            boxes[i:i + 1] = metades
            separados += 1
    return separados


def _pode_ser_par(entry) -> bool:
    altura, largura = entry.y2 - entry.y1, entry.x2 - entry.x1
    return (not entry.char and not entry.angulo and not entry.negativo
            and LARGURA_DO_PAR[0] * altura < largura < LARGURA_DO_PAR[1] * altura)


def _as_metades(cinza: np.ndarray, entry, ver: Ver) -> list:
    """O corte que a rede lê com mais certeza, entre os que dão um par de notação; ou []."""
    largura = entry.x2 - entry.x1
    melhor, certeza = [], CONFIANCA_DA_METADE
    for metades in cortes(cinza, entry, [f * largura for f in CORTE_DO_PAR],
                          entry.y2 - entry.y1):
        vistas = [max(vista.items(), key=lambda par: par[1], default=("", 0.0))
                  for vista in ver(list(metades))]
        menor = min(p for _c, p in vistas)
        if menor >= certeza and _e_notacao(*(c for c, _p in vistas)):
            for metade, (char, p) in zip(metades, vistas):
                metade.char, metade.confidence, metade.source = char, float(p), "neural"
                procedencia.registrar(metade, procedencia.NENHUMA)
            melhor, certeza = list(metades), menor
    return melhor


def _e_notacao(a: str, b: str) -> bool:
    """Dois algarismos ("29."), a casa ("e5") ou as duas colunas da captura curta ("gh")."""
    if not (len(a) == len(b) == 1):
        return False
    return (a in _ALGARISMOS and b in _ALGARISMOS
            or a in _COLUNAS and (b in _LINHAS or b in _COLUNAS))
