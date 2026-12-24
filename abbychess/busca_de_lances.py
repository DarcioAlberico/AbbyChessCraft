"""A posição de cada lance do livro, por várias hipóteses (plano dos lances, etapas 2 e 3). Sem Qt.

Escolher a primeira posição em que o lance é legal erra em silêncio. Aqui, `Busca` guarda até
`Pesos.feixe` hipóteses da leitura inteira, cada uma com um custo, e quem decide é o que vem
**depois**: a hipótese errada esbarra num lance que não se joga, num `x` que não captura, num xeque
que não é, ou num diagrama que não confere, e fica cara.

**De onde o lance sai.** O número diz a vez; as posições com aquela vez são a de agora, as da
partida, as das variantes já lidas, a do diagrama que veio antes e, no `1.`, a inicial. O lance sem
número só segue o anterior colado a ele. Se o livro imprime a partida em **negrito**
(`usa_o_negrito`), o lance em negrito sai da linha da partida, e só ele a faz andar.

**O que não se joga** tem duas explicações, e a busca leva as duas: a leitura errou uma letra (e o
lance legal mais parecido segue no lugar) ou a posição não é conhecida.

**O token sem forma de lance** no lugar de um (`12.Exg6`) entra como lance ilegal, `QUEBRADO`, ou
fica como prosa, sem mexer na posição: a busca leva as duas.

**A saída só afirma com folga.** Quando duas hipóteses chegam ao mesmo lugar, a mais cara sai, e a
diferença fica como a folga dos lances em que elas discordam. Abaixo de `Pesos.folga` o lance fica
sem posição; o ilegal pede `Pesos.folga_do_ilegal`. Nada é trocado no texto.
"""

from __future__ import annotations

from concurrent.futures import Executor
from dataclasses import dataclass
from typing import Dict, Iterator, List, NamedTuple, Optional, Sequence, Tuple

import chess

from abbychess import decodificador_de_lances as dl
from abbychess import lances as lc
from abbychess import tokens as tk
from abbychess.passos_de_lances import (DIAGRAMA, QUEBRADO, TITULO, Estado, Passo,
                                        chave_da_posicao)


@dataclass(frozen=True)
class Pesos:
    """Os custos, perto de `-ln(frequência)`: ajustados nas partidas pares do Aagaard."""

    feixe: int = 24
    #: Hipótese mais cara que a melhor por mais que isto sai do feixe.
    corte: float = 14.0
    folga: float = 0.5
    folga_do_ilegal: float = 3.0
    #: A disputa com folga maior que esta não se guarda.
    maior_folga: float = 4.5
    # O lance que se joga, mas não como está impresso.
    x_sem_captura: float = 2.5
    captura_sem_x: float = 1.5
    xeque_que_nao_e: float = 3.0
    xeque_calado: float = 0.7
    ambiguo: float = 1.0
    # O lance que não se joga.
    letra_errada: float = 5.0
    #: O token quebrado: ser lance, ser prosa, e quanto pode diferir do lance legal.
    quebrado: float = 3.0
    prosa: float = 0.5
    custo_do_quebrado: float = 1.5
    posicao_perdida: float = 5.5
    lance_perdido: float = 0.7
    # De onde o lance sai.
    da_partida: float = 0.5
    da_variante: float = 0.7
    por_variante: float = 0.15
    teto_da_variante: float = 3.0
    do_diagrama: float = 0.4
    da_inicial: float = 1.5
    outro_titulo: float = 3.0
    diagrama_diferente: float = 1.0
    # O negrito, onde ele marca a partida.
    negrito_fora_da_partida: float = 3.0
    partida_sem_negrito: float = 1.5


#: Quantas variantes para trás se procuram.
VARIANTES = 80
#: A fração de lances em negrito que diz que ele marca a partida.
NEGRITO_DA_PARTIDA = (0.05, 0.8)


class Posicao:
    """Uma posição com a vez e o número; os lances jogados nela ficam guardados."""

    __slots__ = ("board", "vez", "chave", "jogados", "parecidos")

    def __init__(self, board: chess.Board):
        self.board = board
        self.vez = vez(board.fullmove_number, not board.turn)
        self.chave = chave_da_posicao(board)
        self.jogados: Dict[tuple, list] = {}
        self.parecidos: Dict[str, list] = {}


def vez(numero: int, pretas: bool) -> int:
    return 2 * numero + pretas


def vez_do_numero(token: tk.Token) -> Optional[int]:
    """A vez que o número da palavra diz (`12...` são as pretas); None sem número."""
    casado = lc.casar_numero(token.numero) if token.numero else None
    return vez(int(casado[1]), casado[2] != ".") if casado is not None else None


class Dito(NamedTuple):
    """O que uma hipótese diz de um lance; `antes` é o do lance anterior."""

    indice: int
    estado: str
    posicao: Optional[Posicao]
    sugestao: str
    antes: Optional["Dito"]


class Linha(NamedTuple):
    """Uma sequência de posições seguidas: `posicoes[:tamanho]`, a lista dividida com as hipóteses
    que ainda não se separaram dela."""

    posicoes: List[Posicao]
    tamanho: int

    def na_vez(self, qual: int) -> Optional[Posicao]:
        k = qual - self.posicoes[0].vez
        return self.posicoes[k] if 0 <= k < self.tamanho else None

    def com(self, posicao: Posicao) -> "Linha":
        if len(self.posicoes) == self.tamanho:
            self.posicoes.append(posicao)
            return Linha(self.posicoes, self.tamanho + 1)
        return Linha(self.posicoes[:self.tamanho] + [posicao], self.tamanho + 1)


class Variantes(NamedTuple):
    """As linhas já lidas, da mais recente à mais antiga; `titulo` diz sob qual título."""

    linha: Linha
    titulo: int
    antes: Optional["Variantes"]

    def com(self, linha: Linha) -> "Variantes":
        return self._replace(linha=linha)


class Hipotese(NamedTuple):
    custo: float = 0.0
    #: A posição depois do último lance; None quando perdida.
    agora: Optional[Posicao] = None
    #: A linha da partida (só onde o negrito a marca).
    partida: Optional[Linha] = None
    variantes: Optional[Variantes] = None
    dito: Optional[Dito] = None
    #: As posições de antes dos parênteses abertos.
    abertas: Tuple[Optional[Posicao], ...] = ()
    #: As hipóteses que chegaram ao mesmo lugar por mais caro.
    disputas: Optional["Disputa"] = None

    @property
    def fim_da_partida(self) -> Optional[Posicao]:
        return self.partida.posicoes[self.partida.tamanho - 1] if self.partida else None

    def com(self, **mudancas) -> "Hipotese":
        return self._replace(**mudancas)

    def fora_do_parentese(self) -> "Hipotese":
        return self.com(agora=self.abertas[-1], abertas=self.abertas[:-1]) if self.abertas else self

    def lugar(self) -> tuple:
        """Duas hipóteses no mesmo lugar seguem iguais dali em diante."""
        return id(self.agora), id(self.fim_da_partida), tuple(map(id, self.abertas))


class Disputa(NamedTuple):
    folga: float
    vencida: Hipotese
    antes: Optional["Disputa"]


class Saida(NamedTuple):
    """Uma posição de onde o lance pode sair, e quanto custa supor isso."""

    posicao: Posicao
    custo: float
    nova: bool          # começa outra linha
    da_partida: bool

    def com(self, custo: float, da_partida: bool) -> "Saida":
        return self._replace(custo=custo, da_partida=da_partida)


class Busca:
    """Os passos do livro inteiro, na ordem. `estados` devolve um `Estado` por lance; `por_passo`,
    pelo índice do passo, também os `QUEBRADO`."""

    def __init__(self, pesos: Pesos = Pesos(), *, negrito: Optional[bool] = None):
        self.pesos = pesos
        #: Se o negrito marca a partida; None: `usa_o_negrito` diz.
        self._negrito = negrito
        self._posicoes: Dict[tuple, Posicao] = {}
        self._feixe = [Hipotese()]
        self._total = 0
        self._titulo = 0
        self._fen = ""
        #: A vez dita pelo número que acabou de passar, e se o lance pode seguir o anterior.
        self._vez: Optional[int] = None
        self._colado = False
        #: O passo de cada `Dito`: um lance, ou um token quebrado.
        self._passos: List[int] = []
        #: A vez do lance que viria a seguir na linha lida.
        self._seguinte: Optional[int] = None

    def estados(self, passos: Sequence[Passo]) -> List[Estado]:
        por_passo = self.por_passo(passos)
        return [por_passo[k] for k, passo in enumerate(passos) if passo.e_lance]

    def por_passo(self, passos: Sequence[Passo]) -> Dict[int, Estado]:
        if self._negrito is None:
            self._negrito = usa_o_negrito(passos)
        for k, passo in enumerate(passos):
            if passo.tipo == TITULO:
                self._no_titulo()
            elif passo.tipo == DIAGRAMA:
                self._no_diagrama(passo.fen)
            else:
                self._na_palavra(k, passo)
        return {k: e for k, e in zip(self._passos, self._concluir())
                if passos[k].e_lance or e.estado == QUEBRADO}

    # ------------------------------------------------------------ o que não é lance

    def _no_titulo(self) -> None:
        self._titulo += 1
        self._fen, self._vez, self._colado = "", None, False
        self._feixe = [h.com(agora=None, partida=None, abertas=()) for h in self._feixe]
        self._podar()

    def _no_diagrama(self, fen: str) -> None:
        """O diagrama confere a posição de quem a tem, e abre a dele para o número seguinte."""
        self._vez, self._colado, self._fen = None, False, fen
        if fen:
            self._feixe = [h if self._confere(h, fen) else
                           h.com(custo=h.custo + self.pesos.diagrama_diferente)
                           for h in self._feixe]

    @staticmethod
    def _confere(h: Hipotese, fen: str) -> bool:
        return any(p is not None and p.chave.split()[0] == fen for p in (h.agora, h.fim_da_partida))

    def _na_palavra(self, k: int, passo: Passo) -> None:
        token = passo.token
        abre, fecha = _parenteses(token)
        if abre:
            self._colado = False
            self._feixe = [h.com(abertas=h.abertas + (h.agora,) * abre) for h in self._feixe]
        dita = vez_do_numero(token)
        self._vez = self._vez if dita is None else dita
        if self._e_da_linha(passo):
            self._passos.append(k)
            self._no_lance(passo)
        elif token.classe == tk.PROSA:
            self._vez, self._colado = None, False
        for _ in range(fecha):
            self._feixe = [h.fora_do_parentese() for h in self._feixe]

    def _e_da_linha(self, passo: Passo) -> bool:
        """O lance, ou o quebrado que tem número ou vem colado a outro."""
        return passo.e_lance or bool(passo.quebrado and (self._vez is not None or self._colado))

    # ------------------------------------------------------------ o lance

    def _no_lance(self, passo: Passo) -> None:
        qual, self._vez = self._vez, None
        solto = qual is None and not self._colado
        do_diagrama = self._do_diagrama(qual, passo.token.san or passo.quebrado)
        comeca = self._contar(qual)
        if solto:                           # o lance no meio da prosa não é a linha
            self._feixe = [self._dizer(h, dl.SEM_POSICAO) for h in self._feixe]
        else:
            self._feixe = [nova for h in self._feixe
                           for nova in self._continuar(h, passo, qual, comeca, do_diagrama)]
        self._total += 1
        self._colado = not solto
        if qual is not None:
            self._fen = ""
        self._podar()

    def _contar(self, qual: Optional[int]) -> bool:
        """Se o número abre outra linha: a leitura que segue contada não paga de novo por perder."""
        comeca = qual is not None and qual != self._seguinte
        self._seguinte = (qual if qual is not None else self._seguinte or 0) + 1
        return comeca

    def _continuar(self, h: Hipotese, passo: Passo, qual: Optional[int], comeca: bool,
                   do_diagrama: Optional[Posicao]) -> Iterator[Hipotese]:
        """A hipótese sem dizer a posição do lance, e com ele jogado em cada uma."""
        if passo.quebrado:
            yield self._dizer(h, dl.SEM_POSICAO, custo=h.custo + self.pesos.prosa)
        else:
            yield self._perder(h, comeca)
        for saida in self._saidas(h, qual, passo.negrito, do_diagrama):
            yield from self._jogar(h, saida, passo)

    def _dizer(self, h: Hipotese, estado: str, posicao: Optional[Posicao] = None,
               sugestao: str = "", **mudancas) -> Hipotese:
        return h.com(dito=Dito(self._total, estado, posicao, sugestao, h.dito), **mudancas)

    def _perder(self, h: Hipotese, comeca: bool) -> Hipotese:
        nova = comeca or h.agora is not None
        custo = self.pesos.lance_perdido + (self.pesos.posicao_perdida if nova else 0)
        return self._dizer(h, dl.SEM_POSICAO, custo=h.custo + custo, agora=None)

    def _do_diagrama(self, qual: Optional[int], san: str) -> Optional[Posicao]:
        if not self._fen or qual is None:
            return None
        board = dl._do_diagrama(self._fen, (qual // 2, bool(qual % 2)))
        if board is None:
            return None
        lc._com_en_passant(board, san)
        return self._a_posicao(board)

    def _a_posicao(self, board: chess.Board) -> Posicao:
        # Sem o relógio dos 50 lances: a mesma posição por dois caminhos é uma só.
        chave = board._transposition_key(), board.fullmove_number
        if chave not in self._posicoes:
            self._posicoes[chave] = Posicao(board)
        return self._posicoes[chave]

    def _saidas(self, h: Hipotese, qual: Optional[int], negrito: bool,
                do_diagrama: Optional[Posicao]) -> List[Saida]:
        """De onde o lance pode sair, cada posição uma vez, pela explicação mais barata."""
        achadas: Dict[int, Saida] = {}
        for saida in self._possiveis(h, qual, do_diagrama):
            if self._negrito:
                custo = saida.custo
                if negrito and not saida.da_partida:
                    custo += self.pesos.negrito_fora_da_partida
                elif negrito:
                    custo = 0.0 if saida.posicao is h.fim_da_partida else custo
                saida = saida.com(custo, negrito)
            anterior = achadas.get(id(saida.posicao))
            if anterior is None or saida.custo < anterior.custo:
                achadas[id(saida.posicao)] = saida
        return list(achadas.values())

    def _possiveis(self, h: Hipotese, qual: Optional[int], do_diagrama: Optional[Posicao]
                   ) -> Iterator[Saida]:
        p, fim = self.pesos, h.fim_da_partida
        if h.agora is not None and (qual is None or h.agora.vez == qual):
            yield Saida(h.agora, 0.0, False, h.agora is fim)
        if qual is None:
            return
        if do_diagrama is not None:
            yield Saida(do_diagrama, p.do_diagrama, True, True)
        if h.partida is not None:
            posicao = h.partida.na_vez(qual)
            if posicao is not None:
                longe = 0.1 * min(fim.vez - qual, 10)
                yield Saida(posicao, p.da_partida + longe, True, posicao is fim)
        yield from self._das_variantes(h, qual)
        if qual == vez(1, False):
            yield Saida(self._a_posicao(chess.Board()), p.da_inicial, True, True)

    def _das_variantes(self, h: Hipotese, qual: int) -> Iterator[Saida]:
        p, v, k = self.pesos, h.variantes, 0
        while v is not None and k < VARIANTES and self._titulo - v.titulo <= 1:
            posicao = v.linha.na_vez(qual)
            if posicao is not None:
                custo = min(p.teto_da_variante, p.da_variante + p.por_variante * k)
                yield Saida(posicao, custo + p.outro_titulo * (self._titulo - v.titulo), True, False)
            v, k = v.antes, k + 1

    def _jogar(self, h: Hipotese, saida: Saida, passo: Passo) -> Iterator[Hipotese]:
        posicao, token = saida.posicao, passo.token
        if passo.quebrado:
            for depois, custo, san in self._parecidos(posicao, passo.quebrado,
                                                      self.pesos.custo_do_quebrado):
                yield from self._seguir(h, saida, depois, self.pesos.quebrado + custo, QUEBRADO, san)
            return
        jogados = self._jogados(posicao, token)
        for depois, custo in jogados:
            yield from self._seguir(h, saida, depois, custo, dl.LEGAL)
        if not jogados:
            for depois, custo, san in self._parecidos(posicao, token.san, 1.0):
                yield from self._seguir(h, saida, depois, self.pesos.letra_errada + custo,
                                        dl.ILEGAL, san)

    def _seguir(self, h: Hipotese, saida: Saida, depois: Posicao, custo: float, estado: str,
                sugestao: str = "") -> List[Hipotese]:
        if saida.nova or h.variantes is None:
            variantes = Variantes(Linha([saida.posicao], 1).com(depois), self._titulo, h.variantes)
        else:
            variantes = h.variantes.com(self._estender(h.variantes.linha, saida, depois))
        partida = h.partida
        if self._negrito and saida.da_partida:
            partida = (partida.com(depois) if saida.posicao is h.fim_da_partida
                       else Linha([saida.posicao], 1).com(depois))
        elif self._negrito and saida.posicao is h.fim_da_partida and saida.posicao is h.agora:
            # O lance da partida que a leitura não viu em negrito.
            custo_extra = self.pesos.partida_sem_negrito
            return [self._com_o_lance(h, saida, custo, estado, sugestao, depois, variantes, partida),
                    self._com_o_lance(h, saida, custo + custo_extra, estado, sugestao, depois,
                                      variantes, partida.com(depois))]
        return [self._com_o_lance(h, saida, custo, estado, sugestao, depois, variantes, partida)]

    @staticmethod
    def _estender(linha: Linha, saida: Saida, depois: Posicao) -> Linha:
        if linha.posicoes[linha.tamanho - 1] is saida.posicao:
            return linha.com(depois)
        return Linha([saida.posicao], 1).com(depois)

    def _com_o_lance(self, h, saida, custo, estado, sugestao, depois, variantes, partida) -> Hipotese:
        return self._dizer(h, estado, saida.posicao, sugestao,
                           custo=h.custo + saida.custo + custo, agora=depois,
                           variantes=variantes, partida=partida)

    # ------------------------------------------------------------ jogar numa posição

    def _jogados(self, posicao: Posicao, token: tk.Token) -> List[Tuple[Posicao, float]]:
        """(a posição seguinte, quanto a impressão desmente o lance); vazio se não se joga."""
        marca = lc._marca(token.xeque.translate(dl._XEQUE_MARCA))
        chave = token.san, marca
        if chave not in posicao.jogados:
            movimentos, custo = self._movimentos(posicao.board, token.san)
            posicao.jogados[chave] = [
                (depois, custo + self._desmentido(posicao.board, m, depois.board, token.san, marca))
                for m in movimentos for depois in [self._depois(posicao, m)]]
        return posicao.jogados[chave]

    def _movimentos(self, board: chess.Board, san: str) -> Tuple[List[chess.Move], float]:
        try:
            return [lc.jogada(board, san)], 0.0
        except chess.AmbiguousMoveError:
            peca = chess.PIECE_SYMBOLS.index(san[0].lower()) if san[0] in "KQRBN" else chess.PAWN
            return [m for m in board.legal_moves if board.piece_type_at(m.from_square) == peca
                    and chess.square_name(m.to_square) == san[-2:]], self.pesos.ambiguo
        except ValueError:
            return [], 0.0

    def _depois(self, posicao: Posicao, movimento: chess.Move) -> Posicao:
        board = posicao.board.copy(stack=False)
        board.push(movimento)
        return self._a_posicao(board)

    def _desmentido(self, antes: chess.Board, movimento: chess.Move, depois: chess.Board, san: str,
                    marca: str) -> float:
        p, captura, custo = self.pesos, antes.is_capture(movimento), 0.0
        if "x" in san and not captura:
            custo += p.x_sem_captura
        elif captura and "x" not in san:
            custo += p.captura_sem_x
        return custo + self._xeque_desmentido(depois, marca)

    def _xeque_desmentido(self, depois: chess.Board, marca: str) -> float:
        if marca and not depois.is_check() or "#" in marca and not depois.is_checkmate():
            return self.pesos.xeque_que_nao_e
        return self.pesos.xeque_calado if depois.is_check() and not marca else 0.0

    def _parecidos(self, posicao: Posicao, san: str, teto: float) -> List[Tuple[Posicao, float, str]]:
        """Os lances legais a uma letra do lido, com o custo de a leitura tê-la errado."""
        from core.estrutura.replay import melhor_lance_legal

        if san not in posicao.parecidos:
            melhor, empatados, custo = melhor_lance_legal(posicao.board, san, None,
                                                          desempate_por_prefixo=False)
            aceitos = empatados[:4] if melhor and custo <= teto else []
            posicao.parecidos[san] = [
                (self._depois(posicao, posicao.board.parse_san(s)), custo, s.rstrip("+#"))
                for s in aceitos]
        return posicao.parecidos[san]

    # ------------------------------------------------------------ o feixe e a folga

    def _podar(self) -> None:
        """Junta as hipóteses no mesmo lugar, guardando a disputa, e fica com as mais baratas."""
        melhores: Dict[tuple, Hipotese] = {}
        teto = min(h.custo for h in self._feixe) + self.pesos.corte
        for h in sorted((h for h in self._feixe if h.custo <= teto), key=lambda h: h.custo):
            lugar = h.lugar()
            vencedora = melhores.get(lugar)
            if vencedora is None:
                melhores[lugar] = h
            elif h.custo - vencedora.custo < self.pesos.maior_folga and h.dito is not vencedora.dito:
                disputa = Disputa(h.custo - vencedora.custo, h, vencedora.disputas)
                melhores[lugar] = vencedora.com(disputas=disputa)
        self._feixe = list(melhores.values())[:self.pesos.feixe]

    def _concluir(self) -> List[Estado]:
        melhor, *outras = sorted(self._feixe, key=lambda h: h.custo)
        ditos: List[Dito] = []
        dito = melhor.dito
        while dito is not None:
            ditos.append(dito)
            dito = dito.antes
        ditos.reverse()
        disputas = melhor.disputas
        for h in outras:
            disputas = Disputa(h.custo - melhor.custo, h, disputas)
        folgas = self._folgas(ditos, disputas)
        return [self._estado(d, folga) for d, folga in zip(ditos, folgas)]

    def _folgas(self, ditos: Sequence[Dito], disputas: Optional["Disputa"]) -> List[float]:
        """De cada lance, quanto custa a mais a hipótese mais barata que diz outra coisa dele: as
        que perderam para a escolhida, e as que perderam para essas."""
        folgas = [float("inf")] * len(ditos)
        vistas = set()
        a_ver = [(0.0, disputas)]
        while a_ver:
            base, disputa = a_ver.pop()
            while disputa is not None and id(disputa) not in vistas:
                vistas.add(id(disputa))
                folga = base + disputa.folga
                if folga < self.pesos.maior_folga:
                    self._discordar(ditos, folgas, disputa.vencida.dito, folga)
                    a_ver.append((folga, disputa.vencida.disputas))
                disputa = disputa.antes
        return folgas

    @staticmethod
    def _discordar(ditos: Sequence[Dito], folgas: List[float], outro: Optional[Dito], folga: float
                   ) -> None:
        while outro is not None and outro is not ditos[outro.indice]:
            nosso = ditos[outro.indice]
            if (outro.estado, _chave(outro)) != (nosso.estado, _chave(nosso)):
                folgas[outro.indice] = min(folga, folgas[outro.indice])
            outro = outro.antes

    def _estado(self, dito: Dito, folga: float) -> Estado:
        pedida = self.pesos.folga if dito.estado == dl.LEGAL else self.pesos.folga_do_ilegal
        if dito.estado == dl.SEM_POSICAO or folga < pedida:
            return Estado(dl.SEM_POSICAO)
        return Estado(dito.estado, dito.posicao.chave, dito.sugestao, dito.posicao.board.fen())


def _chave(dito: Dito) -> str:
    return dito.posicao.chave if dito.posicao is not None else ""


def _parenteses(token: tk.Token) -> Tuple[int, int]:
    return sum(c in "([{" for c in token.abre), sum(c in ")]}" for c in token.fecha)


def usa_o_negrito(passos: Sequence[Passo]) -> bool:
    """Se o negrito separa a partida das variantes: parte dos lances o tem, e não quase todos."""
    lances = [p.negrito for p in passos if p.e_lance]
    menor, maior = NEGRITO_DA_PARTIDA
    return bool(lances) and menor <= sum(lances) / len(lances) <= maior


def _limites(total: int, titulos: Sequence[int], partes: int) -> List[int]:
    """O começo de cada parte: o título mais perto de cada divisão igual."""
    if not titulos:
        return [0]
    alvos = [total * n // partes for n in range(1, partes)]
    return sorted({0, *(min(titulos, key=lambda k: abs(k - a)) for a in alvos)})


def cortes(passos: Sequence[Passo], partes: int) -> List[Tuple[int, int, int]]:
    """(começo, primeiro lance que vale, fim) de cada parte do livro, cortada num título. A parte
    começa dois títulos antes: a busca não olha mais longe que isso (`_das_variantes`)."""
    titulos = [k for k, p in enumerate(passos) if p.tipo == TITULO]
    limites = _limites(len(passos), titulos, partes)
    saida = []
    for inicio, fim in zip(limites, limites[1:] + [len(passos)]):
        antes = [k for k in titulos if k < inicio][-2:]
        saida.append((antes[0] if antes else 0, inicio, fim))
    return saida


def _uma_parte(passos: Sequence[Passo], pesos: Pesos, negrito: bool) -> Dict[int, Estado]:
    return Busca(pesos, negrito=negrito).por_passo(passos)


def em_partes(passos: Sequence[Passo], processos: Executor, partes: int, pesos: Pesos = Pesos()
              ) -> Dict[int, Estado]:
    """`Busca().por_passo(passos)` com o livro dividido entre os processos. Perto dos cortes pode mudar
    um lance ou outro: no Aagaard inteiro, 2 de 41.226."""
    negrito = usa_o_negrito(passos)
    pedidos = [(a, inicio, processos.submit(_uma_parte, passos[a:fim], pesos, negrito))
               for a, inicio, fim in cortes(passos, partes)]
    return {a + k: estado for a, inicio, pedido in pedidos
            for k, estado in pedido.result().items() if a + k >= inicio}
