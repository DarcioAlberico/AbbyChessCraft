"""Um comando que lê o livro inteiro numa thread, com as edições livres (plano dos lances). Sem Qt.

`PaginasLidas` monta cada página uma vez só, mesmo servindo de vizinha às outras. `PercursoDoLivro` dá
o andamento, para se outro projeto foi aberto, e leva o resultado ou o erro à interface.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from typing import Callable, Dict, Iterator, List, Optional, Sequence

from abbychess import passos_de_lances as pl
from abbychess.conta_da_pagina import PAGINAS_ANTES, PAGINAS_DEPOIS, passos_do_modelo
from abbychess.controlador import AVISO_LONGO_MS

log = logging.getLogger(__name__)

#: De quantas em quantas páginas a barra diz o andamento.
PASSO_DO_PROGRESSO = 10


@dataclass(frozen=True)
class PaginaLida:
    """Uma página como foi lida, com o carimbo do arquivo antes da leitura."""

    pagina: object
    carimbo: Optional[tuple]
    passos: List[pl.Passo]


class PaginasLidas:
    """As páginas do livro, para quem anda por elas na ordem."""

    def __init__(self, projeto, letras: str):
        self._projeto, self._letras = projeto, letras
        self._lidas: Dict[int, Optional[PaginaLida]] = {}

    def pagina(self, indice: int) -> Optional[PaginaLida]:
        if indice not in self._lidas:
            projeto = self._projeto
            em_memoria = projeto.paginas_em_memoria.pagina(indice) is not None
            carimbo = None if em_memoria else projeto.carimbo(indice)
            pagina = projeto.ler_sem_migrar(indice)
            self._lidas[indice] = None if pagina is None else PaginaLida(
                pagina, carimbo, passos_do_modelo(indice, pagina, self._letras))
        return self._lidas[indice]

    def com_as_vizinhas(self, indice: int) -> List[pl.Passo]:
        faixa = range(max(0, indice - PAGINAS_ANTES), indice + PAGINAS_DEPOIS + 1)
        return [p for lida in map(self.pagina, faixa) if lida is not None for p in lida.passos]

    def seguir(self, indice: int) -> None:
        """A vez é da página `indice`: as que já não são vizinhas dela saem da memória."""
        self._lidas = {i: lida for i, lida in self._lidas.items() if i >= indice - PAGINAS_ANTES}


class PercursoDoLivro:
    #: O nome do comando, para a falha; o que a barra diz no caminho; e a resposta ao segundo pedido.
    NOME = ANDAMENTO = JA_RODANDO = ""

    def __init__(self, pagina):
        self.pagina = pagina
        self.eventos = pagina.eventos
        self._procurando = False

    def comecar(self, trabalho: Callable[[Iterator[int]], object],
                acabou: Callable[[object], None]) -> None:
        """`trabalho(paginas)` numa thread, com os índices das páginas lidas; `acabou(resultado)` na
        interface, se o projeto ainda é o mesmo e nada falhou."""
        p = self.pagina
        self._procurando = True
        indices, geracao = sorted(p.projeto.resumo.paginas_lidas()), p.geracao

        def rodar() -> None:
            resultado, erro = None, ""
            try:
                resultado = trabalho(self._andar(indices, geracao))
            except Exception as falha:          # o erro vai para a janela
                erro = str(falha) or type(falha).__name__
                if p.geracao == geracao:
                    log.exception("%s: falhou", self.NOME)
            p.executar.na_interface(lambda: self._chegou(geracao, resultado, erro, acabou))

        threading.Thread(target=rodar, name=self.NOME, daemon=True).start()

    def pode_comecar(self) -> bool:
        if self.pagina.projeto is None:
            return False
        if self._procurando:
            self.dizer(self.JA_RODANDO)
        return not self._procurando

    def dizer(self, texto: str, ms: int = AVISO_LONGO_MS) -> None:
        self.eventos.emitir("mensagem", texto, ms)

    def _andar(self, indices: Sequence[int], geracao: int) -> Iterator[int]:
        p = self.pagina
        for feitas, indice in enumerate(indices):
            if p.geracao != geracao:
                return
            if feitas % PASSO_DO_PROGRESSO == 0:
                p.executar.na_interface(lambda n=feitas: self._progresso(geracao, n, len(indices)))
            yield indice

    def _progresso(self, geracao: int, feitas: int, total: int) -> None:
        if self._procurando and self.pagina.geracao == geracao:
            self.dizer(f"{self.ANDAMENTO}: {feitas} de {total} páginas…", 0)

    def _chegou(self, geracao: int, resultado, erro: str, acabou: Callable[[object], None]) -> None:
        self._procurando = False
        if self.pagina.geracao != geracao:
            return
        if erro:
            self.eventos.emitir("falha", self.NOME, erro)
        else:
            acabou(resultado)
