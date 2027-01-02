"""O lance quebrado que se corrige sozinho (plano dos lances, etapa 5). Sem Qt.

A legalidade nunca troca um lance sozinha (SPEC da página perfeita, §2): o livro pode ter erro de
impressão, e a busca pode estar noutra posição. Uma correção só sai com tudo isto de acordo:

- **A forma:** o token nem lance é (`Exg4`, `o—o`). O lance de forma válida nunca muda (CA-L4.2).
- **A legalidade:** o lance certo é legal ali e difere do lido em **uma** letra, no máximo.
- **A continuação:** todos os lances seguintes que o texto traz se jogam depois dele, e há algum.
- **A imagem:** a rede, vendo o glifo, admite a letra nova. Se mais de um lance passa pelas outras
  três, ela tem de ter certeza de um. O glifo colado (`Ex`, que é um "hx") é cortado pela tinta, e
  ela responde por cada letra.

A troca é glifo por glifo: nenhum nasce, some, se junta ou se divide.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import groupby
from typing import Collection, List, Mapping, Optional, Sequence, Tuple

import chess

from abbychess import sugestao_de_lances as sg

#: A probabilidade a partir da qual a rede admite a letra, a que desempata entre dois lances, e
#: quantos lances seguintes a linha precisa ter.
CHANCE, CERTEZA, SEGUINTES = 1e-4, 0.9, 1
_TRACOS = "-‐‑–—−"


@dataclass(frozen=True)
class Correcao:
    """Um lance quebrado e o que o conserta: `trocas` é (gid, o lido, o certo) de cada glifo."""

    pagina: int
    #: Os gids da palavra inteira.
    gids: Tuple[int, ...]
    #: O lance em SAN inglês.
    san: str
    trocas: Tuple[Tuple[int, str, str], ...]
    #: A palavra como estava, e como fica.
    lido: str
    certo: str


def candidatos(caso: sg.Caso) -> List[str]:
    """Os lances legais a uma letra do quebrado, no mesmo comprimento, depois dos quais todos os
    lances seguintes se jogam; vazio se nada vem depois."""
    lido = caso.lido
    if not caso.passo.quebrado or len(caso.seguintes) < SEGUINTES:
        return []
    board, achados = chess.Board(caso.fen), []
    for movimento in board.legal_moves:
        san = board.san(movimento).rstrip("+#")
        if len(san) == len(lido) and sum(a != b for a, b in zip(lido, san)) <= 1:
            depois = board.copy(stack=False)
            depois.push(movimento)
            if sg.quantos_se_jogam(depois, caso.seguintes) == len(caso.seguintes):
                achados.append(san)
    return achados


def escolher(caso: sg.Caso, sans: Sequence[str], vistas: sg.Alternativas) -> str:
    """O candidato que a imagem confirma; vazio se nenhum, ou se ela não decide."""
    minimo = CHANCE if len(sans) == 1 else CERTEZA
    aceitos = admitidos(caso.lido, sans, vistas, minimo)
    return aceitos[0] if len(aceitos) == 1 else ""


def admitidos(lido: str, sans: Sequence[str], vistas: sg.Alternativas, minimo: float = CHANCE) -> List[str]:
    """Os lances cujas letras diferentes das lidas a rede também vê, com `minimo` ou mais."""
    return [san for san in sans
            if all(vista.get(certa, 0.0) >= minimo
                   for lida, certa, vista in zip(lido, san, vistas) if lida != certa)]


def glifos_do_lance(caso: sg.Caso, chars: Mapping[int, str]) -> List[Tuple[int, str]]:
    """(gid, o lido) de cada glifo do lance; vazio se um deles não é da página (o virtual), ou se as
    letras não são as do lance."""
    saida = []
    for gid, letras in groupby(caso.gids_do_lance):
        char = chars.get(gid, "")
        if len(char) != len(list(letras)):
            return []
        saida.append((gid, char))
    return saida if sum(len(c) for _, c in saida) == len(caso.lido) else []


def corrigir(caso: sg.Caso, sans: Sequence[str], impressao: sg.Impressao, chars: Mapping[int, str],
             vistas: Mapping[int, sg.Alternativas], decididos: Collection[int] = ()
             ) -> Optional[Correcao]:
    """A correção do caso, com as letras do livro. `sans` são os `candidatos`, e `vistas`, o que a rede
    vê em cada letra de cada glifo, em letras inglesas. None se a prova não fecha, se nada muda, ou se
    mudaria um dos `decididos` por alguém."""
    glifos = glifos_do_lance(caso, chars)
    letras = [v for gid, _ in glifos for v in vistas.get(gid, ())]
    if len(letras) != len(caso.lido):
        return None
    san = escolher(caso, sans, letras)
    trocas = _trocas(glifos, impressao.do_lance(san)) if san else ()
    if not trocas or any(gid in decididos for gid, _, _ in trocas):
        return None
    passo = caso.passo
    return Correcao(passo.pagina, passo.gids, san, trocas, passo.token.texto,
                    _como_fica(passo.token.texto, glifos, trocas))


def _como_fica(texto: str, glifos: Sequence[Tuple[int, str]], trocas) -> str:
    """A palavra com o lance corrigido dentro."""
    novos = {gid: novo for gid, _, novo in trocas}
    certo = "".join(novos.get(gid, lido) for gid, lido in glifos)
    return texto.replace("".join(lido for _, lido in glifos), certo, 1)


def _trocas(glifos: Sequence[Tuple[int, str]], impresso: str) -> Tuple[Tuple[int, str, str], ...]:
    """O que muda em cada glifo para o lance ficar como `impresso`; vazio se não é letra por letra.
    O traço do roque fica como está."""
    if sum(len(lido) for _, lido in glifos) != len(impresso):
        return ()
    trocas, i = [], 0
    for gid, lido in glifos:
        novo = impresso[i:i + len(lido)]
        i += len(lido)
        if lido != novo and not (lido in _TRACOS and novo in _TRACOS):
            trocas.append((gid, lido, novo))
    return tuple(trocas)
