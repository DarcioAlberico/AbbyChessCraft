"""A captura de peão só com as colunas ("ed", "gf+"), dos livros russos, e os dois pontos da captura
("♘:e5"). O livro não diz a casa: quem a resolve é o tabuleiro (`jogada`)."""

from __future__ import annotations

import re
from typing import Dict, Optional

import chess

#: Os idiomas cujos livros capturam assim.
IDIOMAS = frozenset({"ru"})
#: A chave da tabela das letras (`lances.tabela_das_letras`) que diz que o livro captura assim.
DOIS_PONTOS = ":"
#: O lance, já com o "x": a coluna de onde o peão sai e a vizinha, para onde vai.
_LANCE = "|".join(f"{a}x{b}" for a, b in zip("abcdefgbcdefgh", "bcdefghabcdefg"))
_SO_O_LANCE = re.compile(_LANCE)
_SEM_O_X = re.compile(r"^([a-h])([a-h])")


def padrao(avaliacao: str) -> re.Pattern:
    """O token da captura curta, com os grupos de `lances._LANCE`."""
    return re.compile(rf"^(?P<lance>{_LANCE})(?P<marca>[+#]*)(?P<juizo>[!?‼⁇⁈⁉]*)"
                      rf"(?P<avaliacao>{avaliacao})$")


def casar(regra: re.Pattern, convertido: str, tabela: Dict[str, str]) -> Optional[re.Match]:
    """O token casado, se o livro captura assim."""
    if DOIS_PONTOS not in tabela:
        return None
    return regra.match(_SEM_O_X.sub(r"\1x\2", convertido))


def e_curta(san: str) -> bool:
    return _SO_O_LANCE.fullmatch(san) is not None


def jogada(board: chess.Board, san: str) -> chess.Move:
    """O movimento de "exd": o do único peão que captura de uma coluna na outra, e a dama na
    promoção. As exceções são as de `Board.parse_san`."""
    de, para = (chess.FILE_NAMES.index(c) for c in (san[0], san[2]))
    achados = [m for m in board.generate_legal_moves(board.pawns & chess.BB_FILES[de],
                                                     chess.BB_FILES[para])
               if m.promotion in (None, chess.QUEEN)]
    if not achados:
        raise chess.IllegalMoveError(f"nenhum peão captura {san}")
    if len(achados) > 1:
        raise chess.AmbiguousMoveError(f"mais de um peão captura {san}")
    return achados[0]
