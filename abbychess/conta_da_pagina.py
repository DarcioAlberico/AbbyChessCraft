"""A conta demorada sobre a página aberta, fora da interface (plano dos lances). Sem Qt.

A busca de posição leva uns 0,4 s com as páginas vizinhas, que dão o contexto: ela roda numa thread, só
quando alguém pede, e o que chega vai à interface pelo executor. O que ficou velho, porque a página
mudou no caminho, é descartado e pedido de novo. Nada é gravado nem trocado.
"""

from __future__ import annotations

import logging
import threading
from typing import Callable, List, Optional

from abbychess import motor_de_xadrez as mx
from abbychess import passos_de_lances as pl
from abbychess import servidor_de_leitura as sl
from abbychess import texto as tx

log = logging.getLogger(__name__)

#: As páginas de contexto. Medido no Aagaard: com menos perde-se posição, com mais não muda nada.
PAGINAS_ANTES, PAGINAS_DEPOIS = 2, 1


def passos_do_modelo(indice: int, pagina, chave: str, documento=None) -> List[pl.Passo]:
    return pl.passos_da_pagina(indice, documento or tx.montar(pagina), pagina.diagramas, chave,
                               {b.gid for b in pagina.boxes if b.estilo.negrito})


def passos_com_as_vizinhas(projeto, indice: int, pagina, chave: str, documento=None) -> List[pl.Passo]:
    """Os passos da página com os das vizinhas, que são só lidas."""
    passos: List[pl.Passo] = []
    for i in range(max(0, indice - PAGINAS_ANTES), indice + PAGINAS_DEPOIS + 1):
        modelo = pagina if i == indice else projeto.ler_sem_migrar(i)
        if modelo is not None:
            passos += passos_do_modelo(i, modelo, chave, documento if i == indice else None)
    return passos


class ContaDaPagina:
    """Uma conta por vez: `antes` (na interface), `calcular` (na thread) e `depois` (na interface)."""

    #: O evento que avisa que `agora` mudou, o que `agora` devolve sem conta, e o nome no log.
    EVENTO = ""
    VAZIO: object = ()
    NOME = ""

    def __init__(self, pagina):
        self._p = pagina
        self._chave = None
        self._pronto = self.VAZIO
        self._rodando = False

    def agora(self):
        """O resultado da página como está. Se ainda não há, começa a conta e devolve o vazio: o
        `EVENTO` avisa quando chega."""
        chave = self._chave_de_agora()
        if chave is None:
            return self.VAZIO
        if chave != self._chave:
            self._pedir(chave)
        return self._pronto if chave == self._chave else self.VAZIO

    def _chave_de_agora(self) -> Optional[tuple]:
        """A página e o motor de que a conta depende; None sem página."""
        chave = self._p.evidencia.chave()
        return None if chave is None else (chave, mx.caminho())

    @property
    def calculando(self) -> bool:
        return self._rodando

    # ------------------------------------------------------------ o que cada conta define
    def antes(self, _pagina, pronto: Callable[[object], None]) -> None:
        """O que a conta precisa de fora (a rede), antes da thread."""
        pronto(None)

    def calcular(self, projeto, indice: int, pagina, letras: str, dados):
        raise NotImplementedError

    def depois(self, resultado, _letras: str, pronto: Callable[[object], None]) -> None:
        """O que falta ao resultado, já na interface."""
        pronto(resultado)

    # ------------------------------------------------------------
    def _pedir(self, chave) -> None:
        p = self._p
        pagina = p._pagina_do_documento()
        if self._rodando or pagina is None:
            return                              # a que roda, ao chegar velha, pede de novo
        self._rodando = True
        projeto, indice, geracao = p.projeto, p.indice, p.geracao
        letras = projeto.dados.chave_das_pecas

        def rodar(dados) -> None:
            try:
                resultado = self.calcular(projeto, indice, pagina, letras, dados)
            except Exception:                   # é ajuda: a tela segue sem ela
                log.exception("%s da página %s falhou", self.NOME, indice + 1)
                resultado = None
            p.executar.na_interface(lambda: chegou(resultado))

        def na_thread(dados) -> None:
            if self._vale(chave, geracao):
                threading.Thread(target=rodar, args=(dados,), name=self.NOME, daemon=True).start()

        def chegou(resultado) -> None:
            if not self._vale(chave, geracao):
                return
            if resultado is None:
                guardar(self.VAZIO)
            else:
                self.depois(resultado, letras, guardar)

        def guardar(pronto) -> None:
            if self._vale(chave, geracao):
                self._chave, self._pronto, self._rodando = chave, pronto, False
                p.eventos.emitir(self.EVENTO)

        self.antes(pagina, na_thread)

    def _vale(self, chave, geracao) -> bool:
        """A página é a mesma da conta? Se mudou, a conta acaba e a tela pede outra."""
        if self._p.geracao == geracao and self._chave_de_agora() == chave:
            return True
        self._rodando = False
        self._p.eventos.emitir(self.EVENTO)
        return False

    def perguntar(self, operacao: str, argumentos, aqui: Callable[[], list],
                  chegou: Callable[[list], None]) -> None:
        """O que a rede vê: a do servidor, ou sem ele a daqui (`aqui`); vazio se ela falhou."""
        p = self._p
        if p.servidor is None:
            chegou(aqui())
            return
        if p.servidor.parado:
            chegou([])
            return

        def terminou(pedido: sl.Pedido) -> None:
            if not pedido.ok:
                log.warning("a rede não respondeu a %s: %s", operacao, pedido.resultado)
            chegou(pedido.resultado if pedido.ok else [])

        p.servidor.pedir(operacao, argumentos,
                         ao_terminar=lambda pedido: p.executar.na_interface(lambda: terminou(pedido)))
