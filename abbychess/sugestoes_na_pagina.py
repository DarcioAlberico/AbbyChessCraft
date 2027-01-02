"""As sugestões de lance da página aberta, para a fila Lances (plano dos lances, etapa 3). Sem Qt.

A conta (`sugestao_de_lances`) roda numa thread, só com a fila Lances aberta (`conta_da_pagina`).
Com o Stockfish escolhido, ele desfaz os empates (etapa 6), e uma segunda conta, mais demorada, procura
os lances que se jogam mas que ele estranha (`lances_suspeitos`, etapa 7).
"""

from __future__ import annotations

import logging
import threading
from functools import partial
from typing import Callable, Dict, List, Sequence, Tuple

import chess

from abbychess import evidencia as ev
from abbychess import lances_suspeitos as ls
from abbychess import motor_de_xadrez as mx
from abbychess import pagina as pg
from abbychess import passos_de_lances as pl
from abbychess import servidor_de_leitura as sl
from abbychess import sugestao_de_lances as sg
from abbychess.conta_da_pagina import ContaDaPagina, passos_com_as_vizinhas
from abbychess.rede_no_livro import rede_da_pagina

log = logging.getLogger(__name__)


def calcular(projeto, indice: int, pagina, chave: str) -> Tuple[List[pl.Passo], List[sg.Caso]]:
    """Os passos da página com os das vizinhas, e os casos dela."""
    passos = passos_com_as_vizinhas(projeto, indice, pagina, chave)
    return passos, sg.da_pagina(indice, passos)


def valor_dos_lances(motor: mx.Motor, fen: str, sans: Sequence[str]) -> Dict[str, int]:
    """Quanto vale cada lance para quem joga, em centésimos de peão."""
    valores = {}
    for san in sans:
        board = chess.Board(fen)
        quem = 1 if board.turn else -1
        board.push_san(san)
        valores[san] = quem * motor.avaliar(board).centesimos
    return valores


class SugestoesNaPagina(ContaDaPagina):
    EVENTO = "sugestoes_de_lance_mudaram"
    NOME = "a sugestão dos lances"

    def calcular(self, projeto, indice, pagina, letras, _dados):
        return calcular(projeto, indice, pagina, letras)

    def depois(self, resultado, letras: str, pronto: Callable[[tuple], None]) -> None:
        passos, casos = resultado
        feitos = ev.conferidos(self._p.modelo)
        casos = [c for c in casos if not all(g in feitos for g in c.gids_do_lance)]

        def com_a_rede(vistas) -> None:
            impressao = sg.Impressao.dos_passos(passos, letras)

            def sugerir(avaliar=None) -> tuple:
                achadas = (sg.sugerir(c, impressao, [vistas.get(g, {}) for g in c.gids_do_lance], avaliar)
                           for c in casos)
                return tuple(s for s in achadas if s is not None)

            if casos and mx.caminho():
                self._com_o_motor(sugerir, pronto)
            else:
                pronto(sugerir())

        self._perguntar_dos_glifos({g for c in casos for g in c.gids_do_lance}, letras, com_a_rede)

    def _com_o_motor(self, sugerir, pronto: Callable[[tuple], None]) -> None:
        """As sugestões com os empates desfeitos, noutra thread; o motor que falha não as tira."""
        def rodar() -> None:
            try:
                with mx.Motor(mx.caminho()) as motor:
                    prontas = sugerir(partial(valor_dos_lances, motor))
            except Exception:                   # sem a resposta, a fila ficaria à espera dela
                log.warning("as sugestões ficam sem o desempate do motor", exc_info=True)
                prontas = sugerir()
            self._p.executar.na_interface(lambda: pronto(prontas))

        threading.Thread(target=rodar, name="desempatar", daemon=True).start()

    def _perguntar_dos_glifos(self, gids, letras: str, pronto: Callable[[dict], None]) -> None:
        """{gid: o que a rede vê nele}; vazio sem rede, ou se ela falhou."""
        p = self._p
        indices = [i for i, b in enumerate(p.modelo.boxes) if b.gid in gids]
        if not indices or p.imagem is None:
            pronto({})
            return
        donos = [p.modelo.boxes[i].gid for i in indices]
        recortes = pg.recortes_para_ler(p.imagem, [b.entry for b in p.modelo.boxes], indices)
        self.perguntar("alternativas_dos_recortes", recortes,
                       lambda: sl.alternativas_dos_recortes(recortes, p.leitor),
                       lambda vistas: pronto({g: sg.em_letras_inglesas(v, letras)
                                              for g, v in zip(donos, vistas)}))


class SuspeitosNaPagina(ContaDaPagina):
    """Os lances da página que se jogam e que o motor estranha. Separada das outras sugestões, que não
    esperam por ela: leva alguns segundos na primeira vez, e quase nada depois de uma edição."""

    EVENTO = "sugestoes_de_lance_mudaram"
    NOME = "a procura dos lances suspeitos"

    def __init__(self, pagina):
        super().__init__(pagina)
        self._avaliador = ls.Avaliador()

    def antes(self, _pagina, pronto: Callable[[object], None]) -> None:
        pronto(rede_da_pagina(self._p))

    def calcular(self, projeto, indice, pagina, letras, rede):
        if not mx.caminho():
            return ()
        passos = passos_com_as_vizinhas(projeto, indice, pagina, letras)
        with mx.Motor(mx.caminho()) as motor:
            return tuple(ls.da_pagina(pagina, passos, letras, partial(self._avaliador.valor, motor), rede))
