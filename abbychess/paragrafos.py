"""Onde começa cada parágrafo da página, pela forma das linhas impressas: o recuo da primeira
linha, a linha curta de cima e a linha principal dos lances (em tabela recuada ou em negrito).
É o que o vão entre linhas não diz (`montagem._abre_paragrafo`): o livro que separa os
parágrafos só pelo recuo saía com eles emendados.

É só geometria e a cara de lance do texto, sem Qt. Quem chama é a montagem da exportação, e por
ela a Edição de Texto.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cached_property
from statistics import median
from typing import Hashable, List, Sequence, Tuple

from core.box_model import BoxEntry

from abbychess.blocos_de_texto import largura_da_primeira_palavra
from abbychess.escrita import e_russa

Caixa = Tuple[int, int, int, int]

#: O recuo da primeira linha, em alturas de letra: menos que isto é a margem tremida do scan;
#: mais, é texto centrado ou outra coluna.
MENOR_RECUO, MAIOR_RECUO = 0.6, 6.0
#: O desvio, em alturas, com que duas linhas ainda começam (ou acabam) na mesma margem.
MESMA_MARGEM = 0.4
#: A linha cujo pé desce além do topo da seguinte mais que isto (em alturas) tem uma capitular:
#: o que vem ao lado dela não está recuado.
PE_DE_CAPITULAR = 0.6
#: A tabela de lances (Botvinnik, *Best Games*: "55   ♕f6     ♕d5"): o recuo dela em alturas, ou o
#: vão entre as colunas dela, e quantas palavras tem fora as reticências (número e dois lances,
#: mais uma que a leitura partiu).
RECUO_DA_TABELA, VAO_DA_TABELA, PALAVRAS_DA_TABELA = 3.0, 1.5, 4
#: A linha principal em negrito: quanto dela o está, e quanto a de texto comum pode estar.
EM_NEGRITO, SEM_NEGRITO = 0.7, 0.2
#: O resto da mesma linha impressa fica a no máximo isto à direita, em alturas.
VAO_NA_LINHA = 2.0
#: O que, no fim da linha, diz que a palavra segue na de baixo.
HIFENS = ("-", "\u00ad", "\u2010")
#: Nenhum parágrafo começa por estes: a linha é o resto de outra, que a leitura partiu.
NAO_COMECAM = (".", ",", ";", ":", ")", "]", "!", "?")
#: Com um destes no fim da linha de cima, a minúscula na de baixo pode abrir parágrafo.
ACABAM_A_FRASE = (".", "!", "?", ":", ";", ")", "]", "+", "#", "=")
#: As funções de área em que a forma manda: o título, a legenda e as margens são centrados ou
#: de uma linha só.
FUNCOES = ("texto", "nota")

_RETICENCIAS = re.compile(r"[.…]+$")
_NUMERO = re.compile(r"\d{1,3}[.…]*(?=$|\D)")
#: O lance de peão no começo da linha: a minúscula dele não é a de uma frase que segue.
_LANCE_DE_PEAO = re.compile(r"[a-h](x[a-h])?[1-8]")
_LANCE = re.compile(r"[\d♔-♟]|^[0oO][-–—][0oO]")


@dataclass(frozen=True)
class LinhaImpressa:
    """Uma linha do livro: os glifos dela, o texto, o grupo (a coluna, a função e a área), fora
    do qual ela não se compara com as vizinhas, e quanto dela está em negrito (de 0 a 1)."""

    boxes: Tuple[BoxEntry, ...]
    texto: str
    grupo: Hashable = None
    negrito: float = 0.0

    @cached_property
    def x1(self) -> int:
        return min(b.x1 for b in self.boxes)

    @cached_property
    def x2(self) -> int:
        return max(b.x2 for b in self.boxes)

    @cached_property
    def topo(self) -> int:
        return min(b.y1 for b in self.boxes)

    @cached_property
    def pe(self) -> int:
        return max(b.y2 for b in self.boxes)

    @cached_property
    def maior_vao(self) -> int:
        """O maior branco entre dois glifos vizinhos."""
        ordem = sorted(self.boxes, key=lambda b: b.x1)
        return max((b.x1 - a.x2 for a, b in zip(ordem, ordem[1:])), default=0)

    @cached_property
    def so_de_lances(self) -> bool:
        """O número do lance (ou a figurina, se ele se perdeu) e só lances e reticências."""
        palavras = [p for p in self.texto.split() if not _RETICENCIAS.match(p)]
        return (bool(palavras) and all(_LANCE.search(p) for p in palavras)
                and bool(_NUMERO.match(palavras[0]) or palavras[0][0] in "♔♕♖♗♘♙♚♛♜♝♞♟"))

    @property
    def palavras(self) -> int:
        return sum(1 for p in self.texto.split() if not _RETICENCIAS.match(p))


@dataclass(frozen=True)
class _Coluna:
    """As linhas `[inicio, fim)` de um grupo e as margens do texto dele."""

    inicio: int
    fim: int
    esquerda: int
    direita: int


class Pagina:
    """As linhas da página, na ordem de leitura, com o que se mede uma vez."""

    def __init__(self, linhas: Sequence[LinhaImpressa], tabuleiros: Sequence[Caixa] = ()):
        self.linhas = list(linhas)
        self.tabuleiros = tabuleiros
        self.altura = median([b.y2 - b.y1 for ln in self.linhas for b in ln.boxes] or [1]) or 1
        self.colunas = [self._coluna(a, z) for a, z in _grupos(self.linhas)]
        self.coluna_de = {k: c for c in self.colunas for k in range(c.inicio, c.fim)}
        self.tabela = [self._da_tabela(k) for k in range(len(self.linhas))]

    def _coluna(self, inicio: int, fim: int) -> _Coluna:
        dela = self.linhas[inicio:fim]
        folga = MESMA_MARGEM * self.altura
        return _Coluna(inicio, fim, -_margem([-ln.x1 for ln in dela], folga),
                       _margem([ln.x2 for ln in dela], folga))

    def _da_tabela(self, k: int) -> bool:
        """A linha é uma fila da tabela dos lances principais: só lances, poucos, e muito
        recuada ou com o branco entre a coluna das brancas e a das pretas. A que chega à margem
        direita, ou tem parêntese, é a variante justificada, de brancos largos também."""
        linha, coluna = self.linhas[k], self.coluna_de[k]
        if not linha.so_de_lances or linha.palavras > PALAVRAS_DA_TABELA or "(" in linha.texto:
            return False
        if linha.x1 - coluna.esquerda >= RECUO_DA_TABELA * self.altura:
            return True
        return (linha.maior_vao >= VAO_DA_TABELA * self.altura
                and coluna.direita - linha.x2 > self.altura)

    # ------------------------------------------------------------ começar

    def comeca(self, k: int) -> bool:
        """A linha `k` começa parágrafo pela forma. A primeira do grupo, não: quem monta já abre
        parágrafo quando o grupo muda."""
        if k == self.coluna_de[k].inicio:
            return False
        if self.tabela[k] or self.tabela[k - 1]:
            # As filas seguidas da tabela são uma linha principal só; o comentário é outro.
            return self.tabela[k] != self.tabela[k - 1]
        de_cima, linha = self.linhas[k - 1], self.linhas[k]
        if _muda_o_negrito(de_cima, linha):
            return True
        if _segue_a_frase(de_cima.texto, linha.texto):
            return False
        return self._acabou_antes(k - 1, linha) or self._recuada(k)

    def _acabou_antes(self, k: int, seguinte: LinhaImpressa) -> bool:
        """A primeira palavra da `seguinte` caberia no fim da linha `k`: quem compõe o texto só a
        passaria para baixo para abrir parágrafo. O fim é a margem, ou o tabuleiro à direita."""
        linha = self.linhas[k]
        borda = min([self.coluna_de[k].direita]
                    + [t[0] for t in self.tabuleiros
                       if t[0] >= linha.x2 and t[1] < linha.pe and linha.topo < t[3]])
        return borda - linha.x2 > largura_da_primeira_palavra(seguinte.boxes)

    def _recuada(self, k: int) -> bool:
        """A linha entra em relação à de cima, e a de baixo volta à margem. A de baixo que
        continua recuada é o texto que contorna uma figura, a citação ou o item de lista, não um
        parágrafo; a última do grupo, e a que vem antes da tabela de lances, não têm quem o diga,
        e o recuo basta."""
        de_cima, linha = self.linhas[k - 1], self.linhas[k]
        menor = MENOR_RECUO * self.altura
        if not menor <= linha.x1 - de_cima.x1 <= MAIOR_RECUO * self.altura:
            return False
        if de_cima.pe - linha.topo > PE_DE_CAPITULAR * self.altura:
            return False
        sem_seguinte = k + 1 == self.coluna_de[k].fim or self.tabela[k + 1]
        return sem_seguinte or linha.x1 - self.linhas[k + 1].x1 >= menor

    # ------------------------------------------------------------ continuar

    def continua(self, k: int) -> bool:
        """A linha `k` é do parágrafo de cima, embora o vão, a altura ou a coluna digam que não:
        o resto da mesma linha impressa, ou o parágrafo que passou para a coluna seguinte."""
        if k == 0:
            return False
        return self._na_mesma_linha(self.linhas[k - 1], self.linhas[k]) or self._da_outra_coluna(k)

    def _na_mesma_linha(self, a: LinhaImpressa, b: LinhaImpressa) -> bool:
        """`b` está logo à direita de `a`, na altura dela: a leitura partiu a linha ("-h4 would /
        .give", Botvinnik, p. 100), ou pôs a aspa que a abre numa linha própria (Aagaard, p. 28)."""
        vao = b.x1 - a.x2
        if a.grupo != b.grupo or not -MESMA_MARGEM * self.altura <= vao <= VAO_NA_LINHA * self.altura:
            return False
        so_pontuacao = len(a.texto) <= 2 and not any(c.isalnum() for c in a.texto)
        return (abs(a.topo - b.topo) <= MESMA_MARGEM * self.altura
                or (so_pontuacao and b.topo <= (a.topo + a.pe) / 2 <= b.pe))

    def _da_outra_coluna(self, k: int) -> bool:
        """A primeira linha da coluna continua o parágrafo do pé da coluna de antes: ele não
        acabou na última linha, e ela começa na margem. A frase aberta (sem ponto, ou com a
        minúscula depois) basta; a fechada só emenda no livro que recua os parágrafos."""
        if not self._coluna_seguinte(k) or self.tabela[k] or self.tabela[k - 1]:
            return False
        de_cima, linha = self.linhas[k - 1], self.linhas[k]
        if _muda_o_negrito(de_cima, linha) or self._acabou_antes(k - 1, linha):
            return False
        if linha.x1 - self.coluna_de[k].esquerda >= MENOR_RECUO * self.altura:
            return False
        return (linha.texto[:1].islower() or not de_cima.texto.rstrip().endswith(ACABAM_A_FRASE)
                or self.recua_os_paragrafos)

    def _coluna_seguinte(self, k: int) -> bool:
        """A linha abre a coluna logo à direita da de cima, na mesma faixa da página, com texto
        da mesma função e da mesma área dos dois lados, e cada coluna com linhas que bastem para
        ter margem."""
        coluna, antes = self.coluna_de[k], self.coluna_de[k - 1]
        if k != coluna.inicio or min(coluna.fim - coluna.inicio, antes.fim - antes.inicio) < 3:
            return False
        a, b = self.linhas[k - 1].grupo, self.linhas[k].grupo
        return a[1:] == b[1:] and a[0][0] == b[0][0] and a[0][1] + 1 == b[0][1]

    @cached_property
    def recua_os_paragrafos(self) -> bool:
        """O livro marca o parágrafo com recuo: ao menos duas linhas da página entram em relação
        à margem da coluna, com a de baixo de volta a ela. É pela margem, e não pela linha de
        cima, que pode ser a tabela dos lances, mais recuada ainda."""
        menor, maior = MENOR_RECUO * self.altura, MAIOR_RECUO * self.altura
        return sum(1 for c in self.colunas for k in range(c.inicio, c.fim - 1)
                   if not self.tabela[k] and menor <= self.linhas[k].x1 - c.esquerda <= maior
                   and abs(self.linhas[k + 1].x1 - c.esquerda) < menor) >= 2


def comecos(linhas: Sequence[LinhaImpressa], tabuleiros: Sequence[Caixa] = ()) -> List[bool]:
    """Se cada linha, na ordem de leitura, começa um parágrafo pela forma (`Pagina.comeca`)."""
    pagina = Pagina(linhas, tabuleiros)
    return [pagina.comeca(k) for k in range(len(linhas))]


def marcar(linhas: Sequence, boxes: Sequence[BoxEntry], tabuleiros: Sequence[Caixa]) -> None:
    """Nas linhas da montagem (`montagem._Linha`), `paragrafo` nas que começam parágrafo pela
    forma e `continua` nas que são do parágrafo de cima; o que o Documento pediu fica."""
    pagina = Pagina([LinhaImpressa(tuple(boxes[i] for i in ln.indices), ln.texto,
                                   (ln.trecho, ln.funcao, ln.ordem), _parte_em_negrito(ln))
                     for ln in linhas], tabuleiros)
    for k, linha in enumerate(linhas):
        if linha.funcao in FUNCOES and not linha.paragrafo:
            linha.continua = pagina.continua(k)
            linha.paragrafo = not linha.continua and pagina.comeca(k)


def e_hifen_de_quebra(antes: str, depois: str) -> bool:
    """O hífen no fim de `antes` só parte a palavra: há duas letras ou mais antes dele e uma
    minúscula em `depois`. Uma letra só é a coluna do peão ("the f-/pawn"): o hífen fica. Nos
    livros russos o hífen do fim da linha é lido como travessão ("чер—/ные"), e o travessão
    deles tem sempre um espaço antes."""
    hifen = antes.endswith("-") or antes.endswith(("–", "—")) and e_russa(antes[-2:-1])
    return hifen and antes[-3:-1].isalpha() and len(antes) > 2 and depois[:1].islower()


def _parte_em_negrito(linha) -> float:
    return sum(fim - inicio for inicio, fim in linha.negrito) / max(1, len(linha.texto))


def _grupos(linhas: Sequence[LinhaImpressa]) -> List[Tuple[int, int]]:
    """Os trechos `[início, fim)` de linhas seguidas do mesmo grupo."""
    if not linhas:
        return []
    cortes = [k for k in range(1, len(linhas)) if linhas[k].grupo != linhas[k - 1].grupo]
    return list(zip([0] + cortes, cortes + [len(linhas)]))


def _margem(fins: Sequence[int], folga: float) -> int:
    """O fim mais à direita em que ao menos duas linhas concordam (uma só pode ter um risco ou o
    número da página colado); sem duas, o da mais comprida."""
    ordem = sorted(fins, reverse=True)
    return next((a for a, b in zip(ordem, ordem[1:]) if a - b <= folga), ordem[0])


def _muda_o_negrito(de_cima: LinhaImpressa, linha: LinhaImpressa) -> bool:
    """De uma linha principal em negrito para o texto comum, ou o contrário: o livro que não
    recua nem espaça ainda separa as duas pelo negrito."""
    return ((de_cima.so_de_lances and de_cima.negrito >= EM_NEGRITO
             and linha.negrito <= SEM_NEGRITO)
            or (linha.so_de_lances and linha.negrito >= EM_NEGRITO
                and de_cima.negrito <= SEM_NEGRITO))


def _segue_a_frase(de_cima: str, linha: str) -> bool:
    """Pelo texto, a linha não começa parágrafo: a palavra partida no hífen, a pontuação solta,
    ou a minúscula depois de uma frase que não acabou (o título centrado em duas linhas)."""
    de_cima, linha = de_cima.rstrip(), linha.lstrip()
    if de_cima.endswith(HIFENS):
        return True
    if linha.startswith(NAO_COMECAM) and not linha.startswith("..."):
        return True
    return (linha[:1].islower() and not _LANCE_DE_PEAO.match(linha)
            and not de_cima.endswith(ACABAM_A_FRASE))
