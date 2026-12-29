"""O PGN de um livro como gabarito dos lances: cada lance impresso, com a posição em que foi jogado.

O PGN dá os lances e as posições; o livro, a ordem impressa. Os dois se alinham pelas sequências
de lances iguais, partida a partida (`alinhar_o_jogo`). No vão entre dois trechos iguais, o lance
do PGN é procurado nas palavras do livro: a que joga o mesmo lance está certa (o PGN escreve
`Re8` onde o livro põe `Rae8`), a parecida ou a quebrada (`♕ 4`, `39.M+!`) está **errada**, e sem
nenhuma o lance está ausente (o livro não o imprime, ou a leitura o perdeu). O lance nulo (`--`),
que o PGN usa nas ameaças, não conta.

O PGN não é a página: um "errado" pode ser diferença entre os dois, e só a imagem decide. Por isso
eles também vão à folha de conferência (`ferramentas/folha_de_lances.py`).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import chess
import chess.pgn

from abbychess import lances as lc
from abbychess import tokens as tk
from abbychess.modelo import FIGURINAS
from lances_com_volta import Passo, chave_da_posicao

#: Quantos lances seguidos iguais dão o lugar da partida no livro, e quantos valem como trecho.
ANCORA, TRECHO = 4, 3
#: A âncora que aparece mais vezes que isto no livro não diz o lugar.
REPETICOES = 3
#: O vão em que se procura o lance que falta: palavras do livro e lances do PGN.
VAO_DE_PALAVRAS, VAO_DE_LANCES = 40, 4
MENOR_PARTIDA = 6
#: Como o `python-chess` escreve o lance nulo.
NULO = "--"


@dataclass(frozen=True)
class LanceDoPgn:
    san: str
    fen: str

    @property
    def posicao(self) -> str:
        return chave_da_posicao(chess.Board(self.fen))


@dataclass(frozen=True)
class Verdadeiro:
    """Um lance do PGN achado no livro: o índice do passo dele, e se a leitura está certa."""

    passo: int
    lance: LanceDoPgn
    certo: bool
    partida: int


def sem_enfeite(san: str) -> str:
    return san.rstrip("+#!?").replace("=", "")


def na_ordem_impressa(jogo: chess.pgn.Game) -> List[LanceDoPgn]:
    """Os lances como o livro os imprime: o da linha, as variantes dele, e a linha segue."""
    saida: List[LanceDoPgn] = []
    a_fazer: List[Tuple[chess.pgn.GameNode, bool]] = [(jogo, True)]
    while a_fazer:                                  # em pilha: a linha passa de mil lances
        no, com_variantes = a_fazer.pop()
        if not com_variantes:                       # o lance de uma variante, e depois a linha dela
            saida.append(_do_no(no))
            a_fazer.append((no, True))
        elif no.variations:
            principal, *outras = no.variations
            saida.append(_do_no(principal))
            a_fazer.append((principal, True))
            a_fazer.extend((v, False) for v in reversed(outras))
    return [lance for lance in saida if lance.san != NULO]


def _do_no(no) -> LanceDoPgn:
    board = no.parent.board()
    return LanceDoPgn(sem_enfeite(board.san(no.move)), board.fen())


def ler_o_pgn(arquivo: Path) -> List[List[LanceDoPgn]]:
    """As partidas com lances que bastam para achar o lugar delas."""
    jogos = []
    with open(arquivo, encoding="utf-8-sig", errors="replace") as f:
        while (jogo := chess.pgn.read_game(f)) is not None:
            lances = na_ordem_impressa(jogo)
            if len(lances) >= MENOR_PARTIDA:
                jogos.append(lances)
    return jogos


class LivroIndexado:
    """Os passos do livro, com o índice das sequências de `ANCORA` lances."""

    def __init__(self, passos: Sequence[Passo], letras: str):
        self.passos = passos
        self.tabela = lc.tabela_das_letras(letras)
        #: O índice, em `passos`, de cada lance.
        self.lances = [k for k, p in enumerate(passos) if p.e_lance]
        self.sans = [sem_enfeite(passos[k].token.san) for k in self.lances]
        self._ancoras: Dict[tuple, List[int]] = defaultdict(list)
        for k in range(len(self.sans) - ANCORA + 1):
            self._ancoras[tuple(self.sans[k:k + ANCORA])].append(k)

    def trecho_de(self, sans: Sequence[str]) -> Optional[Tuple[int, int]]:
        """Onde está a partida, em índices de `lances`: a janela com mais âncoras, com folga."""
        votos: Counter = Counter()
        tamanho = len(sans) + 200
        for k in range(len(sans) - ANCORA + 1):
            achados = self._ancoras.get(tuple(sans[k:k + ANCORA]), ())
            if len(achados) <= REPETICOES:
                votos.update(a // tamanho for a in achados)
        if not votos:
            return None
        janela = votos.most_common(1)[0][0]
        return max(0, (janela - 1) * tamanho), min(len(self.sans), (janela + 2) * tamanho)

    def escrito(self, passo: int) -> str:
        """A palavra em letras inglesas, sem o número nem os enfeites, seja lance ou não."""
        token = self.passos[passo].token
        return sem_enfeite(token.san or lc._convertido(token.nucleo, self.tabela)) if token else ""


def alinhar_o_jogo(livro: LivroIndexado, jogo: Sequence[LanceDoPgn], partida: int
                   ) -> Tuple[List[Verdadeiro], int]:
    """(os lances achados no livro, quantos do PGN ficaram ausentes)."""
    trecho = livro.trecho_de([lance.san for lance in jogo])
    if trecho is None:
        return [], len(jogo)
    comeco, fim = trecho
    casador = SequenceMatcher(None, [lance.san for lance in jogo], livro.sans[comeco:fim], False)
    blocos = [b for b in casador.get_matching_blocks() if b.size >= TRECHO]
    saida: List[Verdadeiro] = []
    for n, bloco in enumerate(blocos):
        saida += [Verdadeiro(livro.lances[comeco + bloco.b + k], jogo[bloco.a + k], True, partida)
                  for k in range(bloco.size)]
        if n + 1 < len(blocos):
            seguinte = blocos[n + 1]
            vao = range(livro.lances[comeco + bloco.b + bloco.size - 1] + 1,
                        livro.lances[comeco + seguinte.b])
            saida += _no_vao(livro, jogo[bloco.a + bloco.size:seguinte.a], vao, partida)
    return saida, len(jogo) - len(saida)


def _no_vao(livro: LivroIndexado, faltam: Sequence[LanceDoPgn], vao: range, partida: int
            ) -> List[Verdadeiro]:
    if len(vao) > VAO_DE_PALAVRAS or len(faltam) > VAO_DE_LANCES:
        return []
    saida, cursor = [], vao.start
    for lance in faltam:
        for passo in range(cursor, vao.stop):
            certo = _compara(livro, passo, lance)
            if certo is not None:
                saida.append(Verdadeiro(passo, lance, certo, partida))
                cursor = passo + 1
                break
    return saida


def _quebrada(token: tk.Token) -> bool:
    """A palavra que é resto de um lance: a figurina ou o número com algo que não é lance."""
    return token.classe != tk.LANCE and bool(
        FIGURINAS.intersection(token.texto) or (token.numero and token.nucleo))


def _compara(livro: LivroIndexado, passo: int, lance: LanceDoPgn) -> Optional[bool]:
    """Se a palavra é o lance (True), uma leitura errada dele (False) ou outra coisa (None)."""
    token = livro.passos[passo].token
    if token is None:                               # um diagrama ou um título
        return None
    escrito = livro.escrito(passo)
    if escrito == lance.san or (token.classe == tk.LANCE and _joga_o_mesmo(escrito, lance)):
        return True
    limite = 1 if len(lance.san) <= 3 else 2
    parecida = len(escrito) >= 2 and distancia(escrito, lance.san) <= limite
    return False if parecida or _quebrada(token) else None


def _joga_o_mesmo(escrito: str, lance: LanceDoPgn) -> bool:
    board = chess.Board(lance.fen)
    try:
        return lc.jogada(board, escrito) == board.parse_san(lance.san)
    except ValueError:
        return False


def distancia(a: str, b: str) -> int:
    """A distância de edição entre duas palavras curtas."""
    linha = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        anterior, linha[0] = linha[0], i
        for j, cb in enumerate(b, 1):
            anterior, linha[j] = linha[j], min(linha[j] + 1, linha[j - 1] + 1, anterior + (ca != cb))
    return linha[-1]
