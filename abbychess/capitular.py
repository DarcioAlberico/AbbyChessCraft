"""A capitular: a letra enorme que abre o capítulo e ocupa várias linhas, com o texto ao lado
(o "T" de "The complex defence", Suba, *The Hedgehog*, p. 9).

Ela se perdia em dois lugares. Na segmentação, o core a descarta por ser alta demais
(`devolver` a põe de volta, e `sem_as_figuras` tira, depois da leitura, o desenho que só
parecia uma). Na montagem das linhas, a altura dela a deixava longe da palavra de que é a
primeira letra (`na_primeira_linha`). Sem Qt.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from functools import lru_cache
from typing import Dict, List, Sequence, Tuple

import numpy as np

from core.box_model import BoxEntry

from abbychess.lexicos import carregar_lexico

Caixa = Tuple[int, int, int, int]

#: A altura da capitular, em alturas de letra alta: de duas linhas (~2,4) a dez.
MENOR_ALTURA, MAIOR_ALTURA = 2.0, 14.0
#: Daqui para cima ela tem três linhas ou mais (~3,9). Abaixo, pode ser o par de letras de duas
#: linhas que se tocam no começo delas (Suba, p. 91: 2,1 a 2,4), que o core parte com razão. A
#: capitular de duas é mais larga que o par (Gufeld, *Leonid Stein*, p. 8: 2,7 por 2,2).
TRES_LINHAS = 2.8
DUAS_LINHAS, LARGURA_DE_DUAS = 2.4, 1.9
#: A letra alta é este percentil das alturas (`layout.PERCENTIL_DA_LETRA_ALTA`).
PERCENTIL_DA_LETRA_ALTA = 80
#: A letra comum ao lado dela: até esta altura; menos que a outra é ponto ou poeira.
LETRA_COMUM, MENOR_LETRA = 1.5, 0.4
#: As linhas ao lado começam a no máximo isto dela, e a primeira tem o topo no dela.
VAO_ATE_O_TEXTO, DESVIO_DO_TOPO = 2.5, 0.9
#: Quantas linhas, ao menos, ficam ao lado: com uma só, é um título de letras grandes.
LINHAS_AO_LADO = 2
#: A largura dela sobre a altura: mais fina é fio ou chave; mais larga, figura.
MAIS_FINA, MAIS_LARGA = 0.2, 1.6
#: Quanto da tinta de um box é da capitular para ele ser um pedaço dela.
PEDACO_DELA = 0.6
#: As letras que são também uma palavra ("A game", "O livro", "E", "Y", "I").
PALAVRAS_DE_UMA_LETRA = frozenset("AEIOYÀÉÓ" "АВИКОСУЯ")
#: O branco que separa a palavra dela da seguinte, em alturas de letra alta.
ESPACO = 1.0
#: Os idiomas do léxico que decide entre "As" e "A s": a montagem não sabe o do livro.
IDIOMAS = ("en", "pt")
IDIOMAS_DO_CIRILICO = ("ru",)


@dataclass(frozen=True)
class Capitular:
    """O índice do box dela, os da primeira linha ao lado, da esquerda para a direita, e se o
    tamanho dela já diz que não são letras coladas (`TRES_LINHAS`)."""

    indice: int
    primeira_linha: Tuple[int, ...]
    grande: bool


def achar(boxes: Sequence[BoxEntry]) -> List[Capitular]:
    """As capitulares entre os `boxes`, só pela forma: altas, sem nada encostado à esquerda e com
    duas linhas ou mais de texto comum começando logo à direita, a primeira no topo delas."""
    if len(boxes) < 5:
        return []
    caixas = np.array([(b.x1, b.y1, b.x2, b.y2) for b in boxes], dtype=float)
    alturas = caixas[:, 3] - caixas[:, 1]
    alta = float(np.percentile(alturas, PERCENTIL_DA_LETRA_ALTA))
    candidatas = np.flatnonzero((alturas >= MENOR_ALTURA * alta) & (alturas <= MAIOR_ALTURA * alta))
    achadas = []
    for k in candidatas:
        if not _pode_ser_letra(boxes[k]):
            continue
        linha = _primeira_linha(caixas, alturas, int(k), alta)
        if linha:
            achadas.append(Capitular(int(k), tuple(linha),
                                     _e_grande(caixas[k] / alta)))
    return achadas


def _e_grande(caixa: np.ndarray) -> bool:
    """A `caixa`, em alturas de letra alta, não é a de duas letras coladas de duas linhas."""
    largura, altura = caixa[2] - caixa[0], caixa[3] - caixa[1]
    return bool(altura >= TRES_LINHAS or (altura >= DUAS_LINHAS and largura >= LARGURA_DE_DUAS))


def _pode_ser_letra(box: BoxEntry) -> bool:
    proporcao = (box.x2 - box.x1) / max(1, box.y2 - box.y1)
    return MAIS_FINA <= proporcao <= MAIS_LARGA and (not box.char or box.char.isalpha())


def _primeira_linha(caixas: np.ndarray, alturas: np.ndarray, k: int, alta: float) -> List[int]:
    """Os boxes da primeira linha ao lado de `k`, se ele tem a forma de capitular; senão, []."""
    x1, y1, x2, y2 = caixas[k]
    meios = (caixas[:, 1] + caixas[:, 3]) / 2
    comuns = (alturas >= MENOR_LETRA * alta) & (alturas <= LETRA_COMUM * alta)
    na_altura = comuns & (meios > y1) & (meios < y2)
    a_esquerda = na_altura & (caixas[:, 0] < x1) & (caixas[:, 2] > x1 - alta)
    if a_esquerda.any():
        return []
    a_direita = np.flatnonzero(na_altura & ((caixas[:, 0] + caixas[:, 2]) / 2 > x2))
    linhas = [ln for ln in _em_linhas(a_direita, meios, alta)
              if min(caixas[i, 0] for i in ln) - x2 <= VAO_ATE_O_TEXTO * alta]
    if len(linhas) < LINHAS_AO_LADO:
        return []
    primeira = linhas[0]
    if abs(min(caixas[i, 1] for i in primeira) - y1) > DESVIO_DO_TOPO * alta:
        return []
    return sorted(primeira, key=lambda i: caixas[i, 0])


def _em_linhas(indices: Sequence[int], meios: np.ndarray, alta: float) -> List[List[int]]:
    """Os `indices` em linhas, de cima para baixo: o meio que desce mais de meia letra abre outra."""
    linhas: List[List[int]] = []
    ultimo = 0.0
    for i in sorted(indices, key=lambda i: meios[i]):
        if not linhas or meios[i] - ultimo > 0.5 * alta:
            linhas.append([])
        linhas[-1].append(int(i))
        ultimo = meios[i]
    return linhas


# ------------------------------------------------------------------ na segmentação

def devolver(boxes: List[BoxEntry], binaria: np.ndarray, tabuleiros: Sequence[Caixa] = ()
             ) -> List[BoxEntry]:
    """Os `boxes` com as capitulares que a segmentação descartou, ou partiu em pedaços. Cada uma
    é um componente de tinta inteiro, fora dos `tabuleiros`, com a forma que `achar` pede; a que
    pode ser letras coladas (`_e_grande`), só se nenhum pedaço dela tem box."""
    if len(boxes) < 5 or binaria is None:
        return boxes
    alta = float(np.percentile([b.y2 - b.y1 for b in boxes], PERCENTIL_DA_LETRA_ALTA))
    rotulos, manchas = _manchas_altas(binaria, alta)
    saida = list(boxes)
    for rotulo, nova in manchas:
        if not _toca(tabuleiros, nova):
            saida = _com_a_capitular(saida, nova, rotulos, rotulo)
    return saida


def _com_a_capitular(boxes: List[BoxEntry], nova: BoxEntry, rotulos: np.ndarray, rotulo: int
                     ) -> List[BoxEntry]:
    """Os `boxes` com a `nova` no lugar dos pedaços dela, se ela é uma capitular; senão, eles
    mesmos."""
    outros = [b for b in boxes if not _e_pedaco(b, nova, rotulos, rotulo)]
    inteira = len(outros) == len(boxes)
    com_ela = outros + [nova]
    e_capitular = any(c.indice == len(outros) and (c.grande or inteira) for c in achar(com_ela))
    return com_ela if e_capitular else boxes


def _manchas_altas(binaria: np.ndarray, alta: float) -> Tuple[np.ndarray, List[Tuple[int, BoxEntry]]]:
    """Os rótulos dos componentes de tinta e, dos que têm altura de capitular, `(rótulo, box)`."""
    import cv2

    _total, rotulos, medidas, _c = cv2.connectedComponentsWithStats(
        (binaria > 0).astype(np.uint8), connectivity=8)
    alturas = medidas[:, cv2.CC_STAT_HEIGHT]
    altos = np.flatnonzero((alturas >= MENOR_ALTURA * alta) & (alturas <= MAIOR_ALTURA * alta))
    manchas = []
    for rotulo in altos[altos != 0]:                     # o 0 é o fundo
        x, y, w, h = (int(v) for v in medidas[rotulo][:4])
        manchas.append((int(rotulo), BoxEntry("", x, y, x + w, y + h)))
    return rotulos, manchas


def _toca(caixas: Sequence[Caixa], box: BoxEntry) -> bool:
    return any(c[0] < box.x2 and box.x1 < c[2] and c[1] < box.y2 and box.y1 < c[3] for c in caixas)


def _e_pedaco(box: BoxEntry, nova: BoxEntry, rotulos: np.ndarray, rotulo: int) -> bool:
    """O box está dentro da `nova` e a tinta dele é quase toda dela."""
    if not (nova.x1 <= (box.x1 + box.x2) / 2 <= nova.x2 and nova.y1 <= (box.y1 + box.y2) / 2 <= nova.y2):
        return False
    recorte = rotulos[box.y1:box.y2, box.x1:box.x2]
    return bool((recorte == rotulo).sum() >= PEDACO_DELA * max(1, (recorte > 0).sum()))


def sem_as_figuras(boxes: List[BoxEntry]) -> List[BoxEntry]:
    """Os `boxes` lidos, sem o desenho que só tinha a forma de capitular. A que ninguém leu (a
    letra ornada) fica, para a revisão, se a linha ao lado começa por minúscula: falta a letra
    que a abre."""
    fora = {c.indice for c in achar(boxes)
            if c.grande and not boxes[c.indice].char
            and not boxes[c.primeira_linha[0]].char[:1].islower()}
    return [b for k, b in enumerate(boxes) if k not in fora] if fora else boxes


# ------------------------------------------------------------------ na montagem das linhas

def na_primeira_linha(trecho: Sequence[BoxEntry]) -> Dict[int, BoxEntry]:
    """`id` da capitular -> a cópia dela do tamanho de uma letra da primeira linha, encostada na
    palavra de que ela é a inicial, ou a um espaço dela. O box da página não muda."""
    trocadas = {}
    for capitular in achar(trecho):
        letra = trecho[capitular.indice]
        if not letra.char:
            continue
        linha = [trecho[i] for i in capitular.primeira_linha]
        topo, pe = min(b.y1 for b in linha), max(b.y2 for b in linha)
        altura = max(b.y2 - b.y1 for b in linha)
        vao = int(ESPACO * altura) if _e_palavra_sozinha(letra.char, _palavra(linha)) else 1
        copia = copy.copy(letra)
        copia.x2 = linha[0].x1 - vao
        copia.x1, copia.y1, copia.y2 = copia.x2 - max(1, altura // 2), topo, min(pe, topo + altura)
        trocadas[id(letra)] = copia
    return trocadas


def _palavra(linha: Sequence[BoxEntry]) -> str:
    """A primeira palavra da linha, pelos vãos entre as letras."""
    larguras = sorted(b.x2 - b.x1 for b in linha)
    vao = 0.45 * larguras[len(larguras) // 2]
    texto = linha[0].char
    for a, b in zip(linha, linha[1:]):
        if b.x1 - a.x2 > vao:
            break
        texto += b.char
    return "".join(c for c in texto if c.isalpha())


def _e_palavra_sozinha(letra: str, resto: str) -> bool:
    """A capitular é uma palavra ("A" de "A game") e não a inicial da seguinte ("As", "After").
    O léxico decide: ganha a palavra inteira que existe quando o resto não existe; depois, o
    resto que existe quando a inteira não; na dúvida, é a inicial."""
    if letra.upper() not in PALAVRAS_DE_UMA_LETRA:
        return False
    if len(resto) < 2:
        return False
    juizos = [(lexico.conhece((letra + resto).lower()), lexico.conhece(resto.lower()))
              for lexico in _lexicos(IDIOMAS if letra < "Ѐ" else IDIOMAS_DO_CIRILICO)]
    return (True, False) not in juizos and (False, True) in juizos


@lru_cache(maxsize=2)
def _lexicos(idiomas: tuple) -> tuple:
    """Os léxicos dos `idiomas`, carregados na primeira capitular que pode ser palavra."""
    return tuple(carregar_lexico(idioma) for idioma in idiomas)
