"""A vez da carga pesada (G-1 do `plans/plano-gemma.html`, G1-f5): o Gemma e a leitura nunca
juntos.

O Gemma (o `llama-server` do Ollama, ~3 a 5 GB) e a leitura do servidor (os modelos globais,
~0,7 GB, e a página em memória) não cabem juntos na máquina de 16 GB com folga: a p. 35 do
Seirawan parou porque o modelo da página anterior seguia carregado durante o F5. Então:

- **as leituras** (o F5, o reler, o lote, as áreas e os diagramas: cada pedido pesado ao
  servidor) rodam juntas entre si, como antes: o F5 continua passando na frente do lote entre
  um glifo e outro (CA-11.8), lá no servidor;
- **um recorte do Gemma** roda sozinho.

A vez é **por ordem de chegada**: quem chegou antes passa antes. O F5 pedido durante um
recorte começa logo depois dele, antes do recorte seguinte (CA-G1.5); o recorte pedido durante
uma página do lote roda antes da página seguinte, e o Gemma não fica parado o lote inteiro. A
exceção é a leitura interativa com outra leitura rodando: ela entra junto, mesmo com o Gemma
esperando (senão o F5 esperaria a página do lote e o recorte).

A vez é dada por contagem, não por dono: quem pega e quem solta podem ser threads diferentes
(o pedido ao servidor é feito numa e respondido na ouvinte).
"""

from __future__ import annotations

import contextlib
import itertools
import threading
from typing import Callable, Iterator, Optional, Set


class VezDaCarga:
    """A vez das leituras (compartilhada) e do Gemma (exclusiva), por ordem de chegada."""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._senhas = itertools.count()
        self.leituras = 0
        self.gemma = False
        self._esperando_leitura: Set[int] = set()
        self._esperando_gemma: Set[int] = set()
        #: Chamado com ("leitura" | "gemma", "pegou" | "soltou"), dentro da trava: os testes
        #: anotam a ordem.
        self.ao_mudar: Optional[Callable[[str, str], None]] = None

    def _avisar(self, quem: str, o_que: str) -> None:
        if self.ao_mudar is not None:
            self.ao_mudar(quem, o_que)

    @staticmethod
    def _antes(senhas: Set[int], senha: int) -> bool:
        return any(s < senha for s in senhas)

    # As leituras -------------------------------------------------------
    def _leitura_pode(self, senha: int, interativa: bool) -> bool:
        if self.gemma:
            return False
        if interativa and self.leituras > 0:
            return True
        return not self._antes(self._esperando_gemma, senha)

    def pegar_leitura(self, interativa: bool = True) -> None:
        with self._cond:
            senha = next(self._senhas)
            self._esperando_leitura.add(senha)
            try:
                while not self._leitura_pode(senha, interativa):
                    self._cond.wait()
            finally:
                self._esperando_leitura.discard(senha)
            self.leituras += 1
            self._avisar("leitura", "pegou")
            self._cond.notify_all()

    def soltar_leitura(self) -> None:
        with self._cond:
            self.leituras = max(0, self.leituras - 1)
            self._avisar("leitura", "soltou")
            self._cond.notify_all()

    @contextlib.contextmanager
    def leitura(self, interativa: bool = True) -> Iterator[None]:
        self.pegar_leitura(interativa)
        try:
            yield
        finally:
            self.soltar_leitura()

    def ha_leitura(self) -> bool:
        """Uma leitura rodando ou esperando a vez: a fila do Gemma pausa (G-2, CA-G2.2)."""
        with self._cond:
            return self.leituras > 0 or bool(self._esperando_leitura)

    # O Gemma -----------------------------------------------------------
    def _gemma_pode(self, senha: int) -> bool:
        return (not self.gemma and not self.leituras
                and not self._antes(self._esperando_leitura, senha)
                and not self._antes(self._esperando_gemma, senha))

    @contextlib.contextmanager
    def do_gemma(self) -> Iterator[None]:
        """Um recorte: espera quem chegou antes, e ninguém começa até ele acabar."""
        with self._cond:
            senha = next(self._senhas)
            self._esperando_gemma.add(senha)
            try:
                while not self._gemma_pode(senha):
                    self._cond.wait()
            finally:
                self._esperando_gemma.discard(senha)
            self.gemma = True
            self._avisar("gemma", "pegou")
        try:
            yield
        finally:
            with self._cond:
                self.gemma = False
                self._avisar("gemma", "soltou")
                self._cond.notify_all()


#: A vez do processo da interface (o servidor de leitura tem o seu processo, e lá não vale).
VEZ = VezDaCarga()
