"""O que pôr no lugar do lance que não se joga (plano dos lances, etapa 3). Sem Qt.

`busca_de_lances` diz a posição e qual lance não cabe nela. Aqui, os lances **legais** ali são
ordenados por duas perguntas, e as primeiras `OPCOES` viram a sugestão da fila Lances:

- **A letra:** quanto o lance difere do lido. Trocar uma letra custa menos se a rede, vendo o
  glifo, também a considerou (`alternativas`).
- **A continuação:** quantos dos lances seguintes da linha se jogam depois dele.

No **empate** das duas, e com o Stockfish escolhido (etapa 6), vem antes o lance que ele prefere com
folga; se o livro marca o lance com `?`, o motor não opina.

Nada é trocado: a sugestão vai ao campo quando quem revisa a escolhe, e só o Enter a grava.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import chess

from abbychess import busca_de_lances as bl
from abbychess import decodificador_de_lances as dl
from abbychess import lances as lc
from abbychess import passos_de_lances as pl
from abbychess import tokens as tk

#: Quantas opções a fila mostra, e o quanto a pior pode custar a mais que a melhor.
OPCOES, FOLGA_DA_OPCAO = 3, 1.5
#: Até quanto um lance pode diferir do lido, e quantos lances seguintes contam.
MAIOR_CUSTO, SEGUINTES = 2.0, 6
#: Quanto o lance quebrado pode custar numa posição que só o número dele aponta.
MAIOR_CUSTO_PELO_NUMERO = 1.5
#: O custo de uma continuação que para no primeiro lance.
PESO_DA_CONTINUACAO = 2.0
#: A troca que a rede considerou custa de `MENOR_TROCA` a 1, conforme a probabilidade dela.
MENOR_TROCA, PROBABILIDADE_NULA = 0.2, 1e-4
#: O que começa com zero ("0d") é um roque estragado, antes de ser outro lance.
ZERO_FORA_DO_ROQUE = 0.5
_FIGURINAS = dict(zip("KQRBN", "♔♕♖♗♘"))

#: De cada letra do lance lido, o que a rede vê nela: {caractere: probabilidade}.
Alternativas = Sequence[Mapping[str, float]]
#: (a posição, os lances em SAN) -> quanto vale cada um para quem joga, em centésimos de peão.
Avaliar = Callable[[str, Sequence[str]], Dict[str, int]]
#: Custos mais perto que isto são um empate; o motor só o desfaz com esta folga (centésimos de peão).
EMPATE, FOLGA_DO_MOTOR = 0.05, 100
#: O sinal de lance ruim, sem o `!?`.
RUIM = re.compile(r"(?<!!)\?|[⁇⁈]")


@dataclass(frozen=True)
class Opcao:
    san: str
    #: A palavra inteira com o lance trocado, como o livro a imprimiria.
    texto: str
    #: Quantos dos `Sugestao.seguintes` lances se jogam depois dela.
    continuam: int
    #: As outras eram tão prováveis quanto ela, e o motor a preferiu.
    pelo_motor: bool = False


@dataclass(frozen=True)
class Sugestao:
    """Um lance da página que não se joga, e o que cabe no lugar, do melhor ao pior."""

    pagina: int
    #: Os gids da palavra inteira, e os das letras do lance.
    gids: Tuple[int, ...]
    gids_do_lance: Tuple[int, ...]
    lido: str
    opcoes: Tuple[Opcao, ...]
    seguintes: int
    #: O lido nem forma de lance tem (`12.Exg6`).
    quebrado: bool = False
    #: O lido se joga, mas o Stockfish não acredita nele (`lances_suspeitos`).
    suspeito: bool = False
    #: No suspeito, o lance lido em letras inglesas: uma por gid de `gids_do_lance`.
    lance_lido: str = ""


@dataclass(frozen=True)
class Caso:
    """Um lance por sugerir: o passo dele, a posição e os lances que vêm depois na linha."""

    passo: pl.Passo
    fen: str
    seguintes: Tuple[str, ...]

    @property
    def lido(self) -> str:
        """O lance como lido, em letras inglesas."""
        return self.passo.quebrado or self.passo.token.san

    @property
    def gids_do_lance(self) -> Tuple[int, ...]:
        """Um gid por letra de `lido`."""
        token = self.passo.token
        inicio = len(token.abre) + len(token.numero)
        if self.passo.sem_ponto:
            inicio -= len(token.texto) - len(self.passo.gids)
        return self.passo.gids[inicio:inicio + len(self.lido)]


def casos(passos: Sequence[pl.Passo], estados: Mapping[int, pl.Estado]) -> List[Caso]:
    """Os lances que a busca não consegue jogar e cuja posição ela afirma, os que só perderam o
    ponto do número, e os quebrados que os lances vizinhos situam (`_Vizinhos`)."""
    saida = {k: Caso(passos[k], e.fen, seguintes(passos, k, e.fen)) for k, e in estados.items()
             if e.estado in (dl.ILEGAL, pl.QUEBRADO) or e.fen and passos[k].sem_ponto}
    vizinhos = _Vizinhos()
    for k, passo in enumerate(passos):
        possiveis = vizinhos.andar(passo, estados.get(k))
        caso = _o_que_cabe(passo, [(fen, seguintes(passos, k, fen)) for fen in possiveis])
        if caso is not None:
            saida[k] = caso
    return [saida[k] for k in sorted(saida)]


def _o_que_cabe(passo: pl.Passo, possiveis: Sequence[Tuple[str, Tuple[str, ...]]]) -> Optional[Caso]:
    """Entre as posições, a em que o lance melhor cabe (no empate, a primeira); None se em nenhuma."""
    melhor, menor = None, MAIOR_CUSTO_PELO_NUMERO
    for caso in (Caso(passo, fen, depois) for fen, depois in possiveis):
        ordem = ordenar(caso)
        if ordem and (ordem[0][0] < menor or melhor is None and ordem[0][0] <= menor):
            melhor, menor = caso, ordem[0][0]
    return melhor


class _Vizinhos:
    """As posições que os lances afirmados pela busca deixam, para situar o quebrado que ela tomou
    por prosa, por não ter continuação que o prove: a de depois do lance colado antes ou, pelo número,
    as que o texto já teve naquela vez, desde o título."""

    def __init__(self):
        self._por_vez: Dict[int, List[str]] = {}
        #: A vez e a posição depois do lance colado antes.
        self._anterior: Optional[Tuple[int, str]] = None
        self._dita: Optional[int] = None

    def andar(self, passo: pl.Passo, estado: Optional[pl.Estado]) -> List[str]:
        """Passa pelo passo; se é um quebrado por situar, as posições dele, a mais recente antes."""
        if passo.tipo == pl.TITULO:
            self._por_vez = {}
        if passo.token is None:
            self._soltar()
            return []
        dita = bl.vez_do_numero(passo.token)
        self._dita = self._dita if dita is None else dita
        if estado is not None and estado.estado == dl.LEGAL:
            self._no_legal(estado.fen, passo.token.san)
            return []
        possiveis = self._possiveis() if passo.quebrado and estado is None else []
        if passo.token.classe != tk.NUMERO:
            self._soltar()
        return possiveis

    def _soltar(self) -> None:
        self._anterior = self._dita = None

    def _possiveis(self) -> List[str]:
        if self._anterior is not None and self._dita in (None, self._anterior[0]):
            return [self._anterior[1]]
        return self._por_vez.get(self._dita, [])[::-1]

    def _no_legal(self, fen: str, san: str) -> None:
        self._anterior, self._dita = _jogar(fen, san), None
        if self._anterior is not None:
            vez, depois = self._anterior
            for v, posicao in ((vez - 1, fen), (vez, depois)):
                vistas = [p for p in self._por_vez.get(v, []) if p != posicao]
                self._por_vez[v] = vistas + [posicao]


def _jogar(fen: str, san: str) -> Optional[Tuple[int, str]]:
    """(a vez seguinte, a posição) depois do lance; None se ele é ambíguo."""
    board = chess.Board(fen)
    try:
        board.push(lc.jogada(board, san))
    except ValueError:
        return None
    return bl.vez(board.fullmove_number, not board.turn), board.fen()


def seguintes(passos: Sequence[pl.Passo], k: int, fen: str) -> Tuple[str, ...]:
    """Os lances que continuam a linha depois do passo `k`, que sai da posição `fen`."""
    board = chess.Board(fen)
    linha = _Continuacao(bl.vez(board.fullmove_number, not board.turn) + 1)
    for passo in passos[k + 1:]:
        if passo.tipo == pl.TITULO or not linha.andar(passo):
            break
    return tuple(linha.sans)


class _Continuacao:
    """Os lances seguintes da linha: os colados e, depois da prosa, o do número esperado. O que está
    entre parênteses, e a outra linha, ficam de fora."""

    def __init__(self, vez: int):
        self.sans: List[str] = []
        self._vez, self._fundo, self._colado = vez, 0, True

    def andar(self, passo: pl.Passo) -> bool:
        """Se a linha segue depois deste passo."""
        token = passo.token
        if token is None:
            self._colado = False
            return True
        self._fundo += sum(c in "([{" for c in token.abre)
        segue = self._no_token(token, passo.e_lance and not self._fundo, bl.vez_do_numero(token))
        self._fundo = max(0, self._fundo - sum(c in ")]}" for c in token.fecha))
        return segue and len(self.sans) < SEGUINTES

    def _no_token(self, token: tk.Token, da_linha: bool, dita: Optional[int]) -> bool:
        if da_linha and dita not in (None, self._vez):
            return False                        # outra linha
        if da_linha:
            if dita is not None or self._colado:
                self.sans.append(token.san)
                self._vez, self._colado = self._vez + 1, True
        elif token.classe == tk.PROSA:
            self._colado = False
        elif dita is not None:
            self._colado = dita == self._vez
        return True


def ordenar(caso: Caso, alternativas: Optional[Alternativas] = None) -> List[Tuple[float, str, int]]:
    """(custo, lance, quantos seguintes se jogam) dos lances legais, do melhor ao pior."""
    board = chess.Board(caso.fen)
    saida = []
    for movimento in board.legal_moves:
        san = board.san(movimento).rstrip("+#")
        custo = custo_das_letras(caso.lido, san, alternativas)
        if caso.lido[0] == "O" != san[0]:
            custo += ZERO_FORA_DO_ROQUE
        if custo <= MAIOR_CUSTO:
            depois = board.copy(stack=False)
            depois.push(movimento)
            continuam = quantos_se_jogam(depois, caso.seguintes)
            param = 1 - continuam / len(caso.seguintes) if caso.seguintes else 0
            saida.append((custo + PESO_DA_CONTINUACAO * param, san, continuam))
    return sorted(saida)


def quantos_se_jogam(board: chess.Board, sans: Sequence[str]) -> int:
    """Quantos dos lances se jogam em seguida, até o primeiro que não cabe."""
    for n, san in enumerate(sans):
        try:
            board.push(lc.jogada(board, san))
        except ValueError:                      # também o ambíguo
            return n
    return len(sans)


def custo_das_letras(lido: str, san: str, alternativas: Optional[Alternativas] = None) -> float:
    """A distância de edição do lido ao lance, com os custos do core: a letra perdida custa menos
    que a trocada, e a trocada, o que a rede diz dela."""
    from core.estrutura.replay import CUSTO_INSERIR, CUSTO_REMOVER

    anterior = [j * CUSTO_INSERIR for j in range(len(san) + 1)]
    for i, lida in enumerate(lido):
        da_letra = alternativas[i] if alternativas and i < len(alternativas) else None
        atual = [anterior[0] + CUSTO_REMOVER]
        for j, c in enumerate(san):
            troca = 0.0 if lida == c else _custo_da_troca(da_letra, c)
            atual.append(min(anterior[j] + troca, anterior[j + 1] + CUSTO_REMOVER,
                             atual[j] + CUSTO_INSERIR))
        anterior = atual
    return anterior[-1]


def _custo_da_troca(da_letra: Optional[Mapping[str, float]], c: str) -> float:
    if not da_letra:
        return 1.0
    p = max(da_letra.get(c, 0.0), PROBABILIDADE_NULA)
    return MENOR_TROCA + (1 - MENOR_TROCA) * math.log(p) / math.log(PROBABILIDADE_NULA)


# ------------------------------------------------------------ como o livro imprime

@dataclass(frozen=True)
class Impressao:
    """Como o livro escreve as peças, o roque e a promoção."""

    pecas: Mapping[str, str]
    roque: str = "0-0"

    @classmethod
    def dos_passos(cls, passos: Sequence[pl.Passo], letras: str) -> "Impressao":
        lances = [p.token for p in passos if p.e_lance]
        roques = Counter(token.nucleo for token in lances if token.san == "O-O")
        com_figurina = sum(token.nucleo[:1] in _FIGURINAS.values() for token in lances)
        com_letra = sum(token.peca != "" for token in lances) - com_figurina
        do_idioma = dict(zip("KQRBN", tk.letras_das_pecas(letras)))
        return cls(_FIGURINAS if com_figurina > com_letra else do_idioma,
                   roques.most_common(1)[0][0] if roques else "0-0")

    def do_lance(self, san: str) -> str:
        if san == "O-O":
            return self.roque
        if san == "O-O-O":
            return self.roque + self.roque[1:]
        return "".join(self.pecas.get(c, c) for c in san)


def palavra_com(passo: pl.Passo, impresso: str) -> str:
    """A palavra com o lance trocado; o número, o xeque, o sinal e a pontuação ficam."""
    token = passo.token
    resto = (token.nucleo[len(passo.quebrado):] if passo.quebrado else token.xeque + token.sinal)
    return token.abre + token.numero + impresso + resto + token.fecha


def _desempatar(caso: Caso, ordem: list, avaliar: Avaliar) -> Tuple[list, str]:
    """A ordem com o lance que o motor prefere entre os empatados no começo, e ele; vazio se o motor
    não os separa, ou se o livro critica o lance."""
    empatados = [san for custo, san, _ in ordem if custo <= ordem[0][0] + EMPATE]
    if len(empatados) < 2 or RUIM.search(caso.passo.token.texto):
        return ordem, ""
    valores = avaliar(caso.fen, empatados)
    melhor, segundo = sorted(valores.values(), reverse=True)[:2]
    if melhor - segundo < FOLGA_DO_MOTOR:
        return ordem, ""
    preferido = max(valores, key=valores.__getitem__)
    return sorted(ordem, key=lambda item: item[1] != preferido), preferido


def sugerir(caso: Caso, impressao: Impressao, alternativas: Optional[Alternativas] = None,
            avaliar: Optional[Avaliar] = None) -> Optional[Sugestao]:
    """A sugestão do lance; None se nenhum lance legal se parece com o lido."""
    ordem = ordenar(caso, alternativas)
    if not ordem:
        return None
    preferido = ""
    if avaliar is not None:
        ordem, preferido = _desempatar(caso, ordem, avaliar)
    # O lance que só perdeu o ponto do número não tem o que escolher.
    teto = ordem[0][0] + (FOLGA_DA_OPCAO if ordem[0][1] != caso.lido else 0)
    opcoes = tuple(Opcao(san, palavra_com(caso.passo, impressao.do_lance(san)), continuam,
                         san == preferido)
                   for custo, san, continuam in ordem[:OPCOES] if custo <= teto)
    return Sugestao(caso.passo.pagina, caso.passo.gids, caso.gids_do_lance, caso.passo.token.texto,
                    opcoes, len(caso.seguintes), bool(caso.passo.quebrado) or caso.passo.sem_ponto)


def da_pagina(indice: int, passos: Sequence[pl.Passo]) -> List[Caso]:
    """Os casos da página `indice`, com os passos dela e os das vizinhas, na ordem do livro."""
    return [c for c in casos(passos, bl.Busca().por_passo(passos)) if c.passo.pagina == indice]


def em_letras_inglesas(alternativas: Mapping[str, float], letras: str) -> Dict[str, float]:
    """As classes da rede como `Caso.lido` as escreve: a figurina e a letra do livro em inglês."""
    tabela = lc.tabela_das_letras(letras)
    saida: Dict[str, float] = {}
    for c, p in alternativas.items():
        c = "O" if c == "0" else "x" if c in ":×" else tabela.get(c, c)
        saida[c] = saida.get(c, 0.0) + p
    return saida
