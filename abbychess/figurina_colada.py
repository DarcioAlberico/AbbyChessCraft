"""A peça colada à casa num box só ("♔f7"), separada pela forma na leitura da página (CA-6.16).

No negrito do *Panchenko* (PDF do ClearScan), a cruz do rei e a base do bispo encostam na letra
da coluna, e a segmentação deixa "♔f", "♔b6" ou "♗b" num box. A rede só tem seis classes de
peça com outro glifo ("♕f", "♕x", "♗x", "♗a", "♔e" e ".♗") e devolve a mais parecida com
confiança perto de 1: o rei virava dama ("♔b6" lido "♕f"), e "♗b7", "♗x7", lances plausíveis.

O box mais largo que uma peça, lido como peça ou sem leitura, é cortado onde há menos tinta, e a
rede lê as partes. O corte só vale quando a esquerda é uma peça e a direita é o que vem depois
dela num lance; senão o box fica como estava. O box que um padrão do livro leu também fica: é a
decisão de quem o ensinou. A releitura de um glifo já gravado não separa: só a da página.
"""
from __future__ import annotations

import copy
from typing import Callable, Collection, Dict, Iterator, List, Sequence

import numpy as np
from core.notacao import FIGURINAS

from abbychess import procedencia
from abbychess.figurina_larga import proporcao

#: Acima desta largura, em alturas do box, o corte é tentado. Em 29 páginas do Panchenko as peças
#: soltas medem até 1,1, e a colada mais estreita, 1,22 ("♘h6"); a "♕" do Suba chega a 1,26, e a
#: rede não a lê como peça e casa.
LARGURA_A_CORTAR = 1.15
#: Onde o corte que solta a peça é procurado, em alturas do box a partir da esquerda.
CORTE_DA_PECA = (0.85, 1.25)
#: E o que separa a letra do algarismo, em frações da largura dos dois.
CORTE_DA_CASA = (0.25, 0.75)
#: Até esta largura, em alturas do box, a direita é um glifo só; acima, a letra e o algarismo.
LARGURA_DE_UM_GLIFO = 0.72
#: Quantas colunas de menos tinta são tentadas, e a distância mínima entre elas, em alturas.
CORTES, DISTANCIA_DOS_CORTES = 4, 0.05
#: A probabilidade mínima da peça; e a do resto, que com a peça certa à esquerda pode ser
#: menor: a rede divide o "c" do negrito entre "c" e "C".
CONFIANCA_DA_PECA, CONFIANCA_DA_CASA = 0.7, 0.5
#: Abaixo disto o pixel é tinta.
TINTA = 128

_PECAS, _COLUNAS, _LINHAS = frozenset(FIGURINAS), frozenset("abcdefgh"), frozenset("12345678")
#: O glifo que vem logo depois da peça: a coluna ("♔f7"), a linha ("♖1a3") ou a captura.
_DEPOIS_DA_PECA = _COLUNAS | _LINHAS | {"x"}

#: O que a rede vê em cada recorte: `[BoxEntry]` → `[{caractere: probabilidade}]`.
Ver = Callable[[list], List[Dict[str, float]]]


def separar(cinza: np.ndarray, boxes: list, ver: Ver, fora: Collection[int] = ()) -> int:
    """Troca no lugar, em `boxes`, cada peça colada pelas partes lidas, e devolve quantas
    separou. `cinza`: a página. `fora`: os `id` dos boxes que ficam (os mantidos à mão)."""
    separadas = 0
    for i in reversed(range(len(boxes))):
        if id(boxes[i]) in fora or not _a_separar(boxes[i]):
            continue
        if partes := _as_partes(cinza, boxes[i], ver):
            boxes[i:i + 1] = partes
            separadas += 1
    return separadas


def _a_separar(entry) -> bool:
    return ((not entry.char or entry.char[0] in _PECAS) and entry.source != "livro"
            and not entry.angulo and not entry.negativo
            and proporcao(entry) > LARGURA_A_CORTAR)


def _as_partes(cinza: np.ndarray, entry, ver: Ver) -> list:
    """A divisão do box que a rede lê com mais certeza; [] se nenhuma é peça e casa."""
    melhor: list = []
    for partes in _divisoes(cinza, entry):
        if _ler(partes, ver) and (not melhor or _certeza(partes) > _certeza(melhor)):
            melhor = partes
    return melhor


def _divisoes(cinza: np.ndarray, entry) -> Iterator[list]:
    """As divisões a tentar: a peça e um glifo ou, com a direita larga, a peça, a letra e o
    algarismo."""
    altura = entry.y2 - entry.y1
    for peca, resto in _cortes(cinza, entry, [f * altura for f in CORTE_DA_PECA], altura):
        largura = resto.x2 - resto.x1
        if largura <= LARGURA_DE_UM_GLIFO * altura:
            yield [peca, resto]
            continue
        for letra, algarismo in _cortes(cinza, resto, [f * largura for f in CORTE_DA_CASA],
                                        altura):
            yield [copy.copy(peca), letra, algarismo]


def _cortes(cinza: np.ndarray, entry, faixa: Sequence[float], altura: int) -> Iterator[tuple]:
    """O box cortado em dois nas `CORTES` colunas de menos tinta da `faixa`, que é medida em
    pixels a partir da esquerda dele."""
    de, ate = entry.x1 + round(faixa[0]), min(entry.x2, entry.x1 + round(faixa[1]))
    tinta = (255 - cinza[entry.y1:entry.y2, de:ate].astype(int)).sum(axis=0)
    escolhidas: List[int] = []
    for x in (de + int(k) for k in np.argsort(tinta, kind="stable")):
        if all(abs(x - outra) >= DISTANCIA_DOS_CORTES * altura for outra in escolhidas):
            escolhidas.append(x)
        if len(escolhidas) == CORTES:
            break
    for x in escolhidas:
        partes = _justo(cinza, entry, entry.x1, x), _justo(cinza, entry, x, entry.x2)
        if None not in partes:
            yield partes


def _justo(cinza: np.ndarray, entry, x1: int, x2: int):
    """A cópia do box entre as duas colunas, justa na tinta; None sem tinta."""
    linhas, colunas = np.nonzero(cinza[entry.y1:entry.y2, x1:x2] < TINTA)
    if not len(linhas):
        return None
    parte = copy.copy(entry)
    parte.x1, parte.x2 = x1 + int(colunas.min()), x1 + int(colunas.max()) + 1
    parte.y1, parte.y2 = entry.y1 + int(linhas.min()), entry.y1 + int(linhas.max()) + 1
    return parte


def _ler(partes: list, ver: Ver) -> bool:
    """Põe em cada parte a leitura da rede; False se não é peça, casa e, se houver, linha."""
    aceitos = (_PECAS, _DEPOIS_DA_PECA) if len(partes) == 2 else (_PECAS, _COLUNAS, _LINHAS)
    for k, (parte, vista) in enumerate(zip(partes, ver(partes))):
        char = max(vista, key=vista.get, default="")
        piso = CONFIANCA_DA_CASA if k else CONFIANCA_DA_PECA
        if char not in aceitos[k] or vista[char] < piso:
            return False
        parte.char, parte.confidence, parte.source = char, float(vista[char]), "neural"
        procedencia.registrar(parte, procedencia.NENHUMA)
    return True


def _certeza(partes: list) -> float:
    return min(p.confidence for p in partes)
