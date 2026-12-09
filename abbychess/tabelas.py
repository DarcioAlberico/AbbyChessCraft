"""A área de tabela (função `tabela`, §4.2): os glifos dela em linhas, células e palavras.

A área de tabela é lida como texto, mas não pela ordem de leitura da página: os vãos entre as
colunas de uma tabela parecem calhas, e a ordem de leitura a lia coluna a coluna ("1916 1917
1918… Primera Primera…"). Aqui a tabela é montada pela geometria dos glifos, sem a imagem (o
Documento é função pura dos boxes, §4.2):

- **Linhas**: os glifos de corpo (`CORPO_DA_LINHA` da altura típica ou mais) que se cobrem na
  altura formam uma linha; os pequenos (o "º", a chamada de nota "¹", o ponto) entram na linha
  que mais cobrem, ou na mais perto.
- **Colunas**: em cada linha, os glifos a menos de `VAO_DA_COLUNA` alturas uns dos outros
  formam trechos; o vão entre colunas é onde nenhum trecho de linha nenhuma passa (com a
  folga de `LINHAS_QUE_ATRAVESSAM` das linhas, que podem atravessar: um título que ocupa a
  largura toda).
- **Palavras**: dentro da célula, um vão de mais de `VAO_DA_PALAVRA` alturas.

As réguas da tabela impressa saem antes da segmentação (`pagina.apagar_reguas`): com elas,
a tabela inteira era um contorno só e nenhum glifo saía de dentro dela.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import chain
from statistics import median
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image

from core.notacao import palavras_da_pagina

from abbychess.layout import partir_depois_do_f, partir_nos_vaos

#: Um glifo com menos que isto da altura típica não abre nem estica uma linha (o "º", o "¹").
CORPO_DA_LINHA = 0.6
#: Um vão maior que isto, em alturas típicas, pode separar duas colunas.
VAO_DA_COLUNA = 1.0
#: Um vão maior que isto, em alturas típicas, separa duas palavras na célula.
VAO_DA_PALAVRA = 0.3
#: A fração das linhas que pode atravessar o vão de uma coluna sem desfazê-lo.
LINHAS_QUE_ATRAVESSAM = 0.15

#: linhas -> células -> palavras -> índices dos glifos (na lista dada).
Grade = List[List[List[List[int]]]]


def grade(caixas: Sequence) -> Grade:
    """As linhas da tabela, de cima para baixo, cada uma com as células (da esquerda para a
    direita, todas as linhas com o mesmo número delas; a vazia é `[]`) e cada célula com as
    palavras dela (os índices dos glifos de `caixas`, que têm `x1, y1, x2, y2`)."""
    if not caixas:
        return []
    tipica = max(1.0, median(c.y2 - c.y1 for c in caixas))
    linhas = _linhas(caixas, tipica)
    cortes = _cortes_das_colunas(caixas, linhas, tipica)
    return [_celulas(caixas, linha, cortes, tipica) for linha in linhas]


def _linhas(caixas: Sequence, tipica: float) -> List[List[int]]:
    """Os índices de cada linha, de cima para baixo: as do corpo, e os glifos pequenos na
    linha deles (`_linha_mais_perto`)."""
    corpo = [i for i, c in enumerate(caixas) if c.y2 - c.y1 >= CORPO_DA_LINHA * tipica]
    corpo = corpo or list(range(len(caixas)))
    faixas, linhas = _linhas_do_corpo(caixas, corpo)
    no_corpo = set(corpo)
    for i, c in enumerate(caixas):
        if i not in no_corpo:
            linhas[_linha_mais_perto(c, faixas)].append(i)
    ordem = sorted(range(len(linhas)), key=lambda k: faixas[k][0])
    return [linhas[k] for k in ordem]


def _linhas_do_corpo(caixas: Sequence, corpo: Sequence[int]) -> tuple:
    """As faixas ([topo, pé]) e os índices das linhas dos glifos de corpo: cada um entra na
    linha cuja faixa cobre o meio dele, ou cujo meio ele cobre, entre as três últimas."""
    faixas: List[List[float]] = []
    linhas: List[List[int]] = []
    for i in sorted(corpo, key=lambda i: (caixas[i].y1 + caixas[i].y2) / 2):
        c = caixas[i]
        k = _faixa_do_glifo(c, faixas)
        if k is None:
            faixas.append([c.y1, c.y2])
            linhas.append([i])
        else:
            faixas[k] = [min(faixas[k][0], c.y1), max(faixas[k][1], c.y2)]
            linhas[k].append(i)
    return faixas, linhas


def _faixa_do_glifo(c, faixas: Sequence[Sequence[float]]) -> Optional[int]:
    """A faixa, entre as três últimas, que cobre o meio do glifo ou cujo meio ele cobre."""
    meio = (c.y1 + c.y2) / 2
    return next((k for k in range(len(faixas) - 1, max(-1, len(faixas) - 4), -1)
                 if faixas[k][0] <= meio <= faixas[k][1]
                 or c.y1 <= (faixas[k][0] + faixas[k][1]) / 2 <= c.y2), None)


def _linha_mais_perto(c, faixas: Sequence[Sequence[float]]) -> int:
    """A linha que o glifo pequeno mais cobre na altura; sem nenhuma, a do meio mais perto."""
    def cobre(k: int) -> float:
        return min(c.y2, faixas[k][1]) - max(c.y1, faixas[k][0])

    melhor = max(range(len(faixas)), key=cobre)
    if cobre(melhor) > 0:
        return melhor
    meio = (c.y1 + c.y2) / 2
    return min(range(len(faixas)), key=lambda k: abs(meio - (faixas[k][0] + faixas[k][1]) / 2))


def _trechos(caixas: Sequence, indices: Sequence[int], vao: float) -> List[List[float]]:
    """Os trechos [x1, x2] da linha: os glifos a até `vao` px uns dos outros juntos."""
    trechos: List[List[float]] = []
    for i in sorted(indices, key=lambda i: caixas[i].x1):
        c = caixas[i]
        if trechos and c.x1 - trechos[-1][1] <= vao:
            trechos[-1][1] = max(trechos[-1][1], c.x2)
        else:
            trechos.append([c.x1, c.x2])
    return trechos


def _cortes_das_colunas(caixas: Sequence, linhas: Sequence[Sequence[int]],
                        tipica: float) -> List[float]:
    """O x de cada divisa entre colunas, da esquerda para a direita: o meio de cada vão que
    as linhas (menos as que atravessam, `LINHAS_QUE_ATRAVESSAM`) deixam livre."""
    x0, cobertura = _cobertura(caixas, linhas, tipica)
    folga = int(LINHAS_QUE_ATRAVESSAM * len(linhas)) if len(linhas) >= 5 else 0
    return [x0 + _meio_do_mais_livre(cobertura, inicio, fim)
            for inicio, fim in _vaos(cobertura, folga)
            if fim - inicio >= VAO_DA_COLUNA * tipica]


def _cobertura(caixas: Sequence, linhas: Sequence[Sequence[int]], tipica: float) -> tuple:
    """(o x da esquerda, quantas linhas têm um trecho em cada x dali em diante)."""
    x0 = min(c.x1 for c in caixas)
    cobertura = [0] * (int(max(c.x2 for c in caixas) - x0) + 1)
    for linha in linhas:
        for a, z in _trechos(caixas, linha, VAO_DA_COLUNA * tipica):
            for x in range(int(a - x0), int(z - x0) + 1):
                cobertura[x] += 1
    return x0, cobertura


def _vaos(cobertura: Sequence[int], folga: int) -> List[Tuple[int, int]]:
    """Os trechos [início, fim) com cobertura até `folga`, sem os das pontas (fora da
    tabela)."""
    vaos, inicio = [], None
    for x, n in enumerate(list(cobertura) + [folga + 1]):
        if n <= folga and inicio is None:
            inicio = x
        elif n > folga and inicio is not None:
            if 0 < inicio and x < len(cobertura):
                vaos.append((inicio, x))
            inicio = None
    return vaos


def _meio_do_mais_livre(cobertura: Sequence[int], inicio: int, fim: int) -> float:
    """O meio do trecho mais longo de `cobertura[inicio:fim]` com a menor cobertura: no vão que
    uma linha atravessa ("Federación Argentina" passa da régua), o corte fica onde ninguém
    passa, e não no meio do "a"."""
    menor = min(cobertura[inicio:fim])
    melhor, atual = (inicio, inicio), None
    for x in range(inicio, fim + 1):
        if x < fim and cobertura[x] == menor:
            atual = x if atual is None else atual
        elif atual is not None:
            if x - atual > melhor[1] - melhor[0]:
                melhor = (atual, x)
            atual = None
    return (melhor[0] + melhor[1]) / 2


def _celulas(caixas: Sequence, linha: Sequence[int], cortes: Sequence[float],
             tipica: float) -> List[List[List[int]]]:
    """As células da linha (uma por coluna), cada uma com as palavras dela."""
    celulas: List[List[int]] = [[] for _ in range(len(cortes) + 1)]
    for i in linha:
        c = caixas[i]
        meio = (c.x1 + c.x2) / 2
        celulas[sum(1 for x in cortes if meio > x)].append(i)
    return [_palavras(caixas, celula, tipica) for celula in celulas]


def _palavras(caixas: Sequence, indices: Sequence[int], tipica: float) -> List[List[int]]:
    """As palavras da célula: as do core (`palavras_da_pagina`, que remonta os números: "1916"
    tem vãos de palavra entre os algarismos largos) quando os glifos são `BoxEntry`; senão,
    os glifos da esquerda para a direita, partidos nos vãos de mais de `VAO_DA_PALAVRA`
    alturas."""
    if indices and all(hasattr(caixas[i], "char") for i in indices):
        pelo_core = _palavras_do_core(caixas, indices)
        if pelo_core is not None:
            return pelo_core
    return _palavras_pelo_vao(caixas, indices, tipica)


def _palavras_do_core(caixas: Sequence, indices: Sequence[int]):
    """As palavras da célula pelo core e pelos acertos do Documento (`layout`), em ordem;
    None se elas não cobrem os glifos todos, cada um uma vez."""
    ordem = sorted(indices, key=lambda i: caixas[i].x1)
    celula = [caixas[i] for i in ordem]
    linhas = partir_nos_vaos(partir_depois_do_f(palavras_da_pagina(celula, None), celula), celula)
    palavras = [[ordem[s.indice] for s in p.simbolos] for linha in linhas for p in linha
                if p.simbolos]
    if sorted(chain.from_iterable(palavras)) != sorted(indices):
        return None
    return sorted(palavras, key=lambda p: min(caixas[i].x1 for i in p))


def _palavras_pelo_vao(caixas: Sequence, indices: Sequence[int], tipica: float) -> List[List[int]]:
    """Os glifos da esquerda para a direita, partidos nos vãos de mais de `VAO_DA_PALAVRA`
    alturas."""
    palavras: List[List[int]] = []
    direita = None
    for i in sorted(indices, key=lambda i: caixas[i].x1):
        c = caixas[i]
        if palavras and c.x1 - direita <= VAO_DA_PALAVRA * tipica:
            palavras[-1].append(i)
            direita = max(direita, c.x2)
        else:
            palavras.append([i])
            direita = c.x2
    return palavras


# ----------------------------------------------------------------------
# As réguas, antes de segmentar
# ----------------------------------------------------------------------

#: A régua de tabela: um traço reto de ao menos esta fração da largura (deitada) ou da altura
#: (de pé) da área de tabela, e nunca menos que `REGUA_MINIMA` px (a haste de uma letra).
REGUA_DEITADA, REGUA_DE_PE, REGUA_MINIMA = 1 / 8, 1 / 12, 60


def apagar_reguas(imagem: Image.Image, caixas: Sequence[Tuple[int, int, int, int]]
                  ) -> Image.Image:
    """A página com as réguas das áreas de tabela (`caixas`) pintadas de papel: os traços
    retos, deitados ou de pé, longos demais para ser letra (`REGUA_DEITADA`, `REGUA_DE_PE`).

    **A tabela com réguas não tinha glifo nenhum.** Na p. 5 do *Tratado* do Grau (a campanha
    do autor, 4 colunas e 24 linhas com grade), a grade é um componente de tinta só, que
    engole o que está dentro dela: a área de tabela lida como texto dava 0 boxes. Sem as
    réguas, saem as 24 linhas. Fora das áreas de tabela nada muda; sem área, a mesma imagem."""
    if not caixas:
        return imagem
    cinza = np.asarray(imagem.convert("L")).copy()
    for x1, y1, x2, y2 in caixas:
        recorte = cinza[max(0, y1):y2, max(0, x1):x2]
        if recorte.size == 0:
            continue
        altura, largura = recorte.shape
        tinta = (recorte < 128).astype(np.uint8) * 255
        deitadas = cv2.morphologyEx(tinta, cv2.MORPH_OPEN, cv2.getStructuringElement(
            cv2.MORPH_RECT, (max(REGUA_MINIMA, int(largura * REGUA_DEITADA)), 1)))
        de_pe = cv2.morphologyEx(tinta, cv2.MORPH_OPEN, cv2.getStructuringElement(
            cv2.MORPH_RECT, (1, max(REGUA_MINIMA, int(altura * REGUA_DE_PE)))))
        reguas = cv2.dilate(cv2.bitwise_or(deitadas, de_pe), np.ones((3, 3), np.uint8))
        recorte[reguas > 0] = 255
    limpa = Image.fromarray(cinza)
    return limpa if imagem.mode == "L" else limpa.convert(imagem.mode)


# ----------------------------------------------------------------------
# A exportação
# ----------------------------------------------------------------------

@dataclass
class TabelaDaArea:
    """Uma área de tabela para a exportação: o texto de cada célula, fila a fila (todas com
    o mesmo número de células), a caixa da área e a ordem dela."""

    filas: List[List[str]]
    caixa: Tuple[int, int, int, int]
    ordem: Optional[int] = None


def tabelas_do_documento(documento, zonas, normal) -> List[TabelaDaArea]:
    """As tabelas do Documento da página (`texto.montar`, com as decisões do usuário): o
    texto de cada célula (`normal`izado), a caixa e a ordem da área."""
    areas = {z.id: z for z in zonas if z.funcao == "tabela"}
    return [TabelaDaArea(_filas(bloco, documento.chars, normal), areas[bloco.zona_id].caixa,
                         areas[bloco.zona_id].ordem)
            for bloco in documento.blocos if bloco.funcao == "tabela" and bloco.zona_id in areas]


def _filas(bloco, chars: Dict[int, str], normal) -> List[List[str]]:
    """As filas do bloco de tabela, cada célula com as palavras dela separadas por espaço; a
    coluna sem palavra é a célula vazia."""
    colunas = 1 + max((c for linha in bloco.linhas for c in linha.celulas), default=0)
    filas = []
    for linha in bloco.linhas:
        fila: List[List[str]] = [[] for _ in range(colunas)]
        for n, palavra in enumerate(linha.palavras):
            coluna = linha.celulas[n] if linha.celulas else 0
            fila[coluna].append("".join(normal(chars.get(g, "")) for g in palavra.gids))
        filas.append([" ".join(celula) for celula in fila])
    return filas


def filas_retangulares(tabela) -> List[List[str]]:
    """As filas da `core.pagina.Tabela` com o mesmo número de células (o da maior), as curtas
    completadas com vazio; nenhuma, na tabela sem célula."""
    colunas = max((len(fila) for fila in tabela.linhas), default=0)
    return [list(fila) + [""] * (colunas - len(fila)) for fila in tabela.linhas] if colunas else []
