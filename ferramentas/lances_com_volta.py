"""A posição ao longo do livro **com volta às variantes**: o protótipo que a régua dos lances mede
(PP7, plano dos lances, etapa 1). Só as ferramentas o usam; o programa segue com
`abbychess/decodificador_de_lances.py`, que perde a posição na primeira variante.

- O número diz de onde o lance sai: a posição de agora, as que já passaram com aquele número
  (`HistoricoDePosicoes` do core, da mais recente à mais antiga) ou a do diagrama que veio antes.
- `(` guarda a posição e `)` a devolve. O título esquece tudo.
- Entre as posições possíveis, vale a primeira em que o lance é legal; em nenhuma, é ilegal.

É a volta mais simples, e a linha de base da etapa 2: ela erra a posição em silêncio e marca lance
certo como ilegal. `ferramentas/medir_lances.py` diz quanto.
"""

from __future__ import annotations

from typing import List, Optional, Sequence

import chess

from abbychess import decodificador_de_lances as dl
from abbychess import lances as lc
from abbychess import tokens as tk
from abbychess.passos_de_lances import (DIAGRAMA, PALAVRA, TITULO, Estado, Passo,  # noqa: F401
                                        chave_da_posicao, classificar, passos_da_pagina)

#: O custo mais alto de uma sugestão: uma troca com confiança 1.
CUSTO_DA_SUGESTAO = 1.0


class Volta:
    """A posição enquanto os passos chegam; `estados` tem um `Estado` por lance, na ordem."""

    def __init__(self):
        self.estados: List[Estado] = []
        self._esquecer()

    def _esquecer(self) -> None:
        from core.estrutura.replay import HistoricoDePosicoes

        self._historico = HistoricoDePosicoes()
        self._board: Optional[chess.Board] = None
        self._fen = ""
        self._pilha: List[Optional[chess.Board]] = []
        #: As posições de onde o lance do número que acabou de passar pode sair; None sem número.
        self._candidatas: Optional[List[chess.Board]] = None
        #: Se o lance sem número segue o anterior: só logo depois dele.
        self._colado = False
        #: A posição inicial é hipótese enquanto o primeiro lance não for legal nela.
        self._hipotese = False

    def andar(self, passos: Sequence[Passo]) -> "Volta":
        for passo in passos:
            if passo.tipo == TITULO:
                self._esquecer()
            elif passo.tipo == DIAGRAMA:
                self._soltar()
                self._fen = passo.fen
            else:
                self._na_palavra(passo.token)
        return self

    def _soltar(self) -> None:
        self._board, self._candidatas, self._colado = None, None, False

    def _na_palavra(self, token: tk.Token) -> None:
        for _ in filter("([{".__contains__, token.abre):
            self._pilha.append(self._board)
            self._colado = False
        if token.numero:
            self._no_numero(token.numero)
        if token.classe == tk.LANCE:
            self.estados.append(self._no_lance(token))
        elif token.classe == tk.PROSA:
            self._candidatas, self._colado = None, False
        for _ in filter(")]}".__contains__, token.fecha):
            if self._pilha:
                self._board, self._candidatas, self._colado = self._pilha.pop(), None, False

    def _no_numero(self, numero: str) -> None:
        casado = lc.casar_numero(numero)
        if casado is None:
            return
        n, pretas = int(casado[1]), casado[2] != "."
        candidatas = []
        if self._fen:
            do_diagrama = dl._do_diagrama(self._fen, (n, pretas))
            candidatas += [do_diagrama] if do_diagrama is not None else []
        candidatas += self._historico.candidatas(self._board, (n, not pretas))
        self._hipotese = not candidatas and (n, pretas) == (1, False)
        self._candidatas = [chess.Board()] if self._hipotese else candidatas
        self._colado = False

    def _no_lance(self, token: tk.Token) -> Estado:
        base = self._candidatas
        if base is None:
            base = [self._board] if self._board is not None and self._colado else []
        self._candidatas = None
        lance = lc.Lance(token.nucleo, token.san,
                         marca=lc._marca(token.xeque.translate(dl._XEQUE_MARCA)))
        legal = next((b for b in base if not dl._motivo(b, lance)), None)
        if legal is not None:
            return self._jogar(legal, token.san)
        hipotese, self._hipotese = self._hipotese, False
        self._soltar()
        if not base or hipotese:
            return Estado(dl.SEM_POSICAO)
        return Estado(dl.ILEGAL, sugestao=sugestao(base, token.san))

    def _jogar(self, board: chess.Board, san: str) -> Estado:
        self._historico.guardar(board.fullmove_number, board.turn, board)
        self._board = board.copy(stack=False)
        self._board.push(lc.jogada(board, san))
        self._colado, self._hipotese, self._fen = True, False, ""
        return Estado(dl.LEGAL, chave_da_posicao(board))


def sugestao(boards: Sequence[chess.Board], san: str) -> str:
    """O lance legal mais parecido com `san`, se as posições concordam num só; senão, vazio."""
    from core.estrutura.replay import melhor_lance_legal

    achados = set()
    for board in boards:
        melhor, empatados, custo = melhor_lance_legal(board, san, None, desempate_por_prefixo=False)
        if melhor and len(empatados) == 1 and custo <= CUSTO_DA_SUGESTAO:
            achados.add(melhor.rstrip("+#"))
    return achados.pop() if len(achados) == 1 else ""
