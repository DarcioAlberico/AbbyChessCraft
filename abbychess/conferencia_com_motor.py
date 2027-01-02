"""O que o livro afirma e o Stockfish desmente (plano dos lances, etapas 6 e 7). Sem Qt.

Dois comandos percorrem as páginas lidas e listam o que acham, sem trocar nada. `conferir` olha:

- o **mate anunciado** num diagrama que os lances não confirmam (`mate_anunciado`), e que não aparece;
- o **sinal de avaliação** que diz o contrário do motor (`avaliacao_impressa`).

Nos dois, o mais comum é a leitura estar errada: a peça do diagrama, o sinal, ou um lance de antes.
`procurar_suspeitos` olha todo **lance** com resposta (`lances_suspeitos`), e por isso demora mais.
"""

from __future__ import annotations

from functools import partial
from itertools import filterfalse
from operator import attrgetter
from typing import Iterator, List, NamedTuple, Tuple

from abbychess import avaliacao_impressa as ai
from abbychess import diagrama_pelos_lances as dp
from abbychess import diagramas as dg
from abbychess import lances_suspeitos as ls
from abbychess import mate_anunciado as ma
from abbychess import motor_de_xadrez as mx
from abbychess import passos_de_lances as pl
from abbychess import sugestao_de_lances as sg
from abbychess import texto as tx
from abbychess.busca_de_lances import Busca
from abbychess.percurso_do_livro import PercursoDoLivro, PaginasLidas
from abbychess.rede_no_livro import RedeNoLivro, rede_da_pagina


class Discordancia(NamedTuple):
    pagina: int
    #: A frase ou o lance, para levar até ele.
    gids: Tuple[int, ...]
    texto: str


class ConferenciaDoLivro:
    """As discordâncias do livro, página por página."""

    #: O que ela procura, para dizer que não achou nenhum.
    PROCURA = "mate nem avaliação"

    def __init__(self, projeto, letras: str, motor: mx.Motor, _rede: RedeNoLivro):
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


class SuspeitosDoLivro:
    """Os lances que se jogam e que o motor estranha, página por página."""

    PROCURA = "lance"

    def __init__(self, projeto, letras: str, motor: mx.Motor, rede: RedeNoLivro):
        self._lidas, self._letras, self._rede = PaginasLidas(projeto, letras), letras, rede
        self._valor = partial(ls.Avaliador().valor, motor)

    def da_pagina(self, indice: int) -> List[Discordancia]:
        self._lidas.seguir(indice)
        lida = self._lidas.pagina(indice)
        if lida is None or not any(p.e_lance for p in lida.passos):
            return []
        passos = self._lidas.com_as_vizinhas(indice)
        return [Discordancia(indice, s.gids, _do_suspeito(s))
                for s in ls.da_pagina(lida.pagina, passos, self._letras, self._valor, self._rede)]


def _do_suspeito(s: sg.Sugestao) -> str:
    return (f"{s.lido} perde muito, e a resposta não aproveita. Confira na imagem; talvez seja "
            + " ou ".join(o.texto for o in s.opcoes))


class ConferenciaComMotor(PercursoDoLivro):
    """Os comandos: avisam em `livro_conferido(discordancias)`."""

    NOME = "Conferir com o Stockfish"
    ANDAMENTO = "Conferindo com o Stockfish"
    JA_RODANDO = "O livro já está sendo conferido com o Stockfish."

    #: O que o último comando procurou.
    procura = ""

    def conferir(self) -> None:
        """Os mates anunciados e os sinais de avaliação."""
        self.percorrer(ConferenciaDoLivro)

    def procurar_suspeitos(self) -> None:
        """Os lances que se jogam e não parecem os do livro."""
        self.percorrer(SuspeitosDoLivro)

    def percorrer(self, conferencia) -> None:
        if not self.pode_comecar():
            return
        projeto, executavel = self.pagina.projeto, mx.caminho()
        letras, rede = projeto.dados.chave_das_pecas, rede_da_pagina(self.pagina)
        self.procura = conferencia.PROCURA

        def trabalho(paginas: Iterator[int]) -> List[Discordancia]:
            with mx.Motor(executavel) as motor:
                motor.nome()                    # o motor que não abre falha já, e não na página 200
                livro = conferencia(projeto, letras, motor, rede)
                return [d for indice in paginas for d in livro.da_pagina(indice)]

        self.comecar(trabalho, lambda achadas: self.eventos.emitir("livro_conferido", achadas))
