"""A página sem a trama do painel cinza (o retículo do quadro de abertura de capítulo).

**A letra do painel era lida com os pontos.** No *Chess Evolution 1* o painel "Contents" é
uma nuvem de pontos pretos (o scan é de 1 bit: não há tom que separe o ponto da tinta). A
segmentação do core já os tira, mas o recorte de cada glifo saía da página original, com os
pontos em volta e entre as hastes, e a rede não respondia: "Two methods" saía "··· ···e··s".
Aqui a página é limpa antes de segmentar e de ler. O diagrama é lido da página original.

Medido em 22/12/2026 (docs/medidas/2026-12-22-painel-cinza.json).
"""

from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

from abbychess.pagina import apagar_fios
from core import preprocess
from core.services.box_service import BoxService

#: Dentro do painel, o componente com menos desta fração da escala de texto é miúdo: o pingo, o
#: hífen e o ponto, ou um respingo da trama. Ele só fica a até uma escala de um que não é.
MIUDO = 0.6
#: Os pontos a até esta distância um do outro são uma trama só, com a letra que está entre eles
#: (a haste do título do painel tem uns 12 px a 300 dpi).
VAO = 31


def sem_trama(imagem: Image.Image) -> Image.Image:
    """A página com a trama do painel pintada de papel; a mesma imagem, se não há painel.

    Só age na página com mais contornos que o teto do core, a que ele trata como trama
    (`BoxService.binaria_para_segmentacao`), e só onde estava a tinta que ele tirou."""
    cinza = np.asarray(imagem.convert("L"))
    if not _passa_do_teto(preprocess.binarize(cinza)):      # quase toda página para aqui
        return imagem
    sem_fios = np.asarray(apagar_fios(Image.fromarray(cinza)))
    crua = preprocess.binarize(sem_fios)
    if not _passa_do_teto(preprocess.remover_textura(sem_fios, crua)):
        return imagem
    tinta = BoxService.binaria_para_segmentacao(
        sem_fios, max_contornos=BoxService.MAX_CONTORNOS_DE_TEXTO)
    zona = cv2.morphologyEx(np.where(tinta > 0, 0, crua).astype(np.uint8), cv2.MORPH_CLOSE,
                            np.ones((VAO, VAO), np.uint8)) > 0
    tinta = _sem_respingos(tinta, zona, preprocess.escala_de_texto(tinta))
    limpa = cinza.copy()
    limpa[zona & (tinta == 0)] = 255
    saida = Image.fromarray(limpa)
    return saida if imagem.mode == "L" else saida.convert(imagem.mode)


def _passa_do_teto(binaria: np.ndarray) -> bool:
    contornos, _ = cv2.findContours(binaria, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    return len(contornos) > BoxService.MAX_CONTORNOS_DE_TEXTO


def _sem_respingos(tinta: np.ndarray, zona: np.ndarray, escala: int) -> np.ndarray:
    """A binária sem o miúdo da zona que está longe de tudo o que não é miúdo.

    A vizinhança é a da caixa: o que está dentro da moldura do tabuleiro fica."""
    total, rotulos, medidas, _c = cv2.connectedComponentsWithStats(tinta, connectivity=8)
    x, y, largura, altura = (medidas[:, k] for k in (
        cv2.CC_STAT_LEFT, cv2.CC_STAT_TOP, cv2.CC_STAT_WIDTH, cv2.CC_STAT_HEIGHT))
    miudo = altura < MIUDO * escala
    miudo[0] = True                                          # o fundo
    perto = np.zeros(tinta.shape, np.uint8)
    for i in np.nonzero(~miudo)[0]:
        perto[max(0, y[i] - escala):y[i] + altura[i] + escala,
              max(0, x[i] - escala):x[i] + largura[i] + escala] = 1
    vizinho = np.zeros(total, bool)
    vizinho[np.unique(rotulos[perto > 0])] = True
    na_zona = np.zeros(total, bool)
    na_zona[np.unique(rotulos[zona])] = True
    sai = miudo & na_zona & ~vizinho
    sai[0] = False
    return np.where(sai[rotulos], 0, tinta).astype(np.uint8)
