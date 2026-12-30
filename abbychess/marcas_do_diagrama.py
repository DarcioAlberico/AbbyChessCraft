"""As marcas impressas em volta do tabuleiro, achadas nos boxes lidos: as coordenadas (`1`–`8`
ao lado, `a`–`h` acima ou abaixo) e o símbolo da vez (`△` brancas jogam, `▼` pretas jogam, que
a maioria dos livros põe à direita do tabuleiro). Sem Qt.

**Não são texto.** Na p. 29 do Aagaard (*A Matter of Endgame Technique*) o Documento saía com
`8`, `7`... `2`, `△` e `a b c d e f g h` em blocos próprios entre a prosa, e as áreas
automáticas os marcavam como legenda. Quem monta o texto (`texto.montar`, `montagem`) e as
áreas (`zonas.automaticas`) tira as marcas; o símbolo diz o lado a jogar
(`diagramas._com_lado`).

**Coordenada é geometria**, como em `coordenadas` (que as acha na imagem para a borracha): um
caractere sozinho por casa, centrado nela, numa faixa colada ao tabuleiro, e ao menos
`MARCAS_POR_LADO` no lado (o scanner apaga uma ou outra). A legenda logo abaixo ("1-40 Branco
joga") tem as letras coladas e fica; o lance logo acima ("9.e4 Qh5") também.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, Set, Tuple

import cv2
import numpy as np

from abbychess.geometria import cinza

Caixa = Tuple[int, int, int, int]

#: Até onde, em casas, as coordenadas ficam do tabuleiro.
ALCANCE_DAS_COORDENADAS = 0.9

#: Quanto, em casas, o centro da marca pode fugir do centro da fila ou da coluna dela.
FORA_DO_CENTRO = 0.35

#: A maior marca, em casas: acima disto é peça, moldura ou outro tabuleiro.
MARCA_MAXIMA = 0.8

#: Quantas marcas um lado precisa para ser de coordenadas: menos que isto é prosa.
MARCAS_POR_LADO = 3

#: Os caracteres das coordenadas. O `1` lido como `l` ou `I` ainda é a fila 1.
FILAS = frozenset("12345678lI|")
COLUNAS = frozenset("abcdefgh")

#: O símbolo da vez e o lado que ele diz: os triângulos de `core.lado_a_jogar.SIMBOLOS_DO_LADO`
#: e as outras formas vazadas (brancas) e cheias (pretas) que os livros usam.
SIMBOLOS_DO_LADO = {"△": "w", "▽": "w", "○": "w", "□": "w", "◇": "w",
                    "▲": "b", "▼": "b", "●": "b", "■": "b", "◆": "b"}

#: Até onde, em casas, o símbolo da vez fica do tabuleiro.
ALCANCE_DO_SIMBOLO = 1.5

#: O vão, em casas, que o símbolo da vez tem dos outros caracteres da linha dele: o `□` da
#: prosa que contorna o tabuleiro ("24.♖d1□") tem vizinho colado.
VAO_DO_SIMBOLO = 1.0


@dataclass(frozen=True)
class MarcasDoTabuleiro:
    """O que está impresso em volta de um tabuleiro: os índices dos boxes das coordenadas e o
    do símbolo da vez, com o lado que ele diz."""
    tabuleiro: Caixa
    coordenadas: Tuple[int, ...] = ()
    simbolo: Optional[int] = None
    lado: Optional[str] = None
    #: O caractere do símbolo, para quem confere ver de onde o lado veio.
    trecho: str = ""

    @property
    def indices(self) -> Set[int]:
        saida = set(self.coordenadas)
        if self.simbolo is not None:
            saida.add(self.simbolo)
        return saida


def _centro(b) -> Tuple[float, float]:
    return (b.x1 + b.x2) / 2, (b.y1 + b.y2) / 2


def _dentro(cx: float, cy: float, caixa: Caixa) -> bool:
    x1, y1, x2, y2 = caixa
    return x1 <= cx <= x2 and y1 <= cy <= y2


def _sozinho(k: int, boxes: Sequence, casa: float) -> bool:
    """Sem outro caractere a menos de meia casa na mesma linha: a letra da prosa tem vizinho."""
    b = boxes[k]
    cx, cy = _centro(b)
    for j, o in enumerate(boxes):
        # A coluna primeiro, sem chamar `_centro`: quase todos os boxes da página param aqui.
        if abs((o.x1 + o.x2) / 2 - cx) >= 0.5 * casa or j == k or not o.char:
            continue
        if abs((o.y1 + o.y2) / 2 - cy) < 0.5 * (b.y2 - b.y1 + o.y2 - o.y1):
            return False
    return True


def _celula(valor: float, inicio: float, casa: float) -> Optional[int]:
    """A casa (0 a 7, a partir de `inicio`) em cujo centro `valor` cai, ou None."""
    posicao = (valor - inicio) / casa - 0.5
    celula = round(posicao)
    if 0 <= celula <= 7 and abs(posicao - celula) <= FORA_DO_CENTRO:
        return celula
    return None


def _lugar_da_coordenada(b, caixa: Caixa) -> Optional[Tuple[str, int]]:
    """(o lado do tabuleiro, a casa) em que `b` tem lugar de coordenada, ou None."""
    x1, y1, x2, y2 = caixa
    if max(b.x2 - b.x1, b.y2 - b.y1) > MARCA_MAXIMA * min(x2 - x1, y2 - y1) / 8:
        return None
    if b.char in FILAS:
        return _lugar_da_fila(b, caixa)
    if b.char in COLUNAS:
        return _lugar_da_coluna(b, caixa)
    return None


def _lugar_da_fila(b, caixa: Caixa) -> Optional[Tuple[str, int]]:
    """O número ao lado da fila dele: à esquerda ou à direita do tabuleiro."""
    x1, y1, x2, y2 = caixa
    casa_x, (cx, cy) = (x2 - x1) / 8, _centro(b)
    fila = _celula(cy, y1, (y2 - y1) / 8)
    alcance = ALCANCE_DAS_COORDENADAS * casa_x
    if fila is None:
        return None
    if x1 - alcance <= cx < x1:
        return "esquerda", fila
    return ("direita", fila) if x2 < cx <= x2 + alcance else None


def _lugar_da_coluna(b, caixa: Caixa) -> Optional[Tuple[str, int]]:
    """A letra sob (ou sobre) a coluna dela."""
    x1, y1, x2, y2 = caixa
    casa_y, (cx, cy) = (y2 - y1) / 8, _centro(b)
    coluna = _celula(cx, x1, (x2 - x1) / 8)
    alcance = ALCANCE_DAS_COORDENADAS * casa_y
    if coluna is None:
        return None
    if y2 < cy <= y2 + alcance:
        return "abaixo", coluna
    return ("acima", coluna) if y1 - alcance <= cy < y1 else None


def _e_a_da_casa(char: str, lado: str, celula: int, virado: bool) -> bool:
    """A marca é a daquela casa: `8` na fila de cima e `a` na coluna da esquerda (ou o
    contrário, no tabuleiro visto pelas pretas). A letra da prosa que caiu no centro de uma
    casa raramente é a dela."""
    if lado in ("esquerda", "direita"):
        numero = 1 if char in "lI|" else int(char)
        return numero == (celula + 1 if virado else 8 - celula)
    indice = "abcdefgh".index(char)
    return indice == (7 - celula if virado else celula)


def _coordenadas(boxes: Sequence, caixa: Caixa) -> List[int]:
    """As coordenadas de `caixa`: por lado, as marcas sozinhas, cada uma na casa dela (na
    orientação que mais casa), quando são ao menos `MARCAS_POR_LADO` ou quando não há mais
    nada na faixa daquele lado (`_faixa_so_delas`)."""
    casa = (caixa[2] - caixa[0]) / 8
    por_lado: dict = {}
    for k, b in enumerate(boxes):
        lugar = _lugar_da_coordenada(b, caixa) if b.char else None
        if lugar is not None and _sozinho(k, boxes, casa):
            por_lado.setdefault(lugar[0], []).append((k, lugar[1]))
    saida = []
    for lado, dele in por_lado.items():
        marcas = _as_da_casa(boxes, lado, dele)
        if len(marcas) >= MARCAS_POR_LADO or _faixa_so_delas(boxes, caixa, lado, marcas):
            saida.extend(marcas)
    return sorted(saida)


def _as_da_casa(boxes: Sequence, lado: str, dele: Sequence[Tuple[int, int]]) -> List[int]:
    """As marcas do lado que estão na casa delas, na orientação em que mais estão."""
    return max(([k for k, celula in dele if _e_a_da_casa(boxes[k].char, lado, celula, v)]
                for v in (False, True)), key=len)


def _faixa_so_delas(boxes: Sequence, caixa: Caixa, lado: str, marcas: Sequence[int]) -> bool:
    """A faixa de coordenadas do `lado` só tem as `marcas` (ao menos uma).

    **O `g` que sobra.** A segmentação tira os boxes a `pagina.MARGEM_DO_TABULEIRO` do
    tabuleiro, e no Aagaard (pp. 16, 30, 31, 301, 500, 807-809) só o `g` da fileira de baixo
    escapa, pela perna: com uma marca no lado, a regra das `MARCAS_POR_LADO` o deixava no
    texto, e ele virava uma área "g". Sozinho na faixa e na coluna dele, é coordenada; a
    prosa que passa embaixo do tabuleiro tem outras letras na mesma faixa."""
    if not marcas:
        return False
    x1, y1, x2, y2 = caixa
    alcance = ALCANCE_DAS_COORDENADAS * (x2 - x1) / 8
    faixa = {"abaixo": (x1, y2, x2, y2 + alcance), "acima": (x1, y1 - alcance, x2, y1),
             "esquerda": (x1 - alcance, y1, x1, y2), "direita": (x2, y1, x2 + alcance, y2)}[lado]
    dentro = {k for k, b in enumerate(boxes) if b.char and _dentro(*_centro(b), faixa)}
    return dentro <= set(marcas)


def _candidatos_a_simbolo(boxes: Sequence, caixa: Caixa, tabuleiros: Sequence[Caixa],
                          coordenadas: Set[int]) -> list:
    """[(distância a `caixa`, índice)] dos símbolos da vez isolados, no alcance deste tabuleiro."""
    return [(_distancia(*_centro(b), caixa), k) for k, b in enumerate(boxes)
            if b.char in SIMBOLOS_DO_LADO and _do_tabuleiro(b, caixa, tabuleiros)
            and _isolado(k, boxes, (caixa[2] - caixa[0]) / 8, coordenadas)]


def _simbolo(boxes: Sequence, caixa: Caixa, tabuleiros: Sequence[Caixa],
             coordenadas: Set[int]) -> Optional[int]:
    """O índice do símbolo da vez de `caixa`: fora do tabuleiro, a menos de
    `ALCANCE_DO_SIMBOLO` casas dele, longe dos outros caracteres da linha e mais perto deste
    tabuleiro que de outro. Dois símbolos que dizem lados diferentes não dizem nada.
    `coordenadas`: os índices das de todos os `tabuleiros`, que não contam como vizinhas."""
    achados = _candidatos_a_simbolo(boxes, caixa, tabuleiros, coordenadas)
    if not achados or len({SIMBOLOS_DO_LADO[boxes[k].char] for _d, k in achados}) > 1:
        return None
    return min(achados)[1]


def _do_tabuleiro(b, caixa: Caixa, tabuleiros: Sequence[Caixa]) -> bool:
    """`b` está fora dos tabuleiros, a menos de `ALCANCE_DO_SIMBOLO` casas de `caixa`, e não
    mais perto de outro tabuleiro."""
    x1, y1, x2, y2 = caixa
    alcance = ALCANCE_DO_SIMBOLO * (x2 - x1) / 8
    cx, cy = _centro(b)
    if any(_dentro(cx, cy, t) for t in tabuleiros):
        return False
    if not _dentro(cx, cy, (x1 - alcance, y1 - alcance, x2 + alcance, y2 + alcance)):
        return False
    return _distancia(cx, cy, caixa) <= min(_distancia(cx, cy, t) for t in tabuleiros)


def _distancia(cx: float, cy: float, caixa: Caixa) -> float:
    x1, y1, x2, y2 = caixa
    dx = max(x1 - cx, 0.0, cx - x2)
    dy = max(y1 - cy, 0.0, cy - y2)
    return (dx * dx + dy * dy) ** 0.5


def _isolado(k: int, boxes: Sequence, casa: float, coordenadas=()) -> bool:
    """Nenhum caractere a menos de `VAO_DO_SIMBOLO` casas na linha do box `k`."""
    b = boxes[k]
    for j, o in enumerate(boxes):
        if j == k or j in coordenadas or not o.char:
            continue
        if o.y2 < b.y1 or o.y1 > b.y2:                 # outra linha
            continue
        vao = max(o.x1 - b.x2, b.x1 - o.x2)
        if vao < VAO_DO_SIMBOLO * casa:
            return False
    return True


def marcas(boxes: Sequence, tabuleiros: Iterable[Caixa]) -> List[MarcasDoTabuleiro]:
    """As marcas de cada tabuleiro, na ordem de `tabuleiros`. `boxes` são `BoxEntry` (ou
    qualquer coisa com `char`, `x1`, `y1`, `x2`, `y2`)."""
    tabuleiros = [tuple(int(v) for v in t) for t in tabuleiros]
    # Uma vez por tabuleiro: o símbolo de cada um precisa das coordenadas de todos.
    por_caixa = {t: tuple(_coordenadas(boxes, t)) for t in tabuleiros}
    todas = {k for dele in por_caixa.values() for k in dele}
    saida = []
    for caixa in tabuleiros:
        if caixa[2] - caixa[0] < 8 or caixa[3] - caixa[1] < 8:
            saida.append(MarcasDoTabuleiro(caixa))
            continue
        saida.append(_marcas_de(boxes, caixa, por_caixa[caixa],
                                _simbolo(boxes, caixa, tabuleiros, todas)))
    return saida


def _marcas_de(boxes: Sequence, caixa: Caixa, coordenadas: Tuple[int, ...],
               simbolo: Optional[int]) -> MarcasDoTabuleiro:
    char = boxes[simbolo].char if simbolo is not None else ""
    return MarcasDoTabuleiro(caixa, coordenadas, simbolo, SIMBOLOS_DO_LADO.get(char), char)


def indices_das_marcas(boxes: Sequence, tabuleiros: Iterable[Caixa]) -> Set[int]:
    """Os índices, em `boxes`, de todas as marcas de todos os tabuleiros."""
    return {k for m in marcas(boxes, tabuleiros) for k in m.indices}


def sem_as_marcas(boxes: Sequence, tabuleiros: Iterable[Caixa]) -> list:
    """`boxes` sem as coordenadas nem o símbolo da vez dos tabuleiros."""
    tabuleiros = list(tabuleiros)
    if not tabuleiros:
        return list(boxes)
    fora = indices_das_marcas(boxes, tabuleiros)
    return [b for k, b in enumerate(boxes) if k not in fora]


def lado_do_simbolo(boxes: Sequence, caixa: Caixa,
                    tabuleiros: Sequence[Caixa] = ()) -> Tuple[Optional[str], str]:
    """(o lado que o símbolo da vez de `caixa` diz, o símbolo), ou (None, "")."""
    caixa = tuple(int(v) for v in caixa)
    todos = list(dict.fromkeys([tuple(int(v) for v in t) for t in tabuleiros] + [caixa]))
    simbolo = _simbolo(boxes, caixa, todos, {k for t in todos for k in _coordenadas(boxes, t)})
    if simbolo is None:
        return None, ""
    return SIMBOLOS_DO_LADO[boxes[simbolo].char], boxes[simbolo].char


def caixa_com_as_marcas(boxes: Sequence, m: MarcasDoTabuleiro) -> Caixa:
    """A caixa do tabuleiro estendida até as marcas dele."""
    x1, y1, x2, y2 = m.tabuleiro
    for k in m.indices:
        b = boxes[k]
        x1, y1, x2, y2 = min(x1, b.x1), min(y1, b.y1), max(x2, b.x2), max(y2, b.y2)
    return int(x1), int(y1), int(x2), int(y2)


# ----------------------------------------------------------------------
# O símbolo da vez na imagem
# ----------------------------------------------------------------------

#: O triângulo da vez, em casas: o lado maior da caixa dele.
TRIANGULO_MINIMO, TRIANGULO_MAXIMO = 0.3, 0.95

#: A tinta sobre a área do triângulo (o casco): o cheio passa disto, o vazado fica abaixo.
CHEIO = 0.7

#: O começo da faixa, em casas para fora do tabuleiro: a moldura fica de fora.
FOLGA_DA_MOLDURA = 0.08


def simbolo_na_imagem(imagem, caixa: Caixa) -> Tuple[Optional[str], str]:
    """(o lado, o símbolo) do triângulo da vez impresso ao lado do tabuleiro, achado na
    imagem; (None, "") sem ele.

    **Por que na imagem.** A segmentação tira os boxes a `pagina.MARGEM_DO_TABULEIRO` do
    tabuleiro, e na página de exercícios do Aagaard o `△` e o `▼` caem dentro dela: nenhum box
    os traz. Aqui o triângulo é geometria: um componente sozinho na faixa à direita (ou à
    esquerda) do tabuleiro, de três vértices, cheio (`▲`/`▼`, pretas) ou vazado (`△`/`▽`,
    brancas). Dois triângulos que dizem lados diferentes não dizem nada."""
    arr = cinza(imagem)
    casa = (int(caixa[2]) - int(caixa[0])) / 8
    if casa < 4:
        return None, ""
    achados: List[str] = []
    # A direita primeiro: é onde os livros o põem, e o triângulo do tabuleiro vizinho da
    # esquerda cai na faixa esquerda deste.
    for faixa in _faixas_do_simbolo(arr, caixa):
        achados = _triangulos_da_faixa(faixa, casa)
        if achados:
            break
    lados = {SIMBOLOS_DO_LADO[c] for c in achados}
    if len(lados) != 1:
        return None, ""
    return lados.pop(), achados[0]


def _faixas_do_simbolo(arr, caixa: Caixa) -> list:
    """As faixas onde o símbolo da vez pode estar: à direita do tabuleiro, depois à esquerda;
    da altura do tabuleiro com meia casa a mais, sem a moldura."""
    x1, y1, x2, y2 = (int(v) for v in caixa)
    casa = (x2 - x1) / 8
    folga, alcance = int(round(FOLGA_DA_MOLDURA * casa)), int(round(ALCANCE_DO_SIMBOLO * casa))
    topo, pe = max(0, int(y1 - 0.5 * casa)), min(arr.shape[0], int(y2 + 0.5 * casa))
    faixas = []
    for a, b in ((x2 + folga, x2 + alcance), (x1 - alcance, x1 - folga)):
        a, b = max(0, a), min(arr.shape[1], b)
        if b - a >= casa * TRIANGULO_MINIMO and pe > topo:
            faixas.append(arr[topo:pe, a:b])
    return faixas


def _triangulos_da_faixa(faixa, casa: float) -> List[str]:
    """Os triângulos sozinhos da faixa, inteiros nela (o cortado pela borda é de outro)."""
    if int(faixa.max()) - int(faixa.min()) < 40:           # papel
        return []
    tinta = (faixa < 128).astype(np.uint8)
    contornos, hierarquia = cv2.findContours(tinta, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if hierarquia is None:
        return []
    componentes = [c for k, c in enumerate(contornos) if hierarquia[0][k][3] == -1]
    achados = []
    for contorno in componentes:
        if not _inteiro_na_faixa(contorno, tinta.shape):
            continue
        char = _triangulo(contorno, tinta, casa)
        if char and _sozinho_na_faixa(contorno, componentes, casa):
            achados.append(char)
    return achados


def _inteiro_na_faixa(contorno, forma) -> bool:
    x, y, w, h = cv2.boundingRect(contorno)
    return x > 0 and y > 0 and x + w < forma[1] and y + h < forma[0]


def _triangulo(contorno, tinta, casa: float) -> str:
    """O caractere do triângulo que o contorno é (`△ ▽ ▲ ▼`), ou ""."""
    vertices = _vertices_do_triangulo(contorno, casa)
    if vertices is None:
        return ""
    casco = cv2.convexHull(contorno)
    mascara = np.zeros_like(tinta)
    cv2.drawContours(mascara, [casco], -1, 1, thickness=-1)
    cheio = float((tinta & mascara).sum()) / max(1.0, float(mascara.sum())) > CHEIO
    ys = sorted(int(v[0][1]) for v in vertices)
    para_cima = (ys[1] - ys[0]) > (ys[2] - ys[1])          # dois vértices embaixo
    if cheio:
        return "▲" if para_cima else "▼"
    return "△" if para_cima else "▽"


def _vertices_do_triangulo(contorno, casa: float):
    """Os três vértices do casco do contorno, quando ele é um triângulo do tamanho do
    símbolo da vez; None nos outros (um "7", um "4", a prosa)."""
    _x, _y, w, h = cv2.boundingRect(contorno)
    if not TRIANGULO_MINIMO * casa <= max(w, h) <= TRIANGULO_MAXIMO * casa:
        return None
    if not 0.6 <= w / max(h, 1) <= 1.7:
        return None
    casco = cv2.convexHull(contorno)
    vertices = cv2.approxPolyDP(casco, 0.08 * cv2.arcLength(casco, True), True)
    area = cv2.contourArea(casco)
    if len(vertices) != 3 or not 0.35 * w * h <= area <= 0.65 * w * h:
        return None
    return vertices if cv2.contourArea(contorno) >= 0.9 * area else None


def _sozinho_na_faixa(contorno, componentes, casa: float) -> bool:
    """Nenhum outro componente a menos de meia casa: a prosa e os números têm vizinhos."""
    x, y, w, h = cv2.boundingRect(contorno)
    margem = 0.5 * casa
    for outro in componentes:
        if outro is contorno:
            continue
        ox, oy, ow, oh = cv2.boundingRect(outro)
        if ow * oh < 0.0025 * casa * casa:                 # poeira
            continue
        if (ox < x + w + margem and ox + ow > x - margem
                and oy < y + h + margem and oy + oh > y - margem):
            return False
    return True
