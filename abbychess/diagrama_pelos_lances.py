"""O diagrama contra os lances do texto: a peça lida errada, a orientação e o lado a jogar (plano
dos lances, etapa 4; X-2). Sem Qt.

A busca (`busca_de_lances`) diz a que posição chega cada lance. Se uma delas é a do diagrama, casa por
casa, os lances o **confirmam**, e dizem de quem é a vez. Se não, procura-se um **conserto**, que só
sai com duas testemunhas:

- **a rede**, que na casa trocada via também a outra peça (`CHANCE`). Só os lances não bastam: no
  Aagaard, as seis vezes em que uma posição deles ficou a uma ou duas peças do diagrama, o diagrama
  estava certo, e a rede dava menos de 0,004 % à troca. Nos erros de verdade do Grau I ela dava de
  0,2 % a 38 %;
- **os lances**: a posição consertada é uma das que eles alcançam (ou fica a um lance não lido de
  uma), ou a linha impressa depois do diagrama, que não se joga na posição lida, se joga inteira nela.

O tabuleiro girado é outro conserto, e não precisa da rede: nenhuma posição de jogo é, por acaso, a
de outra virada. Nada aqui troca nada: quem confere aceita o conserto.
"""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from itertools import combinations, islice, product
from typing import Dict, Iterator, List, Mapping, NamedTuple, Optional, Sequence, Tuple

import chess

from abbychess import decodificador_de_lances as dl
from abbychess import lances as lc
from abbychess.passos_de_lances import Estado, Passo

#: A menor probabilidade que a rede dá à peça que entra no lugar da lida.
CHANCE = 1e-3
#: As casas que um conserto troca, no máximo, e quantos consertos se experimentam.
TROCAS, CONSERTOS = 3, 200
#: Os lances de cada lado do diagrama cujas posições contam.
LANCES_PERTO = 60
#: A linha de depois só acusa a leitura com tantos lances, todos legais no conserto.
MENOR_LINHA = 2

ANTES, DEPOIS, LINHA, MATE = "antes", "depois", "linha", "mate"
#: As 64 casas de a8 a h1, uma letra cada, e a vazia.
VAZIA = "."

#: Para cada casa (0 é a8), o que a rede vê nela: {peça ou `VAZIA`: probabilidade}.
Alternativas = Sequence[Mapping[str, float]]


class Troca(NamedTuple):
    casa: int
    lida: str
    dita: str

    @property
    def nome(self) -> str:
        return f"{'abcdefgh'[self.casa % 8]}{8 - self.casa // 8}"


class Alcancada(NamedTuple):
    """Uma posição a que os lances chegam: o FEN, o lance impresso que chega a ela e onde ele está."""

    fen: str
    trecho: str
    lugar: str


class Anuncio(NamedTuple):
    """O "mate em N" impresso junto do diagrama (`mate_anunciado`)."""

    lances: int
    #: Quem dá o mate: "w", "b", ou vazio se a frase não diz.
    lado: str
    gids: Tuple[int, ...] = ()

    def __str__(self) -> str:
        return f"mate em {self.lances}{_DE_QUEM.get(self.lado, '')}"


@dataclass(frozen=True)
class Juizo:
    """O que os lances dizem de um diagrama."""

    #: As 64 casas são as de uma posição dos lances de antes.
    confirmado: bool = False
    trocas: Tuple[Troca, ...] = ()
    girado: bool = False
    #: De onde vem: `ANTES`, `DEPOIS` (a posição), `LINHA` (os lances de depois se jogam) ou `MATE` (o
    #: anunciado aparece).
    de: str = ""
    #: O lance que chega à posição, ou o primeiro da linha; e quantos a linha tem.
    trecho: str = ""
    lances: int = 0
    #: Quem joga na posição dos lances; `None` se eles não dizem.
    lado: Optional[str] = None
    #: O mate que o livro anuncia, se o motor o procurou, e em quantos lances o motor dá mate na
    #: posição lida (None: não acha).
    anuncio: Optional[Anuncio] = None
    acha: Optional[int] = None

    @property
    def conserta(self) -> bool:
        return bool(self.trocas or self.girado)


def em_casas(pecas: str) -> str:
    """As 64 casas do campo das peças de um FEN."""
    return "".join(VAZIA * int(c) if c.isdigit() else c for c in pecas.split()[0] if c != "/")


def em_fen(casas: str) -> str:
    """O campo das peças de 64 casas."""
    board = chess.BaseBoard.empty()
    for k, c in enumerate(casas):
        if c != VAZIA:
            board.set_piece_at(chess.square_mirror(k), chess.Piece.from_symbol(c))
    return board.board_fen()


class Oferta(NamedTuple):
    """O que o editor mostra e, com `rotulo`, o que o botão dele faz."""

    texto: str
    #: A posição que está no editor é a dos lances.
    confirma: bool = False
    rotulo: str = ""
    trocas: Tuple[Troca, ...] = ()
    girar: bool = False
    lado: str = ""
    #: O texto pede atenção, mesmo sem botão.
    aviso: bool = False


# ------------------------------------------------------------ as posições dos lances

class Posicoes:
    """As posições dos lances de perto de um diagrama, pelas 64 casas."""

    def __init__(self, passos: Sequence[Passo], estados: Mapping[int, Estado], k: int):
        legais = sorted(i for i, e in estados.items() if e.estado == dl.LEGAL and e.fen)
        meio = bisect_left(legais, k)
        self._por_casas: Dict[str, List[Alcancada]] = {}
        # Do mais perto do diagrama ao mais longe: o primeiro de cada posição é o que se cita.
        for i in reversed(legais[max(0, meio - LANCES_PERTO):meio]):
            self._guardar(passos[i], estados[i].fen, ANTES)
        for i in legais[meio:meio + LANCES_PERTO]:
            self._guardar(passos[i], estados[i].fen, DEPOIS)

    def _guardar(self, passo: Passo, fen: str, lugar: str) -> None:
        board = chess.Board(fen)
        antes = Alcancada(fen, f"antes de {passo.token.texto}", lugar)
        try:
            board.push(lc.jogada(board, passo.token.san))
        except ValueError:                      # o roque que a posição não declara, por exemplo
            pass
        else:
            self._juntar(Alcancada(board.fen(), f"depois de {passo.token.texto}", lugar))
        self._juntar(antes)

    def _juntar(self, a: Alcancada) -> None:
        self._por_casas.setdefault(em_casas(a.fen), []).append(a)

    def de(self, casas: str, lugares: Sequence[str] = (ANTES, DEPOIS)) -> List[Alcancada]:
        return [a for a in self._por_casas.get(casas, ()) if a.lugar in lugares]

    def a_um_lance(self) -> Dict[str, List[Alcancada]]:
        """As posições a um lance das dos lances: o que o texto conta em prosa, ou a leitura perdeu."""
        saida: Dict[str, List[Alcancada]] = {}
        for alcancadas in self._por_casas.values():
            board = chess.Board(alcancadas[0].fen)
            for movimento in list(board.legal_moves):
                board.push(movimento)
                saida.setdefault(em_casas(board.board_fen()), []).append(
                    Alcancada(board.fen(), alcancadas[0].trecho, alcancadas[0].lugar))
                board.pop()
        return saida


def _lado(alcancadas: Sequence[Alcancada]) -> Optional[str]:
    """Quem joga, se todas as que têm estas casas dizem o mesmo."""
    lados = {a.fen.split()[1] for a in alcancadas}
    return lados.pop() if len(lados) == 1 else None


# ------------------------------------------------------------ os consertos

def ha_duvida(diagrama) -> bool:
    """Se a rede deixou em alguma casa espaço para outra peça: sem isso, não há o que lhe perguntar."""
    return any(min(c.confianca if c.simbolo else 1.0, c.confianca_ocupacao or 1.0) <= 1 - CHANCE
               for c in diagrama.casas if not c.corrigida)


def consertos(casas: str, alternativas: Alternativas) -> Iterator[Tuple[str, Tuple[Troca, ...]]]:
    """As leituras que a rede admite no lugar desta, com um rei de cada cor, das que trocam menos
    casas às que trocam mais e, entre elas, da mais provável à menos."""
    duvidosas = [trocas for k, vista in enumerate(alternativas)
                 if (trocas := _outras_pecas(k, casas[k], vista))]
    escolhas = (e for quantas in range(1, TROCAS + 1) for e in _escolhas(duvidosas, quantas))
    for escolha in islice(escolhas, CONSERTOS):
        trocas = tuple(t for _, t in escolha)
        consertada = com_as_trocas(casas, trocas)
        if consertada.count("K") == consertada.count("k") == 1:
            yield consertada, trocas


def _outras_pecas(k: int, lida: str, vista: Mapping[str, float]) -> List[Tuple[float, Troca]]:
    return [(p, Troca(k, lida, peca)) for peca, p in vista.items() if peca != lida and p >= CHANCE]


def _escolhas(duvidosas, quantas: int) -> list:
    """As trocas em `quantas` casas diferentes, da mais provável à menos."""
    return sorted((e for grupo in combinations(duvidosas, quantas) for e in product(*grupo)),
                  key=_chance, reverse=True)


def _chance(escolha) -> float:
    chance = 1.0
    for p, _ in escolha:
        chance *= p
    return chance


def com_as_trocas(casas: str, trocas: Sequence[Troca]) -> str:
    novas = list(casas)
    for t in trocas:
        novas[t.casa] = t.dita
    return "".join(novas)


# ------------------------------------------------------------ o juízo

def julgar(pecas: str, posicoes: Posicoes, linha: Sequence[lc.Lance],
           alternativas: Alternativas = (), *, conferido: bool = False,
           orientacao_confirmada: bool = False) -> Juizo:
    """O que os lances de perto (`posicoes`) e a `linha` impressa depois dizem do diagrama lido. Do
    `conferido` só sai a confirmação: quem conferiu viu a página."""
    casas = em_casas(pecas)
    iguais = posicoes.de(casas, (ANTES,))
    if iguais:
        return Juizo(True, de=ANTES, trecho=iguais[0].trecho, lado=_lado(iguais))
    if conferido:
        return Juizo()
    propostas = [(casas[::-1], (), True)]
    propostas += [(c, trocas, False) for c, trocas in consertos(casas, alternativas)]
    return (_pela_posicao(propostas, posicoes)
            or _pela_linha(pecas, propostas if not orientacao_confirmada else propostas[1:], linha)
            or Juizo())


def _pela_posicao(propostas, posicoes: Posicoes) -> Optional[Juizo]:
    """O primeiro conserto que é uma posição dos lances; depois, o que fica a um lance de uma."""
    for casas, trocas, girado in propostas:
        achadas = posicoes.de(casas)
        if achadas:
            return Juizo(trocas=trocas, girado=girado, de=achadas[0].lugar,
                         trecho=achadas[0].trecho, lado=_lado(achadas))
    if len(propostas) == 1:                     # só o girado: um lance a mais não o justifica
        return None
    a_um_lance = posicoes.a_um_lance()
    for casas, trocas, girado in propostas[1:]:
        achadas = a_um_lance.get(casas)
        if achadas:
            return Juizo(trocas=trocas, girado=girado, de=achadas[0].lugar,
                         trecho=f"um lance {achadas[0].trecho}", lado=_lado(achadas))
    return None


def _pela_linha(pecas: str, propostas, linha: Sequence[lc.Lance]) -> Optional[Juizo]:
    """O único conserto em que se joga inteira a linha que na posição lida não se joga."""
    if len(linha) < MENOR_LINHA or _joga(pecas, linha):
        return None
    servem = [p for p in propostas if _joga(em_fen(p[0]), linha)]
    if len(servem) != 1:
        return None
    _, trocas, girado = servem[0]
    return Juizo(trocas=trocas, girado=girado, de=LINHA, trecho=linha[0].rotulo(), lances=len(linha),
                 lado="b" if linha[0].pretas else "w")


def _joga(pecas: str, linha: Sequence[lc.Lance]) -> bool:
    validacao = lc.validar(pecas, linha)
    return validacao is not None and validacao.confiavel


# ------------------------------------------------------------ a oferta

#: As origens do lado que os lances não contestam: a página o imprimiu, ou alguém o disse.
LADO_FIRME = frozenset({"legenda", "usuario"})
_JOGAM = {"w": "as brancas", "b": "as pretas"}
_DE_QUEM = {"w": " das brancas", "b": " das pretas"}
_FIGURAS = dict(zip("KQRBNPkqrbnp", "♔♕♖♗♘♙♚♛♜♝♞♟"))


def oferta(juizo: Juizo, lida: str, no_editor: str, lado: str = "", lado_origem: str = ""
           ) -> Optional[Oferta]:
    """O que dizer do diagrama com a posição (FEN) que está no editor, com o `lado` e a origem dele.
    `None` se os lances não dizem nada dela: a pessoa pôs outra peça, por exemplo."""
    lida, no_editor = em_casas(lida), em_casas(no_editor)
    if juizo.girado:
        return _virar(juizo) if no_editor == lida else None
    faltam = tuple(t for t in juizo.trocas if no_editor[t.casa] != t.dita)
    if com_as_trocas(no_editor, faltam) != com_as_trocas(lida, juizo.trocas):
        return None
    if faltam:
        return _trocar(juizo, faltam)
    return _sem_mudar(juizo, lado, lado_origem)


def _sem_mudar(juizo: Juizo, lado: str, lado_origem: str) -> Optional[Oferta]:
    """A posição do editor é a que os lances ou o mate pedem, ou nenhum dos dois diz nada dela."""
    if juizo.anuncio is not None:
        return _pelo_mate(juizo, lado, lado_origem)
    return _confirmar(juizo, lado, lado_origem) if juizo.confirmado or juizo.trocas else None


def _pelo_mate(juizo: Juizo, lado: str, lado_origem: str) -> Oferta:
    """O mate do livro na posição do editor. Achado, não confirma as 64 casas: só diz quem joga."""
    if not juizo.trocas and juizo.acha != juizo.anuncio.lances:
        outro = f" (acha em {juizo.acha})" if juizo.acha else ""
        return Oferta(f"O livro anuncia {juizo.anuncio}, e o Stockfish não o acha aqui{outro}. Confira as "
                      "peças e o lado; o livro também pode errar.", aviso=True)
    texto = f"O Stockfish acha aqui o {juizo.anuncio} que o livro anuncia."
    return Oferta(texto) if _lado_ja_dito(juizo, lado, lado_origem) else _com_o_lado(juizo, texto)


def _lado_ja_dito(juizo: Juizo, lado: str, lado_origem: str) -> bool:
    return (juizo.lado is None or lado_origem in LADO_FIRME
            or (lado_origem == lc.LADO_DOS_LANCES and lado == juizo.lado))


def _com_o_lado(juizo: Juizo, texto: str, confirma: bool = False) -> Oferta:
    return Oferta(texto, confirma, f"Jogam {_JOGAM[juizo.lado]}", lado=juizo.lado)


def _confirmar(juizo: Juizo, lado: str, lado_origem: str) -> Oferta:
    texto = f"Confirmado pelos lances: as 64 casas são as da {_de_onde(juizo)}."
    if _lado_ja_dito(juizo, lado, lado_origem):
        return Oferta(texto, True)
    return _com_o_lado(juizo, f"{texto} Nela jogam {_JOGAM[juizo.lado]}.", True)


def _virar(juizo: Juizo) -> Oferta:
    return Oferta(f"Os lances dizem que o tabuleiro está de cabeça para baixo: girado, {_prova(juizo)}",
                  rotulo="Girar o tabuleiro", girar=True)


def _trocar(juizo: Juizo, faltam: Tuple[Troca, ...]) -> Oferta:
    ditas = "; ".join(f"em {t.nome}, {_FIGURAS.get(t.dita, 'casa vazia')} e não "
                      f"{_FIGURAS.get(t.lida, 'casa vazia')}" for t in faltam)
    unica = faltam[0]
    por = f"Pôr {_FIGURAS[unica.dita]} em {unica.nome}" if unica.dita != VAZIA else f"Esvaziar {unica.nome}"
    quem_diz = "O mate anunciado pede" if juizo.de == MATE else "Os lances dizem"
    return Oferta(f"{quem_diz} outra peça: {ditas}. Assim, {_prova(juizo)}",
                  rotulo=por if len(faltam) == 1 else f"Trocar as {len(faltam)} casas", trocas=faltam)


def _de_onde(juizo: Juizo) -> str:
    return f"posição {juizo.trecho}" if juizo.de != LINHA else f"linha que começa em {juizo.trecho}"


def _prova(juizo: Juizo) -> str:
    if juizo.de == MATE:
        return f"o Stockfish acha o {juizo.anuncio}; na posição lida, não."
    if juizo.de == LINHA:
        return (f"os {juizo.lances} lances do texto a partir de {juizo.trecho} são legais; na posição "
                "lida, não.")
    return f"as 64 casas são as da {_de_onde(juizo)}."
