"""O que o livro afirma e o Stockfish desmente (plano dos lances, etapa 6). Sem Qt.

Um comando percorre as páginas lidas e lista dois casos, sem trocar nada:

- o **mate anunciado** num diagrama que os lances não confirmam (`mate_anunciado`), e que não aparece;
- o **sinal de avaliação** que diz o contrário do motor (`avaliacao_impressa`).

Nos dois, o mais comum é a leitura estar errada: a peça do diagrama, o sinal, ou um lance de antes.
"""

from __future__ import annotations

from itertools import filterfalse
from operator import attrgetter
from typing import Iterator, List, NamedTuple, Tuple

from abbychess import avaliacao_impressa as ai
from abbychess import diagrama_pelos_lances as dp
from abbychess import diagramas as dg
from abbychess import mate_anunciado as ma
from abbychess import motor_de_xadrez as mx
from abbychess import passos_de_lances as pl
from abbychess import texto as tx
from abbychess.busca_de_lances import Busca
from abbychess.percurso_do_livro import PercursoDoLivro, PaginasLidas


class Discordancia(NamedTuple):
    pagina: int
    #: A frase ou o lance, para levar até ele.
    gids: Tuple[int, ...]
    texto: str


class ConferenciaDoLivro:
    """As discordâncias do livro, página por página."""

    def __init__(self, projeto, letras: str, motor: mx.Motor):
        self._lidas, self._motor = PaginasLidas(projeto, letras), motor

    def da_pagina(self, indice: int) -> List[Discordancia]:
        """O que se desmente na página. A busca de posição, que é o caro, só roda se ela tem sinal ou
        mate."""
        self._lidas.seguir(indice)
        lida = self._lidas.pagina(indice)
        if lida is None:
            return []
        anuncios = ma.da_pagina(lida.pagina, tx.montar(lida.pagina))
        if not anuncios and not ai.tem_sinal(lida.passos):
            return []
        passos = self._lidas.com_as_vizinhas(indice)
        estados = Busca().por_passo(passos)
        return [*self._dos_mates(indice, lida.pagina, anuncios, passos, estados),
                *self._dos_sinais(indice, passos, estados)]

    def _dos_mates(self, indice, pagina, anuncios, passos, estados) -> Iterator[Discordancia]:
        lugar = {p.diagrama: k for k, p in enumerate(passos) if p.tipo == pl.DIAGRAMA and p.pagina == indice}
        anunciados = [d for d in dg.com_ids(pagina.diagramas) if d.id in lugar and tuple(d.caixa) in anuncios]
        for d in filterfalse(attrgetter("conferido"), anunciados):
            pelos_lances = dp.julgar(d.fen, dp.Posicoes(passos, estados, lugar[d.id]), ())
            juizo = ma.julgar(pelos_lances, d.fen, anuncios[tuple(d.caixa)], self._motor)
            if ma.desmentido(juizo):
                yield Discordancia(indice, juizo.anuncio.gids, _do_mate(juizo))

    def _dos_sinais(self, indice, passos, estados) -> Iterator[Discordancia]:
        for passo, sinal, board in ai.da_pagina(indice, passos, estados):
            avaliacao = self._motor.avaliar(board)
            if ai.contradiz(sinal, avaliacao):
                yield Discordancia(indice, passo.gids, f"{passo.token.texto}: o Stockfish dá {avaliacao}. "
                                   "Confira o sinal e os lances de antes")


def _do_mate(juizo: dp.Juizo) -> str:
    acha = f"acha em {juizo.acha}" if juizo.acha else "não acha mate"
    return f"o livro anuncia {juizo.anuncio}; o Stockfish {acha}. Confira o diagrama"


class ConferenciaComMotor(PercursoDoLivro):
    """O comando: avisa em `livro_conferido(discordancias)`."""

    NOME = "Conferir com o Stockfish"
    ANDAMENTO = "Conferindo mates e avaliações"
    JA_RODANDO = "O livro já está sendo conferido com o Stockfish."

    def conferir(self) -> None:
        if not self.pode_comecar():
            return
        projeto, executavel = self.pagina.projeto, mx.caminho()
        letras = projeto.dados.chave_das_pecas

        def trabalho(paginas: Iterator[int]) -> List[Discordancia]:
            with mx.Motor(executavel) as motor:
                motor.nome()                    # o motor que não abre falha já, e não na página 200
                livro = ConferenciaDoLivro(projeto, letras, motor)
                return [d for indice in paginas for d in livro.da_pagina(indice)]

        self.comecar(trabalho, lambda achadas: self.eventos.emitir("livro_conferido", achadas))
