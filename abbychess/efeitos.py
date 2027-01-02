"""O negrito e o itálico dos glifos da página (§9.3): a espessura do traço, a régua do
negrito por palavra, a inclinação do itálico pela projeção, e o filtro do efeito na leitura.

Sem interface, como a `pagina`, de onde vêm a página em tons de cinza (`cinza`), o recorte
em pé (`recorte`) e a leitura no box (`por_leitura`).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from math import isnan
from statistics import median
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image

from core import preprocess, proporcao, vertical
from core.box_model import BoxEntry
from core.notacao import parece_lance

from abbychess import procedencia
from abbychess.layout import OrdemDeLeitura, largura_mediana
from abbychess.leitor import LeitorDoLivro
from abbychess.pagina import cinza, por_leitura, recorte


def espessura_do_traco(recorte: np.ndarray) -> Optional[float]:
    """A meia largura do traço do glifo em alturas da tinta, como `core.negrito.espessura`,
    mas pela massa da tinta em tons de cinza: `massa ÷ perímetro`, e não pela transformada de
    distância da tinta binarizada. ``None`` se o recorte não tem o que medir.

    **O traço do corpo de texto tem uns 2 px a 300 dpi**, e a medida binária anda de pixel em
    pixel: o mesmo "t" redondo media 1,00 numa ocorrência e 1,18 na outra, conforme a fase do
    traço na grade. A massa em tons de cinza guarda a fração do pixel da borda. Medido no Odds
    & Ends (`ferramentas/medir_efeitos.py`, o negrito pela camada, com o negrito falso do
    ChessBase; as páginas de validação), a régua da página acha 84% das palavras em negrito na
    página limpa (79% com a medida do core) e 64% na escaneada (40%), e os falsos da limpa
    caem de 1,4% para 0,4%; com a régua do livro (`regua_do_negrito`), 99% e 91%.

    O fundo e a tinta são os do próprio recorte (os quantis 90 e 10), e a massa só conta perto
    da tinta: o ruído do papel não engorda o traço."""
    import cv2

    from core import negrito

    if recorte.size == 0:
        return None
    tinta = preprocess.binarize(recorte, "otsu")
    ys, _xs = np.nonzero(tinta)
    if len(ys) < negrito.MINIMO_DE_TINTA or len(ys) == tinta.size:
        return None
    tons = recorte.astype(np.float32)
    fundo = _quantil_dos_tons(recorte, 0.90)
    escuro = _quantil_dos_tons(recorte[tinta > 0], 0.10)
    if fundo - escuro < CONTRASTE_MINIMO_DO_TRACO:
        return None
    perto = cv2.dilate(tinta, np.ones((3, 3), np.uint8)) > 0
    massa = float(np.clip((fundo - tons[perto]) / (fundo - escuro), 0.0, 1.0).sum())
    contornos, _ = cv2.findContours(tinta, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    perimetro = sum(cv2.arcLength(c, True) for c in contornos)
    if perimetro <= 0:
        return None
    altura = int(ys.max() - ys.min()) + 1
    # Num traço de largura w e comprimento L, a massa é wL e o perímetro, 2L: massa ÷
    # perímetro é a meia largura, a mesma grandeza da medida do core.
    return massa / perimetro / altura


#: A diferença de tom entre o papel e a tinta abaixo da qual o recorte não tem traço que se
#: meça (um borrão, um pedaço de fundo).
CONTRASTE_MINIMO_DO_TRACO = 30


def _quantil_dos_tons(tons: np.ndarray, q: float) -> float:
    """O quantil `q` de tons de 0 a 255, pelo histograma: o `np.percentile` ordena o recorte
    e custava 250 ms por página (duas vezes por glifo)."""
    acumulado = np.cumsum(np.bincount(np.asarray(tons, np.uint8).ravel(), minlength=256))
    return float(np.searchsorted(acumulado, q * (acumulado[-1] - 1), side="right"))


@dataclass
class Efeitos:
    """O negrito e o itálico de cada glifo de uma página (`medir_efeitos`), e a régua do
    negrito dela (`regua_do_negrito.regua_da_pagina`), que vai ao resumo do livro."""

    negritos: List[Optional[bool]]
    italicos: List[Optional[bool]]
    regua: dict


def medir_efeitos(imagem: Image.Image, boxes: Sequence[BoxEntry],
                  regua_do_livro: Optional[dict] = None) -> Efeitos:
    """O negrito e o itálico de cada glifo, medidos por palavra.

    ``None`` quando a palavra não basta para uma decisão, ``False``/``True`` quando o efeito
    é conhecido. O negrito é a régua do core sobre a espessura em tons de cinza
    (`decidir_negritos`), com a régua das outras páginas do livro quando ela é dada; o
    itálico, a inclinação das bordas das letras (`_italicos`), porque o core não tem régua do
    itálico."""
    from abbychess import regua_do_negrito as rn

    if not boxes:
        return Efeitos([], [], {})
    # A página em tons de cinza uma vez: convertê-la a cada glifo dobrava o tempo do lote.
    pagina = cinza(imagem)
    linhas = linhas_de_palavras(boxes)
    palavras = [palavra for linha in linhas for palavra in linha]
    medidas = espessuras_da_pagina(pagina, boxes)
    regua = rn.regua_da_pagina([box.char for box in boxes], medidas)
    italicos = _italicos(pagina, boxes, palavras)
    return Efeitos(decidir_negritos(boxes, palavras_do_negrito(linhas), medidas, regua,
                                    regua_do_livro, italicos),
                   italicos, regua)


def efeitos_da_pagina(imagem: Image.Image, boxes: Sequence[BoxEntry],
                      regua_do_livro: Optional[dict] = None
                      ) -> Tuple[List[Optional[bool]], List[Optional[bool]]]:
    """`(negritos, itálicos)` de `medir_efeitos`."""
    efeitos = medir_efeitos(imagem, boxes, regua_do_livro)
    return efeitos.negritos, efeitos.italicos


def espessuras_da_pagina(pagina: np.ndarray, boxes: Sequence[BoxEntry]
                         ) -> List[Optional[float]]:
    """A espessura do traço de cada glifo (`espessura_do_traco`) na página em tons de cinza."""
    return [espessura_do_traco(recorte(pagina, box)) for box in boxes]


#: **O que não diz o peso.** A figurina é o mesmo desenho no lance em negrito e no da variante
#: (mediana de 0,97 e 1,00 do redondo no *The Hedgehog*, do Suba: 49% de erro, uma moeda), e o
#: ponto, o hífen e a vírgula têm pixels de menos. Na mediana da palavra eles puxavam o lance em
#: negrito para o redondo ("♘f6" ficava de fora no meio da linha principal). Ficam as letras, os
#: algarismos e estes sinais, e a palavra que só tem os outros leva o peso das vizinhas.
SINAIS_COM_PESO = frozenset("!?+#()")

#: O negrito se decide na ordem de leitura: cada palavra vota pelo peso dela contra o normal,
#: de `MEIO_DO_NEGRITO` para cima em negrito, e trocar de peso de uma palavra para a outra tem
#: custo. A palavra sozinha entre duas do outro peso precisa passar do `LIMIAR` do core, como
#: antes; a do meio de uma linha em negrito, só do meio do caminho. Assim o "7" e o "0-0" da
#: linha principal, que sozinhos não bastam, saem com ela.
MEIO_DO_NEGRITO = 1.11
#: O voto do glifo sozinho para o negrito, no máximo: ele acompanha a linha, não a muda.
VOTO_DO_GLIFO_SOZINHO = 0.25
#: O voto mais forte, em custos de troca: a palavra muito grossa não arrasta as vizinhas.
TETO_DO_VOTO = 6.0


def palavras_do_negrito(linhas: Sequence[List[List[int]]]) -> List[List[int]]:
    """As palavras, em ordem, das linhas que têm alguma palavra de dois glifos ou mais. **As
    coordenadas do diagrama** ("a b c d", uma letra por palavra, numa fonte mais grossa que a do
    texto) ficam de fora: na sequência, elas se apoiavam umas nas outras e saíam em negrito."""
    return [palavra for linha in linhas if any(len(palavra) >= 2 for palavra in linha)
            for palavra in linha]


def decidir_negritos(boxes: Sequence[BoxEntry], palavras: Sequence[List[int]],
                     medidas: Sequence[Optional[float]], regua_da_pagina: dict,
                     regua_do_livro: Optional[dict] = None,
                     italicos: Sequence[Optional[bool]] = ()) -> List[Optional[bool]]:
    """O negrito de cada glifo, decidido por palavra, com as palavras na ordem de leitura: a
    espessura de cada glifo contra a do mesmo caractere no peso redondo (a régua pública do
    core), o peso da palavra contra o normal, e as vizinhas (`_negritos_em_sequencia`). Com a
    régua do livro (`regua_do_negrito.referencia_e_normal`), a referência e o normal vêm do
    livro com a página; sem ela, ou com o livro ainda curto, da página só. As palavras em
    itálico se medem contra o peso normal do itálico da página (`_normal_do_italico`)."""
    medidas_das_palavras, normal = _medidas_das_palavras(
        boxes, palavras, medidas, regua_da_pagina, regua_do_livro, italicos)
    normal *= _tinta_da_pagina([m.peso / normal for m in medidas_das_palavras
                                if m.prosa_redonda and m.glifos >= 3])
    do_italico = _normal_do_italico([m.peso for m in medidas_das_palavras if m.prosa_italica],
                                    normal)
    votos = [_voto_do_negrito(m.peso, do_italico if m.inclinada else normal, m.glifos,
                              m.prosa_italica) for m in medidas_das_palavras]
    return _por_palavra(len(boxes), palavras, _negritos_em_sequencia(votos))


@dataclass(frozen=True)
class _DaPalavra:
    """O que a decisão do negrito precisa saber de uma palavra."""

    peso: Optional[float]                   # a espessura contra a referência do peso redondo
    glifos: int                             # quantos glifos dizem o peso
    inclinada: bool
    da_prosa: bool

    @property
    def prosa_redonda(self) -> bool:
        return bool(self.peso) and self.da_prosa and not self.inclinada

    @property
    def prosa_italica(self) -> bool:
        return bool(self.peso) and self.da_prosa and self.inclinada


def _medidas_das_palavras(boxes, palavras, medidas, regua_da_pagina, regua_do_livro, italicos
                          ) -> Tuple[List[_DaPalavra], float]:
    """A medida de cada palavra contra a referência do caractere, e o peso normal: os do livro
    com a página, ou, sem eles, os da página só."""
    from abbychess import regua_do_negrito as rn
    from core import negrito

    referencia, normal = (rn.referencia_e_normal(regua_da_pagina, regua_do_livro)
                          or (negrito.referencia(_amostras_do_traco(boxes, medidas)), None))
    saida = []
    for indices in palavras:
        medidos = _medidos(boxes, medidas, indices)
        primeiro = next(iter(indices), len(italicos))
        inclinada = primeiro < len(italicos) and italicos[primeiro] is True
        saida.append(_DaPalavra(negrito.relativo(medidos, referencia), len(medidos), inclinada,
                                e_de_prosa(boxes, indices)))
    if normal is None:
        normal = negrito.escala([m.peso for m in saida if m.peso is not None and m.glifos >= 2])
    return saida, normal


#: Quantas palavras de prosa a página precisa ter para dizer a tinta dela, e o quanto ela pode
#: mudar o normal do livro. Nas páginas rotuladas do *The Hedgehog* a tinta vai de 7% mais fina a
#: 3% mais grossa; muito mais que isso já pode ser uma página toda em negrito (a de um negrito
#: leve, até 1,18 do normal, sai redonda).
MINIMO_DE_PROSA = 20
TINTA_DA_PAGINA = (0.94, 1.07)


def _tinta_da_pagina(pesos: Sequence[float]) -> float:
    """O quanto a prosa redonda da página é mais grossa (ou mais fina) que a do livro; 1 com
    prosa de menos."""
    if len(pesos) < MINIMO_DE_PROSA:
        return 1.0
    return min(TINTA_DA_PAGINA[1], max(TINTA_DA_PAGINA[0], median(pesos)))


#: Quantas palavras de prosa em itálico a página precisa ter para dizer o peso normal dele.
MINIMO_DE_ITALICAS = 2
#: O mais fino que o normal do itálico pode ser, em normais do redondo: duas ou três palavras de
#: um cabeçalho fino não fazem negrito de uma itálica do corpo.
PISO_DO_ITALICO = 0.9


def _normal_do_italico(da_prosa: Sequence[float], normal: float) -> float:
    """O peso normal das palavras em itálico: a mediana das de prosa da página, que costuma ser
    mais fina que o redondo (0,85 a 0,95 dele no *The Hedgehog*, e o "(138)" em negrito itálico
    media como reto). Nunca acima do normal do redondo, para o título todo em negrito itálico
    não virar a régua dele mesmo, nem abaixo de `PISO_DO_ITALICO`; e o do redondo com itálicas
    de menos."""
    if len(da_prosa) < MINIMO_DE_ITALICAS:
        return normal
    return min(normal, max(PISO_DO_ITALICO * normal, median(da_prosa)))


def _voto_do_negrito(peso: Optional[float], normal: float, glifos: int,
                     prosa_italica: bool = False) -> Optional[float]:
    """O quanto a palavra pende para o negrito (negativo: para o redondo), em custos de troca;
    None na palavra que não diz nada. A prosa em itálico pende a metade: a letra inclinada se
    compara com as de pé, e a medida dela varia o dobro."""
    from core import negrito

    if peso is None or normal <= 0:
        return None
    voto = 2.0 * (peso / normal - MEIO_DO_NEGRITO) / (negrito.LIMIAR - MEIO_DO_NEGRITO)
    voto = min(TETO_DO_VOTO, max(-TETO_DO_VOTO, voto))
    if prosa_italica and voto > 0:
        voto /= 2
    return voto if glifos >= 2 else min(voto / 2, VOTO_DO_GLIFO_SOZINHO)


def _negritos_em_sequencia(votos: Sequence[Optional[float]]) -> List[Optional[bool]]:
    """O negrito das palavras na ordem de leitura: a sequência que soma mais votos, com custo 1
    a cada troca de peso (o caminho de Viterbi de dois estados). Tudo None sem voto nenhum."""
    if all(voto is None for voto in votos):
        return [None] * len(votos)
    redondo, grosso = 0.0, 0.0
    veio_do_outro = []                           # por palavra: (o redondo, o negrito)
    for voto in votos:
        troca = (grosso - 1.0 > redondo, redondo - 1.0 >= grosso)
        redondo, grosso = max(redondo, grosso - 1.0), max(grosso, redondo - 1.0) + (voto or 0.0)
        veio_do_outro.append(troca)
    estado = grosso > redondo
    saida: List[Optional[bool]] = []
    for troca in reversed(veio_do_outro):
        saida.append(estado)
        if troca[estado]:
            estado = not estado
    return saida[::-1]


def _amostras_do_traco(boxes: Sequence[BoxEntry], medidas: Sequence[Optional[float]]) -> dict:
    """As espessuras medidas de cada caractere da página (a referência do peso redondo)."""
    amostras = defaultdict(list)
    for box, medida in zip(boxes, medidas):
        if box.char and medida is not None and not isnan(medida):
            amostras[box.char].append(medida)
    return amostras


def _medidos(boxes: Sequence[BoxEntry], medidas: Sequence[Optional[float]], indices
             ) -> List[Tuple[str, float]]:
    """`(caractere, espessura)` dos glifos da palavra que dizem o peso dela e têm medida."""
    return [(boxes[i].char, medidas[i]) for i in indices
            if _diz_o_peso(boxes[i]) and medidas[i] is not None and not isnan(medidas[i])]


#: A confiança da leitura abaixo da qual o glifo não diz o peso: a espessura se compara com a do
#: mesmo caractere, e com o caractere errado a comparação não vale (o itálico que a rede lê "7d").
#: Só para a leitura da rede e da base global: a dos padrões do livro é outra escala (0,25 a 0,5
#: na leitura certa), e a da linha e a do usuário são seguras.
CONFIANCA_DO_PESO = 0.6
FONTES_COM_CONFIANCA = frozenset(("neural", "learner"))


def _diz_o_peso(box: BoxEntry) -> bool:
    # O box de duas letras coladas ("c3") só se compara com os outros iguais a ele, que são
    # poucos e às vezes todos em negrito.
    if len(box.char) != 1 or not (box.char.isalnum() or box.char in SINAIS_COM_PESO):
        return False
    return box.source not in FONTES_COM_CONFIANCA or box.confidence >= CONFIANCA_DO_PESO


def _por_palavra(n: int, palavras: Sequence[List[int]], decididos: Sequence[Optional[bool]]
                 ) -> List[Optional[bool]]:
    """O efeito de cada um dos `n` glifos: o da palavra dele (None fora de palavra decidida)."""
    efeitos: List[Optional[bool]] = [None] * n
    for indices, decidido in zip(palavras, decididos):
        if decidido is None:
            continue
        for i in indices:
            efeitos[i] = decidido
    return efeitos


#: O itálico (`_italicos`): a palavra cujas letras pendem de `INCLINACAO_DO_ITALICO` a
#: `TETO_DO_ITALICO` graus além das retas da página, com a projeção da inclinação
#: `GANHO_DO_ITALICO` vezes mais afiada que a de pé, medida em `MINIMO_DE_LETRAS_DO_ITALICO`
#: letras ou mais. Ajustados no Odds & Ends (o itálico pela fonte do PDF, a página limpa e
#: degradada como escaneada, `ferramentas/medir_efeitos.py`): nas páginas que não entraram
#: no ajuste, 0 falsos em ~11.500 palavras retas e 99,8% das itálicas na página limpa, 98,9%
#: na escaneada, 99,1% na escaneada em preto e branco e 99,0% na ruim (a régua de antes, pelo
#: gradiente das bordas: 95,9%, 88,7%, 0% e 37,8%).
INCLINACAO_DO_ITALICO = 7.0
#: O itálico dos livros pende 10–20° (no Odds & Ends, o p99 das itálicas é 20°); as palavras
#: que passam de 22° são as de diagonais (v, w, y, A), que a projeção afia na diagonal.
TETO_DO_ITALICO = 22.0
GANHO_DO_ITALICO = 1.03
MINIMO_DE_LETRAS_DO_ITALICO = 3
#: A palavra de prosa (`_evidencia`) se decide pela projeção no ângulo do itálico da página
#: contra a do ângulo das retas (o logaritmo da razão): não pede que as letras tenham sido
#: lidas, nem que o pico caia no ângulo certo ("very", só de diagonais). Acima de
#: `EVIDENCIA_DO_ITALICO` (na de duas letras, `EVIDENCIA_NA_CURTA`) ela é itálica; abaixo de
#: `EVIDENCIA_DA_RETA`, reta; no meio, e na de uma letra que não é reta, vale o das vizinhas,
#: se as duas concordam. **O limite:** "we", só de diagonais, mede como reta mesmo inclinada, e
#: fica reta. Ajustados no Odds & Ends, no Ulf e no Meu Sistema com a leitura de verdade
#: (`ferramentas/medir_leitura_do_italico.py`).
EVIDENCIA_DO_ITALICO = 0.06
EVIDENCIA_NA_CURTA = 0.15
EVIDENCIA_DA_RETA = -0.12
#: O ângulo do itálico na página que não tem palavra itálica medida, além das retas.
ANGULO_COMUM_DO_ITALICO = 14.0
#: A altura mínima, em alturas da página, do box que conta como letra na palavra de prosa: a
#: pontuação e a sujeira não têm inclinação.
ALTURA_DE_LETRA = 0.5
#: Os ângulos que a projeção experimenta, em graus (positivo com o topo à direita).
ANGULOS_DO_ITALICO = np.arange(-20.0, 31.0, 1.0)
#: A inclinação até a qual a palavra conta como reta na referência da página (a página quase
#: toda em itálico não puxa a referência para o itálico).
RETA_ATE = 5.0


def _pontos_da_projecao(recorte: np.ndarray, mascara: np.ndarray) -> Optional[np.ndarray]:
    """O quanto a projeção da tinta é afiada em cada ângulo de `ANGULOS_DO_ITALICO`; None com
    tinta de menos."""
    tinta = (preprocess.binarize(recorte.astype(np.uint8), "otsu") > 0) & mascara
    ys, xs = np.nonzero(tinta)
    if len(ys) < 30:
        return None
    ys = ys - ys.mean()
    deslocados = np.rint(xs[None, :] + ys[None, :] * np.tan(np.radians(ANGULOS_DO_ITALICO))[:, None]
                         ).astype(np.int64)
    deslocados -= deslocados.min(axis=1, keepdims=True)
    largura = int(deslocados.max()) + 1
    # Uma bincount só para todos os ângulos: cada ângulo na sua faixa de colunas.
    faixas = deslocados + (np.arange(len(ANGULOS_DO_ITALICO)) * largura)[:, None]
    projecoes = np.bincount(faixas.ravel(), minlength=largura * len(ANGULOS_DO_ITALICO))
    return (projecoes.reshape(len(ANGULOS_DO_ITALICO), largura).astype(np.float64) ** 2).sum(1)


def _inclinacao_por_projecao(recorte: np.ndarray, mascara: np.ndarray
                             ) -> Optional[Tuple[float, float]]:
    """`(graus, ganho)`: o cisalhamento que deixa as letras mais de pé (positivo com o topo à
    direita) e quanto ele afia a projeção da tinta contra a de pé. ``None`` com tinta de
    menos.

    A tinta da palavra é cisalhada por cada ângulo de `ANGULOS_DO_ITALICO` e projetada nas
    colunas; as hastes e os lados das letras redondas se empilham na mesma coluna quando o
    cisalhamento desfaz a inclinação, e a soma dos quadrados da projeção chega ao pico. **Não
    depende da direção do gradiente**, que a régua de antes media: na página escaneada em
    preto e branco a borda inclinada vira uma escada de degraus verticais, e o itálico sumia
    (0% no Odds & Ends em 1 bit)."""
    pontos = _pontos_da_projecao(recorte, mascara)
    return None if pontos is None else _pico(pontos)


def _pico(pontos: np.ndarray) -> Tuple[float, float]:
    """`(graus, ganho)` do pico da projeção (`_inclinacao_por_projecao`)."""
    k = int(np.argmax(pontos))
    desvio = 0.0
    if 0 < k < len(pontos) - 1:                 # o pico entre os ângulos, pela parábola
        a, b, c = pontos[k - 1], pontos[k], pontos[k + 1]
        if a - 2 * b + c != 0:
            desvio = float((a - c) / (2 * (a - 2 * b + c)))
    de_pe = pontos[int(np.argmin(np.abs(ANGULOS_DO_ITALICO)))]
    return float(ANGULOS_DO_ITALICO[k] + desvio), float(pontos[k] / max(de_pe, 1e-9))


def linhas_de_palavras(boxes: Sequence[BoxEntry]) -> List[List[List[int]]]:
    """As palavras de cada linha da página, em índices e na ordem de leitura, com o glifo sem
    leitura no lugar dele: a letra itálica é a que mais fica sem leitura. São as linhas do texto
    do programa; as de `core.notacao` colam às vezes o fim de uma no começo da outra
    ("8...exd5?A"), e a palavra colada saía inclinada."""
    from abbychess import texto as tx

    pagina = tx.pagina_avulsa(list(boxes))
    indice = {b.gid: i for i, b in enumerate(pagina.boxes)}
    return [[[indice[g] for g in palavra] for palavra in linha if palavra]
            for linha in tx.linhas_dos_gids(pagina)]


#: O caractere do glifo sem leitura em `linhas_de_palavras`.
NAO_LIDO = "□"


def _italicos(pagina: np.ndarray, boxes: Sequence[BoxEntry], palavras: Sequence[List[int]]
              ) -> List[Optional[bool]]:
    """O itálico de cada glifo, pela inclinação das letras da palavra contra a das palavras
    retas da página (a página escaneada torta não vira itálico). A palavra inteira leva o
    resultado; sem o que medir, `None`.

    **A palavra de prosa** conta a tinta de todos os boxes com altura de letra, lidos ou não
    (`_evidencia`): a rede não conhece a letra inclinada, e pedir que ela fosse lida como letra
    deixava de fora metade das itálicas ("level" lido "/ee/"). **O lance, o número e a
    figurina** seguem a regra de antes, só com as letras: algarismos, peças e a barra do ½ têm
    diagonais que não são itálico."""
    prosa = [e_de_prosa(boxes, indices) for indices in palavras]
    letras = _letras_medidas(boxes, palavras, prosa)
    pontos = [_pontos_da_palavra(pagina, da_palavra) for da_palavra in letras]
    medidas = [_medida(p, len(da_palavra)) for p, da_palavra in zip(pontos, letras)]
    normal = _inclinacao_das_retas(medidas)
    decididas = [_inclinada(m, normal) for m in medidas]
    angulo = _angulo_do_italico(medidas, decididas, normal)
    sozinhas = {k: _prosa_sozinha(letras[k], pontos[k], normal, angulo)
                for k, da_prosa in enumerate(prosa) if da_prosa and letras[k]}
    sozinhas.update(_numeros_sozinhos(pagina, boxes, palavras, normal, angulo))
    return _por_palavra(len(boxes), palavras, _com_a_sequencia(decididas, sozinhas))


def _prosa_sozinha(letras: List[BoxEntry], pontos: Optional[np.ndarray], normal: float,
                   angulo: float) -> Optional[bool]:
    """O itálico da palavra de prosa pela tinta dela; None na que não se decide sozinha."""
    return _sozinha(len(letras), None if _de_diagonais(letras)
                    else _evidencia(pontos, normal, angulo))


#: O número ("(138)" na margem da variante, o da página no cabeçalho) se decide pela mesma
#: evidência da prosa, com os algarismos e os parênteses, sem o "7": a haste dele pende também
#: no redondo. No *The Hedgehog* (1.470 números rotulados), a evidência dos redondos vai até
#: -0,008 e a dos itálicos do ajuste começa em 0,024. Com um algarismo só, vale o das vizinhas.
EVIDENCIA_DO_NUMERO = 0.02
SINAIS_DO_NUMERO = frozenset("()[]")


def _numeros_sozinhos(pagina: np.ndarray, boxes: Sequence[BoxEntry],
                      palavras: Sequence[List[int]], normal: float, angulo: float
                      ) -> Dict[int, Optional[bool]]:
    """`{palavra: itálico}` das palavras que são número; None na que não se decide sozinha."""
    return {k: _numero_italico(pagina, [boxes[i] for i in indices], normal, angulo)
            for k, indices in enumerate(palavras)
            if _so_algarismos("".join(boxes[i].char or NAO_LIDO for i in indices))
            and not any(boxes[i].char in SEM_ITALICO for i in indices)}


def _numero_italico(pagina: np.ndarray, glifos: Sequence[BoxEntry], normal: float,
                    angulo: float) -> Optional[bool]:
    medem = [b for b in glifos if _mede_o_numero(b)]
    evidencia = _evidencia(_pontos_da_palavra(pagina, medem), normal, angulo)
    if evidencia is None or abs(evidencia) < EVIDENCIA_DO_NUMERO:
        return None
    if evidencia < 0:
        return False
    return True if len(medem) >= 2 else None


def _mede_o_numero(box: BoxEntry) -> bool:
    """O algarismo (menos o 7) ou o parêntese, de pé e em positivo."""
    if box.angulo or getattr(box, "negativo", False):
        return False
    return box.char.isdigit() and box.char != "7" or box.char in SINAIS_DO_NUMERO


#: As letras de traços inclinados também no redondo.
DIAGONAIS = frozenset("vwxyzkAVWXYZKM")


def _de_diagonais(letras: Sequence[BoxEntry]) -> bool:
    """A palavra curta com mais da metade das letras lidas diagonais ("way", "we"): a tinta
    não diz se ela é itálica, e quem diz são as vizinhas."""
    return len(letras) <= 3 and 2 * sum(b.char in DIAGONAIS for b in letras) > len(letras)


def _com_a_sequencia(decididas: Sequence[Optional[bool]],
                     sozinhas: Dict[int, Optional[bool]]) -> List[Optional[bool]]:
    """As decisões das palavras, com as de prosa e as dos números (`sozinhas`, por palavra)
    completadas pelas vizinhas."""
    ordem = sorted(sozinhas)
    completas = dict(zip(ordem, _com_as_vizinhas([sozinhas[k] for k in ordem])))
    return [completas.get(k, decidida) for k, decidida in enumerate(decididas)]


def _medida(pontos: Optional[np.ndarray], letras: int) -> Optional[Tuple[float, float]]:
    """O `_pico` da palavra; None sem a projeção ou com letras de menos."""
    if pontos is None or letras < MINIMO_DE_LETRAS_DO_ITALICO:
        return None
    return _pico(pontos)


def _letras_medidas(boxes: Sequence[BoxEntry], palavras: Sequence[List[int]],
                    prosa: Sequence[bool]) -> List[List[BoxEntry]]:
    """Os boxes que contam em cada palavra: na prosa, pela forma; fora dela, as letras lidas."""
    minima = ALTURA_DE_LETRA * (proporcao.altura_de_referencia(list(boxes)) or 0)
    return [_letras_pela_forma(boxes, indices, minima) if da_prosa
            else _letras_de_pe(boxes, indices) for indices, da_prosa in zip(palavras, prosa)]


def e_de_prosa(boxes: Sequence[BoxEntry], indices: List[int]) -> bool:
    """A palavra não é lance, número nem tem figurina, pelo que foi lido. **O algarismo
    sozinho não a tira da prosa**: a rede lê o "n" e o "m" itálicos como "7" ("nem" vira
    "77f□7") e o "o" como "0"; número é a palavra toda lida em algarismos. A letra sozinha
    fica na prosa mesmo quando pode ser uma coluna ("o peão d"): o "e" itálico é lido "f", e o
    "a", "d"; tirá-las perdia 16 itálicas em 449 no Meu Sistema, por 2 falsos a menos."""
    # O não lido fica no texto: sem ele, "em" lido "f□7" seria a casa f7.
    texto = "".join(boxes[i].char or NAO_LIDO for i in indices)
    if any(c in SEM_ITALICO for c in texto) or parece_lance(texto.lstrip(NUMERO_DO_LANCE)):
        return False
    return texto == "0" or not _so_algarismos(texto)


def _so_algarismos(texto: str) -> bool:
    """O número: tem algarismo, e fora eles só pontuação (nem letra, nem glifo não lido)."""
    return (any(c.isdigit() for c in texto) and NAO_LIDO not in texto
            and not any(c.isalpha() for c in texto))


#: O que vem antes do lance na mesma palavra ("3.e5", "(12...c5").
NUMERO_DO_LANCE = "0123456789.…([ "


#: O que tira a palavra da prosa: as figurinas, o ½ e os sinais de avaliação.
SEM_ITALICO = frozenset("♔♕♖♗♘♙♚♛♜♝♞♟½±∓⩲⩱=+#")


def _letras_pela_forma(boxes: Sequence[BoxEntry], indices: List[int], minima: float
                       ) -> List[BoxEntry]:
    """Os boxes da palavra com altura de letra, lidos ou não, sem os girados e em negativo."""
    return [boxes[i] for i in indices
            if boxes[i].y2 - boxes[i].y1 >= minima and not boxes[i].angulo
            and not getattr(boxes[i], "negativo", False)]


def _angulo_do_italico(medidas, decididas: Sequence[Optional[bool]], normal: float) -> float:
    """O ângulo das palavras já achadas itálicas na página, ou o comum."""
    inclinadas = [m[0] for m, italica in zip(medidas, decididas) if italica]
    return median(inclinadas) if inclinadas else normal + ANGULO_COMUM_DO_ITALICO


def _evidencia(pontos: Optional[np.ndarray], normal: float, angulo: float) -> Optional[float]:
    """O logaritmo da projeção no ângulo do itálico sobre a no ângulo das retas: positivo na
    palavra itálica. None sem a projeção."""
    if pontos is None:
        return None
    de_pe, inclinada = np.interp([normal, angulo], ANGULOS_DO_ITALICO, pontos)
    return float(np.log(max(inclinada, 1e-9) / max(de_pe, 1e-9)))


def _com_as_vizinhas(sozinhas: Sequence[Optional[bool]]) -> List[Optional[bool]]:
    """O itálico das palavras de prosa, na ordem de leitura: a que não se decide sozinha leva
    o das vizinhas decididas, se as duas concordam."""
    antes, depois = _ultima_decidida(sozinhas), _ultima_decidida(sozinhas[::-1])[::-1]
    return [propria if propria is not None else (a if a == d else None)
            for propria, a, d in zip(sozinhas, antes, depois)]


def _sozinha(letras: int, evidencia: Optional[float]) -> Optional[bool]:
    """O itálico da palavra só pela evidência dela; None no meio do caminho."""
    if evidencia is None:
        return None
    if evidencia <= EVIDENCIA_DA_RETA:
        return False
    if letras >= MINIMO_DE_LETRAS_DO_ITALICO and evidencia >= EVIDENCIA_DO_ITALICO:
        return True
    return True if letras == 2 and evidencia >= EVIDENCIA_NA_CURTA else None


def _ultima_decidida(sozinhas: Sequence[Optional[bool]]) -> List[Optional[bool]]:
    """Para cada palavra, a decisão da última decidida antes dela."""
    saida, ultima = [], None
    for decidida in sozinhas:
        saida.append(ultima)
        ultima = ultima if decidida is None else decidida
    return saida


def _letras_de_pe(boxes: Sequence[BoxEntry], indices: List[int]) -> List[BoxEntry]:
    """As letras da palavra que contam para o itálico: sem algarismos, figurinas e a barra do
    ½ (as diagonais deles não são itálico), nem os glifos girados ou em negativo."""
    return [boxes[i] for i in indices
            if boxes[i].char.isalpha() and not boxes[i].angulo
            and not getattr(boxes[i], "negativo", False)]


def _pontos_da_palavra(pagina: np.ndarray, letras: List[BoxEntry]) -> Optional[np.ndarray]:
    """A projeção das letras da palavra na caixa delas (`_pontos_da_projecao`); None sem letra
    ou com a caixa estreita demais."""
    if not letras:
        return None
    x1, y1, x2, y2 = _caixa_das_letras(letras, *pagina.shape[:2])
    if x2 - x1 <= 2 or y2 - y1 <= 2:
        return None
    return _pontos_da_projecao(pagina[y1:y2, x1:x2],
                               _mascara_das_letras(letras, x1, y1, x2, y2))


def _caixa_das_letras(letras: List[BoxEntry], altura: int, largura: int
                      ) -> Tuple[int, int, int, int]:
    """A caixa que cobre as letras, dentro da página."""
    x1, y1 = max(0, min(b.x1 for b in letras)), max(0, min(b.y1 for b in letras))
    x2 = min(largura, max(b.x2 for b in letras))
    y2 = min(altura, max(b.y2 for b in letras))
    return x1, y1, x2, y2


def _mascara_das_letras(letras: List[BoxEntry], x1: int, y1: int, x2: int, y2: int
                        ) -> np.ndarray:
    """Os pixels da caixa que estão dentro de alguma letra (a tinta de fora não conta)."""
    mascara = np.zeros((y2 - y1, x2 - x1), bool)
    for b in letras:
        mascara[max(0, b.y1 - y1):max(0, b.y2 - y1),
                max(0, b.x1 - x1):max(0, b.x2 - x1)] = True
    return mascara


def _inclinacao_das_retas(medidas: Sequence[Optional[Tuple[float, float]]]) -> float:
    """A inclinação das palavras retas da página (a referência: a página escaneada torta não
    vira itálico); 0 sem nenhuma."""
    retas = [m[0] for m in medidas if m is not None and abs(m[0]) <= RETA_ATE]
    return median(retas) if retas else 0.0


def _inclinada(medida: Optional[Tuple[float, float]], normal: float) -> Optional[bool]:
    """A palavra é itálica: pende de `INCLINACAO_DO_ITALICO` a `TETO_DO_ITALICO` graus além
    da referência, com a projeção `GANHO_DO_ITALICO` vezes mais afiada; None sem medida."""
    if medida is None:
        return None
    return (INCLINACAO_DO_ITALICO <= medida[0] - normal <= TETO_DO_ITALICO
            and medida[1] >= GANHO_DO_ITALICO)


def reler_pelo_efeito(imagem: Image.Image, boxes: Sequence[BoxEntry], leitor: LeitorDoLivro,
                      negritos: Sequence[Optional[bool]], italicos: Sequence[Optional[bool]]
                      ) -> int:
    """O filtro do efeito (§9.3, CA-9.3) na leitura do lote e do F5: a página é lida antes de
    o efeito ser medido (a medida precisa das palavras lidas), e um glifo lido por uma
    amostra de efeito incompatível com o medido (uma legenda em negrito vizinha do corpo
    reto) é lido de novo com o efeito. Devolve quantos foram relidos."""
    alvos = _lidos_com_outro_efeito(boxes, leitor.padroes, negritos, italicos)
    if not alvos:
        return 0
    pagina = np.asarray(imagem.convert("L"))
    referencia = proporcao.altura_de_referencia(list(boxes))
    for i, efeito in alvos:
        box = boxes[i]
        por_leitura(box, leitor.ler(vertical.recorte_de_pe(pagina, box),
                                    altura_de_referencia=referencia, efeito=efeito))
    return len(alvos)


def _lidos_com_outro_efeito(boxes: Sequence[BoxEntry], padroes,
                            negritos: Sequence[Optional[bool]],
                            italicos: Sequence[Optional[bool]]) -> list:
    """`(índice, (negrito, itálico))` de cada glifo com o efeito medido que foi lido por uma
    amostra do livro de efeito incompatível com ele."""
    from abbychess.padroes import efeitos_compativeis

    alvos = []
    for i, box in enumerate(boxes):
        negrito = negritos[i] if i < len(negritos) else None
        italico = italicos[i] if i < len(italicos) else None
        if negrito is None and italico is None:
            continue
        amostra = procedencia.amostra_de(box)
        if not amostra or amostra == procedencia.NENHUMA:
            continue
        if not efeitos_compativeis(padroes.efeito_de(amostra), (negrito, italico)):
            alvos.append((i, (negrito, italico)))
    return alvos


#: O espaço que a cauda do itálico esconde (`espacos_do_italico`): a lacuna pela tinta, em
#: larguras medianas do trecho, de onde começa palavra nova. No vol. 7 do Yusupov (88
#: páginas), dentro da palavra itálica a lacuna pela tinta fica até 0,44 no p99, e entre
#: palavras itálicas de 0,68 para cima; "that|you" e "which|you" ficam de 0,73 a 1,06. No
#: romano não serve: 222 de 37 mil lacunas dentro da palavra passam de 0,6.
ESPACO_PELA_TINTA = 0.6
#: As letras que medem a faixa da letra baixa: a altura do x e a linha de base.
LETRAS_BAIXAS = frozenset("acemnorsuvwxz")
SEM_DESCENDENTE = frozenset("abcdefhiklmnorstuvwxz")
#: Quantas letras baixas a linha precisa ter para a faixa valer.
MINIMO_DE_LETRAS_BAIXAS = 3


def espacos_do_italico(imagem, boxes: Sequence[BoxEntry], italicos: Sequence[Optional[bool]]
                       ) -> List[int]:
    """Os índices dos glifos antes dos quais começa palavra nova, medida pela tinta.

    **A cauda da letra itálica entra no espaço**: o "y" de "that you" desce para a esquerda,
    por baixo do "t", e o box dele começa antes do espaço; a lacuna de box a box fica a de
    dentro da palavra (4 px no Yusupov, p. 1738, contra 11 a 23 entre as palavras da linha), e
    a palavra saía colada. Na faixa da letra baixa (da linha de base à altura do x) a cauda
    não entra, e o espaço aparece: a lacuna é a menor distância, linha a linha da faixa, da
    tinta da letra da esquerda à da direita.

    Só entre duas letras itálicas da mesma palavra, sem box no meio (a letra que a leitura
    perdeu, "wr|ng", não é espaço), e acima de `ESPACO_PELA_TINTA` larguras do trecho."""
    if not any(italicos):
        return []
    tinta: List[np.ndarray] = []                 # a página binarizada, uma vez, se precisar
    leitura = OrdemDeLeitura.da_pagina(list(boxes))
    saida = []
    for _chave, trecho in leitura.trechos(boxes):
        if any(italicos[i] for i in trecho if i < len(italicos)):
            saida.extend(_espacos_do_trecho(imagem, boxes, italicos, leitura, trecho, tinta))
    return sorted(saida)


def _espacos_do_trecho(imagem, boxes, italicos, leitura, trecho, tinta) -> List[int]:
    do_trecho = [boxes[i] for i in trecho]
    limiar = ESPACO_PELA_TINTA * largura_mediana(do_trecho)
    saida = []
    for linha in leitura.linhas_do_trecho(trecho, boxes):
        faixa = _faixa_baixa([do_trecho[s.indice] for p in linha for s in p.simbolos])
        if faixa is not None:
            saida.extend(j for i, j in _pares_italicos(boxes, italicos, linha, trecho)
                         if _espaco_entre(imagem, tinta, boxes[i], boxes[j], faixa, limiar,
                                          do_trecho))
    return saida


def _pares_italicos(boxes, italicos, linha, trecho) -> list:
    """Os pares de letras itálicas vizinhas dentro da mesma palavra da linha, em índices."""
    pares = [(trecho[a.indice], trecho[b.indice])
             for p in linha for a, b in zip(p.simbolos, p.simbolos[1:])]
    return [(i, j) for i, j in pares
            if _italica(boxes, italicos, i) and _italica(boxes, italicos, j)]


def _espaco_entre(imagem, tinta: list, esquerda: BoxEntry, direita: BoxEntry,
                  faixa: Tuple[int, int], limiar: float, do_trecho: Sequence[BoxEntry]) -> bool:
    """Há espaço pela tinta entre as duas letras, e nada no meio. A página é binarizada na
    primeira vez que precisa (`tinta`, a lista que a guarda)."""
    if not tinta:
        tinta.append(preprocess.binarize(cinza(imagem).astype(np.uint8), "otsu") > 0)
    lacuna = _lacuna_pela_tinta(tinta[0], esquerda, direita, faixa)
    return lacuna is not None and lacuna > limiar and _nada_entre(do_trecho, esquerda, direita)


def _italica(boxes, italicos, i: int) -> bool:
    return (i < len(italicos) and italicos[i] is True and len(boxes[i].char) == 1
            and boxes[i].char.isalpha())


def _faixa_baixa(linha: Sequence[BoxEntry]) -> Optional[Tuple[int, int]]:
    """`(topo, base)` da letra baixa na linha: a base é a mediana do pé das letras sem
    descendente, e o topo fica uma altura do x acima. None com letras baixas de menos."""
    baixas = [b for b in linha if b.char in LETRAS_BAIXAS]
    bases = sorted(b.y2 for b in linha if b.char in SEM_DESCENDENTE)
    if len(baixas) < MINIMO_DE_LETRAS_BAIXAS or not bases:
        return None
    alturas = sorted(b.y2 - b.y1 for b in baixas)
    base = bases[len(bases) // 2]
    return base - alturas[len(alturas) // 2], base


def _lacuna_pela_tinta(tinta: np.ndarray, esquerda: BoxEntry, direita: BoxEntry,
                       faixa: Tuple[int, int]) -> Optional[int]:
    """A menor distância, linha a linha da faixa, da última tinta da letra da esquerda à
    primeira da direita; None sem linha com tinta nas duas."""
    topo = max(faixa[0], esquerda.y1, direita.y1, 0)
    base = min(faixa[1], esquerda.y2, direita.y2, tinta.shape[0])
    if base - topo < 2:
        return None
    da_esquerda = tinta[topo:base, max(esquerda.x1, 0):max(esquerda.x2, 0)]
    da_direita = tinta[topo:base, max(direita.x1, 0):max(direita.x2, 0)]
    com_as_duas = da_esquerda.any(axis=1) & da_direita.any(axis=1)
    if not com_as_duas.any() or not da_esquerda.size or not da_direita.size:
        return None
    ultima = esquerda.x1 + da_esquerda.shape[1] - 1 - np.argmax(da_esquerda[:, ::-1], axis=1)
    primeira = direita.x1 + np.argmax(da_direita, axis=1)
    return int((primeira - ultima - 1)[com_as_duas].min())


def _nada_entre(boxes: Sequence[BoxEntry], esquerda: BoxEntry, direita: BoxEntry) -> bool:
    """Nenhum outro box entre as duas letras, na altura delas."""
    return not any(c.x1 < direita.x1 and c.x2 > esquerda.x2 and c.y1 < esquerda.y2
                   and c.y2 > esquerda.y1 and c is not esquerda and c is not direita
                   for c in boxes)
