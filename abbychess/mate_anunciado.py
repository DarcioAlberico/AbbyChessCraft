"""O "mate em 3" que o livro anuncia junto do diagrama, conferido pelo motor (plano dos lances, etapa
6). Sem Qt.

É a terceira testemunha do diagrama, depois dos lances (`diagrama_pelos_lances`) e da rede: um problema
não tem lances antes que o confirmem. Se o motor não acha o mate na posição lida, procura-se, entre as
peças que a rede também via, a troca de uma casa em que ele aparece (com duas, a prova fabricada deu
consertos errados). Quem confere aceita ou não.

Achar o mate não confirma as 64 casas: um peão longe do rei pode estar errado, e o mate ser o mesmo. Não
achar também não condena a leitura: o livro conta às vezes a defesa que se jogou, e não a melhor.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import replace
from functools import partial
from itertools import islice, takewhile
from typing import Dict, Iterator, List, NamedTuple, Optional, Sequence, Tuple

import chess

from abbychess import diagrama_pelos_lances as dp
from abbychess import lances as lc
from abbychess import texto as tx
from abbychess.motor_de_xadrez import Motor

Caixa = Tuple[int, int, int, int]

#: A que distância do tabuleiro a frase ainda é dele, em alturas da linha dela.
LINHAS_PERTO = 6
#: Quantos consertos o motor experimenta.
CONSERTOS_COM_MOTOR = 12
_NUMEROS = {
    1: "one um uma un uno una une ein einem", 2: "two dois duas dos deux zwei",
    3: "three tres trois drei", 4: "four quatro cuatro quatre vier", 5: "five cinco cinq funf",
    6: "six seis sechs", 7: "seven sete siete sept sieben", 8: "eight oito ocho huit acht",
    9: "nine nove nueve neuf neun", 10: "ten dez diez dix zehn"}
_POR_EXTENSO = {nome: n for n, nomes in _NUMEROS.items() for nome in nomes.split()}
#: Depois do número por extenso, o fim da palavra ou a seguinte colada nele ("dosjugadas").
_MATE_EM = re.compile(
    r"\b(?:mate|matt?)\s+(?:in|en|em)\s+(?:(?P<nome>" + "|".join(sorted(_POR_EXTENSO, key=len, reverse=True))
    + r")(?=\W|$|jug|mov|lan|cou|zug)|(?P<algarismo>[1-9l]\d?)(?!\w))(?!\s+(?:or|ou|o|oder)\s)")
_BRANCAS = re.compile(r"\b(?:white|blanc|branc|weiss)")
_PRETAS = re.compile(r"\b(?:black|negr|pret|schwarz|noir)")
#: O zero e o um no meio de uma palavra; o um de "f1" fica, que é uma casa.
_TROCADO = re.compile(r"[01](?=[a-z])|(?<=[a-z])0|(?<=[i-z])1")
#: O que, antes do "mate em", diz que não é o enunciado do diagrama: a ameaça, ou um lance.
_NAO_E_ENUNCIADO = re.compile(r"threat|amenaz|ameac|menac|droh|[a-h][1-8]")


class _Linha(NamedTuple):
    texto: str
    gids: Tuple[int, ...]
    caixa: Caixa
    bloco: str


def ler_a_frase(texto: str) -> Optional[Tuple[int, str]]:
    """(em quantos lances, "w", "b" ou "") do mate que a frase anuncia; None sem um. A ameaça e a
    prosa com lances não são anúncio."""
    limpo = _sem_enfeite(texto)
    achado = _MATE_EM.search(limpo)
    if achado is None or _NAO_E_ENUNCIADO.search(limpo[:achado.start()]):
        return None
    lances = (_POR_EXTENSO[achado["nome"]] if achado["nome"]
              else int(achado["algarismo"].replace("l", "1")))
    brancas, pretas = _BRANCAS.search(limpo), _PRETAS.search(limpo)
    return lances, "" if bool(brancas) == bool(pretas) else "w" if brancas else "b"


def _sem_enfeite(texto: str) -> str:
    """Em minúsculas, sem acento, e com os trocados do OCR nas palavras ("b1anc0" -> "blanco")."""
    sem_acento = "".join(c for c in unicodedata.normalize("NFD", texto.lower().replace("ß", "ss"))
                         if not unicodedata.combining(c))
    return _TROCADO.sub(lambda m: "ol"[int(m[0])], sem_acento)


def da_pagina(pagina, documento) -> Dict[Caixa, dp.Anuncio]:
    """O mate anunciado de cada diagrama lido, pela caixa dele: o da frase mais perto, logo abaixo ou
    logo acima, na mesma coluna."""
    caixas = [tuple(d.caixa) for d in pagina.diagramas if d.lido]
    if not caixas:
        return {}
    perto = []
    for linha, frase in _frases(_linhas(pagina, documento)):
        distancia, caixa = min((_distancia(linha.caixa, c), c) for c in caixas)
        if distancia <= LINHAS_PERTO:
            perto.append((distancia, caixa, dp.Anuncio(*frase, linha.gids)))
    # Da mais longe à mais perto: a última de cada diagrama é a que fica.
    return {caixa: anuncio for _, caixa, anuncio in sorted(perto, key=lambda p: -p[0])}


def _frases(linhas: Sequence[_Linha]) -> Iterator[Tuple[_Linha, Tuple[int, str]]]:
    """(a linha em que a frase começa, o que ela anuncia). A frase pode acabar na linha de baixo, e o
    lado, ou o lance que a faz prosa, estar na de cima do mesmo bloco."""
    for k, linha in enumerate(linhas):
        antes, depois = _do_bloco(linhas, k - 1, linha), _do_bloco(linhas, k + 1, linha)
        inteira = linha.texto
        if not ler_a_frase(inteira) and not ler_a_frase(depois):
            inteira = f"{inteira} {depois}"
        frase = ler_a_frase(inteira) and ler_a_frase(f"{antes} {inteira}")
        if frase:
            yield linha, frase


def _do_bloco(linhas: Sequence[_Linha], k: int, linha: _Linha) -> str:
    """O texto da linha `k`, se ela é do mesmo bloco da `linha`."""
    return linhas[k].texto if 0 <= k < len(linhas) and linhas[k].bloco == linha.bloco else ""


def _linhas(pagina, documento) -> List[_Linha]:
    caixas = {b.gid: b.entry for b in pagina.boxes}
    normal = tx.normalizador(tx.IMPRESSO)
    linhas = (_linha([lc.palavra_impressa(p, documento, normal) for p in linha.palavras], caixas, bloco.id)
              for bloco in documento.blocos for linha in bloco.linhas)
    return [linha for linha in linhas if linha.gids]


def _linha(palavras, caixas, bloco: str) -> _Linha:
    gids = tuple(g for _, da_palavra in palavras for g in da_palavra if g in caixas)
    entries = [caixas[g] for g in gids]
    return _Linha(" ".join(texto for texto, _ in palavras), gids,
                  _em_volta(entries) if gids else (0, 0, 0, 0), bloco)


def _em_volta(entries) -> Caixa:
    return (min(e.x1 for e in entries), min(e.y1 for e in entries),
            max(e.x2 for e in entries), max(e.y2 for e in entries))


def _distancia(linha: Caixa, tabuleiro: Caixa) -> float:
    """Do tabuleiro à linha, em alturas dela; infinita se ela não está em cima nem embaixo dele."""
    if not tabuleiro[0] <= (linha[0] + linha[2]) / 2 <= tabuleiro[2]:
        return float("inf")
    vao = max(linha[1] - tabuleiro[3], tabuleiro[1] - linha[3])
    return max(vao, 0) / max(linha[3] - linha[1], 1)


# ------------------------------------------------------------ o juízo

def julgar(juizo: dp.Juizo, pecas: str, anuncio: dp.Anuncio, motor: Motor,
           alternativas: dp.Alternativas = ()) -> dp.Juizo:
    """O juízo dos lances com o do mate. O que os lances já disseram fica como está. O tabuleiro virado
    não é proposta: no Grau I, um diagrama com uma dama trocada dava, virado, o mate por acaso."""
    if juizo.confirmado or juizo.conserta:
        return juizo
    casas = dp.em_casas(pecas)
    acha = _procurar(casas, anuncio, motor)
    if acha == anuncio.lances:
        return replace(juizo, anuncio=anuncio, acha=acha, lado=anuncio.lado or None)
    de_uma_casa = takewhile(lambda c: len(c[1]) == 1, dp.consertos(casas, alternativas))
    for consertada, trocas in islice(de_uma_casa, CONSERTOS_COM_MOTOR):
        if _procurar(consertada, anuncio, motor) == anuncio.lances:
            return dp.Juizo(trocas=trocas, de=dp.MATE, anuncio=anuncio, acha=acha,
                            lado=anuncio.lado or None)
    return replace(juizo, anuncio=anuncio, acha=acha)


def _procurar(casas: str, anuncio: dp.Anuncio, motor: Motor) -> Optional[int]:
    """O mate do lado anunciado; sem lado dito, o de qualquer um, e antes o que dá certo."""
    achados = [motor.mate_em(board, anuncio.lances)
               for board in map(partial(_no_tabuleiro, casas), anuncio.lado or "wb") if board.is_valid()]
    return anuncio.lances if anuncio.lances in achados else next((a for a in achados if a), None)


def _no_tabuleiro(casas: str, lado: str) -> chess.Board:
    pecas = dp.em_fen(casas)
    return chess.Board(f"{pecas} {lado} {lc.roque_inferido(pecas) or '-'} - 0 1")


def desmentido(juizo: dp.Juizo) -> bool:
    """O livro anuncia um mate que o motor não acha na posição lida."""
    return juizo.anuncio is not None and juizo.acha != juizo.anuncio.lances
