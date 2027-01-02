"""O lance que se joga, mas que o livro não deve ter impresso (plano dos lances, etapa 7). Sem Qt.

O lance lido com uma letra trocada costuma continuar legal (`Nh3` por `Nf3`), e aí nem a posição nem a
continuação o acusam. O Stockfish ajuda a acusar, quando cinco coisas concordam:

- o lance **perde** `FOLGA` ou mais para quem o joga;
- a **resposta** impressa devolve essa vantagem, como se o erro não existisse;
- outro lance legal, a **uma letra** do lido e com a mesma continuação, não perde;
- o livro não critica o lance com `?`;
- a **imagem**: a rede, vendo o glifo, admite a letra nova (`com_a_imagem`).

O motor só não basta: o livro de iniciante mostra lances ruins sem `?` e sem castigo. Nada é
trocado: o lance de forma válida nunca muda sozinho (CA-L4.2), e a opção entra pela fila Lances.
"""

from __future__ import annotations

from dataclasses import replace
from itertools import groupby
from typing import Callable, Dict, Iterator, List, Mapping, NamedTuple, Optional, Sequence, Tuple

import chess

from abbychess import correcao_de_lances as cl
from abbychess import decodificador_de_lances as dl
from abbychess import evidencia as ev
from abbychess import lances as lc
from abbychess import motor_de_xadrez as mx
from abbychess import passos_de_lances as pl
from abbychess import sugestao_de_lances as sg
from abbychess.busca_de_lances import Busca
from abbychess.rede_no_livro import RedeNoLivro

#: O quanto o lance perde e a resposta devolve, em centésimos de peão; e o teto de uma avaliação, para
#: a diferença entre ganho e mais ganho não contar.
FOLGA, TETO = 150, 1000
#: O primeiro olhar, mais barato, só separa o que merece o segundo.
NOS_DA_TRIAGEM, FOLGA_DA_TRIAGEM = 10_000, 100
#: As posições que `Avaliador` guarda: umas cem páginas.
MAIOR_MEMORIA = 10_000


class Candidato(NamedTuple):
    """Um lance lido que se joga, com os que a leitura pode ter trocado por ele."""

    caso: sg.Caso
    #: O lance como o `python-chess` o escreve, sem o xeque.
    san: str
    vizinhos: Tuple[str, ...]


class Avaliador:
    """O motor com memória: a posição depois de um lance é a de antes do seguinte."""

    def __init__(self, memoria: Optional[Dict[tuple, int]] = None):
        self._memoria: Dict[tuple, int] = {} if memoria is None else memoria

    def valor(self, motor: mx.Motor, board: chess.Board, nos: int) -> int:
        """Em centésimos de peão, visto das brancas e até `TETO`."""
        chave = (mx.caminho(), board.fen(), nos)
        if chave not in self._memoria:
            if len(self._memoria) >= MAIOR_MEMORIA:
                self._memoria.clear()
            self._memoria[chave] = max(-TETO, min(TETO, _sem_perguntar(board, motor, nos)))
        return self._memoria[chave]


def _sem_perguntar(board: chess.Board, motor: mx.Motor, nos: int) -> int:
    """O valor da partida acabada é o da regra; o das outras, o do motor."""
    if board.is_checkmate():
        return -TETO if board.turn else TETO
    return 0 if board.is_stalemate() else motor.avaliar(board, nos).centesimos


#: (a posição, os nós) -> o valor dela, visto das brancas.
Valor = Callable[[chess.Board, int], int]


def candidatos(indice: int, passos: Sequence[pl.Passo], estados: Mapping[int, pl.Estado]) -> List[Candidato]:
    """Os lances da página que o motor pode julgar: legais, sem `?`, com resposta impressa e com um
    vizinho a uma letra."""
    saida = []
    for k, estado in estados.items():
        passo = passos[k]
        if (passo.pagina == indice and passo.e_lance and not passo.sem_ponto and estado.fen
                and estado.estado == dl.LEGAL and not sg.RUIM.search(passo.token.texto)):
            candidato = _candidato(passo, estado.fen, sg.seguintes(passos, k, estado.fen))
            if candidato is not None:
                saida.append(candidato)
    return saida


def _candidato(passo: pl.Passo, fen: str, depois: Tuple[str, ...]) -> Optional[Candidato]:
    board = chess.Board(fen)
    try:
        jogada = lc.jogada(board, passo.token.san)
    except ValueError:                          # o ambíguo: não se sabe qual foi lido
        return None
    depois = depois[:_continuam(board, jogada, depois)]
    caso, san = sg.Caso(passo, fen, depois), _san(board, jogada)
    trocados = vizinhos(caso, san) if depois else ()
    # O lance escrito de outro jeito (`Ngf3` por `Nf3`) não se compara letra por letra com os vizinhos.
    return Candidato(caso, san, trocados) if trocados and caso.lido == san else None


def vizinhos(caso: sg.Caso, san: str) -> Tuple[str, ...]:
    """Os outros lances legais a uma letra de `san` depois dos quais tudo o que segue se joga."""
    board, depois = chess.Board(caso.fen), caso.seguintes
    return tuple(sorted(
        outro for m in board.legal_moves
        if _a_uma_letra(san, outro := _san(board, m)) and _continuam(board, m, depois) == len(depois)))


def _san(board: chess.Board, jogada: chess.Move) -> str:
    return board.san(jogada).rstrip("+#")


def _a_uma_letra(san: str, outro: str) -> bool:
    return len(san) == len(outro) and sum(a != b for a, b in zip(san, outro)) == 1


def _continuam(board: chess.Board, jogada: chess.Move, sans: Sequence[str]) -> int:
    depois = board.copy(stack=False)
    depois.push(jogada)
    return sg.quantos_se_jogam(depois, sans)


def melhores(candidato: Candidato, valor: Valor) -> Tuple[str, ...]:
    """Os vizinhos que não perdem o que o lido perde, do melhor ao pior; vazio se o lido não é suspeito."""
    board = chess.Board(candidato.caso.fen)
    quem = 1 if board.turn else -1

    def de(*sans: str, nos: int = mx.NOS_DA_AVALIACAO) -> int:
        depois = board.copy(stack=False)
        for san in sans:
            depois.push(lc.jogada(depois, san))
        return quem * valor(depois, nos)

    lido, resposta = candidato.san, candidato.caso.seguintes[0]
    for nos, folga in ((NOS_DA_TRIAGEM, FOLGA_DA_TRIAGEM), (mx.NOS_DA_AVALIACAO, FOLGA)):
        do_lido = de(lido, nos=nos)
        if de(nos=nos) - do_lido < folga or de(lido, resposta, nos=nos) - do_lido < folga:
            return ()
    valores = {san: de(san) for san in candidato.vizinhos}
    bons = [san for san, v in valores.items() if v - do_lido >= FOLGA]
    return tuple(sorted(bons, key=lambda san: -valores[san])[:sg.OPCOES])


def sugestoes(achados: Sequence[Candidato], impressao: sg.Impressao, valor: Valor) -> Iterator[sg.Sugestao]:
    """O que o motor estranha, como a fila Lances o mostra; falta ouvir a imagem."""
    for candidato in achados:
        caso, sans = candidato.caso, melhores(candidato, valor)
        if sans:
            opcoes = tuple(sg.Opcao(san, sg.palavra_com(caso.passo, impressao.do_lance(san)),
                                    len(caso.seguintes)) for san in sans)
            yield sg.Sugestao(caso.passo.pagina, caso.passo.gids, caso.gids_do_lance,
                              caso.passo.token.texto, opcoes, len(caso.seguintes), suspeito=True,
                              lance_lido=caso.lido)


def com_a_imagem(achadas: Sequence[sg.Sugestao], vistas: Callable[[sg.Sugestao], sg.Alternativas]
                 ) -> List[sg.Sugestao]:
    """As sugestões só com as opções que a imagem admite; sem nenhuma, ou sem a resposta da rede sobre
    cada letra, a sugestão sai. `vistas(sugestao)` é o que a rede vê em cada letra do lance lido."""
    saida = []
    for s in achadas:
        das_letras = vistas(s)
        if len(das_letras) == len(s.gids_do_lance):
            bons = cl.admitidos(s.lance_lido, [o.san for o in s.opcoes], das_letras)
            if bons:
                saida.append(replace(s, opcoes=tuple(o for o in s.opcoes if o.san in bons)))
    return saida


def da_pagina(pagina, passos: Sequence[pl.Passo], letras: str, valor: Valor, rede: RedeNoLivro
              ) -> List[sg.Sugestao]:
    """Os suspeitos da página, fora os já conferidos; `passos` são os dela com os das vizinhas."""
    feitos = ev.conferidos(pagina)
    achados = [c for c in candidatos(pagina.indice, passos, Busca().por_passo(passos))
               if not feitos.issuperset(c.caso.gids_do_lance)]
    achadas = list(sugestoes(achados, sg.Impressao.dos_passos(passos, letras), valor))
    em_jogo = {g for s in achadas for g in s.gids_do_lance}
    vistas = rede.vistas(pagina.indice, {b.gid: b.entry for b in pagina.boxes if b.gid in em_jogo})
    return com_a_imagem(achadas, lambda s: [v for gid, _ in groupby(s.gids_do_lance)
                                            for v in vistas.get(gid, ())])
