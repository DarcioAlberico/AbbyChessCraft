"""O Stockfish, como conselheiro (plano dos lances, etapa 6). Sem Qt.

Nunca decide sozinho: o livro imprime lances ruins de propósito. Ele desempata sugestões que a letra e
a continuação deixaram iguais, e confere o que o próprio livro afirma: "mate em 3", `+–`, `±`.

É opcional, e o programa não o traz: usa o executável que a pessoa escolheu (`escolher`), ou o de
`ABBY_STOCKFISH`. Sem ele, nada disto aparece. O processo abre na primeira pergunta e fecha no fim do
`with`, com uma thread e limite por nós: a mesma posição dá a mesma resposta.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import chess
import chess.engine

VARIAVEL = "ABBY_STOCKFISH"
#: O quanto se procura: a avaliação, o mate à primeira vista e o mate que não apareceu.
NOS_DA_AVALIACAO, NOS_DO_MATE, NOS_DO_MATE_TEIMOSO = 60_000, 60_000, 400_000
#: O teto de uma pergunta, numa máquina ocupada; e a memória das posições vistas.
TEMPO_S, MEMORIA_MB = 10.0, 32
#: O valor de um mate, em centésimos de peão: acima de qualquer avaliação.
MATE = 30_000
_LADOS = {True: "das brancas", False: "das pretas"}

_escolhido = ""


class MotorFalhou(RuntimeError):
    """O motor não abriu ou parou de responder."""


def escolher(caminho: str) -> None:
    """O executável escolhido pela pessoa; vazio desliga."""
    global _escolhido
    _escolhido = caminho


def caminho() -> str:
    """O executável do motor, se ele existe; vazio sem um."""
    achado = os.environ.get(VARIAVEL) or _escolhido
    return achado if achado and Path(achado).is_file() else ""


@dataclass(frozen=True)
class Avaliacao:
    """Uma posição para o motor, vista das brancas."""

    #: Em centésimos de peão; perto de `MATE`, num mate.
    centesimos: int
    #: Em quantos lances é o mate, de quem quer que seja; None sem mate.
    mate: Optional[int] = None

    def __str__(self) -> str:
        if self.mate is not None:
            return f"mate em {self.mate} {_LADOS[self.centesimos > 0]}"
        return f"{self.centesimos / 100:+.1f}".replace(".", ",").replace("-", "−")


class Motor:
    """Um processo do motor, para um `with`: abre na primeira pergunta."""

    def __init__(self, executavel: str):
        self._executavel = executavel
        self._uci: Optional[chess.engine.SimpleEngine] = None

    def __enter__(self) -> "Motor":
        return self

    def __exit__(self, *_erro) -> None:
        if self._uci is not None:
            self._uci.close()
            self._uci = None

    def nome(self) -> str:
        return self._aberto().id.get("name", "")

    def avaliar(self, board: chess.Board, nos: int = NOS_DA_AVALIACAO) -> Avaliacao:
        placar = self._perguntar(board, nos).white()
        mate = placar.mate()
        return Avaliacao(placar.score(mate_score=MATE), None if mate is None else abs(mate))

    def mate_em(self, board: chess.Board, esperado: int) -> Optional[int]:
        """Em quantos lances quem joga dá mate; None se o motor não acha um. Só procura mais se o
        primeiro olhar não deu o `esperado`."""
        achado = self._mate(board, NOS_DO_MATE)
        return achado if achado == esperado else self._mate(board, NOS_DO_MATE_TEIMOSO)

    def _mate(self, board: chess.Board, nos: int) -> Optional[int]:
        mate = self._perguntar(board, nos).relative.mate()
        return mate if mate is not None and mate > 0 else None

    def _perguntar(self, board: chess.Board, nos: int) -> chess.engine.PovScore:
        motor = self._aberto()
        try:
            return motor.analyse(board, chess.engine.Limit(nodes=nos, time=TEMPO_S))["score"]
        except (chess.engine.EngineError, OSError, TimeoutError, KeyError) as erro:
            raise MotorFalhou(f"o motor parou de responder: {_motivo(erro)}") from erro

    def _aberto(self) -> chess.engine.SimpleEngine:
        if self._uci is None:
            try:
                self._uci = chess.engine.SimpleEngine.popen_uci(self._executavel, **_sem_janela())
                self._uci.configure({"Threads": 1, "Hash": MEMORIA_MB})
            except (chess.engine.EngineError, OSError, TimeoutError) as erro:
                self.__exit__()
                raise MotorFalhou(f"o motor não abriu: {_motivo(erro)}") from erro
        return self._uci


def _motivo(erro: Exception) -> str:
    return str(erro) or type(erro).__name__


def _sem_janela() -> dict:
    """No Windows, o processo não abre um console. A prioridade é a normal: na baixa, com a máquina
    lotada, ele ficava sem processador e não abria em 10 s (como a leitura, `vigia_da_leitura`)."""
    if os.name != "nt":
        return {}
    return {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.NORMAL_PRIORITY_CLASS}
