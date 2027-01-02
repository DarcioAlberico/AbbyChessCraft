"""O vigia do servidor de leitura (SPEC §11, CA-C3): o filho calado está travado, ou sem a vez?

O relógio sozinho não distingue. Com a CPU a 100 % por causa de outros programas, o filho, na
prioridade baixa, recebeu 3 s de processador em 25 s, e uma página de 6 s passou dos 60 s sem
sinal: o vigia matava duas vezes uma leitura que ia bem. Por isso, na metade do prazo o filho
calado ganha a prioridade normal (`socorrer`), e, vencido o prazo, vale o tempo de processador dele:

- **parado** (quase nada na última janela): está preso numa espera que não volta;
- **gastou o prazo inteiro** de processador sem dar sinal: está num laço sem fim;
- no meio dos dois: anda devagar, sem a vez, e continua, até o `limite`.
"""

from __future__ import annotations

import logging
import os
import time
from typing import Callable, Optional

import psutil

log = logging.getLogger(__name__)

#: A janela em que se olha se o filho anda, em fração do prazo (10 s para o prazo de 60 s).
JANELA = 1 / 6
#: Até esta fração da janela em processador, ele está parado. O filho sem a vez, na prioridade
#: baixa, chegou a ter só 0,05 s em 10 s (0,5 %); o que dorme, zero.
PARADO = 0.002
#: Com esta fração do prazo sem sinal, o filho é socorrido.
SOCORRO = 0.5


def cpu_do_processo(pid: int) -> Optional[float]:
    """Os segundos de processador que o processo já gastou; `None` se não dá para saber."""
    try:
        tempos = psutil.Process(pid).cpu_times()
        return tempos.user + tempos.system
    except psutil.Error:                        # já morreu, ou sem permissão
        log.debug("o tempo de processador do filho não foi lido", exc_info=True)
        return None


def prioridade_normal(pid: int) -> None:
    """O filho disputa o processador como os outros programas, até ele mesmo baixar de novo. Só no
    Windows: fora dele, subir a prioridade pede o administrador."""
    try:
        if os.name == "nt":
            psutil.Process(pid).nice(psutil.NORMAL_PRIORITY_CLASS)
    except psutil.Error:
        log.debug("a prioridade do filho não subiu", exc_info=True)


class Vigia:
    """`sinal()` a cada mensagem do filho; `travado(pid)` a cada volta com um pedido em curso."""

    def __init__(self, prazo: float, limite: float, *,
                 cpu: Callable[[int], Optional[float]] = cpu_do_processo,
                 socorrer: Callable[[int], None] = prioridade_normal,
                 relogio: Callable[[], float] = time.monotonic):
        self.prazo, self.limite = prazo, max(prazo, limite)
        self._cpu, self._socorrer, self._relogio = cpu, socorrer, relogio
        self.sinal()

    def sinal(self) -> None:
        """O filho falou (ou acabou de abrir): a conta recomeça."""
        self._desde = self._relogio()
        #: O processador gasto na primeira volta depois do sinal; `None`, ainda não olhado.
        self._cpu_no_sinal: Optional[float] = None
        #: O começo da janela em curso, `(hora, processador)`, e se a última fechada andou.
        self._janela = (self._desde, 0.0)
        self._andou = self._socorrido = False

    def travado(self, pid: int) -> bool:
        agora = self._relogio()
        gasto = self._medir(pid, agora)
        calado = agora - self._desde
        if calado > self.prazo * SOCORRO and not self._socorrido:
            self._socorrido = True
            self._socorrer(pid)
        if calado <= self.prazo:
            return False
        if gasto is None or calado > self.limite:
            return True
        return not self._andou or gasto >= self.prazo

    def _medir(self, pid: int, agora: float) -> Optional[float]:
        """O processador gasto desde o sinal, e a janela em dia."""
        cpu = self._cpu(pid)
        if cpu is None:
            return None
        if self._cpu_no_sinal is None:
            self._cpu_no_sinal, self._janela = cpu, (agora, cpu)
        inicio, cpu_no_inicio = self._janela
        if agora - inicio >= self.prazo * JANELA:
            self._andou = cpu - cpu_no_inicio > PARADO * (agora - inicio)
            self._janela = (agora, cpu)
        return cpu - self._cpu_no_sinal
