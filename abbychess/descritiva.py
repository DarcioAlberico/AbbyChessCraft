"""A notação descritiva dos livros em português, espanhol, francês e inglês: o lance como o
livro o imprime ("P4R", "C3BD", "BxPB", "DxC3T"; "P-K4", "N-KB3", "QBPxP") vira o movimento da
posição. Sem Qt.

O lance chega com as letras já em inglês: `lances._em_san` troca cada letra do idioma pela da
peça (em português R→K, D→Q, T→R, B→B, C→N), e a ordem fica a da descritiva latina, a peça, a
fileira e a coluna ("P4K" é o "P4R"). Por isso uma regra só vale para os três idiomas. **A
descritiva inglesa** põe a coluna antes da fileira e o lado antes do nome ("KB3", a terceira
do bispo do rei), com hífen entre a peça e a casa ("P-K4") e "Kt" no cavalo dos livros antigos;
ela é reescrita na ordem latina ("N-KB3" é "N3BK") e segue a mesma regra.

- **A fileira** conta do lado de quem joga: a 4R das brancas é e4; a das pretas, e5.
- **A coluna** tem o nome da peça que começa nela: T, C e B dizem duas colunas, e o R ou a D
  depois dizem o lado (TR é h, BD é c); D é d, R é e.
- **A peça** pode vir com o lado ("TR", a torre do rei), e o peão, com a coluna ("PB", o peão
  do bispo). A coluna do peão é a de agora e filtra; o lado da peça diz de onde ela saiu, o que
  a posição não sabe, e por isso ele só desempata. A peça com o nome de outra coluna ("TC", a
  torre da coluna do cavalo; Pachman, *Táctica moderna II*) também diz a coluna de agora: o C
  não pode ser lado, e filtra. A casa de onde a peça sai vem entre
  parênteses quando duas podem ir ("T(7C)7TR", a torre de 7C), e essa filtra.
- **A tomada** diz a peça tomada, com a coluna do peão e a casa, se o livro as dá ("BxPB",
  "DxC3T"). A falta do "x" não conta, como no algébrico: o OCR perde mais do que inventa.
- **A promoção** vem com "=" ou entre parênteses; sem ela, a dama.

O que não dá movimento levanta `chess.IllegalMoveError`; o que dá mais de um, depois do
desempate, `chess.AmbiguousMoveError`: as exceções de `Board.parse_san`, e os mesmos avisos.
"""

from __future__ import annotations

import re
from typing import Callable, FrozenSet, List, Optional

import chess

_COLUNA = r"(?:[RNB][KQ]?|[KQ])"
_PECA = rf"(?:[KQ]|[RNB][KQ]?|[RNB][RNB][KQ]?|P{_COLUNA}?)"
_CASA = rf"[1-8]{_COLUNA}"
#: O lance descritivo, com as letras em inglês e sem xeque nem juízo: `lances` o usa no meio do
#: padrão dela, que traz o resto.
NUCLEO = (rf"(?P<peca>{_PECA})(?:\((?P<origem>{_CASA}|[1-8])\))?(?:[-–]?(?P<casa>{_CASA})|"
          rf"[x:×](?P<tomada>{_PECA})(?P<casa_tomada>{_CASA})?)(?:[=(](?P<promocao>[QRBN])\)?)?")
_LANCE = re.compile(NUCLEO)

_NOME_INGLES = r"(?:Kt|[RNB])"
_COLUNA_INGLESA = rf"(?:[KQ]?{_NOME_INGLES}|[KQ])"
#: A casa na descritiva inglesa ("K4", "QB4", "KKt3"): a coluna antes da fileira.
CASA_INGLESA = rf"{_COLUNA_INGLESA}[1-8]"
_CASA_INGLESA = CASA_INGLESA
_PECA_INGLESA = rf"(?:{_COLUNA_INGLESA}?P|[KQ]?{_NOME_INGLES}|[KQ])"
#: O lance na descritiva inglesa, sem xeque nem juízo: a coluna antes da fileira ("K4", "KB3"),
#: o hífen entre a peça e a casa (ou o travessão, que o OCR do Internet Archive lê "--"), a casa
#: da tomada depois de "/" ou entre parênteses.
NUCLEO_INGLES = (rf"(?P<peca>{_PECA_INGLESA})(?:\((?P<origem>{_CASA_INGLESA}|[1-8])\))?"
                 rf"(?:(?:--|[-–—])(?P<casa>{_CASA_INGLESA})|[x:×](?P<tomada>{_PECA_INGLESA})"
                 rf"(?:[/(](?P<casa_tomada>{_CASA_INGLESA})\)?)?)"
                 rf"(?:[=(/](?P<promocao>Kt|[QRBN])\)?)?")
_LANCE_INGLES = re.compile(NUCLEO_INGLES)
#: O xeque e o mate da descritiva inglesa, por extenso ("ch", "dis.ch", "mate"), ou em sinal.
MARCA_INGLESA = r"(?:[+#]|(?:dis|dbl)?\.?ch\.?|mate)*"

_TIPO = {"K": chess.KING, "Q": chess.QUEEN, "R": chess.ROOK, "B": chess.BISHOP,
         "N": chess.KNIGHT, "P": chess.PAWN}
#: As colunas de cada nome: a da peça que começa nela.
_COLUNAS = {"R": frozenset({0, 7}), "N": frozenset({1, 6}), "B": frozenset({2, 5}),
            "Q": frozenset({3}), "K": frozenset({4})}
#: As colunas de cada lado: o do rei e o da dama.
_LADO = {"K": frozenset(range(4, 8)), "Q": frozenset(range(0, 4))}


def e_descritivo(san: str) -> bool:
    """Se o lance (com as letras em inglês) é descritivo, e não SAN."""
    return _casado(san) is not None


def peca(san: str) -> str:
    """A letra inglesa da peça que joga o lance descritivo ("N", "R"); vazia no peão e no que
    não é descritivo."""
    casado = _casado(san)
    letra = casado["peca"][0] if casado is not None else "P"
    return "" if letra == "P" else letra


def jogada(board: chess.Board, san: str) -> chess.Move:
    """O movimento legal que o lance descritivo diz (o módulo diz as regras)."""
    casado = _casado(san)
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


def _casado(san: str) -> Optional[re.Match]:
    """O lance na ordem latina; o da inglesa, reescrito nela antes."""
    casado = _LANCE.fullmatch(san)
    if casado is None:
        ingles = _LANCE_INGLES.fullmatch(san)
        if ingles is not None:
            casado = _LANCE.fullmatch(_na_ordem_latina(ingles))
    return casado


def _na_ordem_latina(ingles: re.Match) -> str:
    """"N-KB3" -> "N3BK", "QBPxP" -> "PBQxP", "R(QR1)-Q1" -> "R(1RQ)1Q", "P-R8/Kt" -> "P8R=N"."""
    peca = ingles["peca"]
    saida = "P" + _coluna_latina(peca[:-1]) if peca.endswith("P") else _coluna_latina(peca)
    origem = ingles["origem"]
    if origem:
        saida += f"({origem if origem.isdigit() else _casa_latina(origem)})"
    if ingles["casa"]:
        saida += _casa_latina(ingles["casa"])
    else:
        tomada, casa = ingles["tomada"], ingles["casa_tomada"]
        saida += "x" + ("P" + _coluna_latina(tomada[:-1]) if tomada.endswith("P")
                        else _coluna_latina(tomada))
        saida += _casa_latina(casa) if casa else ""
    promocao = ingles["promocao"]
    return saida + (f"={_coluna_latina(promocao)}" if promocao else "")


def _coluna_latina(nome: str) -> str:
    """O nome inglês ("KB", "QKt", "R") na ordem latina ("BK", "NQ", "R"): o lado depois."""
    return nome.replace("Kt", "N")[::-1]


def _casa_latina(casa: str) -> str:
    """"KB3" -> "3BK": a fileira antes da coluna."""
    return casa[-1] + _coluna_latina(casa[:-1])


def _fileira(casa: chess.Square, vez: chess.Color) -> int:
    """A fileira da casa contada do lado de quem joga."""
    return chess.square_rank(casa) + 1 if vez == chess.WHITE else 8 - chess.square_rank(casa)


def _colunas(nome: str) -> FrozenSet[int]:
    """As colunas do nome ("R", "BK", "Q"): a da peça, e o lado, se ele vem."""
    colunas = _COLUNAS[nome[0]]
    return colunas & _LADO[nome[1]] if len(nome) > 1 else colunas


def _na_casa(casa: chess.Square, nome: str, vez: chess.Color) -> bool:
    """Se a casa é a do nome ("4K", "3BQ"), com a fileira contada do lado de quem joga; o nome
    só com a fileira ("1", a origem "T(1)1D") não olha a coluna."""
    if nome.isdigit():
        return _fileira(casa, vez) == int(nome)
    return _fileira(casa, vez) == int(nome[0]) and chess.square_file(casa) in _colunas(nome[1:])


def _casa_tomada(board: chess.Board, movimento: chess.Move) -> chess.Square:
    """Onde está a peça que o movimento toma: a do lado, no en passant."""
    if board.is_en_passant(movimento):
        return chess.square(chess.square_file(movimento.to_square),
                            chess.square_rank(movimento.from_square))
    return movimento.to_square


def _na_coluna_dita(nome: str, casa: chess.Square) -> bool:
    """O peão com a coluna ("PB") e a peça com o nome de outra coluna ("RN", a torre da coluna
    do cavalo) estão numa dela; a peça com o lado ("RK") passa (só desempata)."""
    coluna = nome[1:]
    if not coluna or (nome[0] != "P" and coluna[0] in "KQ"):
        return True
    return chess.square_file(casa) in _colunas(coluna)


def _bate(board: chess.Board, movimento: chess.Move, casado: re.Match) -> bool:
    peca = casado["peca"]
    if board.piece_type_at(movimento.from_square) != _TIPO[peca[0]]:
        return False
    if not _na_coluna_dita(peca, movimento.from_square) or not _promocao(movimento, casado):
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
    if board.piece_type_at(alvo) != _TIPO[tomada[0]] or not _na_coluna_dita(tomada, alvo):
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
    if not nome or nome[0] == "P" or len(nome) == 1 or nome[1] not in "KQ":
        return candidatos
    do_lado = [m for m in candidatos if chess.square_file(casa(m)) in _LADO[nome[1]]]
    return do_lado or candidatos
