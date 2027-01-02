"""A letra que só a palavra decide, trocada já na leitura: `o` e `0`, `l`, `1` e `I`, `,` e `'`.

São desenhos quase iguais, e a rede os troca com confiança alta. O `contexto` já os achava e
mandava à revisão com a sugestão; aqui a sugestão é aplicada, só nas trocas que a medida deu por
seguras (844 páginas do Aagaard, *A Matter of Endgame Technique*, contra a camada do PDF:
`0→o` 1.628 certas e 3 erradas, `1→l` 1.240 e 5, `'→,` 1.025 e 0). A troca de caixa que o
`contexto` sugere fica na revisão: das 158 medidas nas letras, nenhuma estava certa ("zugZwang").

- **`0→o`:** só se a palavra fica sem algarismo: "40th" não vira "4oth";
- **`1→l`:** também isso, e o dicionário do idioma da página conhece a palavra: "whe11" é
  "when", e "whell" sairia da revisão sem estar certo. O idioma sem dicionário (o espanhol)
  fica com o juízo do `contexto`;
- **`l→1`, `o→0`:** só no número do lance ou na palavra com figurina ("l5.♘f3", "♕dl");
- **`,→'` e `.→'`:** só no fim de palavra inglês ("Black,s", "don,t", "king.s");
- **`I→l`:** o `I` depois de uma minúscula ("foIlows", "exceIIent", "DoImatov"), e o do começo da
  palavra que o dicionário só conhece com o `l` ("Iimited", "BIack");
- **`l→I`:** a palavra que o dicionário só conhece com o `I` ("lt", "lnternet"), e o `l` sozinho
  antes de uma minúscula, na página em inglês ("l think"; "(l point)" é "1 point").

Fica para a revisão a que pede letra e algarismo ao mesmo tempo ("l0"). O que o usuário
confirmou e o texto nativo do PDF não mudam.

A palavra com **um glifo sem leitura** ganha a letra pelo palpite da rede que a faz conhecida
(`completar_os_nao_lidos`, só na leitura da página, que tem a imagem e a rede).
"""

from __future__ import annotations

import copy
import itertools
import re
import statistics
from functools import lru_cache
from types import SimpleNamespace
from typing import Callable, Collection, Dict, Iterator, List, Optional, Sequence

from abbychess import contexto, idioma, layout, lexicos, sinal_do_lance
from abbychess import palavras_lidas as pl
from abbychess import texto as tx

_PARA_LETRA = {("0", "o"), ("1", "l")}
_PARA_ALGARISMO = {("l", "1"), ("I", "1"), ("|", "1"), ("o", "0"), ("O", "0")}
_ASPAS = ("'", "’", "‘")
_PARA_VIRGULA = {(aspa, ",") for aspa in _ASPAS}
_PARA_APOSTROFO = {(",", "'"), (",", "’"), (".", "'")}
_FIGURINA = re.compile("[♔-♟]")
_ALGARISMO_OU_FIGURINA = re.compile(r"[\d♔-♟]")
_NUMERO_DO_LANCE = re.compile(r"^\W*\d+(?:\.|…|$)")
_POSSESSIVO = re.compile(r"^\W*[^\W\d]+'(?:s|t|d|m|re|ve|ll)\W*$")
#: O fim que o dicionário não traz: "shouldn't" se procura como "should".
_PONTUACAO = ".,;:!?…()[]{}\"'“”‘’«»–—-"
_PONTAS = _PONTUACAO.translate({ord(c): None for c in "-–—"})
_CONTRACAO = re.compile(r"(?:n't|'(?:s|d|m|re|ve|ll))\W*$")
#: Só letras e zeros, com uma letra que não se confunde com algarismo: "0f", "t0", "tw0".
_LETRAS_E_ZEROS = re.compile(r"^\W*(?=\w*[^\W\doOlI])(?:[^\W\d]|0)+\W*$")
#: O `I` depois de uma minúscula, e o do começo da palavra ("Iimited", "BIack's").
_I_DEPOIS_DE_MINUSCULA = re.compile(r"(?<=[^\W\d_A-Z])I")
_I_E_MINUSCULAS = re.compile(r"^\W*[A-Z]?I[^\W\d_A-Z]+(?:'[a-z]+)?\W*$")
#: Nenhuma palavra começa por "l" e consoante, fora o "ll" do espanhol, o "lh" do português e as
#: abreviaturas, que são minúsculas no dicionário; o ordinal "1st" se lê "lst".
_I_INICIAL = re.compile(r"^\W*(?!l(?:st|ls|td|bs?)\b)l(?:[bcdfgjkmnpqrstvwxz]|l(?=l))[^\W\d]*\W*$")
_L_SOZINHO = re.compile(r"^[\"“'‘]?l$")
#: O sobrenome em que a maiúscula vem depois de uma minúscula ("McIntyre", "MacIver").
_MC = re.compile(r"^\W*Ma?c$")
#: O pronome inglês e o algarismo romano, colados à palavra anterior ("thatI", "butI'd", "PartI").
_I_SOZINHO = re.compile(r"^I\W*$")
_I_CONTRAIDO = re.compile(r"^I['’](?:d|ll|m|ve)\W*$")
#: As palavras que vêm antes desse `I` e que, com um `l`, também estão no dicionário ("asl", "sol",
#: "howl", "Partl").
_ANTES_DO_I = frozenset(("as so how do have had here until once was is part "
                          "hand more done made see he him me").split())
#: O que se conta: antes destas o `l` sozinho é o número ("1 point", "1 move"). O `p` inteiro,
#: porque o "point" do Yusupov chega também como "pOint" e "pTint".
_SE_CONTA = re.compile(r"^(?:p|(?:move|minute|hour|game|day|year|tempo|square|file|rank)s?\b)")


def corrigir_na_leitura(boxes: Sequence, fora: Collection[int] = ()) -> int:
    """Troca no lugar os glifos recém-lidos que a palavra desmente com segurança, menos os de
    `fora` (`id` dos confirmados), os manuais e os nativos. Devolve quantos trocou."""
    pagina = tx.pagina_avulsa(list(boxes))
    entry = {b.gid: b.entry for b in pagina.boxes}
    char = tx.chars_dos_gids(pagina, pagina.boxes, list(entry.values()))
    sugestoes = contexto.sugestoes(pagina)
    linhas = tx.linhas_dos_gids(pagina)
    lingua = idioma.provavel((" ".join(_texto(p, char) for p in linha) for linha in linhas),
                             minimo=contexto.MINIMO_DO_ESPANHOL)
    trocas: Dict[int, str] = {}
    for linha in linhas:
        for palavra in linha:
            da_palavra = _na_palavra(palavra, char, sugestoes, lingua)
            trocas.update({**_o_i_que_e_l(palavra, {**char, **da_palavra}, lingua), **da_palavra})
            trocas.update(sinal_do_lance.trocas(palavra, char, entry))
        trocas.update(_aspa_que_fecha(linha, char, sugestoes))
    trocas.update(_o_i_das_linhas(linhas, {**char, **trocas}, sugestoes, lingua))
    return _aplicar(pagina, trocas, fora)


def _aplicar(pagina, trocas: Dict[int, str], fora: Collection[int]) -> int:
    aplicadas = 0
    for b in pagina.boxes:
        if (b.gid in trocas and id(b.entry) not in fora
                and contexto.volta_pelo_contexto(b.entry.source)):
            b.entry.char = trocas[b.gid]
            aplicadas += 1
    return aplicadas


def _na_palavra(palavra: Sequence[int], char: Dict[int, str], sugestoes: Dict[int, str],
                lingua: Optional[str]) -> Dict[int, str]:
    """As trocas seguras de uma palavra: a pontuação, e as letras ou os algarismos."""
    trocas = _pontuacao(palavra, char, sugestoes)
    if any(not char[g] for g in palavra):
        return trocas
    char = {**char, **trocas}                       # "shou1dn,t" se procura como "shouldn't"
    letras = _letras(palavra, char, sugestoes, lingua)
    algarismos = _do_tipo(palavra, char, sugestoes, _PARA_ALGARISMO)
    if letras and not algarismos:
        trocas.update(letras)
    elif algarismos and not letras and _e_de_lance(_texto(palavra, char, algarismos)):
        trocas.update(algarismos)
    return trocas


def _do_tipo(palavra: Sequence[int], char: Dict[int, str], sugestoes: Dict[int, str], tipo
             ) -> Dict[int, str]:
    return {g: sugestoes[g] for g in palavra if (char[g], sugestoes.get(g)) in tipo}


def _pontuacao(palavra: Sequence[int], char: Dict[int, str], sugestoes: Dict[int, str]
               ) -> Dict[int, str]:
    """A vírgula lida apóstrofo, depois de uma letra ou sinal que não é aspa, e o contrário no
    possessivo e na contração do inglês."""
    baixas = _do_tipo(palavra, char, sugestoes, _PARA_VIRGULA)
    trocas = {g: "," for antes, g in zip(palavra, palavra[1:])
              if g in baixas and char[antes] not in _ASPAS}
    altas = dict.fromkeys(_do_tipo(palavra, char, sugestoes, _PARA_APOSTROFO), "'")
    # O "0" e o "1" que ainda são letra contam como letra: "shou1dn,t".
    texto = _texto(palavra, char, altas).replace("0", "o").replace("1", "l")
    if altas and _POSSESSIVO.match(texto):
        trocas.update(altas)
    return trocas


def _aspa_que_fecha(linha: Sequence[Sequence[int]], char: Dict[int, str],
                    sugestoes: Dict[int, str]) -> Dict[int, str]:
    """A vírgula no alto depois da letra, com uma aspa simples aberta antes na linha: é a que a
    fecha ("the 'sights,", no Chess Evolution 1)."""
    trocas: Dict[int, str] = {}
    aberta = False
    for antes, g, ultimo in _depois_de_que(linha, char):
        if not antes.isalpha():
            aberta = aberta or char[g] in _ASPAS
        elif aberta and (char[g], sugestoes.get(g)) in _PARA_APOSTROFO:
            trocas[g] = "'"
            aberta = False
        elif ultimo and char[g] in _ASPAS:
            aberta = False
    return trocas


def _depois_de_que(linha: Sequence[Sequence[int]], char: Dict[int, str]) -> Iterator[tuple]:
    """(o caractere antes dele na palavra, ou "", o glifo, se é o último dela) de cada glifo."""
    for palavra in linha:
        for k, g in enumerate(palavra):
            yield char[palavra[k - 1]] if k else "", g, k == len(palavra) - 1


def _letras(palavra: Sequence[int], char: Dict[int, str], sugestoes: Dict[int, str],
            lingua: Optional[str]) -> Dict[int, str]:
    """O `0` e o `1` que são letra, ou nada: a palavra fica só de letras e, com `1`, conhecida."""
    f6 = _o_f6_que_e_fo(palavra, char, lingua)
    if f6:
        return f6
    trocas = _do_tipo(palavra, char, sugestoes, _PARA_LETRA)
    if _LETRAS_E_ZEROS.match(_texto(palavra, char)):
        trocas = {g: "o" for g in palavra if char[g] == "0"}
    if not trocas:
        return {}
    texto = _texto(palavra, char, trocas)
    desconhecida = "l" in trocas.values() and _conhece(texto, lingua) is False
    return {} if desconhecida or _tem_lance(texto) else trocas


def _o_i_que_e_l(palavra: Sequence[int], char: Dict[int, str], lingua: Optional[str]
                 ) -> Dict[int, str]:
    """O `l` lido `I` na palavra em minúsculas. Depois de uma minúscula ele só não é `l` quando
    começa outra palavra, colada ("inItaly"), ou no "McIntyre"; no começo, decide o dicionário."""
    texto = _texto(palavra, char)
    if not lingua or not all(map(char.get, palavra)):
        return {}
    lido = _I_DEPOIS_DE_MINUSCULA.search(texto)
    if not lido and not _I_E_MINUSCULAS.match(texto):
        return {}
    trocas = _trocados(palavra, char, lido.start() if lido else 0)
    conhecida = _conhece(_texto(palavra, char, trocas), lingua)
    return trocas if _o_l_e_seguro(texto, lido, conhecida, lingua) else {}


def _o_l_e_seguro(texto: str, lido: Optional[re.Match], conhecida: Optional[bool],
                   lingua: str) -> bool:
    """Se o `I` da palavra é `l`; `conhecida`, se o dicionário tem a palavra com o `l`."""
    if lido:
        antes, resto = texto[:lido.start()], texto[lido.start():]
        return not _e_o_pronome(antes, resto, lingua) and (
            conhecida or not _comeca_outra(antes, resto, lingua))
    return conhecida and _conhece(texto, lingua) is False


def _e_o_pronome(antes: str, resto: str, lingua: str) -> bool:
    """Se o `I` é outra palavra mesmo quando o dicionário tem a palavra com o `l`."""
    if _I_CONTRAIDO.match(resto):
        return _conhece(antes, lingua) is not False
    return bool(_I_SOZINHO.match(resto)) and antes.strip(_PONTUACAO).lower() in _ANTES_DO_I


def _comeca_outra(antes: str, resto: str, lingua: str) -> bool:
    """Se o `I` começa uma palavra: a colada na de antes, ou a do "McIntyre"."""
    if _I_SOZINHO.match(resto):
        return _conhece(antes, lingua) is not False
    return bool(_MC.match(antes)) or _conhece(resto, lingua) is not False


def _trocados(palavra: Sequence[int], char: Dict[int, str], desde: int) -> Dict[int, str]:
    """Os `I` da palavra, a partir dessa posição no texto dela, trocados por `l`."""
    trocas, posicao = {}, 0
    for g in palavra:
        if char[g] == "I" and posicao >= desde:
            trocas[g] = "l"
        posicao += len(char[g])
    return trocas


def _o_f6_que_e_fo(palavra: Sequence[int], char: Dict[int, str], lingua: Optional[str]
                   ) -> Dict[int, str]:
    """O "fo" num box só, que a rede lê como a casa: "f6r" é "for", e "f6." continua a casa."""
    trocas = {g: "fo" for g in palavra if char[g] == "f6"}
    texto = _texto(palavra, char, trocas)
    de_palavra = trocas and len(texto.strip(_PONTUACAO)) > 2 and _conhece(texto, lingua)
    return trocas if de_palavra else {}


def _texto(palavra: Sequence[int], char: Dict[int, str],
           trocas: Optional[Dict[int, str]] = None) -> str:
    return "".join((trocas or {}).get(g, char[g]) for g in palavra)


def _tem_lance(texto: str) -> bool:
    """Um algarismo ou uma figurina."""
    return bool(_ALGARISMO_OU_FIGURINA.search(texto))


def _e_de_lance(texto: str) -> bool:
    """O número do lance ou a figurina; o "10" sozinho também se lê "lo", e não decide."""
    if texto.strip(".,;:()") == "10" and "." not in texto:
        return False
    return bool(_NUMERO_DO_LANCE.match(texto) or _FIGURINA.search(texto))


@lru_cache(maxsize=2)
def _lexico(lingua: str):
    return lexicos.carregar_lexico(lingua)


def dicionario_do_texto(linhas: Sequence[str], boxes: Sequence = ()
                        ) -> Callable[[str], Optional[bool]]:
    """Se o dicionário do idioma tem a palavra: o das `linhas`, ou, se elas são poucas para
    dizer, o da página inteira (`boxes`). Sem idioma claro, ou sem lista dele, `None`."""
    lingua = idioma.provavel(linhas, minimo=contexto.MINIMO_DO_ESPANHOL)
    if lingua is None and boxes:
        pagina = tx.pagina_avulsa(list(boxes))
        lingua = _palavras_e_lingua(pagina, {b.gid: b.entry.char for b in pagina.boxes})[1]
    return lambda palavra: _conhece(palavra, lingua) if lingua else None


def com_as_metades(conhece: Callable[[str], Optional[bool]], linhas: Sequence[str]
                   ) -> Callable[[str], Optional[bool]]:
    """O `conhece` que aceita também as metades da palavra partida no fim de uma das `linhas` e
    a composta ("матч-реванш") de partes conhecidas."""
    palavras = [linha.split() for linha in linhas]
    lex = SimpleNamespace(vazio=False, conhece=lambda palavra: conhece(palavra) is True)
    metades = {metade.strip(_PONTUACAO) for k in lexicos.metades_no_fim_da_linha(palavras, lex)
               for metade in (palavras[k][-1], palavras[k + 1][0])}

    def com_elas(palavra: str) -> Optional[bool]:
        nucleo = palavra.strip(_PONTUACAO)
        if nucleo in metades:
            return True
        resposta = conhece(palavra)
        return (all(conhece(p) for p in re.split("[-–]", nucleo)) if resposta is False
                else resposta)
    return com_elas


def _conhece(palavra: str, lingua: Optional[str]) -> Optional[bool]:
    """Se o dicionário do idioma tem a palavra; `None` no idioma sem dicionário. A página que
    não diz o idioma não confirma nada."""
    if lingua is None:
        return False
    lexico = _lexico(lingua)
    # O dicionário só acha a palavra sem a pontuação em volta: "diagonal," não está nele.
    nucleo = _CONTRACAO.sub("", palavra.strip(_PONTUACAO))
    return lexico.conhece(nucleo) if lexico.palavras else None


def _o_i_das_linhas(linhas: Sequence[Sequence[Sequence[int]]], char: Dict[int, str],
                    sugestoes: Dict[int, str], lingua: Optional[str]) -> Dict[int, str]:
    """O `I` lido `l`: no começo da palavra, e sozinho antes de uma minúscula em inglês."""
    trocas = {}
    for linha in linhas:
        for vizinhas in zip([(), *linha], linha, [*linha[1:], ()]):
            gid = _primeiro_l(vizinhas[1], char)
            if gid is not None and _e_i([_texto(p, char) for p in vizinhas],
                                        gid in sugestoes, lingua):
                trocas[gid] = "I"
    return trocas


def _primeiro_l(palavra: Sequence[int], char: Dict[int, str]) -> Optional[int]:
    """O gid do primeiro `l` da palavra toda lida, ou None."""
    if any(not char[g] for g in palavra):
        return None
    return next((g for g in palavra if char[g] == "l"), None)


def _e_i(vizinhas: Sequence[str], sugerido: bool, lingua: Optional[str]) -> bool:
    """Se o primeiro `l` da palavra do meio é o `I`: o dicionário a conhece assim, ou ele está
    sozinho no lugar do pronome inglês, e o `contexto` não o quer número (`sugerido`)."""
    anterior, texto, seguinte = vizinhas
    if _I_INICIAL.match(texto):
        return bool(_conhece(texto.replace("l", "I", 1), lingua))
    return (lingua == "en" and not sugerido and bool(_L_SOZINHO.match(texto))
            and _e_o_eu(anterior, seguinte))


def _e_o_eu(anterior: str, seguinte: str) -> bool:
    """As palavras em volta do `l` sozinho fazem dele o "I": a seguinte é minúscula, e não uma
    coisa que se conta; a anterior não é um lance ("♖f l" é o "♖f1" partido)."""
    return (seguinte[:1].islower() and seguinte != "l" and not _SE_CONTA.match(seguinte)
            and not _tem_lance(anterior))


# ----------------------------------------------------------------------
# O glifo sem leitura
# ----------------------------------------------------------------------
#
# No vol. 7 do Yusupov ficavam 1.755 glifos sem leitura no texto: o "o" itálico de "wr□ng" e
# "Y□ur" (a rede o vê, abaixo do limiar), o par colado num box só de "Dia□am" ("gr") e
# "Conten□" ("ts"). A palavra decide: das classes que a rede mais vê no glifo (e nas duas
# metades dele, cortado pela tinta), vale a que faz uma palavra que o dicionário conhece **e
# que a página já leu inteira** em outro lugar. Só o dicionário não basta: o inglês dele traz
# "wur", "theron", "piay", "Diam", e o "□ur" de "Your" (o "Yo" colado) virava "wur" 16 vezes.
# Vale também a palavra lida inteira em outra página do livro (o vocabulário do livro,
# `ResumoDoLivro.vocabulario_do_livro`, das `palavras_lidas.da_pagina` de cada página): "wr□ng" e
# "Conten□" estão em páginas que não têm "wrong" e "Contents" inteiros.
#
# **O par colado lido como uma letra só.** O "gr" de "Diagram" colado num box de 36 px sai
# "g" com confiança 0,97, e a palavra, "Diagam". Na palavra que o dicionário não conhece, o
# glifo mais largo que `LARGURA_DO_PAR` vezes a mediana da mesma letra na página é tentado
# como duas (o corte pela tinta), com a mesma regra. Medido nas 264 páginas gravadas do vol.
# 7: 8 palavras ("Diagam" → "Diagram" 5, "strengh" → "strength", "motfs" → "motifs",
# "quichy" → "quickly"), nenhuma errada, ainda com 1,3 no lugar de `LARGURA_DO_PAR`.
#
# **O par lido como outro par.** A rede tem classes de duas letras, e no *Hedgehog* do Suba o
# "tw" de "two" saía "rw", o "th" de "three", "tr", e o "fy" de "justify", "fx", com confiança
# de 0,9 ou mais. As duas metades, lidas uma a uma, dão o par certo com 0,7 a 1,0
# (`CONFIANCA_DO_CORTE`), e aí a palavra não precisa ter sido lida em outro lugar: "cannot",
# lido "camot", sai errado em metade das vezes. O "rn" colado tem quase a largura do
# "m" ("Toumament") e não tem vão: o "m" é tentado desde `LARGURA_DO_RN`, cortado na largura do
# "r" da página (`_no_r`), e também o "rm" de "uniform". Aí a rede não desempata, porque a metade
# de um "m" também é um "r"; quem decide é a largura e o dicionário.
#
# **O "w" partido.** O "w" lido como o par "wr" vira dois boxes ("writh", "pawrn"); o "r" dele é
# uma lasca, mais fina que `LARGURA_DA_LASCA` do "r" da página (`_os_w_partidos`).
#
# **A letra trocada.** Na palavra desconhecida sem glifo largo, cada glifo lido pela máquina é
# tentado pelas alternativas da rede, e vale a melhor palavra entre todos, com a mesma regra
# ("Exetcise" → "Exercise", "dways" → "always", "seFies" → "series", "StockhoIm" →
# "Stockholm"). A letra que a rede lê com quase certeza não muda: a alternativa fica abaixo
# da `PROBABILIDADE_DO_PALPITE` ("variafions", com o "fi" a 0,92).

#: Quantas classes da rede se tentam em cada letra do glifo sem leitura.
PALPITES = 8
#: A probabilidade mínima do palpite escolhido (o produto, no par colado), que também precisa
#: ser o dobro da da segunda palavra possível.
PROBABILIDADE_DO_PALPITE = 0.1
#: O glifo lido que pode ser um par colado: esta vez a largura mediana da mesma letra na
#: página, ou mais (com ao menos `AMOSTRAS_DA_LARGURA` delas).
LARGURA_DO_PAR = 1.25
AMOSTRAS_DA_LARGURA = 3
#: O "m" que pode ser "rn" colado, em larguras do "m" da página: o do Suba mede 1,06 a 1,13.
#: Um em cada vinte "m" redondos de verdade também passa (um em quatro no Ulf), e quem os protege
#: é o dicionário: só muda a palavra que ele não conhece e conhece com "rn" (o nome "Lemer" viraria
#: "Lerner").
LARGURA_DO_RN = 1.05
#: O par lido com esta probabilidade nas duas metades vale sem a palavra ter sido lida antes.
CONFIANCA_DO_CORTE = 0.7
#: O "r" que sobra do "w" partido, em larguras do "r" da página (6 a 8 px contra 14 no Suba).
LARGURA_DA_LASCA = 0.65
#: A letra trocada: só o glifo lido com menos desta confiança é tentado pelas alternativas.
#: Os trocados do vol. 7 vinham de 0,19 a 0,81; tentar todos custava 18 % do tempo da leitura.
CONFIANCA_DA_TROCA = 0.9

#: O que a rede vê em cada recorte: `[BoxEntry]` → `[{caractere: probabilidade}]`.
Ver = Callable[[list], List[Dict[str, float]]]
#: O box cortado pela tinta em duas partes (`edicao.partes_pela_tinta`).
Cortar = Callable[[object], list]


def completar_os_nao_lidos(boxes: list, paralelas: Sequence[list], ver: Ver, cortar: Cortar,
                           fora: Collection[int] = (),
                           vocabulario: Collection[str] = frozenset()) -> int:
    """Dá ao glifo sem leitura, sozinho numa palavra de letras, a letra (ou as duas, no par
    colado, que vira dois boxes) que faz uma palavra conhecida e já lida na página; e conserta
    o par colado lido como outra letra, que com `CONFIANCA_DO_CORTE` dispensa a já lida. Muda
    `boxes` no lugar, e com ele as listas `paralelas` (uma entrada por box: o negrito e o
    itálico medidos), que repetem a do box partido. `fora`: os `id` dos que ficam (os mantidos
    à mão). `vocabulario`: as palavras lidas inteiras nas outras páginas do livro. A leitura
    vem com a probabilidade da rede como confiança, e fica na revisão. O "w" partido volta a
    ser um box. Devolve quantos completou."""
    lascas = _os_w_partidos(boxes, fora)
    for w, r in lascas:
        boxes[w] = _unidos(boxes[w], boxes[r])
    # Só depois de todas as uniões: a lista nem sempre está na ordem de leitura, e apagar
    # no meio mudaria os índices das que faltam.
    for r in sorted((r for _w, r in lascas), reverse=True):
        for lista in (boxes, *paralelas):
            del lista[r]
    achados = _completados(boxes, ver, cortar, fora, vocabulario)
    for i, partes in sorted(achados.items(), reverse=True):
        boxes[i:i + 1] = partes
        for lista in paralelas:
            lista[i:i + 1] = [lista[i]] * len(partes)
    return len(achados) + len(lascas)


def _os_w_partidos(boxes: list, fora: Collection[int]) -> List[tuple]:
    """[(o "w", o "r" que é a lasca dele)], pelos índices: na palavra que o dicionário não
    conhece e conhece sem esse "r"."""
    pagina = tx.pagina_avulsa(list(boxes))
    indice = {b.gid: i for i, b in enumerate(pagina.boxes)}
    char = {b.gid: b.entry.char for b in pagina.boxes}
    palavras, lingua = _palavras_e_lingua(pagina, char)
    larguras = _larguras_das_letras(boxes)

    def lasca(w: int, r: int) -> bool:
        return (char[w] in ("w", "W") and char[r] == "r"
                and 0 < _razao(boxes[indice[r]], larguras) < LARGURA_DA_LASCA
                and all(_da_maquina(boxes[indice[g]], fora) for g in (w, r)))

    achados = []
    for palavra in (_sem_as_pontas(p, char) for p in palavras):
        par = next((p for p in zip(palavra, palavra[1:]) if lasca(*p)), None)
        if par and _so_existe_sem(palavra, par[1], char, lingua):
            achados.append((indice[par[0]], indice[par[1]]))
    return achados


def _so_existe_sem(palavra: Sequence[int], gid: int, char: Dict[int, str], lingua) -> bool:
    """O dicionário só conhece a palavra sem esse glifo."""
    sem = _texto([g for g in palavra if g != gid], char)
    return _desconhecida(palavra, char, lingua) and bool(_conhece(sem, lingua))


def _unidos(a, b):
    """A cópia do box `a` que cobre também o `b`."""
    novo = copy.copy(a)
    novo.x1, novo.y1 = min(a.x1, b.x1), min(a.y1, b.y1)
    novo.x2, novo.y2 = max(a.x2, b.x2), max(a.y2, b.y2)
    return novo


def _da_maquina(entry, fora: Collection[int]) -> bool:
    """O glifo que a máquina leu e que não foi mantido à mão."""
    return id(entry) not in fora and contexto.volta_pelo_contexto(entry.source)


def _completados(boxes: list, ver: Ver, cortar: Cortar, fora: Collection[int],
                 vocabulario: Collection[str]) -> Dict[int, list]:
    """{índice do glifo sem leitura: as partes lidas que o completam}."""
    pagina = tx.pagina_avulsa(list(boxes))
    indice = {b.gid: i for i, b in enumerate(pagina.boxes)}
    char = {b.gid: b.entry.char for b in pagina.boxes}
    palavras, lingua = _palavras_e_lingua(pagina, char)
    if not lingua or not _lexico(lingua).palavras:
        return {}
    lidas = pl.contadas(palavras, char)

    def vista(palavra: str) -> bool:
        return bool(lidas[palavra]) or palavra in vocabulario

    larguras = _larguras_das_letras(boxes)
    achados = {}
    for palavra in (_sem_as_pontas(p, char) for p in palavras):
        alvos = _os_alvos(palavra, char, boxes, indice, fora, larguras, cortar, lingua)
        alvo, partes = _o_melhor(palavra, alvos, char, ver, vista, lingua)
        if partes:
            achados[indice[alvo]] = partes
    return achados


def _os_alvos(palavra, char, boxes, indice, fora, larguras, cortar: Cortar, lingua) -> list:
    """[(gid, as tentativas de partes)]: o glifo sem leitura, lido como uma letra ou duas; ou os
    largos da palavra desconhecida, só como duas; ou, nela, cada glifo como uma letra (a letra
    trocada, "Exetcise") e o "m" como duas ("Toumament"); [] sem nenhum."""
    vazio = _o_vazio(palavra, char, boxes, indice, fora)
    if vazio is not None:
        entry = boxes[indice[vazio]]
        return [(vazio, ([copy.copy(entry)], cortar(entry)))]
    if not _desconhecida(palavra, char, lingua):
        return []
    return _os_da_desconhecida([(g, boxes[indice[g]]) for g in palavra
                                if _da_maquina(boxes[indice[g]], fora)], larguras, cortar)


def _os_da_desconhecida(glifos: List[tuple], larguras: Dict[str, float], cortar: Cortar) -> list:
    """`_os_alvos` da palavra lida inteira que o dicionário não conhece; `glifos`: os `(gid,
    box)` que a máquina leu."""
    largos = [(g, (cortar(e), *_no_r(e, larguras))) for g, e in glifos if _e_par(e, larguras)]
    if largos:
        return largos
    return ([(g, ([copy.copy(e)],)) for g, e in glifos if e.confidence < CONFIANCA_DA_TROCA]
            + [(g, _no_r(e, larguras)) for g, e in glifos
               if _razao(e, larguras) >= LARGURA_DO_RN])


def _e_par(entry, larguras: Dict[str, float]) -> bool:
    """O glifo lido como duas letras, ou largo demais para a dele (`LARGURA_DO_PAR`)."""
    return len(entry.char) == 2 or _razao(entry, larguras) >= LARGURA_DO_PAR


def _no_r(entry, larguras: Dict[str, float]) -> tuple:
    """O "m" cortado na largura do "r" da página: o "rn" e o "rm" colados não têm vão, e o corte
    pela tinta cai na haste do meio. Vazio nas outras letras e na página sem a medida do "r"."""
    if (entry.char != "m" or entry.angulo or entry.negativo
            or not 0 < larguras.get("r", 0) < entry.x2 - entry.x1):
        return ()
    r, resto = copy.copy(entry), copy.copy(entry)
    r.x2 = resto.x1 = entry.x1 + round(larguras["r"])
    return ([r, resto],)


def _larguras_das_letras(boxes: list) -> Dict[str, float]:
    """A largura mediana de cada letra lida na página, com `AMOSTRAS_DA_LARGURA` ou mais."""
    por_letra: Dict[str, list] = {}
    for b in boxes:
        if len(b.char) == 1 and b.char.isalpha():
            por_letra.setdefault(b.char, []).append(b.x2 - b.x1)
    return {c: statistics.median(v) for c, v in por_letra.items() if len(v) >= AMOSTRAS_DA_LARGURA}


def _desconhecida(palavra: Sequence[int], char: Dict[int, str], lingua) -> bool:
    """A palavra de letras (3 ou mais), toda lida, que o dicionário do idioma não conhece."""
    return (sum(len(char[g]) for g in palavra) >= 3 and all(char[g] for g in palavra)
            and _de_letras(palavra, char)
            and _conhece(_texto(palavra, char), lingua) is False)


def _razao(entry, larguras: Dict[str, float]) -> float:
    """A largura do glifo em larguras medianas da letra dele (0 sem a mediana)."""
    mediana = larguras.get(entry.char)
    return (entry.x2 - entry.x1) / mediana if mediana else 0.0


def _palavras_e_lingua(pagina, char: Dict[int, str]) -> tuple:
    """As palavras (gids) da página, com os não lidos, e o idioma provável dela."""
    linhas = tx.linhas_dos_gids(pagina)
    lingua = idioma.provavel((" ".join(_texto(p, char) for p in linha) for linha in linhas),
                             minimo=contexto.MINIMO_DO_ESPANHOL)
    return [p for linha in linhas for p in linha], lingua




def _o_vazio(palavra: Sequence[int], char: Dict[int, str], boxes: list, indice: Dict[int, int],
             fora: Collection[int]) -> Optional[int]:
    """O gid do glifo sem leitura, se ele é o único da palavra de letras (3 ou mais glifos) e
    pode ser completado."""
    vazios = [g for g in palavra if not char[g]]
    if len(vazios) != 1 or len(palavra) < 3 or not _de_letras(palavra, char):
        return None
    entry = boxes[indice[vazios[0]]]
    return None if entry.negativo or id(entry) in fora else vazios[0]


def _sem_as_pontas(palavra: Sequence[int], char: Dict[int, str]) -> List[int]:
    """A palavra sem a pontuação em volta ("winning.)"); o hífen fica, que é palavra partida."""
    a, b = 0, len(palavra)
    while a < b and char[palavra[a]] and char[palavra[a]] in _PONTAS:
        a += 1
    while a < b and char[palavra[b - 1]] and char[palavra[b - 1]] in _PONTAS:
        b -= 1
    return list(palavra[a:b])


def _de_letras(palavra: Sequence[int], char: Dict[int, str]) -> bool:
    return all(char[g].isalpha() for g in palavra if char[g])


def _o_melhor(palavra: Sequence[int], alvos: list, char: Dict[int, str], ver: Ver,
              vista: Callable[[str], bool], lingua: str) -> tuple:
    """(gid, as partes lidas) da melhor palavra entre as de todos os `alvos`
    (`PROBABILIDADE_DO_PALPITE`), ou (None, None). `alvos`: cada glifo com as listas de partes
    (cópias) em cada jeito de lê-lo."""
    opcoes: Dict[str, tuple] = {}
    for alvo, tentativas in alvos:
        _as_opcoes(opcoes, palavra, alvo, char, tentativas, ver, vista, lingua)
    return _escolhido(sorted(opcoes.values(), key=lambda o: -o[0]))


def _as_opcoes(opcoes: Dict[str, tuple], palavra: Sequence[int], alvo: int,
               char: Dict[int, str], tentativas, ver: Ver, vista: Callable[[str], bool],
               lingua: str) -> None:
    """Põe em `opcoes` ({palavra nova: (probabilidade, partes, combinação, gid)}) as do glifo
    `alvo`, a de maior probabilidade de cada palavra."""
    k = list(palavra).index(alvo)
    antes, depois = _texto(palavra[:k], char), _texto(palavra[k + 1:], char)
    for partes in tentativas:
        if not 1 <= len(partes) <= 2:
            continue
        for combo in itertools.product(*[list(a.items()) for a in ver(partes)]):
            meio = "".join(c for c, _p in combo)
            nova = antes + meio + depois
            prob = _produto(p for _c, p in combo)
            aceita = _exigencia(vista, partes, prob)
            if prob > opcoes.get(nova, (0.0,))[0] and _vale(antes, meio, depois, aceita, lingua):
                opcoes[nova] = (prob, partes, combo, alvo)


def _exigencia(vista: Callable[[str], bool], partes: list, prob: float) -> Callable[[str], bool]:
    """A palavra precisa ter sido lida em outro lugar, menos no par de leitura segura
    (`CONFIANCA_DO_CORTE`)."""
    if len(partes) == 2 and prob >= CONFIANCA_DO_CORTE:
        return lambda _palavra: True
    return vista


def _na_caixa(antes: str, meio: str, depois: str) -> bool:
    """A letra posta no meio da palavra é minúscula, salvo na palavra toda em maiúsculas
    ("BuiLl" não é "Build")."""
    return not antes or meio.islower() or (antes + depois).isupper()


def _produto(valores) -> float:
    total = 1.0
    for v in valores:
        total *= v
    return total


def _vale(antes: str, meio: str, depois: str, vista: Callable[[str], bool], lingua: str) -> bool:
    """Letras só, na caixa da palavra (`_na_caixa`), a palavra aceita por `vista` (lida inteira
    em outro lugar, da página ou do livro), e no dicionário."""
    nova = antes + meio + depois
    return (meio.isalpha() and _na_caixa(antes, meio, depois) and vista(nova.strip(pl.PONTUACAO))
            and bool(_conhece(nova, lingua)))


def _escolhido(opcoes: list) -> tuple:
    """(gid, as partes lidas) da primeira opção, se ela passa da `PROBABILIDADE_DO_PALPITE` e
    do dobro da segunda; (None, None) senão."""
    if not opcoes:
        return None, None
    prob, partes, combo, alvo = opcoes[0]
    segunda = opcoes[1][0] if len(opcoes) > 1 else 0.0
    if prob < PROBABILIDADE_DO_PALPITE or prob < 2 * segunda:
        return None, None
    for parte, (c, p) in zip(partes, combo):
        parte.char, parte.confidence, parte.source = c, float(p), "neural"
    return alvo, list(partes)



#: O espaço perdido entre duas palavras (`espacos_pela_palavra`): a lacuna, em larguras
#: medianas da página, e quantas vezes ela passa da segunda maior lacuna da palavra.
ESPACO_DA_PALAVRA = 0.4
VEZES_A_SEGUNDA = 2
#: O gancho do "f", em larguras medianas, somado à lacuna depois dele: o box do "f" passa da
#: tinta do corpo e a lacuna sai menor ("ofa", lacuna 6 com largura 17). O medido nos livros
#: fica de 0,32 a 0,35 (`layout.gancho_relativo`); este é menor, de folga.
GANCHO_DO_F = 0.25


def espacos_pela_palavra(boxes: Sequence) -> List[int]:
    """Os índices dos glifos antes dos quais começa palavra nova: na palavra que o dicionário
    não conhece, as lacunas que passam de `ESPACO_DA_PALAVRA` larguras e de `VEZES_A_SEGUNDA`
    vezes a maior das outras (sem as da pontuação), se partem a palavra em palavras que ele
    conhece. Pode ser mais de uma: na leitura, "whichmakesuse" é uma palavra só. Depois do
    "f", a lacuna ganha o `GANCHO_DO_F`.

    **O limiar do core é a metade da largura mediana do trecho**, e na linha justificada
    apertada o espaço fica abaixo dele: "rookand" (lacuna 10, as outras até 4, largura 17),
    "whichyou", "NewYork". No vol. 7 do Yusupov (264 páginas), 106 palavras; sem o
    dicionário, a lacuna sozinha partiria também "fi|rst" (a ligadura), "1|947" e os lances."""
    pagina = tx.pagina_avulsa(list(boxes))
    char = {b.gid: b.entry.char for b in pagina.boxes}
    palavras, lingua = _palavras_e_lingua(pagina, char)
    if not lingua or not _lexico(lingua).palavras:
        return []
    indice = {b.gid: i for i, b in enumerate(pagina.boxes)}
    largura = layout.largura_mediana(list(boxes))
    saida = []
    for palavra in palavras:
        cortes = _os_espacos(palavra, char, [boxes[indice[g]] for g in palavra], largura,
                             lingua)
        saida.extend(indice[palavra[k]] for k in cortes)
    return sorted(saida)


def _os_espacos(palavra: Sequence[int], char: Dict[int, str], entries: Sequence,
                largura: float, lingua: str) -> List[int]:
    """As posições, na palavra, dos glifos que começam palavra nova (`espacos_pela_palavra`)."""
    if len(palavra) < 3 or not all(char[g] for g in palavra) or _conhece(
            _texto(palavra, char), lingua) is not False:
        return []
    cortes = _cortes_pela_lacuna(_lacunas(entries, largura), entries, largura)
    pedacos = [_texto(palavra[a:b], char) for a, b in zip([0] + cortes, cortes + [len(palavra)])]
    if not cortes or not all(_de_letras_conhecida(p, lingua) for p in pedacos):
        return []
    return cortes


def _lacunas(entries: Sequence, largura: float) -> List[float]:
    """As lacunas entre os glifos vizinhos, a de depois do "f" com o `GANCHO_DO_F`."""
    return [b.x1 - a.x2 + (GANCHO_DO_F * largura if a.char == "f" else 0)
            for a, b in zip(entries, entries[1:])]


def _cortes_pela_lacuna(lacunas: Sequence[float], entries: Sequence, largura: float
                        ) -> List[int]:
    """As posições depois das lacunas largas (`ESPACO_DA_PALAVRA`), se todas passam de
    `VEZES_A_SEGUNDA` vezes a maior das estreitas entre letras; [] senão."""
    limiar = ESPACO_DA_PALAVRA * largura
    estreitas = [v for k, v in enumerate(lacunas) if v < limiar and _entre_letras(entries, k)]
    largas = [k for k, v in enumerate(lacunas) if v >= limiar]
    if any(lacunas[k] < VEZES_A_SEGUNDA * max(estreitas + [1]) for k in largas):
        return []
    return [k + 1 for k in largas]


def _entre_letras(entries: Sequence, k: int) -> bool:
    return entries[k].char.isalpha() and entries[k + 1].char.isalpha()


#: As palavras de uma letra só, que o dicionário não traz ("of|a", "I|think").
PALAVRAS_DE_UMA_LETRA = {"en": frozenset("aAI"), "es": frozenset("aAyYoOeEuU"),
                         "pt": frozenset("aAeEoOàÀ")}


def _de_letras_conhecida(texto: str, lingua: str) -> bool:
    """O núcleo (sem a pontuação em volta) só de letras, e no dicionário (ou palavra de uma
    letra do idioma, `PALAVRAS_DE_UMA_LETRA`)."""
    nucleo = texto.strip(_PONTUACAO)
    if len(nucleo) == 1:
        return nucleo in PALAVRAS_DE_UMA_LETRA.get(lingua, frozenset())
    return nucleo.isalpha() and bool(_conhece(nucleo, lingua))
