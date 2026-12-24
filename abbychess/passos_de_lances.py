"""Os passos de um livro, para achar a posição de cada lance: o que a leitura encontra, na ordem
(título, diagrama, palavra). Quem anda por eles é `busca_de_lances.Busca`. Sem Qt."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Collection, List, Optional, Sequence, Tuple

import chess

from abbychess import diagramas as dg
from abbychess import lances as lc
from abbychess import texto as tx
from abbychess import tokens as tk

TITULO, DIAGRAMA, PALAVRA = "titulo", "diagrama", "palavra"
#: O token que devia ser um lance e perdeu a forma: `12.Exg6`, `15.0:0` (`lance_quebrado`).
QUEBRADO = "quebrado"
_NOVIDADE = re.compile(r"(?<=[1-8!?‼⁇⁈⁉+#†‡])N(?=[.,;:)\]]*$)")
#: O número que perdeu o ponto: `79♗d7`, `85g5+`, `24:g3`.
_SEM_PONTO = re.compile(r"^([(\[]?[1-9]\d{0,2})[:'’]?(?=[♔-♞KQRBNa-h])")
#: Um lance quebrado: até quantas letras, a palavra que ele não é, e a casa que o sem número pede.
MAIOR_LANCE = 7
_PALAVRA = re.compile(r"[^\W\d_]{4}")
_CASA = re.compile(r"(?=.{3}).*(?:[a-h][0-9]|[1-8]$)")


@dataclass(frozen=True)
class Passo:
    """O que a leitura encontra, na ordem: um título, um diagrama (com o FEN) ou uma palavra."""

    tipo: str
    pagina: int
    token: Optional[tk.Token] = None
    gids: Tuple[int, ...] = ()
    fen: str = ""
    #: Se a maior parte da palavra está em negrito.
    negrito: bool = False
    #: As letras do lance que a leitura quebrou (`lance_quebrado`); vazio nos outros.
    quebrado: str = ""
    #: O número perdeu o ponto na leitura (`79♗d7`); o `token` o tem de volta.
    sem_ponto: bool = False
    #: O `id` do diagrama na página; vazio nos outros.
    diagrama: str = ""

    @property
    def e_lance(self) -> bool:
        return self.token is not None and self.token.classe == tk.LANCE


@dataclass(frozen=True)
class Estado:
    """O que a busca diz de um lance: `dl.LEGAL`, `dl.ILEGAL`, `dl.SEM_POSICAO` ou
    `QUEBRADO`, o token sem forma de lance no lugar de um."""

    estado: str
    #: A posição de antes do lance legal (`chave_da_posicao`); vazia nos outros.
    posicao: str = ""
    #: O lance legal mais parecido com o ilegal, em SAN inglês; vazio sem um.
    sugestao: str = ""
    #: A posição inteira (FEN) de antes do lance; vazia no que não tem posição.
    fen: str = field(default="", compare=False)


def chave_da_posicao(board: chess.Board) -> str:
    """As peças e o lado: o que decide se duas posições são a mesma, sem o roque nem o número."""
    return f"{board.board_fen()} {'w' if board.turn else 'b'}"


def classificar(texto: str, chave: str) -> tk.Token:
    """O token da palavra. Não escondem o lance o "N" de novidade colado a ele ("18.♗c4!!N") nem o
    ponto que a leitura perdeu depois do número ("79♗d7")."""
    token = tk.classificar_token(texto, chave)
    if token.classe != tk.PROSA:
        return token
    for remendado in (_NOVIDADE.sub("", texto), _SEM_PONTO.sub(r"\1.", texto)):
        if remendado != texto:
            outro = tk.classificar_token(remendado, chave)
            if outro.classe == tk.LANCE:
                return outro
    return token


def e_lance_estragado(token: tk.Token, chave: str) -> bool:
    """Se a palavra é um lance **numerado** que a leitura estragou (`27.Exg6?`, `37♗xc6!`): sozinho
    na linha, ele a põe na fila Lances. A avaliação (`0.65`) não é."""
    if token.classe != tk.PROSA:
        return False
    outro = classificar(token.texto, chave)
    return outro.classe == tk.LANCE or bool(
        outro.numero and re.search(r"[a-hKQRBNx]|^O-O", lance_quebrado(outro, chave)))


def passos_da_pagina(indice: int, documento, diagramas: Sequence, chave: str,
                     negritos: Collection[int] = frozenset()) -> List[Passo]:
    """Os passos da página; `negritos`, os gids dos glifos em negrito."""
    normal, tabela = tx.normalizador(tx.IMPRESSO), lc.tabela_das_letras(chave)
    fens = {d.id: d.fen.split()[0] for d in dg.com_ids(list(diagramas)) if d.lido and d.fen}

    def do_texto(bloco) -> List[Passo]:
        impressas = (lc.palavra_impressa(p, documento, normal)
                     for linha in bloco.linhas for p in linha.palavras)
        return [da_palavra(indice, texto, tuple(gids), chave, negritos)
                for texto, gids in lc.juntar_palavras(impressas, tabela)]

    saida: List[Passo] = []
    for bloco in documento.blocos:
        if bloco.diagrama_id is not None:
            saida.append(Passo(DIAGRAMA, indice, fen=fens.get(bloco.diagrama_id, ""),
                               diagrama=bloco.diagrama_id))
        elif bloco.funcao in lc.FIM_DO_TEXTO:
            saida.append(Passo(TITULO, indice))
        elif bloco.funcao not in lc.FORA_DO_TEXTO:
            saida += do_texto(bloco)
    return saida


def da_palavra(indice: int, texto: str, gids: Tuple[int, ...], chave: str,
               negritos: Collection[int]) -> Passo:
    token = classificar(texto, chave)
    return Passo(PALAVRA, indice, token, gids, quebrado=lance_quebrado(token, chave),
                 negrito=2 * sum(g in negritos for g in gids) > len(gids),
                 sem_ponto=token.texto != texto and _SEM_PONTO.match(texto) is not None)


def lance_quebrado(token: tk.Token, chave: str) -> str:
    """As letras de um lance que perdeu a forma, em inglês e sem os sinais ("12.Exg6" -> "Exg6",
    "15.0:0" -> "O-O"); vazio se o token é prosa ou outra coisa. Só diz que **pode** ser um lance:
    quem decide é a posição."""
    if token.classe != tk.PROSA or not token.nucleo:
        return ""
    letras = lc.tabela_das_letras(chave)
    cru = "".join(letras.get(c, c) for c in token.nucleo).rstrip("!?‼⁇⁈⁉+#†‡'’")
    if not 2 <= len(cru) <= MAIOR_LANCE or _PALAVRA.search(cru):
        return ""
    if cru[0] in "0oO":
        return re.sub("[:.–—−=~]", "-", re.sub("[0oQ]", "O", cru))
    return re.sub("[:×]", "x", cru) if token.numero or _CASA.match(cru) else ""
