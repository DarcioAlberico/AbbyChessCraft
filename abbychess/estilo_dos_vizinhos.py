"""O estilo (negrito, itálico, sublinhado) da letra que a correção pôs na página (§6.3, §9.3).

A letra digitada que não tem box (o glifo virtual) não tem estilo próprio: ela tem o dos
vizinhos, tirado na hora de mostrar e de exportar. Assim o negrito não se perde quando se
corrige uma palavra, vale também nas páginas já gravadas, e o Ctrl+B na palavra leva a letra
junto. Módulo folha: sem Qt e sem a página.
"""

from __future__ import annotations

import unicodedata
from itertools import chain
from typing import AbstractSet, Callable, Dict, Iterable, List, Optional, Sequence, Tuple


def _e_pontuacao(texto: str) -> bool:
    return bool(texto) and unicodedata.category(texto[-1]).startswith("P")


def _primeiro(valores: Iterable):
    """O primeiro valor que não é `None`; sem ele, `None`."""
    return next((v for v in valores if v is not None), None)


def na_palavra(valores: Sequence, letras: Sequence[str]) -> List:
    """Os `valores` de cada glifo da palavra, com os `None` (os virtuais) preenchidos pelo
    vizinho: o de antes; o de depois, se antes não há glifo ou se é pontuação ("1." e "e4"
    colados: a letra que falta depois do ponto é do lance). A palavra só de `None` fica."""
    return [_do_vizinho(valores, letras, k) if valor is None else valor
            for k, valor in enumerate(valores)]


def _do_vizinho(valores: Sequence, letras: Sequence[str], k: int):
    antes = _primeiro(i for i in range(k - 1, -1, -1) if valores[i] is not None)
    depois = _primeiro(valores[k + 1:])
    if antes is None or (depois is not None and _e_pontuacao(letras[antes])):
        return depois
    return valores[antes]


def na_linha(palavras: Sequence[Sequence]) -> List[List]:
    """As palavras (já por `na_palavra`, nenhuma vazia) com as só de `None` preenchidas: o
    valor das duas vizinhas, se é o mesmo, ou o da única que há; entre duas diferentes,
    `None`."""
    return [[_das_vizinhas(palavras, k)] * len(p) if p[0] is None else list(p)
            for k, p in enumerate(palavras)]


def _das_vizinhas(palavras: Sequence[Sequence], k: int):
    antes = _primeiro(p[-1] for p in reversed(palavras[:k]))
    depois = _primeiro(p[0] for p in palavras[k + 1:])
    if antes is None or depois is None:
        return depois if antes is None else antes
    return antes if antes == depois else None


def dos_virtuais(linhas: Iterable[Sequence[Sequence[int]]], estilos: Dict[int, object],
                 chars: Dict[int, str]) -> Dict[int, object]:
    """gid -> o estilo de cada virtual das `linhas` (as palavras delas, em gids): os que não
    estão em `estilos`. O virtual sem vizinho que o diga fica fora."""
    saida: Dict[int, object] = {}
    for linha in linhas:
        faltam = set(chain.from_iterable(linha)).difference(estilos)
        if faltam:
            da_linha = _estilos_da_linha([p for p in linha if p], estilos, chars)
            saida.update((g, da_linha[g]) for g in faltam if da_linha[g] is not None)
    return saida


def _estilos_da_linha(linha: Sequence[Sequence[int]], estilos, chars) -> Dict[int, object]:
    valores = na_linha([na_palavra([estilos.get(g) for g in p], [chars.get(g, "") for g in p])
                        for p in linha])
    return dict(zip(chain.from_iterable(linha), chain.from_iterable(valores)))


def trechos_do_estilo(palavras_da_linha, ids: Dict[int, int], marcados: AbstractSet[int],
                      estrutura, letra: Callable[[object], str]) -> List[Tuple[int, int]]:
    """Os trechos `(início, fim)` da linha exportada com o estilo, glifo a glifo, e a letra
    digitada como os vizinhos. `palavras_da_linha`: o texto de cada palavra e os índices dos
    boxes dela; `ids`, o `id()` do box de cada índice; `marcados`, os que têm o estilo; `letra`,
    o texto de um box (pelo índice) ou de um virtual (pelo caractere)."""
    palavras = [_glifos_da_palavra(texto, grupo, ids, marcados, estrutura, letra)
                for texto, grupo in palavras_da_linha if texto]
    marcas = na_linha([na_palavra([m for _t, m in p], [t for t, _m in p]) for p in palavras])
    saida, posicao = [], 0
    for palavra, da_palavra in zip(palavras, marcas):
        textos = [texto for texto, _m in palavra]
        saida += _marcados(textos, da_palavra, posicao)
        posicao += sum(map(len, textos)) + 1    # o espaço entre as palavras
    return saida


def _marcados(textos: Sequence[str], marcas: Sequence, posicao: int) -> List[Tuple[int, int]]:
    saida = []
    for texto, marcado in zip(textos, marcas):
        if marcado and texto:
            saida.append((posicao, posicao + len(texto)))
        posicao += len(texto)
    return saida


def _glifos_da_palavra(texto: str, grupo: Sequence[int], ids, marcados, estrutura, letra
                       ) -> List[Tuple[str, Optional[bool]]]:
    """Os `(texto, marcado)` dos glifos da palavra (`None`: um virtual), pela palavra do
    Documento. Se as letras não somam o `texto`, a palavra inteira, marcada se todos os boxes
    o são."""
    if not grupo:
        return [(texto, None)]                  # só virtuais
    if len(texto) == len(grupo):                # um caractere por glifo: letra a letra
        return [(c, ids[i] in marcados) for c, i in zip(texto, grupo)]
    pares = _pares_do_documento(grupo, ids, marcados, estrutura, letra)
    if sum(len(t) for t, _m in pares) == len(texto):
        return pares
    return [(texto, all(ids[i] in marcados for i in grupo))]


def _pares_do_documento(grupo, ids, marcados, estrutura, letra) -> list:
    n = estrutura.palavra_de.get(ids[grupo[0]])
    indice_de = {ids[i]: i for i in grupo}
    pares: List[Tuple[str, Optional[bool]]] = []
    for item in () if n is None else estrutura.palavras_do_documento[n]:
        if isinstance(item, str):
            pares.append((letra(item), None))
        elif item in indice_de:
            pares.append((letra(indice_de[item]), item in marcados))
    return pares


def trechos_da_duvida(palavras_da_linha, ids: Dict[int, int], marcados: AbstractSet[int]
                      ) -> List[Tuple[int, int]]:
    """Os trechos dos duvidosos: letra a letra quando a palavra tem um caractere por glifo;
    senão, a palavra inteira se um glifo só o é (é onde olhar)."""
    saida: List[Tuple[int, int]] = []
    posicao = 0
    for texto, grupo in palavras_da_linha:
        if not texto:
            continue
        if len(texto) == len(grupo):
            saida += [(posicao + k, posicao + k + 1) for k, i in enumerate(grupo)
                      if ids[i] in marcados]
        elif any(ids[i] in marcados for i in grupo):
            saida.append((posicao, posicao + len(texto)))
        posicao += len(texto) + 1
    return saida
