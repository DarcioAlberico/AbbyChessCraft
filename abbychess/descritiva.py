"""A notação descritiva dos livros em português, espanhol e francês: o lance como o livro o
imprime ("P4R", "C3BD", "BxPB", "DxC3T") vira o movimento da posição. Sem Qt.

O lance chega com as letras já em inglês: `lances._em_san` troca cada letra do idioma pela da
peça (em português R→K, D→Q, T→R, B→B, C→N), e a ordem fica a da descritiva latina, a peça, a
fileira e a coluna ("P4K" é o "P4R"). Por isso uma regra só vale para os três idiomas.

- **A fileira** conta do lado de quem joga: a 4R das brancas é e4; a das pretas, e5.
- **A coluna** tem o nome da peça que começa nela: T, C e B dizem duas colunas, e o R ou a D
  depois dizem o lado (TR é h, BD é c); D é d, R é e.
- **A peça** pode vir com o lado ("TR", a torre do rei), e o peão, com a coluna ("PB", o peão
  do bispo). A coluna do peão é a de agora e filtra; o lado da peça diz de onde ela saiu, o que
  a posição não sabe, e por isso ele só desempata. A casa de onde a peça sai vem entre
  parênteses quando duas podem ir ("T(7C)7TR", a torre de 7C), e essa filtra.
- **A tomada** diz a peça tomada, com a coluna do peão e a casa, se o livro as dá ("BxPB",
  "DxC3T"). A falta do "x" não conta, como no algébrico: o OCR perde mais do que inventa.
- **A promoção** vem com "=" ou entre parênteses; sem ela, a dama.

O que não dá movimento levanta `chess.IllegalMoveError`; o que dá mais de um, depois do
desempate, `chess.AmbiguousMoveError`: as exceções de `Board.parse_san`, e os mesmos avisos.
"""

from __future__ import annotations

import re
from typing import Callable, FrozenSet, List

import chess

_COLUNA = r"(?:[RNB][KQ]?|[KQ])"
_PECA = rf"(?:[KQ]|[RNB][KQ]?|P{_COLUNA}?)"
_CASA = rf"[1-8]{_COLUNA}"
#: O lance descritivo, com as letras em inglês e sem xeque nem juízo: `lances` o usa no meio do
#: padrão dela, que traz o resto.
NUCLEO = (rf"(?P<peca>{_PECA})(?:\((?P<origem>{_CASA})\))?(?:[-–]?(?P<casa>{_CASA})|"
          rf"[x:×](?P<tomada>{_PECA})(?P<casa_tomada>{_CASA})?)(?:[=(](?P<promocao>[QRBN])\)?)?")
_LANCE = re.compile(NUCLEO)

_TIPO = {"K": chess.KING, "Q": chess.QUEEN, "R": chess.ROOK, "B": chess.BISHOP,
         "N": chess.KNIGHT, "P": chess.PAWN}
#: As colunas de cada nome: a da peça que começa nela.
_COLUNAS = {"R": frozenset({0, 7}), "N": frozenset({1, 6}), "B": frozenset({2, 5}),
            "Q": frozenset({3}), "K": frozenset({4})}
#: As colunas de cada lado: o do rei e o da dama.
_LADO = {"K": frozenset(range(4, 8)), "Q": frozenset(range(0, 4))}


def e_descritivo(san: str) -> bool:
    """Se o lance (com as letras em inglês) é descritivo, e não SAN."""
    return _LANCE.fullmatch(san) is not None


def jogada(board: chess.Board, san: str) -> chess.Move:
    """O movimento legal que o lance descritivo diz (o módulo diz as regras)."""
    casado = _LANCE.fullmatch(san)
    if casado is None:
        raise chess.InvalidMoveError(f"não é lance descritivo: {san!r}")
    candidatos = [m for m in board.legal_moves if _bate(board, m, casado)]
    if len(candidatos) > 1:
        candidatos = _desempatar(board, candidatos, casado)
    if not candidatos:
        raise chess.IllegalMoveError(f"nenhum movimento é {san!r} em {board.fen()}")
    if len(candidatos) > 1:
        raise chess.AmbiguousMoveError(f"{san!r} é ambíguo em {board.fen()}")
    return candidatos[0]


def _colunas(nome: str) -> FrozenSet[int]:
    """As colunas do nome ("R", "BK", "Q"): a da peça, e o lado, se ele vem."""
    colunas = _COLUNAS[nome[0]]
    return colunas & _LADO[nome[1]] if len(nome) > 1 else colunas


def _na_casa(casa: chess.Square, nome: str, vez: chess.Color) -> bool:
    """Se a casa é a do nome ("4K", "3BQ"), com a fileira contada do lado de quem joga."""
    fileira = chess.square_rank(casa) + 1 if vez == chess.WHITE else 8 - chess.square_rank(casa)
    return fileira == int(nome[0]) and chess.square_file(casa) in _colunas(nome[1:])


def _casa_tomada(board: chess.Board, movimento: chess.Move) -> chess.Square:
    """Onde está a peça que o movimento toma: a do lado, no en passant."""
    if board.is_en_passant(movimento):
        return chess.square(chess.square_file(movimento.to_square),
                            chess.square_rank(movimento.from_square))
    return movimento.to_square


def _peao_na_coluna(nome: str, casa: chess.Square) -> bool:
    """O peão com a coluna ("PB") está numa dela; a peça com o lado passa (só desempata)."""
    return nome[0] != "P" or len(nome) == 1 or chess.square_file(casa) in _colunas(nome[1:])


def _bate(board: chess.Board, movimento: chess.Move, casado: re.Match) -> bool:
    peca = casado["peca"]
    if board.piece_type_at(movimento.from_square) != _TIPO[peca[0]]:
        return False
    if not _peao_na_coluna(peca, movimento.from_square) or not _promocao(movimento, casado):
        return False
    if casado["origem"] is not None and not _na_casa(movimento.from_square, casado["origem"],
                                                     board.turn):
        return False
    if casado["tomada"] is not None:
        return _tomada(board, movimento, casado)
    return _na_casa(movimento.to_square, casado["casa"], board.turn)


def _promocao(movimento: chess.Move, casado: re.Match) -> bool:
    """A peça da promoção é a dita, ou a dama sem nenhuma dita; sem promoção, nada dito."""
    pedida = casado["promocao"]
    if movimento.promotion is None:
        return pedida is None
    return movimento.promotion == _TIPO[pedida or "Q"]


def _tomada(board: chess.Board, movimento: chess.Move, casado: re.Match) -> bool:
    """O movimento toma a peça dita, na coluna do peão e na casa, se o livro as deu."""
    if not board.is_capture(movimento):
        return False
    alvo = _casa_tomada(board, movimento)
    tomada = casado["tomada"]
    if board.piece_type_at(alvo) != _TIPO[tomada[0]] or not _peao_na_coluna(tomada, alvo):
        return False
    casa = casado["casa_tomada"]
    return casa is None or _na_casa(movimento.to_square, casa, board.turn)


def _desempatar(board: chess.Board, candidatos: List[chess.Move],
                casado: re.Match) -> List[chess.Move]:
    """O lado da peça ("TR") e o da peça tomada ("CD") ficam com os candidatos dele, se algum
    é: a posição não diz de onde a peça saiu, e o livro só o escreve quando há dois."""
    onde: List[tuple] = [("peca", lambda m: m.from_square),
                         ("tomada", lambda m: _casa_tomada(board, m))]
    for grupo, casa in onde:
        candidatos = _do_lado(candidatos, casado[grupo], casa)
    return candidatos


def _do_lado(candidatos: List[chess.Move], nome, casa: Callable) -> List[chess.Move]:
    if not nome or nome[0] == "P" or len(nome) == 1:
        return candidatos
    do_lado = [m for m in candidatos if chess.square_file(casa(m)) in _LADO[nome[1]]]
    return do_lado or candidatos
