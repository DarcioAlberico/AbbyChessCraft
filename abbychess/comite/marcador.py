"""KL-1 (SPEC-ocr-comite, §8.1): o glifo de xadrez sai antes do leitor de linha.

Antes de a linha ir ao leitor, as figurinas e os sinais que os votantes leram com verde viram um
**marcador único**, na imagem e no texto. O leitor de linha não vota nesses glifos: ele lê o
marcador como lê uma letra, e o comitê sabe o que está embaixo.

- `GLIFOS_DE_XADREZ`: as figurinas das duas cores e os sinais do Informator que estão no mapa de
  classes (`±`, `∞`, `□`, `★`...). Os sinais em ASCII (`!`, `?`, `+`, `=`) ficam de fora: são
  também da prosa.
- `MARCADOR`: o caractere do marcador no texto, um da área de uso privado do Unicode, que nenhum
  livro traz.
- `marcar`: apaga cada caixa com a cor do papel e desenha nela o marcador, dois blocos de tinta
  na diagonal (como `▚`), de altura fixa e largura da caixa. A mesma função marca a linha no
  treino e no app, sobre a imagem já na altura do leitor (`escalar` leva as caixas para lá).
- `marcar_texto`: o marcador no lugar dos caracteres dados.

Sem torch e sem Qt: só `numpy`.
"""

from __future__ import annotations

from typing import Iterable, List, Sequence, Tuple

import numpy as np

MARCADOR = "\ue000"
FIGURINAS = "♔♕♖♗♘♙♚♛♜♝♞♟"
SINAIS_DE_XADREZ = "±∓⩲⩱∞Δ△□■↑→⇄⇔⇗∟⊞⊥⌓○★☆✕✝⟪⟳⨀⨼⬄⮜⮞⯹⯺⯻⯼⯽🗸▼"
GLIFOS_DE_XADREZ = frozenset(FIGURINAS + SINAIS_DE_XADREZ)
#: A altura do marcador, em fração da altura da linha (20 px na altura 48 do leitor).
ALTURA_DO_MARCADOR = 0.42
#: A largura mínima, em fração da altura da linha (10 px na altura 48).
LARGURA_MINIMA = 0.21

Caixa = Tuple[int, int, int, int]


def de_xadrez(caractere: str) -> bool:
    return caractere in GLIFOS_DE_XADREZ


def posicoes_de_xadrez(texto: str) -> List[int]:
    return [i for i, c in enumerate(texto) if c in GLIFOS_DE_XADREZ]


def marcar_texto(texto: str, posicoes: Iterable[int]) -> str:
    letras = list(texto)
    for i in posicoes:
        letras[i] = MARCADOR
    return "".join(letras)


def escalar(caixas: Sequence[Caixa], de: Tuple[int, int], para: Tuple[int, int]) -> List[Caixa]:
    """As caixas `(x0, y0, x1, y1)` da imagem de forma `de` (altura, largura) na de forma `para`."""
    sy, sx = para[0] / de[0], para[1] / de[1]
    return [(int(np.floor(x0 * sx)), int(np.floor(y0 * sy)), int(np.ceil(x1 * sx)), int(np.ceil(y1 * sy)))
            for x0, y0, x1, y1 in caixas]


def tons(imagem: np.ndarray) -> Tuple[int, int]:
    """(papel, tinta) da linha: o percentil 90 e o 2 do cinza, com a tinta ao menos 80 abaixo."""
    papel = int(np.percentile(imagem, 90))
    tinta = int(min(np.percentile(imagem, 2), max(0, papel - 80)))
    return papel, tinta


def _desenho(caixa: Caixa, altura: int, largura: int) -> Tuple[int, int, int, int]:
    """O retângulo do marcador: largura da caixa (com mínimo), altura fixa, no centro dela."""
    x0, y0, x1, y1 = caixa
    alto = max(4, int(round(ALTURA_DO_MARCADOR * altura)))
    largo = max(x1 - x0, int(round(LARGURA_MINIMA * altura)))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    a = int(round(cx - largo / 2))
    b = int(round(cy - alto / 2))
    b = min(max(0, b), max(0, altura - alto))
    return max(0, a), b, min(largura, a + largo), min(altura, b + alto)


def marcar(imagem: np.ndarray, caixas: Sequence[Caixa]) -> np.ndarray:
    """A linha (cinza `uint8`) com cada caixa apagada e o marcador desenhado nela."""
    saida = np.array(imagem, dtype=np.uint8, copy=True)
    if not len(caixas):
        return saida
    altura, largura = saida.shape
    papel, tinta = tons(saida)
    for x0, y0, x1, y1 in caixas:
        saida[max(0, y0 - 1):min(altura, y1 + 1), max(0, x0 - 1):min(largura, x1 + 1)] = papel
    for caixa in caixas:
        a, b, c, d = _desenho(caixa, altura, largura)
        meio_x, meio_y = (a + c) // 2, (b + d) // 2
        saida[b:meio_y, a:meio_x] = tinta
        saida[meio_y:d, meio_x:c] = tinta
    return saida
