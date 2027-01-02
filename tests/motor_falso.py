"""Um motor no mesmo processo, para a suíte rápida (plano dos lances, etapa 6): acha o mate de até dois
lances por força bruta, e dá a toda posição a avaliação que o teste escolheu."""

from __future__ import annotations

from abbychess import motor_de_xadrez as mx


def _da_mate(board, lances: int) -> bool:
    """Se quem joga dá mate em até `lances`."""
    for jogada in list(board.legal_moves):
        board.push(jogada)
        try:
            if board.is_checkmate() or lances > 1 and any(board.legal_moves) and _nao_escapa(board, lances - 1):
                return True
        finally:
            board.pop()
    return False


def _nao_escapa(board, lances: int) -> bool:
    for defesa in list(board.legal_moves):
        board.push(defesa)
        try:
            if not _da_mate(board, lances):
                return False
        finally:
            board.pop()
    return True


class MotorFalso:
    """A interface do `Motor`; `centesimos` é o que `avaliar` responde. Conta o que lhe perguntam."""

    def __init__(self, centesimos: int = 0):
        self.centesimos, self.perguntas, self.falha = centesimos, 0, ""

    def __call__(self, _executavel: str) -> "MotorFalso":
        return self

    def __enter__(self) -> "MotorFalso":
        return self

    def __exit__(self, *_erro) -> None:
        pass

    def _contar(self) -> None:
        self.perguntas += 1
        if self.falha:
            raise mx.MotorFalhou(self.falha)

    def nome(self) -> str:
        self._contar()
        return "Falso"

    def avaliar(self, _board, _nos=0) -> mx.Avaliacao:
        self._contar()
        return mx.Avaliacao(self.centesimos)

    def mate_em(self, board, _esperado: int):
        self._contar()
        return next((n for n in (1, 2) if _da_mate(board, n)), None)
