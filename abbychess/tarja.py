"""O nome dos jogadores na tarja preta: a letra clara sobre o fundo escuro, lida como uma linha.

Nos livros do Yusupov (Quality Chess) toda partida e todo exercício abrem com uma tarja
("J.Zukertort – J.Blackburne") que tem, logo acima, uma sombra cinza. No scan de 1 bit a sombra
vira uma nuvem de pontos encostada na tarja, ou um borrão preto fundido a ela, e o core
(`core.negativo`) segmentava os pontos junto com as letras.

- **O retângulo sai das pontas.** A sombra é mais curta que a tarja nos dois lados: nas pontas
  só há a tarja, e as colunas dali dizem onde ela começa e acaba, mesmo torta (`achar`).
- **A linha é lida inteira.** A tinta é partida em átomos (componentes, e os pedaços deles entre
  os vales), e uma busca escolhe de uma vez os cortes e as letras, com a rede e com a altura de
  cada letra na linha (`ler_positiva`). O par colado, a letra quebrada em pedaços, o `o` e o `O` se
  resolvem na mesma conta.

Medido em 30/12/2026 (docs/medidas/2026-12-30-tarja-preta.json). Na amostra cega, lida pela
primeira vez, 65 das 70 tarjas saíram exatas, com 1,65 % de erro por letra.
"""

from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from core.box_model import BoxEntry

#: Até este tom é o escuro da tarja; a sombra cinza lisa (uns 180) e o papel ficam fora. A tarja
#: mais clara medida (*Chess Evolution 3*) tem uns 100.
ESCURO = 150
#: Em pixels de 300 dpi: o fechamento que tapa as letras, e a menor tarja (altura, largura);
#: ímpares, porque o núcleo par desloca o resultado em um pixel.
_TAPA, _ALTURA_MINIMA, _LARGURA_MINIMA = 25, 25, 201
_ALTURA_MAXIMA = 130
#: A largura mínima em alturas: a palavra em negrito com sublinhado não chega a isso.
_RAZAO = 5.0
#: As colunas da ponta que medem a tarja (pula as primeiras, da borda serrilhada) e a fração de
#: escuro da linha cheia.
_PULA, _PONTAS, _CHEIA = 3, (12, 4), 0.7
#: A fração de escuro da tarja com o texto já carvado.
_PREENCHIDA = 0.55
#: E das linhas mais cheias de cada metade dela, que são o fundo acima e abaixo das letras.
_MARGEM_CHEIA = 0.85


@dataclass(frozen=True)
class Tarja:
    """O retângulo escuro, sem a sombra. A tarja torta tem topo e base em rampa."""

    x1: int
    x2: int
    topo: Tuple[int, int]            # na ponta esquerda e na direita
    base: Tuple[int, int]

    @property
    def altura(self) -> int:
        return int(round((self.base[0] - self.topo[0] + self.base[1] - self.topo[1]) / 2))

    @property
    def caixa(self) -> Tuple[int, int, int, int]:
        return self.x1, min(self.topo), self.x2, max(self.base)


def achar(cinza: np.ndarray) -> List[Tarja]:
    """As tarjas escuras da página, de cima para baixo."""
    escuro = (cinza < ESCURO).astype(np.uint8)
    tapada = cv2.morphologyEx(escuro, cv2.MORPH_CLOSE, np.ones((_TAPA, _TAPA), np.uint8))
    cheia = cv2.morphologyEx(tapada, cv2.MORPH_OPEN,
                             np.ones((_ALTURA_MINIMA, _LARGURA_MINIMA), np.uint8))
    _n, _r, medidas, _c = cv2.connectedComponentsWithStats(cheia, connectivity=8)
    achadas = (_tarja_em(escuro, *(int(v) for v in m[:4])) for m in medidas[1:])
    return sorted((t for t in achadas if t is not None), key=lambda t: (t.topo[0], t.x1))


def _tarja_em(escuro: np.ndarray, x: int, y: int, largura: int, altura: int) -> Optional[Tarja]:
    """A tarja da região, que pode trazer junto a sombra e o título acima dela."""
    if altura > 2 * _ALTURA_MAXIMA:
        return None
    regiao = escuro[y:y + altura, x:x + largura]
    esquerda, direita = _na_ponta(regiao), _na_ponta(regiao[:, ::-1])
    alturas = [b - a for a, b in (esquerda, direita)]
    if min(alturas) < 0.8 * _ALTURA_MINIMA or max(alturas) > 1.25 * min(alturas):
        return None
    tarja = Tarja(x, x + largura, (y + esquerda[0], y + direita[0]),
                  (y + esquerda[1], y + direita[1]))
    x1, y1, x2, y2 = tarja.caixa
    e_tarja = (tarja.altura <= _ALTURA_MAXIMA and largura >= _RAZAO * tarja.altura
               and escuro[y1:y2, x1:x2].mean() >= _PREENCHIDA and _tem_margens(escuro, tarja))
    return tarja if e_tarja else None


def _na_ponta(regiao: np.ndarray) -> Tuple[int, int]:
    """Onde a tarja começa e acaba nas primeiras colunas. O nome comprido chega perto da ponta:
    a faixa estreita vale quando a larga pega a primeira letra."""
    corridas = [_corrida(regiao[:, _PULA:_PULA + n].mean(axis=1) >= _CHEIA) for n in _PONTAS]
    return max(corridas, key=lambda c: c[1] - c[0])


def _tem_margens(escuro: np.ndarray, tarja: Tarja) -> bool:
    """Há fundo escuro acima e abaixo das letras, de lado a lado: a palavra em negrito e a
    espiral do caderno, que o fechamento também tapa, não têm."""
    x1, y1, x2, y2 = tarja.caixa
    margem = max(2, tarja.altura // 12)
    linhas = escuro[y1:y2, x1:x2].mean(axis=1)
    meio = len(linhas) // 2
    return all(np.sort(parte)[-margem:].mean() >= _MARGEM_CHEIA
               for parte in (linhas[:meio], linhas[meio:]))


def _corrida(linhas: np.ndarray) -> Tuple[int, int]:
    """(início, fim) da maior sequência de linhas cheias."""
    borda = np.diff(np.concatenate([[0], linhas.astype(np.int8), [0]]))
    inicios, fins = np.nonzero(borda == 1)[0], np.nonzero(borda == -1)[0]
    if not len(inicios):
        return 0, 0
    k = int(np.argmax(fins - inicios))
    return int(inicios[k]), int(fins[k])


# ----------------------------------------------------------------------
# A tinta clara, em positivo e sem a sombra
# ----------------------------------------------------------------------

def positiva(cinza: np.ndarray, tarja: Tarja) -> np.ndarray:
    """A tarja desentortada, com a letra preta no papel branco e o contraste cheio: a linha 0 é
    a primeira do retângulo. O que está fora dele (a sombra, o papel) não entra."""
    altura, largura = tarja.altura, tarja.x2 - tarja.x1
    topos = np.linspace(tarja.topo[0], tarja.topo[1], largura).round().astype(int)
    linhas = np.clip(topos[None, :] + np.arange(altura)[:, None], 0, cinza.shape[0] - 1)
    recorte = cinza[linhas, np.arange(tarja.x1, tarja.x2)[None, :]].astype(np.float32)
    fundo = float(np.median(recorte))
    # A letra ocupa uns 10 a 20 % da tarja: o tom dela é o do 1 % mais claro.
    letra = max(float(np.percentile(recorte, 99)), fundo + 40)
    return (255 - np.clip((recorte - fundo) / (letra - fundo), 0, 1) * 255).astype(np.uint8)


#: Em alturas da tarja: abaixo disto nos dois eixos é cisco; e encostado na borda, com menos que
#: isto de altura, é a falha do contorno.
_CISCO, _FALHA_DA_BORDA = 0.06, 0.2
#: O componente tem de chegar a este tom em algum ponto: a mancha da compressão não chega.
_FIRME = 70


@dataclass
class _Atomo:
    x1: int
    y1: int
    x2: int
    y2: int
    mascara: np.ndarray = field(repr=False)
    #: O componente de onde ele saiu: cortar dentro dele custa, juntar outro também.
    dono: int = 0

    @property
    def centro(self) -> float:
        return (self.x1 + self.x2) / 2


#: Em alturas da tarja: a beira onde o contorno falha, e a corrida de tinta que é falha dele.
_BEIRA, _CORRIDA_DA_FALHA = 0.08, 0.35


def _sem_a_beira(tinta: np.ndarray) -> np.ndarray:
    """A tinta sem o papel que entra pela beira: o contorno da tarja é serrilhado, e a lasca
    clara comprida juntava num componente só as pernas do "g" e do "p"."""
    altura = tinta.shape[0]
    limpa = tinta.copy()
    limpa[:, :_PULA + 1] = limpa[:, -_PULA - 1:] = 0
    beira = max(2, int(round(_BEIRA * altura)))
    corrida = np.ones((1, max(3, int(round(_CORRIDA_DA_FALHA * altura)))), np.uint8)
    for faixa in (limpa[:beira], limpa[-beira:]):
        faixa[cv2.morphologyEx(faixa, cv2.MORPH_OPEN, corrida) > 0] = 0
    return limpa


def _componentes(imagem: np.ndarray) -> List[_Atomo]:
    """Os componentes de tinta da tarja em positivo, sem os ciscos e as falhas do contorno."""
    tinta = _sem_a_beira((imagem < 128).astype(np.uint8))
    altura, largura = tinta.shape
    _n, rotulos, medidas, _c = cv2.connectedComponentsWithStats(tinta, connectivity=8)
    saida = []
    for k, (x, y, w, h, _a) in enumerate(medidas[1:].tolist(), start=1):
        if _e_falha(x, y, w, h, altura, largura):
            continue
        mascara = (rotulos[y:y + h, x:x + w] == k).astype(np.uint8)
        if imagem[y:y + h, x:x + w][mascara > 0].min() <= _FIRME:
            saida.append(_Atomo(x, y, x + w, y + h, mascara, k))
    return saida


def _e_falha(x: int, y: int, w: int, h: int, altura: int, largura: int) -> bool:
    na_borda = y <= 1 or y + h >= altura - 1
    na_ponta = x <= _PULA or x + w >= largura - _PULA
    return (max(w, h) < _CISCO * altura or (na_borda and h < _FALHA_DA_BORDA * altura)
            or (na_ponta and w < _FALHA_DA_BORDA * altura))


# ----------------------------------------------------------------------
# Os átomos: os componentes, partidos nos vales
# ----------------------------------------------------------------------

#: Em alturas da tarja: o componente mais estreito que isto não se corta, e nenhum pedaço fica
#: menor que o segundo.
_CORTAVEL, _PEDACO = 0.42, 0.1
#: A tinta da coluna do vale, em alturas da tarja, e quantos vales por componente.
_VALE, _VALES = 0.24, 9


def _atomos(componentes: Sequence[_Atomo], p: Pauta, altura: int) -> List[_Atomo]:
    saida: List[_Atomo] = []
    for c in componentes:
        traco = _pontuacao(c.x1, c.y1, c.x2, c.y2, p, altura)
        saida.extend([c] if traco else _partir(c, altura))
    return sorted(saida, key=lambda a: a.centro)


def _partir(c: _Atomo, altura: int) -> List[_Atomo]:
    largura = c.x2 - c.x1
    if largura < _CORTAVEL * altura:
        return [c]
    cortes = _vales(c.mascara.sum(axis=0), altura)
    pontas = [0, *cortes, largura]
    pedacos = []
    for a, b in zip(pontas, pontas[1:]):
        mascara = c.mascara[:, a:b]
        linhas = np.nonzero(mascara.any(axis=1))[0]
        if len(linhas):
            y1, y2 = int(linhas[0]), int(linhas[-1]) + 1
            pedacos.append(_Atomo(c.x1 + a, c.y1 + y1, c.x1 + b, c.y1 + y2, mascara[y1:y2],
                                  c.dono))
    return pedacos


def _vales(perfil: np.ndarray, altura: int) -> List[int]:
    """As colunas de menos tinta, das mais fundas para as mais rasas, longe uma da outra."""
    folga = max(3, int(round(_PEDACO * altura)))
    escolhidas: List[int] = []
    for x in sorted(range(folga, len(perfil) - folga), key=lambda i: (perfil[i], i)):
        if perfil[x] > _VALE * altura or len(escolhidas) >= _VALES:
            break
        if all(abs(x - e) >= folga for e in escolhidas):
            escolhidas.append(x)
    return sorted(escolhidas)


# ----------------------------------------------------------------------
# A linha: onde a letra apoia, e até onde sobem a minúscula e a maiúscula
# ----------------------------------------------------------------------

@dataclass(frozen=True)
class Pauta:
    base: float
    x: float
    alta: float


def pauta(componentes: Sequence[_Atomo], altura: int) -> Pauta:
    """A pauta pelos componentes com altura de letra: a base é onde mais deles apoiam; os topos
    se juntam em dois degraus, o da minúscula e o da maiúscula."""
    letras = [c for c in componentes if c.y2 - c.y1 >= 0.3 * altura]
    if not letras:
        return Pauta(0.8 * altura, 0.37 * altura, 0.15 * altura)
    folga = 0.05 * altura
    base = _mais_cheio([c.y2 for c in letras], folga)
    topos = [c.y1 for c in letras if c.y2 <= base + folga]
    corte = base - 0.53 * altura
    return _completa(base, _degrau(topos, corte, math.inf, folga),
                     _degrau(topos, -math.inf, corte, folga), altura)


def _completa(base: float, x: Optional[float], alta: Optional[float], altura: int) -> Pauta:
    """O degrau que faltou sai do outro, pela proporção da fonte."""
    if x is None:
        x = base - 0.64 * (base - alta) if alta is not None else 0.37 * altura
    if alta is None:
        alta = base - (base - x) / 0.64
    return Pauta(base, x, alta)


def _degrau(topos: Sequence[float], acima_de: float, ate: float, folga: float) -> Optional[float]:
    do_degrau = [t for t in topos if acima_de < t <= ate]
    return _mais_cheio(do_degrau, folga) if do_degrau else None


def _mais_cheio(valores: Sequence[float], folga: float) -> float:
    """A mediana dos valores na janela que junta mais deles."""
    melhor = max(valores, key=lambda v: sum(abs(o - v) <= folga for o in valores))
    return float(np.median([o for o in valores if abs(o - melhor) <= folga]))


# ----------------------------------------------------------------------
# As letras possíveis: a rede, e a altura de cada letra na pauta
# ----------------------------------------------------------------------

_LETRAS_X = frozenset("acemnorsuvwxzı")
_COM_PERNA = frozenset("gpqy")
_COM_HASTE = frozenset("bdfhkl")
#: As que a rede não separa (o recorte vai a 32x32) e a altura separa: a probabilidade delas se
#: soma, e a pauta decide.
_IRMAS = ("cC", "oO0", "sS", "vV", "wW", "xX", "zZ", "uU", "pP", "kK", "jJ", "Il1|")
_FAMILIA = {c: grupo for grupo in _IRMAS for c in grupo}
#: A letra de perna que a borda da tarja corta parece outra: o "j" sem o gancho é um "i", o "y"
#: sem a cauda é um "v". Ela entra com esta fração da probabilidade da outra, e a base decide.
_CORTADAS = {"i": "j", "l": "J", "I": "J", "v": "y"}
_FRACAO_DA_CORTADA = 0.5
_TRACOS = "-–—"
#: O que uma tarja traz além das letras; o resto (figurina, sinal de avaliação) custa caro.
_PONTUACAO = "'’&()"
#: Em log: o preço do algarismo e o do que não é letra, algarismo nem pontuação.
_PRECO_DO_ALGARISMO, _PRECO_DA_PONTUACAO, _PRECO_DO_SINAL = 3.0, 1.0, 4.0
#: Quanto pesa cada ponta fora do lugar: o desvio, em alturas da tarja, que custa 0,5; e o teto.
_DESVIO, _TETO_DO_DESVIO = 0.05, 4.0
#: O piso da probabilidade: uma leitura ruim não vale menos que isto.
_PISO = 1e-4


def _extremos(char: str, p: Pauta, altura: int) -> Tuple[float, Optional[float]]:
    """O topo e a base esperados da letra (a base `None` é a da perna, que a borda da tarja pode
    cortar)."""
    simples = unicodedata.normalize("NFD", char)
    letra = simples[0]
    if len(simples) == 1:
        topo = _topo_da_letra(letra, p, altura)
    else:                                                # o acento
        topo = p.alta + 0.1 * altura if letra.islower() else p.alta - 0.12 * altura
    return topo, None if letra in _COM_PERNA or letra in "jJQ" else p.base


def _topo_da_letra(letra: str, p: Pauta, altura: int) -> float:
    if letra in _LETRAS_X or letra in _COM_PERNA:
        return p.x
    if letra in _COM_HASTE:
        return p.alta - 0.03 * altura
    if letra == "t":
        return p.x - 0.4 * (p.x - p.alta)
    return p.alta + 0.06 * altura if letra in "ij" else p.alta    # o pingo, abaixo da maiúscula


def _custo_da_altura(char: str, y1: int, y2: int, p: Pauta, altura: int) -> float:
    """O preço, em log, da letra com o topo e a base fora do lugar dela."""
    if len(char) > 1:                                    # a ligadura: o topo da letra mais alta
        topos = [_extremos(c, p, altura) for c in char]
        topo = min(t for t, _b in topos)
        base = None if any(b is None for _t, b in topos) else p.base
    else:
        topo, base = _extremos(char, p, altura)
    custo = _desvio(y1 - topo, altura)
    if base is not None:
        return custo + _desvio(y2 - base, altura)
    if char in "JQj":                                    # o J e o j encostam na base ou descem
        return custo + (_desvio(y2 - p.base, altura) if y2 < p.base else 0.0)
    return custo + _desvio(min(0.0, y2 - (p.base + 0.1 * altura)), altura)


#: A largura de cada letra, em alturas da maiúscula: a mediana das lidas certas nos dez volumes
#: do Yusupov (Adobe Garamond Bold), com 3 a 10 % de variação. `Q`, `U`, `q` e `x` não apareceram
#: na amostra e vão pelas vizinhas.
_LARGURAS = {c: w / 0.78 for c, w in dict(
    A=.74, B=.64, C=.71, D=.81, E=.63, F=.55, G=.76, H=.81, I=.36, J=.36, K=.79, L=.64, M=1.0,
    N=.81, O=.81, P=.61, Q=.82, R=.71, S=.51, T=.70, U=.78, V=.79, W=1.12, X=.71, Y=.71, Z=.65,
    a=.47, b=.53, c=.42, d=.57, e=.43, f=.43, g=.54, h=.56, i=.26, j=.26, k=.60, l=.25, m=.83,
    n=.56, o=.51, p=.52, q=.52, r=.38, s=.34, t=.31, u=.55, v=.50, w=.78, x=.52, y=.56,
    z=.45, **dict.fromkeys("0123456789", .42)).items()}
#: O desvio relativo de largura que custa 0,5, e o teto; largo o bastante para outra fonte.
_DESVIO_DA_LARGURA, _TETO_DA_LARGURA = 0.15, 3.0
_LIGADURAS = frozenset(("fi", "fl", "ff", "ffi", "ffl"))
#: O preço do par de letras lido como um glifo só: vale mais cortar.
_PRECO_DO_PAR = 1.0


def _custo_da_largura(char: str, largura: int, p: Pauta) -> float:
    letras = [_LARGURAS.get(unicodedata.normalize("NFD", c)[0]) for c in char]
    if None in letras:
        return 0.0
    esperada = sum(letras) * (0.87 if char in _LIGADURAS else 1.0) * (p.base - p.alta)
    desvio = math.log(largura / esperada) / _DESVIO_DA_LARGURA
    return min(_TETO_DA_LARGURA, 0.5 * desvio ** 2)


def _desvio(distancia: float, altura: int) -> float:
    return min(_TETO_DO_DESVIO, 0.5 * (distancia / (_DESVIO * altura)) ** 2)


def _pontuacao(x1: int, y1: int, x2: int, y2: int, p: Pauta, altura: int) -> Optional[str]:
    """O traço e o ponto se leem pela forma e pelo lugar, sem a rede."""
    w, h = x2 - x1, y2 - y1
    if h <= 0.14 * altura and w >= 2.2 * h and p.x - 0.05 * altura <= (y1 + y2) / 2 <= p.base:
        return "–" if w >= 0.36 * altura else "-"
    if max(w, h) <= 0.26 * altura and w <= 1.7 * h and h <= 1.7 * w and y1 > (p.x + p.base) / 2:
        return "."
    return None


# ----------------------------------------------------------------------
# A linha inteira de uma vez
# ----------------------------------------------------------------------

#: Quantos átomos cabem numa letra, e a largura máxima dela em alturas da tarja.
_ATOMOS_POR_LETRA, _LARGURA_DA_LETRA = 9, 1.25
#: E quantos componentes: a haste e os dois pingos, ou a letra quebrada em três.
_COMPONENTES_POR_LETRA = 3
#: O preço de cortar um componente e o de juntar dois, em log.
_PRECO_DO_CORTE, _PRECO_DE_JUNTAR, _PRECO_DE_JUNTAR_LETRAS = 0.35, 0.35, 1.0
#: O hífen, que nestas tarjas quase sempre é um caco do travessão.
_PRECO_DO_HIFEN = 0.7
#: O pedaço cortado de uma letra raramente é um ponto (é a serifa), mas o "V." pode colar.
_PRECO_DO_SINAL_COLADO = 2.0
#: Pular um cisco: até este tamanho, em alturas da tarja, e a este preço.
_CISCO_PULAVEL, _PRECO_DE_PULAR = 0.2, 0.9
#: A tarja tem ao menos estas letras, com esta confiança média (as medidas ficam acima de 0,8).
_LETRAS_DO_NOME, _CERTEZA_DO_NOME = 3, 0.6
#: Quantas letras por pedaço entram na busca, e quantas classes da rede se olham para achá-las.
_CANDIDATAS, _CLASSES = 4, 60


@dataclass
class Letra:
    """Um glifo da tarja: a caixa (relativa à tarja desentortada), o que é e com que certeza."""

    char: str
    confianca: float
    x1: int
    y1: int
    x2: int
    y2: int


@dataclass
class _Pedaco:
    fim: int
    caixa: Tuple[int, int, int, int]
    #: [(char, custo, probabilidade)], do mais barato ao mais caro.
    leituras: List[Tuple[str, float, float]]
    #: O preço dos cortes e das junções dele.
    forma: float


def ler_positiva(imagem: np.ndarray, alternativas) -> List[Letra]:
    """As letras de uma tarja em positivo (`positiva`), da esquerda para a direita; vazio se não
    há uma linha de texto ali. `alternativas(recorte)` é o `{char: probabilidade}` da rede."""
    altura = imagem.shape[0]
    componentes = _componentes(imagem)
    if sum(c.y2 - c.y1 >= 0.3 * altura for c in componentes) < 3:
        return []
    p = pauta(componentes, altura)
    atomos = _atomos(componentes, p, altura)
    grade = [_pedacos(imagem, atomos, i, p, alternativas) for i in range(len(atomos))]
    letras = _com_o_e_comercial(_melhor_caminho(grade, altura), altura)
    _acertar_o_i(letras, altura)
    return letras if _e_nome(letras) else []


def _com_o_e_comercial(letras: List[Letra], altura: int) -> List[Letra]:
    """O "&" entre dois autores ("L.Kubbel & A.Troitzky"), que a rede lê "X" ou "K" nesta
    fonte: a maiúscula larga sozinha entre dois espaços, sem o ponto da inicial."""
    for antes, letra, depois in zip(letras, letras[1:], letras[2:]):
        sozinha = min(letra.x1 - antes.x2, depois.x1 - letra.x2) > _ESPACO * altura
        if (sozinha and letra.char.isupper() and letra.x2 - letra.x1 >= 0.6 * altura
                and antes.char.isalpha() and depois.char.isupper()):
            letra.char = "&"
    return letras


def _acertar_o_i(letras: List[Letra], altura: int) -> None:
    """O "l" e o "I" que só a palavra separa: a inicial é maiúscula ("l.Kan" é "I.Kan"), e a
    partícula não é ("L.de Ia Bourdonnais")."""
    for palavra in _palavras(letras, altura):
        _acertar_a_palavra(palavra)


#: A inicial minúscula que não é a mesma letra em maiúscula.
_INICIAL = {"l": "I"}


def _acertar_a_palavra(palavra: List[Letra]) -> None:
    escrita = "".join(letra.char for letra in palavra)
    if escrita in ("Ia", "Ie", "Ias", "Ios"):
        palavra[0].char = "l"
    elif len(escrita) > 2 and escrita[-1] == "I" and escrita[-2].islower():
        palavra[-1].char = "l"                           # "JadouI"
    elif len(escrita) == 2 and escrita[1] == "." and escrita[0].islower():
        palavra[0].char = _INICIAL.get(escrita[0], escrita[0].upper())


def _palavras(letras: List[Letra], altura: int) -> List[List[Letra]]:
    palavras: List[List[Letra]] = []
    for antes, letra in zip([None, *letras], letras):
        if antes is None or letra.x1 - antes.x2 > _ESPACO * altura or antes.char in ".–-(":
            palavras.append([])
        palavras[-1].append(letra)
    return palavras


def _e_nome(letras: Sequence[Letra]) -> bool:
    """Três letras ou mais, e lidas com certeza: a foto e a espiral do caderno não passam."""
    lidas = [x for x in letras if x.char.isalnum()]
    return (len(lidas) >= _LETRAS_DO_NOME
            and len(lidas) >= 0.4 * len(letras)          # "N.N. – N.N." tem quatro em nove
            and float(np.mean([x.confianca for x in letras])) >= _CERTEZA_DO_NOME)


def _pedacos(imagem: np.ndarray, atomos: Sequence[_Atomo], inicio: int, p: Pauta, alternativas
             ) -> List[_Pedaco]:
    """O que pode começar no átomo `inicio`: ele sozinho, com o seguinte, com os dois..."""
    altura = imagem.shape[0]
    saida = []
    for fim in range(inicio + 1, min(len(atomos), inicio + _ATOMOS_POR_LETRA) + 1):
        grupo = atomos[inicio:fim]
        caixa = _caixa(grupo)
        if saida and not _cabe_numa_letra(grupo, caixa, altura):
            break
        cortado = fim < len(atomos) and atomos[fim].dono == grupo[-1].dono
        sobra = inicio > 0 and atomos[inicio - 1].dono == grupo[0].dono
        sinal = _pontuacao(*caixa, p, altura)
        if sinal:
            leituras = [(sinal, _custo_do_sinal(sinal, cortado or sobra), 0.98)]
        else:
            leituras = _leituras(alternativas(_recorte(imagem, grupo, caixa)), caixa, p, altura)
        saida.append(_Pedaco(fim, caixa, leituras,
                             _PRECO_DO_CORTE * cortado + _juncoes(grupo, altura)))
    return saida + _pulo(saida[0], inicio, altura)


def _cabe_numa_letra(grupo: Sequence[_Atomo], caixa, altura: int) -> bool:
    return (caixa[2] - caixa[0] <= _LARGURA_DA_LETRA * altura
            and len({a.dono for a in grupo}) <= _COMPONENTES_POR_LETRA)


def _caixa(grupo: Sequence[_Atomo]) -> Tuple[int, int, int, int]:
    return (min(a.x1 for a in grupo), min(a.y1 for a in grupo),
            max(a.x2 for a in grupo), max(a.y2 for a in grupo))


def _custo_do_sinal(sinal: str, colado: bool) -> float:
    return (_PRECO_DO_HIFEN if sinal == "-" else 0.02) + _PRECO_DO_SINAL_COLADO * colado


def _pulo(primeiro: _Pedaco, inicio: int, altura: int) -> List[_Pedaco]:
    """A saída de não ler o átomo, se ele é pequeno como um cisco; pular o ponto custa mais."""
    x1, y1, x2, y2 = primeiro.caixa
    if max(x2 - x1, y2 - y1) > _CISCO_PULAVEL * altura:
        return []
    e_ponto = primeiro.leituras[0][0] == "."
    return [_Pedaco(inicio + 1, primeiro.caixa, [], _PRECO_DE_PULAR * (3 if e_ponto else 1))]


def _juncoes(grupo: Sequence[_Atomo], altura: int) -> float:
    """O preço de ler componentes separados como uma letra: pouco pelo pingo e pela lasca, muito
    por dois com altura de letra lado a lado ("li" não é "h", nem "rn" é "m")."""
    donos: Dict[int, int] = {}
    for a in grupo:
        donos[a.dono] = max(donos.get(a.dono, 0), a.y2 - a.y1)
    inteiros = sum(h >= 0.35 * altura for h in donos.values())
    return (_PRECO_DE_JUNTAR * (len(donos) - 1)
            + _PRECO_DE_JUNTAR_LETRAS * max(0, inteiros - 1))


def _recorte(imagem: np.ndarray, grupo: Sequence[_Atomo], caixa) -> np.ndarray:
    """A tinta dos átomos do grupo no papel branco: o ponto que está sob o "V" não entra."""
    x1, y1, x2, y2 = caixa
    mascara = np.zeros((y2 - y1, x2 - x1), np.uint8)
    for a in grupo:
        mascara[a.y1 - y1:a.y2 - y1, a.x1 - x1:a.x2 - x1] |= a.mascara
    mascara = cv2.dilate(mascara, np.ones((3, 3), np.uint8))    # o cinza da borda da letra
    return np.where(mascara > 0, imagem[y1:y2, x1:x2], 255).astype(np.uint8)


def _leituras(vistas: Dict[str, float], caixa, p: Pauta, altura: int
              ) -> List[Tuple[str, float, float]]:
    saida = []
    for char, probabilidade in _com_as_irmas(vistas).items():
        if probabilidade < _PISO or char in _TRACOS or char in ".,|":
            continue
        custo = -math.log(min(1.0, probabilidade)) + _preco(char)
        custo += _custo_da_altura(char, caixa[1], caixa[3], p, altura)
        custo += _custo_da_largura(char, caixa[2] - caixa[0], p)
        saida.append((char, custo, min(1.0, probabilidade)))
    saida.sort(key=lambda leitura: leitura[1])
    return saida[:_CANDIDATAS] or [("", -math.log(_PISO), 0.0)]


def _com_as_irmas(vistas: Dict[str, float]) -> Dict[str, float]:
    """As probabilidades da rede, com as das letras que ela confunde somadas (`_IRMAS` e
    `_CORTADAS`)."""
    por_letra: Dict[str, float] = {}
    for char, probabilidade in vistas.items():
        if not char.strip():
            continue
        for irma in _FAMILIA.get(char, (char,)):
            por_letra[irma] = por_letra.get(irma, 0.0) + probabilidade
        cortada = _CORTADAS.get(char)
        if cortada:
            por_letra[cortada] = (por_letra.get(cortada, 0.0)
                                  + _FRACAO_DA_CORTADA * probabilidade)
    return por_letra


def _preco(char: str) -> float:
    if all(c.isalpha() for c in char):
        return 0.0 if len(char) == 1 or char in _LIGADURAS else _PRECO_DO_PAR
    if all(c.isalnum() for c in char):
        return _PRECO_DO_ALGARISMO
    return _PRECO_DA_PONTUACAO if char in _PONTUACAO else _PRECO_DO_SINAL


def _melhor_caminho(grade: Sequence[Sequence[_Pedaco]], altura: int) -> List[Letra]:
    """O caminho mais barato do primeiro ao último átomo. O custo da letra pesa pela largura:
    sem isso, uma letra larga mal lida sairia mais barata que as três que ela esconde."""
    n = len(grade)
    # estado: (átomo seguinte, última letra) → (custo, de onde veio, a letra)
    estados: List[Dict[str, tuple]] = [dict() for _ in range(n + 1)]
    estados[0][""] = (0.0, None, None)
    for i in range(n):
        for ultima, (custo, _de, anterior) in list(estados[i].items()):
            for pedaco in grade[i]:
                _estender(estados[pedaco.fim], pedaco, (i, ultima), custo, anterior, altura)
    return _refazer(estados) if estados[n] else []


def _estender(estados: Dict[str, tuple], pedaco: _Pedaco, de: Tuple[int, str], custo: float,
              anterior: Optional[Letra], altura: int) -> None:
    """Os estados a que se chega lendo o pedaço depois da letra `anterior`."""
    if not pedaco.leituras:                              # o cisco pulado: a letra de antes fica
        _propor(estados, de[1], (custo + pedaco.forma, de, anterior))
        return
    x1, y1, x2, y2 = pedaco.caixa
    peso = max(0.35, (x2 - x1) / (0.5 * altura))
    vao = x1 - anterior.x2 if anterior is not None else altura
    for char, preco, probabilidade in pedaco.leituras:
        total = custo + peso * preco + pedaco.forma + _vizinhas(de[1], char, vao > _ESPACO * altura)
        _propor(estados, char, (total, de, Letra(char, probabilidade, x1, y1, x2, y2)))


def _refazer(estados: Sequence[Dict[str, tuple]]) -> List[Letra]:
    """As letras do caminho mais barato, do último estado para o primeiro e viradas."""
    i = len(estados) - 1
    ultima = min(estados[i], key=lambda c: estados[i][c][0])
    saida: List[Letra] = []
    while i:
        _custo, de, letra = estados[i][ultima]
        if letra is not None and (not saida or saida[-1] is not letra):
            saida.append(letra)
        i, ultima = de
    return saida[::-1]


def _propor(estados: Dict[str, tuple], char: str, proposta: tuple) -> None:
    if char not in estados or proposta[0] < estados[char][0]:
        estados[char] = proposta


#: O vão que abre uma palavra, em alturas da tarja.
_ESPACO = 0.16


#: Os preços da vizinhança: a palavra que começa por minúscula, a maiúscula dentro dela, a
#: maiúscula logo depois de outra (falta o ponto da inicial) e o sinal repetido.
_MINUSCULA_NO_COMECO, _MAIUSCULA_NO_MEIO, _DUAS_MAIUSCULAS, _SINAL_REPETIDO = 2.0, 0.9, 2.0, 2.0
#: O "ii", que quase sempre é um "ü".
_DOIS_IS = 1.5
#: O que o algarismo depois de outro devolve do preço dele: o número é uma corrida deles.
_ALGARISMO_SEGUINTE = -2.7


def _vizinhas(antes: str, char: str, espaco: bool) -> float:
    """O preço de uma letra depois da outra num nome: a palavra começa por maiúscula, e dentro
    dela vem minúscula ("McDonnell" e "de la Bourdonnais" pagam e passam)."""
    if not char:
        return 0.0
    if char.isdigit():
        return _ALGARISMO_SEGUINTE if antes.isdigit() and not espaco else 0.0
    if not char[0].isalpha():
        return _sinal_depois(antes, char, espaco)
    return _letra_depois(antes, char, espaco)


def _sinal_depois(antes: str, char: str, espaco: bool) -> float:
    repetido = not antes.isdigit() and (antes == char or antes in _TRACOS and char in _TRACOS)
    solto = char == "(" and not espaco or char == ")" and espaco
    return _SINAL_REPETIDO * bool(antes and (repetido or solto))


def _letra_depois(antes: str, char: str, espaco: bool) -> float:
    if antes == ")" and not espaco:
        return _SINAL_REPETIDO
    if espaco or not antes or not antes[-1].isalpha():
        return 0.0 if char[0].isupper() else _MINUSCULA_NO_COMECO
    return _dentro_da_palavra(antes, char)


def _dentro_da_palavra(antes: str, char: str) -> float:
    if not char[0].isupper():
        return _DOIS_IS if antes == char == "i" else 0.0
    if char == "I" and antes[-1].islower():              # "JadouI": é o "l"
        return _DUAS_MAIUSCULAS
    return _DUAS_MAIUSCULAS if antes[-1].isupper() else _MAIUSCULA_NO_MEIO


# ----------------------------------------------------------------------
# Na página: a tarja sai da segmentação, e as letras dela entram prontas
# ----------------------------------------------------------------------

#: A sombra acima da tarja: até onde sobe, em alturas dela, e o tom e a fração de tinta das
#: linhas que ainda são dela (o cinza liso do scan em tons, uns 180, conta).
_SOMBRA, _TOM_DA_SOMBRA, _TINTA_DA_SOMBRA = 0.6, 225, 0.12
#: A folga em volta do que se apaga, em alturas da tarja: a serrilha do contorno.
_FOLGA = 0.08


def separar(cinza: np.ndarray, leitor) -> Tuple[np.ndarray, List[BoxEntry]]:
    """A página com as tarjas e as sombras pintadas de papel, e os boxes das letras delas, já
    lidos. A mesma matriz e nenhum box, se não há tarja que se leia ou a rede para lê-la."""
    boxes: List[BoxEntry] = []
    limpa = cinza
    if leitor is None or getattr(leitor, "rede", None) is None:
        return limpa, boxes

    def alternativas(recorte: np.ndarray) -> Dict[str, float]:
        return leitor.alternativas(recorte, _CLASSES)

    for tarja in achar(cinza):
        letras = ler_positiva(positiva(cinza, tarja), alternativas)
        if not letras:
            continue
        if limpa is cinza:
            limpa = cinza.copy()
        _apagar(limpa, cinza, tarja)
        boxes.extend(_box(letra, tarja) for letra in letras)
    return limpa, boxes


def _apagar(limpa: np.ndarray, cinza: np.ndarray, tarja: Tarja) -> None:
    x1, y1, x2, y2 = tarja.caixa
    folga = int(round(_FOLGA * tarja.altura)) + 1
    limpa[max(0, _topo_da_sombra(cinza, tarja) - folga):y2 + folga,
          max(0, x1 - folga):x2 + folga] = 255


def _topo_da_sombra(cinza: np.ndarray, tarja: Tarja) -> int:
    """A primeira linha da sombra: sobe da tarja enquanto a linha tem tinta de lado a lado, e
    para no branco antes do título."""
    x1, y1, x2, _y2 = tarja.caixa
    recuo = tarja.altura
    limite = max(0, y1 - int(round(_SOMBRA * tarja.altura)))
    y = y1
    while y > limite and (cinza[y - 1, x1 + recuo:x2 - recuo] < _TOM_DA_SOMBRA
                          ).mean() >= _TINTA_DA_SOMBRA:
        y -= 1
    return y


def _box(letra: Letra, tarja: Tarja) -> BoxEntry:
    meio = (letra.x1 + letra.x2) / 2 / max(1, tarja.x2 - tarja.x1)
    topo = int(round(tarja.topo[0] + meio * (tarja.topo[1] - tarja.topo[0])))
    return BoxEntry(letra.char, tarja.x1 + letra.x1, topo + letra.y1,
                    tarja.x1 + letra.x2, topo + letra.y2, negativo=True,
                    confidence=letra.confianca, source="neural" if letra.char else "none")
