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

from abbychess.fios import apagar_fios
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


# ----------------------------------------------------------------------
# O que ninguém leu: o respingo sai, o traço curto é o hífen
# ----------------------------------------------------------------------

#: Em alturas do x da página. O respingo é um caco até este tamanho...
_CACO = 0.6
#: ... com pelo menos estes pontos (até `_PONTO` nos dois lados) a menos de uma altura dele. Em
#: volta do hífen há letras, e no máximo o pingo de um "i" e um ponto final.
_PONTO, _PONTOS_EM_VOLTA = 0.25, 6
#: O traço: (largura mínima, máxima, altura máxima, largura / altura, fração de tinta da caixa).
_TRACO = (0.3, 1.4, 0.35, 1.6, 0.6)
#: Até esta largura o traço é o hífen; a rede troca um pelo outro ("criss–cross").
_HIFEN = 0.8
_TRACOS = "-–—"
_MEDEM_O_X = frozenset("acemnorsuvwxz")


def resolver_os_nao_lidos(imagem: Image.Image, boxes: list, sugerir, marcados=()) -> list:
    """Os boxes sem os respingos da trama que ninguém leu, e com o hífen que a rede só leu
    abaixo do limiar.

    No *Chess Evolution 1* o retículo da borda dos quadros de partida deixava dezenas de caixas
    sem leitura por página, na fila de revisão e no texto; e "2-1", "criss-cross" saíam com um
    buraco no lugar do hífen (a rede o lê entre 0,6 e 0,8). `sugerir` é o palpite da rede
    (`LeitorDoLivro.sugerir`). Só o glifo sem leitura muda, e nunca um dos `marcados` à mão: o
    respingo lido como ponto fica, porque a mesma regra levava as reticências de um lance
    impresso perto do retículo (p. 1764)."""
    x = _altura_do_x(boxes)
    nao_lidos = _nao_lidos(boxes, marcados)
    if not x or not nao_lidos:
        return boxes
    cinza = np.asarray(imagem.convert("L"))
    respingos = {id(b) for b in nao_lidos if _e_respingo(cinza, b, x)}
    ficam = [b for b in boxes if id(b) not in respingos]
    for b in _nao_lidos(ficam, marcados):
        if _e_traco(cinza, b, x):
            _ler_o_traco(cinza, b, x, sugerir)
    return ficam


def _altura_do_x(boxes: list) -> float:
    """A mediana das letras sem haste nem perna; 0 sem nenhuma lida."""
    alturas = [b.y2 - b.y1 for b in boxes if b.char in _MEDEM_O_X]
    return float(np.median(alturas)) if alturas else 0.0


def _nao_lidos(boxes: list, marcados) -> list:
    """Os sem leitura, menos os `marcados` à mão e os claros sobre a tarja escura."""
    a_mao = {id(m) for m in marcados or ()}
    return [b for b in boxes if not (b.char or b.negativo or id(b) in a_mao)]


def _e_respingo(cinza: np.ndarray, b, x: float) -> bool:
    """O caco cercado de pontos: o retículo, e não um sinal da linha."""
    if max(b.x2 - b.x1, b.y2 - b.y1) > _CACO * x:
        return False
    folga = int(round(x))
    janela = cinza[max(0, b.y1 - folga):b.y2 + folga, max(0, b.x1 - folga):b.x2 + folga]
    _n, _r, medidas, _c = cv2.connectedComponentsWithStats(
        (janela < 128).astype(np.uint8), connectivity=8)
    lados = medidas[1:, [cv2.CC_STAT_WIDTH, cv2.CC_STAT_HEIGHT]].max(axis=1, initial=0)
    return int((lados <= _PONTO * x).sum()) >= _PONTOS_EM_VOLTA


def _e_traco(cinza: np.ndarray, b, x: float) -> bool:
    """A forma é a de um hífen ou travessão: largo, baixo e cheio de tinta."""
    minima, maxima, alto, razao, cheia = _TRACO
    largura, altura = b.x2 - b.x1, b.y2 - b.y1
    if not minima * x <= largura <= maxima * x or altura > min(alto * x, largura / razao):
        return False
    return float((cinza[b.y1:b.y2, b.x1:b.x2] < 128).mean()) >= cheia


def _ler_o_traco(cinza: np.ndarray, b, x: float, sugerir) -> None:
    """Dá ao box a leitura da rede, se ela também o acha um traço."""
    palpite = sugerir(cinza[b.y1:b.y2, b.x1:b.x2], x)
    if palpite is not None and palpite[0] in _TRACOS:
        b.char = "-" if b.x2 - b.x1 <= _HIFEN * x else palpite[0]
        b.confidence, b.source = float(palpite[1]), "neural"
