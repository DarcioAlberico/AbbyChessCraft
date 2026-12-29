"""Os fios soltos da página, apagados antes de segmentar: o traço embaixo do cabeçalho corrido e
o risco que o scan deixa na borda. Sem Qt."""

from __future__ import annotations

import numpy as np
from PIL import Image

#: O fio horizontal: ao menos esta fração da largura da página, no máximo esta da altura, e com
#: a tinta enchendo ao menos esta fração da caixa dele.
FIO_LARGURA, FIO_ALTURA, FIO_CHEIO = 0.25, 0.012, 0.6
#: O risco da borda, vertical: ao menos esta fração da altura da página, no máximo esta da
#: largura, e a no máximo esta da borda esquerda ou da direita.
RISCO_ALTURA, RISCO_LARGURA, RISCO_NA_BORDA = 0.5, 0.012, 0.02


def apagar_fios(cinza: Image.Image) -> Image.Image:
    """A página em tons de cinza sem os fios horizontais soltos (o traço embaixo do cabeçalho
    corrido, o de cima do rodapé) nem o risco vertical da borda.

    **O fio levava o cabeçalho junto.** No *Chess School 1* do Mirkovic o cabeçalho corrido
    fica de 4 a 11 px acima de um fio da largura do texto: "CHESS SCHOOL" (p. 18) saía sem
    box nenhum, e o da p. 89 em dez pedaços lidos como "bi i i h i h ifi ♘", no meio do texto.
    Sem o fio, saem os 11 e os 36 glifos, e os tabuleiros são os mesmos.

    O fio é um componente de tinta sozinho, longo (`FIO_LARGURA`), fino (`FIO_ALTURA`) e
    cheio (`FIO_CHEIO`). A moldura do tabuleiro tem os lados no mesmo componente e não é
    fio; o sublinhado encostado nas letras também não (as letras esvaziam a caixa).

    **O risco da borda partia o parágrafo.** No Suba (*The Hedgehog*) ele tem a altura da página,
    era lido como "|" e entrava na primeira linha da coluna da direita, com o topo em zero. Longe
    da borda o traço vertical fica: pode ser a régua de uma tabela."""
    import cv2

    matriz = np.asarray(cinza)
    altura, largura = matriz.shape[:2]
    tinta = (matriz < 128).astype(np.uint8)
    _total, rotulos, medidas, _c = cv2.connectedComponentsWithStats(tinta, connectivity=8)
    esquerdas, larguras, alturas, areas = (medidas[:, k] for k in (
        cv2.CC_STAT_LEFT, cv2.CC_STAT_WIDTH, cv2.CC_STAT_HEIGHT, cv2.CC_STAT_AREA))
    fio = (larguras >= FIO_LARGURA * largura) & (alturas <= FIO_ALTURA * altura)
    na_borda = ((esquerdas <= RISCO_NA_BORDA * largura)
                | (esquerdas + larguras >= (1 - RISCO_NA_BORDA) * largura))
    risco = (alturas >= RISCO_ALTURA * altura) & (larguras <= RISCO_LARGURA * largura) & na_borda
    fios = np.nonzero((fio | risco) & (areas >= FIO_CHEIO * larguras * alturas))[0]
    fios = fios[fios != 0]                               # o fundo
    if not len(fios):
        return cinza
    limpa = matriz.copy()
    limpa[np.isin(rotulos, fios)] = 255
    return Image.fromarray(limpa)
