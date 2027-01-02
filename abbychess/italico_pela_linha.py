"""A palavra itálica lida pela linha, encaixada nos boxes (I3 e I4 do `plans/plano-italico.md`).

A rede de glifos não conhece a letra inclinada; o `leitor_de_linha` a lê bem, mas devolve texto,
e o programa precisa de um caractere por box. Aqui, em cada linha com prosa itálica:

1. a tira da linha é lida inteira, com a prosa reta e os lances em volta, que dão o contexto;
2. os pedaços do texto lido (entre espaços) se ligam às palavras do programa pelo lugar na tira
   (`_grupos`); o grupo com lance, número, figurina, letra reta ou box decidido pelo usuário
   fica como está;
3. dentro do grupo, os caracteres e os boxes se casam na ordem, pelo lugar (`_casar`): um para
   um; um box com dois ou três caracteres (as letras coladas: o box é cortado entre elas, e a
   ligadura fica inteira); ou dois boxes para um caractere (a letra partida, que se junta).
   A palavra com sobra de caractere ou de box fica como estava;
4. a palavra encaixada leva a fonte `linha`. A que o dicionário não conhece, ou lida com pouca
   confiança, muda e vai para a revisão, com uma letra marcada (`CONFIANCA_DUVIDOSA`). A letra
   que um padrão ensinado lia de outro jeito também muda e vai para a revisão: nas 91 vezes
   medidas em que os dois discordavam, a linha estava certa em 90 e o padrão em nenhuma.

No livro em outro alfabeto, a linha lê a prosa toda, e não só a itálica (`escrita.Escrita`).
"""

from __future__ import annotations

import itertools
import math
import re
import unicodedata
from bisect import bisect_left, bisect_right
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from statistics import median
from typing import Callable, Collection, Dict, List, NamedTuple, Optional, Sequence, Tuple

import numpy as np
from PIL import Image

from core.box_model import BoxEntry
from core.notacao import parece_lance

from abbychess import editar_boxes as eb
from abbychess import lances_com_letra as lc
from abbychess import lances_russos as lr
from abbychess.efeitos import SEM_ITALICO, e_de_prosa, linhas_de_palavras
from abbychess.escrita import LATINA, Escrita, palavra_russa, prosa_ou_numero, sem_a_casa
from abbychess.leitor import FONTE_LINHA, FONTE_LIVRO, FONTE_MANUAL, FONTE_NATIVA
from abbychess.leitor_de_linha import LINHAS_JUNTAS, Letra
from abbychess.letra_pela_palavra import com_as_metades
from abbychess.pagina import cinza

#: A margem da tira, em larguras medianas dos boxes da linha.
MARGEM = 0.5
#: A lacuna, em larguras medianas, que separa dois trechos da mesma linha (a outra coluna).
LACUNA_DO_TRECHO = 8.0
#: Quanto o pedaço lido precisa cobrir da palavra, em larguras medianas, para ser dela.
COBERTURA = 0.5
#: O custo, em larguras medianas, de cortar um box, de juntar dois e de deixar um sem par.
CUSTO_DO_CORTE, CUSTO_DA_JUNCAO, CUSTO_DA_SOBRA = 0.6, 0.6, 2.5
#: O desconto do caractere que a rede de glifos já tinha lido igual.
DESCONTO_DO_IGUAL = 0.4
#: O peso da largura do box contra a esperada das letras (o logaritmo da razão das duas).
PESO_DA_LARGURA = 0.8
#: A largura das letras itálicas, em larguras medianas dos boxes da linha: a mediana de 3.686
#: letras de três livros de fontes diferentes, que variam pouco entre si.
_LARGURAS = {"i": 0.62, "l": 0.75, "t": 0.75, "s": 0.85, "e": 0.92, "c": 0.93, "r": 0.95,
             "v": 0.95, "d": 1.3, "g": 1.25, "y": 1.25, "p": 1.4, "f": 1.5, "w": 1.55, "m": 1.6,
             "I": 0.9, "J": 1.2, "L": 1.2, "S": 1.15, "M": 2.0, "W": 2.1}
LARGURA_DA_MINUSCULA, LARGURA_DA_MAIUSCULA, LARGURA_DO_SINAL = 1.07, 1.45, 0.4
#: A tangente da inclinação comum do itálico (14 graus), para o centro da letra inclinada.
INCLINACAO = 0.25
#: As ligaduras impressas numa peça só: o box fica inteiro, com as duas letras.
LIGADURAS = frozenset({"fi", "fl", "ff", "ffi", "ffl", "Th"})
#: A confiança com que a palavra vai para a revisão, abaixo de qualquer limiar de uso.
CONFIANCA_DUVIDOSA = 0.3

#: Os sinais de largura inteira, que o alfabeto do modelo tem por causa do chinês.
_LARGOS = str.maketrans({"，": ",", "．": ".", "：": ":", "；": ";", "！": "!", "？": "?",
                         "（": "(", "）": ")", "。": ".", "、": ","})
#: Os desenhos que a leitura da linha não distingue: vale o que o programa leu.
_IGUAIS = ("'’‘`´", "\"“”„", "-–—")

#: A captura de peão sem a fileira ("exd"), que `parece_lance` não conhece.
_CAPTURA = re.compile(r"[a-h]x[a-h]\b")

#: A figurina com a casa ("♘f6", "♕:d5", "♖ad1"), que é da rede; a sem casa pode ser um "ф".
_LANCE_COM_FIGURINA = re.compile(r"[♔-♟][a-h1-8]?[:x]?[a-h][1-8]")

#: O custo do espaço que só o programa ou só a linha tem.
CUSTO_DO_ESPACO = 0.5

#: Uma ligação: os boxes (posições no grupo) e os caracteres (posições no texto).
Par = Tuple[range, range]
#: Se o dicionário conhece a palavra (`None`: não há dicionário do idioma da página), e o que o
#: escolhe pelo texto das linhas lidas.
Conhece = Callable[[str], Optional[bool]]
Dicionario = Callable[[List[str]], Conhece]


@dataclass
class Encaixe:
    """O que mudou na página: as palavras trocadas, as delas que ficaram para a revisão, as que
    não encaixaram, e os boxes antes dos quais a linha tem um espaço que o programa não via."""

    trocadas: int = 0
    duvidosas: int = 0
    sem_encaixe: int = 0
    espacos: List[BoxEntry] = field(default_factory=list)
    #: As figurinas separadas da letra colada, que a rede ainda tem de ler.
    figurinas: List[BoxEntry] = field(default_factory=list)

    def lidos(self, boxes: Sequence[BoxEntry]) -> set:
        """Os `id` dos boxes que a linha leu: a palavra inteira já serviu de contexto, e a rede
        de glifos não os completa nem os troca."""
        return {id(b) for b in boxes if b.source == FONTE_LINHA}


def encaixar(imagem: Image.Image, boxes: List[BoxEntry], italicos: List[Optional[bool]],
             paralelas: Sequence[list], ler: Callable[[np.ndarray], List[Letra]],
             dicionario: Dicionario, fora: Collection[int] = (),
             escrita: Escrita = LATINA) -> Encaixe:
    """Troca no lugar a leitura das palavras de prosa itálicas. Muda `boxes` e, com ele,
    `italicos` e as listas `paralelas` (uma entrada por box). O idioma sai das linhas lidas
    (`dicionario`): na página toda em itálico, a rede de glifos não lê palavra que o diga.
    `fora`: os `id` dos boxes que o usuário decidiu; `escrita`: o alfabeto do livro."""
    resultado = Encaixe()
    if escrita.toda_a_prosa:
        lr.juntar_os_dois_pontos(boxes, [italicos, *paralelas], lambda b: not _decidido(b, fora))
    elif not any(italicos):
        return resultado
    trocas: Dict[int, tuple] = {}
    trechos = _trechos_que_mudam(boxes, italicos, fora, escrita)
    lidos = _ler_os_trechos(cinza(imagem), boxes, trechos, ler, escrita)
    conhece = _do_dicionario(dicionario, lidos, escrita)
    escrita, lidos = _com_as_letras(boxes, escrita, lidos, fora)
    for trecho, letras in lidos:
        for grupo in _grupos(boxes, trecho, letras, escrita, italicos):
            _encaixar_o_grupo(imagem, boxes, grupo, conhece, trocas, resultado)
    if escrita.toda_a_prosa:
        resultado.figurinas = _consertar_os_lances(imagem, boxes, lidos, trocas, fora)
    _aplicar(boxes, [italicos, *paralelas], trocas, resultado)
    if escrita.toda_a_prosa:
        _minusculas_pela_altura(boxes)
    if escrita.letras_nos_lances:
        _acertar_os_da_rede(boxes, fora)
    return resultado


def _de_letras(boxes, lidos) -> bool:
    return lc.e_de_letras(
        [_texto_da_rede(boxes, p.indices) for trecho, _l in lidos for p in trecho],
        [p for _t, letras in lidos for p in "".join(x.char for x in letras).split()])


def _com_as_letras(boxes, escrita: Escrita, lidos, fora) -> Tuple[Escrita, list]:
    """Na página que imprime as letras das peças, a escrita que aceita o lance com letra, e os
    trechos em que também mudam as palavras em que a rede viu uma figurina: ali, ela é falsa."""
    if not (escrita.toda_a_prosa and _de_letras(boxes, lidos)):
        return escrita, lidos

    def acertar(palavra: str) -> str:
        return lc.acertar(palavra) or escrita.acertar(palavra)

    return (replace(escrita, acertar=acertar, letras_nos_lances=True),
            [([replace(p, muda=p.muda or not _tem_decidido(boxes, p.indices, fora))
               for p in trecho], letras) for trecho, letras in lidos])


def _texto_da_rede(boxes, indices: Sequence[int]) -> str:
    return "".join(boxes[i].char or lr.NAO_LIDO for i in indices)


def _acertar_os_da_rede(boxes: List[BoxEntry], fora: Collection[int]) -> None:
    """O lance que a linha não trocou fica com as letras da peça no alfabeto delas."""
    for indices in (p for linha in linhas_de_palavras(boxes) for p in linha):
        certo = lc.da_rede(_texto_da_rede(boxes, indices))
        if certo and len(certo) == len(indices) and not _tem_decidido(boxes, indices, fora):
            for i, char in zip(indices, certo):
                if boxes[i].char != char:
                    boxes[i] = replace(boxes[i], char=char)


def _do_dicionario(dicionario: Dicionario, lidos, escrita: Escrita) -> Conhece:
    textos = ["".join(letra.char for letra in letras) for _t, letras in lidos]
    conhece = dicionario(textos)
    return com_as_metades(conhece, textos) if escrita.toda_a_prosa else conhece


def _consertar_os_lances(imagem, boxes, lidos, trocas: dict,
                          fora: Collection[int]) -> List[BoxEntry]:
    """O que a linha põe nas palavras que ficaram da rede e deviam ser lance (`lances_russos`).
    Devolve as figurinas separadas, sem leitura."""
    figurinas: List[BoxEntry] = []
    for indices, letras in [(p.indices, letras) for trecho, letras in lidos for p in trecho]:
        if trocas.keys() & set(indices) or _tem_decidido(boxes, indices, fora):
            continue
        for k, novas in lr.consertar([boxes[i] for i in indices], letras).items():
            i = indices[k]
            partes = _partes_do_lance(imagem, boxes[i], novas)
            trocas[i] = ([i], partes, False)
            figurinas += _sem_leitura(partes)
    return figurinas


def _sem_leitura(boxes: List[BoxEntry]) -> List[BoxEntry]:
    return [b for b in boxes if not b.char]


def _tem_decidido(boxes, indices: List[int], fora: Collection[int]) -> bool:
    return any(_decidido(boxes[i], fora) for i in indices)


def _partes_do_lance(imagem, box: BoxEntry, letras: List[Letra]) -> List[BoxEntry]:
    """Os boxes do conserto. A figurina colada à letra sai sem leitura, e a letra, da linha."""
    if letras[0].char != lr.COLADA:
        return _partes(imagem, [box], letras)
    a, b = lr.coluna_da_colada(box)
    tons = np.asarray(imagem.convert("L"))[box.y1:box.y2, a:b]
    partes = [box]
    try:
        eb.dividir(imagem, partes, 0, None, x=a + int(np.argmin((255.0 - tons).sum(axis=0))))
    except ValueError:
        return [box]
    return [replace(partes[0], char="", confidence=0.0),
            _lida(partes[1], letras[1].char, letras[1].confianca)]


#: As letras russas de desenho igual nas duas caixas, sem haste que mude a altura.
_IGUAIS_NAS_CAIXAS = frozenset("вгжзиклмнопстхчшъыьэюядцщ")
#: Até quantas alturas da minúscula a letra lida maiúscula é minúscula (a maiúscula tem 1,45).
ALTURA_DA_MINUSCULA = 1.28


def _minusculas_pela_altura(boxes: List[BoxEntry]) -> None:
    """A linha curta não diz ao modelo a altura das letras, e ele lê "витии" em maiúsculas. A
    régua são as minúsculas de perto (o cabeçalho tem o corpo menor) ou, sem elas, as da página."""
    iguais = [k for k, b in enumerate(boxes) if _igual_nas_caixas(b)]
    minusculas = [k for k in iguais if boxes[k].char.islower()]
    if minusculas:
        _baixar(boxes, sorted(set(iguais) - set(minusculas)), minusculas)


def _baixar(boxes: List[BoxEntry], maiusculas: List[int], minusculas: List[int]) -> None:
    da_pagina = [boxes[k].y2 - boxes[k].y1 for k in minusculas]
    for i in maiusculas:
        perto = _alturas_de_perto(boxes, minusculas, i)
        regua = median(perto if len(perto) >= 3 else da_pagina)
        if boxes[i].y2 - boxes[i].y1 <= ALTURA_DA_MINUSCULA * regua:
            boxes[i] = replace(boxes[i], char=boxes[i].char.lower())


def _igual_nas_caixas(box: BoxEntry) -> bool:
    return box.source == FONTE_LINHA and box.char.lower() in _IGUAIS_NAS_CAIXAS


def _alturas_de_perto(boxes: List[BoxEntry], minusculas: List[int], i: int) -> List[int]:
    """As alturas das minúsculas a até 8 boxes do `i`, na mesma linha."""
    alturas = [(boxes[k].y2 - boxes[k].y1, boxes[k].y2)
               for k in minusculas[bisect_left(minusculas, i - 8):bisect_right(minusculas, i + 8)]]
    return [altura for altura, pe in alturas if abs(pe - boxes[i].y2) < altura / 2]


# ------------------------------------------------------------------ as linhas

@dataclass
class _Palavra:
    indices: List[int]
    x1: int
    x2: int
    #: De prosa, itálica (ou de qualquer letra, na escrita que a linha lê toda) e sem box
    #: decidido pelo usuário: pode mudar.
    muda: bool


def _trechos_que_mudam(boxes, italicos, fora, escrita) -> List[List[_Palavra]]:
    """Os trechos de linha com ao menos uma palavra que pode mudar."""
    trechos = []
    for linha in linhas_de_palavras(boxes):
        palavras = [_palavra(boxes, italicos, fora, escrita, p) for p in linha]
        if palavras:
            trechos += _partir_nas_lacunas(palavras, _largura_mediana(boxes, palavras))
    if escrita.toda_a_prosa:                    # a linha só de lances é lida para o conserto
        return [_sem_as_capturas(boxes, trecho) for trecho in trechos]
    return [trecho for trecho in trechos if _alguma_muda(trecho)]


def _alguma_muda(trecho: List[_Palavra]) -> bool:
    return any(p.muda for p in trecho)


def _sem_as_capturas(boxes, trecho: List[_Palavra]) -> List[_Palavra]:
    """O trecho com a captura curta ("ed") junto de um lance entre as palavras que não mudam."""
    curtas = lr.capturas_ao_lado_de_lance(
        ["".join(boxes[i].char or lr.NAO_LIDO for i in p.indices) for p in trecho])
    return [replace(p, muda=False) if k in curtas else p for k, p in enumerate(trecho)]


def _palavra(boxes, italicos, fora, escrita: Escrita, indices: List[int]) -> _Palavra:
    texto = "".join(boxes[i].char for i in indices)
    if escrita.toda_a_prosa:                # quem diz o que é prosa é a linha (`_e_de_texto`)
        prosa = not _LANCE_COM_FIGURINA.search(texto)
    else:
        prosa = _prosa_italica(boxes, italicos, indices) and not _CAPTURA.search(texto)
    muda = prosa and not any(_decidido(boxes[i], fora) for i in indices)
    return _Palavra(indices, min(boxes[i].x1 for i in indices),
                    max(boxes[i].x2 for i in indices), muda)


def _prosa_italica(boxes, italicos, indices: List[int]) -> bool:
    return all(italicos[i] for i in indices) and e_de_prosa(boxes, indices)


def _decidido(box: BoxEntry, fora: Collection[int]) -> bool:
    """O box que a linha não toca: do usuário, do texto do PDF, girado ou em negativo."""
    return (id(box) in fora or box.source in (FONTE_MANUAL, FONTE_NATIVA)
            or bool(box.angulo) or box.negativo)


def _largura_mediana(boxes, palavras: Sequence[_Palavra]) -> float:
    return max(1.0, median(boxes[i].x2 - boxes[i].x1 for p in palavras for i in p.indices))


def _partir_nas_lacunas(palavras: List[_Palavra], largura: float) -> List[List[_Palavra]]:
    trechos, atual = [], []
    for p in sorted(palavras, key=lambda p: p.x1):
        if atual and p.x1 - max(q.x2 for q in atual) > LACUNA_DO_TRECHO * largura:
            trechos.append(atual)
            atual = []
        atual.append(p)
    return trechos + ([atual] if atual else [])


def _alcance(boxes, trechos: List[List[_Palavra]]) -> Tuple[float, float]:
    """Quanto as linhas da página sobem e descem do pé das letras. A tira da linha curta sem
    letra alta ("слово...") vai até aí: justa nela, o modelo a lia em maiúsculas."""
    medidas = []
    for trecho in trechos:
        da_linha = [boxes[i] for p in trecho for i in p.indices]
        pe, (y1, y2) = median(b.y2 for b in da_linha), _faixa(da_linha)
        medidas.append((pe - y1, y2 - pe))
    return tuple(median(m) for m in zip(*medidas)) if medidas else (0.0, 0.0)


def _ate_o_alcance(da_linha: List[BoxEntry], y1: int, y2: int,
                   alcance: Tuple[float, float]) -> Tuple[int, int]:
    pe = median(b.y2 for b in da_linha)
    return min(y1, round(pe - alcance[0])), max(y2, round(pe + alcance[1]))


def _ler_os_trechos(pagina: np.ndarray, boxes, trechos: List[List[_Palavra]], ler,
                    escrita: Escrita) -> List[Tuple[List[_Palavra], List[Letra]]]:
    alcance = _alcance(boxes, trechos) if escrita.toda_a_prosa else None
    with ThreadPoolExecutor(LINHAS_JUNTAS) as juntas:
        return list(zip(trechos, juntas.map(
            lambda trecho: _ler_o_trecho(pagina, boxes, trecho, ler, alcance), trechos)))


def _ler_o_trecho(pagina: np.ndarray, boxes, trecho: List[_Palavra], ler,
                  alcance: Optional[Tuple[float, float]]) -> List[Letra]:
    """Os caracteres do trecho, com o `x` nas colunas da página. Com o `alcance`, sem os da
    margem: o "10,5" às vezes vem em dois trechos, e a vírgula saía nos dois."""
    da_linha = [boxes[i] for p in trecho for i in p.indices]
    margem = round(MARGEM * _largura_mediana(boxes, trecho))
    y1, y2 = _faixa(da_linha)
    if alcance:
        y1, y2 = _ate_o_alcance(da_linha, y1, y2, alcance)
    fim = max(p.x2 for p in trecho)
    x1, x2 = trecho[0].x1 - margem, fim + margem
    x1, y1 = max(0, x1), max(0, y1 - margem // 2)
    tira = pagina[y1:y2 + margem // 2, x1:x2]
    letras = [replace(letra, char=letra.char.translate(_LARGOS), x=letra.x + x1)
              for letra in ler(tira)]
    return [x for x in letras if trecho[0].x1 - margem / 2 <= x.x <= fim] if alcance else letras


def _faixa(da_linha: List[BoxEntry]) -> Tuple[int, int]:
    """O topo e o pé da linha, sem o box perdido de outra linha ou a letra capitular: os que
    passam mais de uma altura mediana do centro mediano ficam cortados nela."""
    altura = median(b.y2 - b.y1 for b in da_linha)
    meio = median((b.y1 + b.y2) / 2 for b in da_linha)
    limite = 1.6 * altura
    return (round(max(meio - limite, min(b.y1 for b in da_linha))),
            round(min(meio + limite, max(b.y2 for b in da_linha))))


# ------------------------------------------------------------------ os grupos

@dataclass
class _Grupo:
    """As palavras do programa e os pedaços do texto lido que se cobrem."""

    palavras: List[_Palavra]
    pedacos: List[List[Letra]]
    largura: float
    escrita: Escrita
    inclinacao: float


def _grupos(boxes, trecho: List[_Palavra], letras: List[Letra], escrita: Escrita,
            italicos: Sequence[Optional[bool]]) -> List[_Grupo]:
    """Os grupos do trecho em que toda palavra pode mudar. O que não tem pedaço nenhum (a linha
    não leu nada ali) fica fora."""
    largura = _largura_mediana(boxes, trecho)
    pedacos = [_num_alfabeto_so(p, escrita) for p in _pedacos(letras, _divisas(trecho))]
    return [_Grupo(palavras, [pedacos[k] for k in deles], largura, escrita,
                   INCLINACAO * all(italicos[i] for p in palavras for i in p.indices))
            for palavras, deles in _juntos(trecho, pedacos, largura, escrita.toda_a_prosa)
            if deles and all(p.muda for p in palavras)]


def _num_alfabeto_so(pedaco: List[Letra], escrita: Escrita) -> List[Letra]:
    certa = escrita.acertar("".join(letra.char for letra in pedaco))
    return [replace(letra, char=c, lida=letra.char) for letra, c in zip(pedaco, certa)]


def _juntos(trecho: List[_Palavra], pedacos: List[List[Letra]], largura: float,
            soltas: bool) -> list:
    """`(palavras, posições dos pedaços)`: a palavra que divide um pedaço com a de antes fica
    no grupo dela. `soltas`: a letra sozinha é da palavra em que o lugar dela cai, mesmo na
    beira (o modelo marca o "в" no começo dele)."""
    abertos: List[Tuple[list, list]] = []
    for palavra in trecho:
        dela = [k for k, p in enumerate(pedacos) if _e_dela(p, palavra, largura, soltas)]
        if abertos and set(dela) & set(abertos[-1][1]):
            abertos[-1][0].append(palavra)
            abertos[-1][1].extend(k for k in dela if k not in abertos[-1][1])
        else:
            abertos.append(([palavra], dela))
    return abertos


def _e_dela(pedaco: List[Letra], palavra: _Palavra, largura: float, soltas: bool) -> bool:
    return (_cobre(pedaco, palavra, largura)
            or soltas and _solta_em(pedaco, palavra, largura))


def _solta_em(pedaco: List[Letra], palavra: _Palavra, largura: float) -> bool:
    return (len(pedaco) == 1 == len(palavra.indices)
            and palavra.x1 - largura / 2 < pedaco[0].x < palavra.x2)


def _divisas(trecho: List[_Palavra]) -> List[float]:
    """O meio da lacuna entre a palavra que pode mudar e a vizinha que não pode: a linha às
    vezes engole o espaço, e sem a divisa o lance vizinho prenderia a palavra."""
    return [(a.x2 + b.x1) / 2 for a, b in zip(trecho, trecho[1:]) if a.muda != b.muda]


def _pedacos(letras: List[Letra], divisas: Sequence[float]) -> List[List[Letra]]:
    saida: List[List[Letra]] = [[]]
    for letra in letras:
        if saida[-1] and any(saida[-1][-1].x < d <= letra.x for d in divisas):
            saida.append([])
        if letra.char.isspace():
            saida.append([])
        else:
            saida[-1].append(letra)
    return [p for p in saida if p]


def _cobre(pedaco: List[Letra], palavra: _Palavra, largura: float) -> bool:
    meia = largura / 2
    a, b = pedaco[0].x - meia, pedaco[-1].x + meia
    comum = min(b, palavra.x2) - max(a, palavra.x1)
    return comum > COBERTURA * min(largura, palavra.x2 - palavra.x1, b - a)


# ------------------------------------------------------------------ o encaixe

@dataclass(frozen=True)
class _Casado:
    """O grupo casado: os índices dos boxes e as letras, na ordem, e onde começa cada pedaço."""

    imagem: Image.Image
    boxes: List[BoxEntry]
    indices: List[int]
    letras: List[Letra]
    comecos: set
    #: Os pontos seguidos que a linha leu num só ficam como a rede os leu.
    reticencias: bool


def _encaixar_o_grupo(imagem, boxes, grupo: _Grupo, conhece: Conhece, trocas: dict,
                      resultado: Encaixe) -> None:
    """Casa o grupo inteiro e julga cada parte dele (`_partes_do_grupo`) sozinha: a sobra ou o
    algarismo de uma palavra não prende as vizinhas."""
    casado, partes = _casar_o_grupo(imagem, boxes, grupo, conhece)
    for parte in partes:
        pedacos = _pedacos_da_parte(parte, casado.letras, casado.comecos)
        if not _pode_trocar(casado, parte, pedacos, grupo.escrita):
            resultado.sem_encaixe += 1
            continue
        duvidosas = _duvidosas(casado, parte, pedacos, conhece)
        resultado.trocadas += 1
        resultado.duvidosas += bool(duvidosas)
        for par in parte:
            troca = _troca_do_par(casado, par, duvidosas, par is not parte[0])
            trocas[troca[0][0]] = troca


def _pode_trocar(casado: _Casado, parte: List[Par], pedacos: List[List[Letra]],
                 escrita: Escrita) -> bool:
    """Todo box tem letra, toda letra tem box, e o que a linha leu é prosa."""
    return (all(a and b for a, b in parte) and _sao_de_texto(pedacos, escrita)
            and not _casa_da_rede(casado, parte, pedacos)
            and (escrita.letras_nos_lances or not _figurina_de_verdade(casado, parte, pedacos)))


def _sao_de_texto(pedacos: List[List[Letra]], escrita: Escrita) -> bool:
    """Na página com as letras das peças, também a casa grudada na palavra vizinha ("слонаf4")."""
    grudada = escrita.letras_nos_lances and len(pedacos) > 1
    return all(_e_de_texto(p, escrita) or grudada and lc.e_casa("".join(x.char for x in p))
               for p in pedacos)


def _casa_da_rede(casado: _Casado, parte: List[Par], pedacos: List[List[Letra]]) -> bool:
    return lc.casa_so_na_rede(
        _texto_da_rede(casado.boxes, [casado.indices[k] for dos_boxes, _l in parte
                                      for k in dos_boxes]),
        "".join(x.char for p in pedacos for x in p))


def _figurina_de_verdade(casado: _Casado, parte: List[Par], pedacos: List[List[Letra]]) -> bool:
    """A rede viu uma figurina, e a linha não leu ali uma palavra. Bastam duas letras ("фи-", do
    fim da linha) quando o que a linha leu no lugar da figurina é só o "ф"."""
    no_lugar = ["".join(casado.letras[k].char for k in das_letras) for dos_boxes, das_letras in parte
                if _tem_figurina(casado, dos_boxes)]
    minimo = 2 if set(no_lugar) <= {"ф"} else 3
    return bool(no_lugar) and not all(
        palavra_russa("".join(x.char for x in p), minimo) for p in pedacos)


def _tem_figurina(casado: _Casado, dos_boxes: Sequence[int]) -> bool:
    return any(c in SEM_ITALICO for k in dos_boxes for c in casado.boxes[casado.indices[k]].char)


def _casar_o_grupo(imagem, boxes, grupo: _Grupo, conhece: Conhece
                   ) -> Tuple[_Casado, List[List[Par]]]:
    de_quem = {i: k for k, p in enumerate(grupo.palavras) for i in p.indices}
    meio = _meio_da_linha([boxes[i] for i in de_quem])
    indices = sorted(de_quem, key=lambda i: (de_quem[i], _centro(boxes[i], meio,
                                                                    grupo.inclinacao)))
    letras = [letra for pedaco in grupo.pedacos for letra in _pelo_dicionario(pedaco, conhece)]
    casado = _Casado(imagem, boxes, indices, letras, _comecos(grupo.pedacos),
                     grupo.escrita.toda_a_prosa)
    donas = [de_quem[i] for i in indices]
    pares = _casar([boxes[i] for i in indices], letras, _Medidas(
        grupo.largura, meio, _mudancas(donas), casado.comecos, grupo.inclinacao,
        grupo.escrita.larguras))
    return casado, _partes_do_grupo(pares, donas)


def _mudancas(donas: List[int]) -> set:
    """As posições em que começa outra palavra, sem a primeira."""
    return {k for k in range(1, len(donas)) if donas[k] != donas[k - 1]}


def _duvidosas(casado: _Casado, parte: List[Par], pedacos: List[List[Letra]],
               conhece: Conhece) -> set:
    """As posições, nas letras do grupo, das que vão para a revisão."""
    primeira = parte[0][1][0]
    firmes = {das_letras[0] - primeira for dos_boxes, das_letras in parte
              if len(dos_boxes) == len(das_letras) == 1
              and _confirmada(casado.boxes[casado.indices[dos_boxes[0]]],
                              casado.letras[das_letras[0]].char)}
    return {primeira + k for k in _duvidosos(pedacos, conhece, firmes)}


def _confirmada(box: BoxEntry, char: str) -> bool:
    """O padrão do livro e a linha leem o mesmo: a letra fica como o livro a leu."""
    return box.source == FONTE_LIVRO and _mesmo(box.char, char)


def _troca_do_par(casado: _Casado, par: Par, duvidosas: set, no_meio: bool) -> tuple:
    """`(índices que saem, boxes que entram, se a linha tem um espaço antes deles)`."""
    dos_boxes, das_letras = par
    origem = [casado.indices[k] for k in dos_boxes]
    lidas = [replace(casado.letras[k], confianca=CONFIANCA_DUVIDOSA) if k in duvidosas
             else casado.letras[k] for k in das_letras]
    vizinhos = [_box_na_posicao(casado, k) for k in (dos_boxes[0] - 1, dos_boxes[-1] + 1)]
    espaco = no_meio and das_letras[0] in casado.comecos
    velhos = [casado.boxes[i] for i in origem]
    lidas = _de_italico(velhos, lidas)
    if casado.reticencias and _pontos_juntados(velhos, lidas):
        return origem, velhos, espaco
    pontos = _pontos_que_a_linha_perdeu(velhos, lidas, vizinhos[0]) if casado.reticencias else 0
    peca = _com_a_letra_perdida(velhos[pontos:], lidas, *vizinhos)
    return origem, velhos[:pontos] + _partes(casado.imagem, peca, lidas), espaco


def _box_na_posicao(casado: _Casado, k: int) -> Optional[BoxEntry]:
    return casado.boxes[casado.indices[k]] if 0 <= k < len(casado.indices) else None


def _pontos_juntados(boxes: List[BoxEntry], letras: List[Letra]) -> bool:
    """As reticências e o "!!", que a linha lê com um sinal a menos."""
    return len(boxes) > 1 and {x.char for x in [*boxes, *letras]} in ({"."}, {"!"})


def _de_italico(boxes: List[BoxEntry], letras: List[Letra]) -> List[Letra]:
    if len(boxes) != 1 or len(letras) != 1:
        return letras
    [letra] = letras
    return [replace(letra, char=lc.pela_rede(letra.lida, letra.char, boxes[0].char))]


def _pontos_que_a_linha_perdeu(boxes: List[BoxEntry], letras: List[Letra],
                               antes: Optional[BoxEntry]) -> int:
    """Quantos pontos das reticências ("...Кf6") vieram juntos com a letra seguinte, porque a
    linha leu um a menos: eles ficam."""
    if antes is None or antes.char != "." or letras[0].char == ".":
        return 0
    pontos = len(list(itertools.takewhile(lambda b: b.char == ".", boxes)))
    return pontos if pontos < len(boxes) else 0


def _com_a_letra_perdida(peca: List[BoxEntry], letras: List[Letra], antes: Optional[BoxEntry],
                         depois: Optional[BoxEntry]) -> List[BoxEntry]:
    """A letra a mais que a linha leu na beira do box, ao lado de um vão, pode ser uma que a
    segmentação perdeu ("Mobil dade"): o box vai até o vizinho, e o corte dá a cada letra a
    tinta dela. Se o vão estava vazio, o corte o devolve."""
    if len(letras) <= len(peca):
        return peca
    primeiro, ultimo, saida = peca[0], peca[-1], list(peca)
    if antes and antes.x2 < letras[0].x < primeiro.x1 + _beira(primeiro):
        saida[0] = _ate(saida[0], antes, x1=antes.x2)
    if depois and ultimo.x2 - _beira(ultimo) < letras[-1].x < depois.x1:
        saida[-1] = _ate(saida[-1], depois, x2=depois.x1)
    return saida


def _beira(box: BoxEntry) -> float:
    return (box.x2 - box.x1) / 5


def _ate(box: BoxEntry, vizinho: BoxEntry, **lado) -> BoxEntry:
    return replace(box, y1=min(box.y1, vizinho.y1), y2=max(box.y2, vizinho.y2), **lado)


def _pelo_dicionario(pedaco: List[Letra], conhece: Conhece) -> List[Letra]:
    """O pedaço que o dicionário não conhece, com a letra trocada pela gêmea que a rede viu no
    mesmo lugar, se só uma troca faz uma palavra conhecida ("conbecida" é "conhecida",
    "artisticos" é "artísticos"); senão, como veio. Com qualquer letra, o nome próprio e a
    palavra estrangeira viravam a vizinha do dicionário ("Nimzovitsch", "tabiyat")."""
    texto = "".join(letra.char for letra in pedaco)
    if len(pedaco) < 4 or conhece(texto) is not False:
        return pedaco
    achadas = {}
    for k, letra in enumerate(pedaco):
        for outro in letra.outros:
            if _gemeas(letra.char, outro) and conhece(texto[:k] + outro + texto[k + 1:]):
                achadas[k, outro] = letra
    if len(achadas) != 1:
        return pedaco
    [((k, outro), letra)] = achadas.items()
    return pedaco[:k] + [replace(letra, char=outro)] + pedaco[k + 1:]


def _gemeas(lida: str, outra: str) -> bool:
    """A mesma letra com outro acento, ou o par `b` e `h`, que o itálico fecha igual."""
    return (LATINA.do_livro(outra) and _sem_acento(lida) == _sem_acento(outra) and lida.isalpha()
            or {lida, outra} == {"b", "h"})


def _sem_acento(char: str) -> str:
    return unicodedata.normalize("NFD", char)[0]


def _partes_do_grupo(pares: List[Par], de_quem: List[int]) -> List[List[Par]]:
    """Os pares partidos entre as palavras do programa. O caractere que sobrou entre duas fica
    na de antes; o par com boxes de duas palavras as prende numa parte só."""
    partes: List[List[Par]] = [[]]
    ultima = None
    for dos_boxes, das_letras in pares:
        if dos_boxes:
            if ultima is not None and de_quem[dos_boxes[0]] != ultima:
                partes.append([])
            ultima = de_quem[dos_boxes[-1]]
        partes[-1].append((dos_boxes, das_letras))
    return partes


def _pedacos_da_parte(parte: List[Par], letras: List[Letra], comecos: set) -> List[List[Letra]]:
    """As letras da parte, separadas onde a linha tem espaço."""
    pedacos: List[List[Letra]] = [[]]
    for k in (k for _boxes, das_letras in parte for k in das_letras):
        if k in comecos and pedacos[-1]:
            pedacos.append([])
        pedacos[-1].append(letras[k])
    return [p for p in pedacos if p]


@dataclass(frozen=True)
class _Medidas:
    """O que o casamento mede do grupo: a largura mediana e o meio da altura dos boxes, e as
    posições em que começa cada palavra (nos boxes) e cada pedaço (nas letras), sem a primeira."""

    largura: float
    meio: float
    palavras: set
    pedacos: set
    inclinacao: float
    larguras: Dict[str, float]


def _meio_da_linha(boxes: List[BoxEntry]) -> float:
    return median((b.y1 + b.y2) / 2 for b in boxes)


def _centro(box: BoxEntry, meio: float, inclinacao: float) -> float:
    """O centro do box com a inclinação desfeita: a ponta solta do "f", no alto, fica sobre o
    próprio "f", e não sobre a letra seguinte."""
    return (box.x1 + box.x2) / 2 + inclinacao * ((box.y1 + box.y2) / 2 - meio)


def _e_de_texto(pedaco: List[Letra], escrita: Escrita) -> bool:
    """O pedaço lido é prosa: sem cara de lance, só com caracteres do livro e sem algarismo (na
    escrita que a linha lê toda, sem letra junto dele)."""
    texto = "".join(letra.char for letra in pedaco)
    if escrita.letras_nos_lances and lc.acertar(texto) == texto:
        return True
    texto = sem_a_casa(texto)
    com_numero = prosa_ou_numero(texto) if escrita.toda_a_prosa else not any(
        c.isdigit() for c in texto)
    return (all(map(escrita.do_livro, texto)) and com_numero
            and not parece_lance(texto) and not _CAPTURA.search(texto))


def _comecos(pedacos: List[List[Letra]]) -> set:
    """As posições, no texto sem espaços, em que começa cada pedaço, menos o primeiro."""
    saida, k = set(), 0
    for pedaco in pedacos[:-1]:
        k += len(pedaco)
        saida.add(k)
    return saida


#: Abaixo desta confiança, o caractere põe a palavra na revisão.
CONFIANCA_DA_LETRA = 0.6
#: O mesmo, na página sem dicionário (o espanhol), em que nada mais confirma a palavra.
CONFIANCA_SEM_DICIONARIO = 0.9


def _duvidosos(pedacos: List[List[Letra]], conhece: Conhece, firmes: set) -> set:
    """As posições das letras que vão para a revisão: as de pouca confiança, e a mais fraca do
    pedaço que o dicionário não conhece (uma por palavra: a revisão mostra a palavra). As
    `firmes`, que o livro confirma, nunca vão."""
    saida, k = set(), 0
    for pedaco in pedacos:
        saida |= {k + i for i in _duvidosos_do_pedaco(
            pedaco, conhece, [i for i in range(len(pedaco)) if k + i not in firmes])}
        k += len(pedaco)
    return saida


def _duvidosos_do_pedaco(pedaco: List[Letra], conhece: Conhece, soltas: List[int]) -> set:
    texto = "".join(letra.char for letra in pedaco)
    conhecida = conhece(texto) if any(map(str.isalpha, texto)) else True
    minima = CONFIANCA_SEM_DICIONARIO if conhecida is None else CONFIANCA_DA_LETRA
    saida = {i for i in soltas if pedaco[i].confianca < minima}
    if conhecida is False and soltas:
        saida.add(min(soltas, key=lambda i: pedaco[i].confianca))
    return saida


def _casar(boxes: List[BoxEntry], letras: List[Letra], linha: _Medidas) -> List[Par]:
    """Os pares de boxes e caracteres de menor custo, na ordem. O que sobrou vem com o
    outro lado vazio."""
    n, m = len(boxes), len(letras)
    dos_boxes = _pecas(boxes, _peca_dos_boxes, (1, 2, 3), linha)
    das_letras = _pecas(letras, _peca_das_letras, (1, 2, 3, 4, 5), linha)
    melhor = {(0, 0): (0.0, None, None)}
    for onde in itertools.product(range(n + 1), range(m + 1)):
        ate_aqui = melhor.get(onde, _LONGE)[0]
        for ate, custo in _passos(onde, dos_boxes, das_letras, linha.largura):
            if ate[0] <= n and ate[1] <= m and ate_aqui + custo < melhor.get(ate, _LONGE)[0]:
                melhor[ate] = (ate_aqui + custo, onde, (ate[0] - onde[0], ate[1] - onde[1]))
    return _caminho(melhor, n, m)


_LONGE = (math.inf,)


def _passos(onde: Tuple[int, int], dos_boxes: dict, das_letras: dict, largura: float):
    """`(aonde o passo chega, custo)` de cada passo que sai dali, na ordem dos `_PASSOS`."""
    i, j = onde
    for a, b in _PASSOS:
        peca, letra = dos_boxes.get((i, a)), das_letras.get((j, b))
        if peca and letra:
            yield (i + a, j + b), _custo(peca, letra, largura)
        elif not (a and b):
            yield (i + a, j + b), CUSTO_DA_SOBRA


class _Peca(NamedTuple):
    """Os boxes seguidos, ou os caracteres, que um passo casa: o centro e a largura (a deles, ou
    a esperada), quantos são, o caractere do que é um só, se há espaço antes e quantos dentro."""

    centro: float
    largura: float
    quantos: int
    char: str
    espaco_antes: bool
    espacos_dentro: int


def _pecas(itens: list, peca: Callable, tamanhos: Sequence[int], linha: _Medidas) -> Dict[tuple, _Peca]:
    """`{(começo, quantos): peça}`: cada uma entra em muitos pares, e a conta dela é uma só."""
    return {(k, n): peca(itens[k:k + n], range(k, k + n), linha)
            for n in tamanhos for k in range(len(itens) - n + 1)}


def _peca_dos_boxes(boxes: List[BoxEntry], onde: range, linha: _Medidas) -> _Peca:
    x1, x2 = min(b.x1 for b in boxes), max(b.x2 for b in boxes)
    centro = _centro(boxes[0], linha.meio, linha.inclinacao) if len(boxes) == 1 else (x1 + x2) / 2
    return _Peca(centro, max(1, x2 - x1), len(boxes), boxes[0].char, onde[0] in linha.palavras,
                 sum(k in linha.palavras for k in onde[1:]))


def _peca_das_letras(letras: List[Letra], onde: range, linha: _Medidas) -> _Peca:
    esperada = sum(_largura_da_letra(letra.char, linha.larguras) for letra in letras) * linha.largura
    return _Peca(sum(letra.x for letra in letras) / len(letras), esperada, len(letras),
                 letras[0].char, onde[0] in linha.pedacos,
                 sum(k in linha.pedacos for k in onde[1:]))


#: Quantos boxes e quantos caracteres cada passo casa.
_PASSOS = ((1, 1), (1, 2), (1, 3), (1, 4), (1, 5), (2, 1), (3, 1), (1, 0), (0, 1))


def _caminho(melhor: dict, n: int, m: int) -> List[Par]:
    pares, onde = [], (n, m)
    while onde != (0, 0):
        _custo_total, anterior, (a, b) = melhor[onde]
        pares.append((range(anterior[0], anterior[0] + a), range(anterior[1], anterior[1] + b)))
        onde = anterior
    return pares[::-1]


def _custo(boxes: _Peca, letras: _Peca, largura: float) -> float:
    """O custo de casar estes boxes com estes caracteres, em larguras medianas: a distância
    entre os centros, a largura que não é a das letras, o corte ou a junção, e o espaço que só
    um dos lados tem antes do par ou que o par engoliria."""
    um_para_um = boxes.quantos == letras.quantos == 1
    espacos = ((boxes.espaco_antes != letras.espaco_antes)
               + boxes.espacos_dentro + letras.espacos_dentro)
    return (abs(boxes.centro - letras.centro) / largura
            + PESO_DA_LARGURA * abs(math.log(boxes.largura / letras.largura))
            + CUSTO_DO_CORTE * (letras.quantos - 1) + CUSTO_DA_JUNCAO * (boxes.quantos - 1)
            - DESCONTO_DO_IGUAL * (um_para_um and _mesmo(boxes.char, letras.char))
            + CUSTO_DO_ESPACO * espacos)


def _largura_da_letra(char: str, proprias: Dict[str, float]) -> float:
    if char in proprias:
        return proprias[char]
    base = _sem_acento(char)
    if not base.isalpha():
        return LARGURA_DO_SINAL
    return _LARGURAS.get(base, LARGURA_DA_MAIUSCULA if base.isupper() else LARGURA_DA_MINUSCULA)


def _mesmo(lido: str, da_linha: str) -> bool:
    return lido == da_linha or bool(lido) and any(lido in g and da_linha in g for g in _IGUAIS)


def _partes(imagem, dos_boxes: List[BoxEntry], letras: List[Letra]) -> List[BoxEntry]:
    """Os boxes novos: o mesmo, os vários juntos num só, ou o cortado entre as letras."""
    inteiro = _uniao(dos_boxes) if len(dos_boxes) > 1 else dos_boxes[0]
    texto = "".join(letra.char for letra in letras)
    if len(letras) > 1 and texto not in LIGADURAS:
        cortadas = _cortar(imagem, inteiro, letras)
        if cortadas:
            return [_lida(p, letra.char, letra.confianca) for p, letra in zip(cortadas, letras)]
    confianca = min(letra.confianca for letra in letras)
    if len(dos_boxes) > 1:
        return [_lida(inteiro, texto, confianca)]
    return [_no_lugar(inteiro, texto, confianca)]


def _uniao(boxes: List[BoxEntry]) -> BoxEntry:
    return replace(boxes[0], x1=min(b.x1 for b in boxes), y1=min(b.y1 for b in boxes),
                   x2=max(b.x2 for b in boxes), y2=max(b.y2 for b in boxes))


def _no_lugar(box: BoxEntry, texto: str, confianca: float) -> BoxEntry:
    """O box que fica do mesmo tamanho: a leitura equivalente continua a do programa (a aspa
    curva), a que um padrão do livro confirma fica dele, com a amostra, e a que contraria um
    vai para a revisão."""
    if _confirmada(box, texto):
        return box
    if _mesmo(box.char, texto):
        return _lida(box, box.char, confianca)
    contraria = box.char and box.source == FONTE_LIVRO
    return _lida(box, texto, CONFIANCA_DUVIDOSA if contraria else confianca)


def _lida(box: BoxEntry, char: str, confianca: float) -> BoxEntry:
    return replace(box, char=char, confidence=confianca, source=FONTE_LINHA)


def _cortar(imagem, inteiro: BoxEntry, letras: List[Letra]) -> Optional[List[BoxEntry]]:
    """O box cortado entre cada duas letras, na coluna de menos tinta perto do meio delas;
    `None` se um corte cai fora dele ou deixa um lado sem tinta."""
    x, y = inteiro.x1, inteiro.y1           # no recorte: a página inteira é cara de converter
    recorte = imagem.crop((x, y, inteiro.x2, inteiro.y2)).convert("L")
    tinta = (255.0 - np.asarray(recorte)).sum(axis=0)
    partes = [_deslocado(inteiro, -x, -y)]
    try:
        for a, b in zip(letras, letras[1:]):
            corte = _coluna_do_corte(tinta, (a.x + b.x) / 2 - x, (b.x - a.x) / 4)
            eb.dividir(recorte, partes, len(partes) - 1, None, x=corte)
    except ValueError:
        return None
    return [_deslocado(parte, x, y) for parte in partes]


def _deslocado(box: BoxEntry, x: int, y: int) -> BoxEntry:
    return replace(box, x1=box.x1 + x, y1=box.y1 + y, x2=box.x2 + x, y2=box.y2 + y)


def _coluna_do_corte(tinta: np.ndarray, meio: float, folga: float) -> int:
    a = max(1, int(meio - folga))
    b = min(len(tinta) - 1, int(meio + folga) + 1)
    if a >= b:
        raise ValueError("o corte cai fora do box")
    return a + int(np.argmin(tinta[a:b]))


def _aplicar(boxes: List[BoxEntry], paralelas: Sequence[list], trocas: dict,
             resultado: Encaixe) -> None:
    """Refaz as listas no lugar, com os boxes trocados onde estava o primeiro de cada par."""
    saem = {i for origem, _partes_novas, _e in trocas.values() for i in origem}
    novos: List[BoxEntry] = []
    de_onde: List[int] = []
    for i, box in enumerate(boxes):
        if i in trocas:
            _origem, partes, espaco = trocas[i]
            if espaco:
                resultado.espacos.append(partes[0])
            novos += partes
            de_onde += [i] * len(partes)
        elif i not in saem:
            novos.append(box)
            de_onde.append(i)
    boxes[:] = novos
    for lista in paralelas:
        lista[:] = [lista[i] for i in de_onde]
