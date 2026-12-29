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
- **`,→'`:** só no fim de palavra inglês ("Black,s", "don,t");
- **`l→I`:** a palavra que o dicionário só conhece com o `I` ("lt", "lnternet"), e o `l` sozinho
  antes de uma minúscula, na página em inglês ("l think"; "(l point)" é "1 point").

Ficam para a revisão a palavra com um glifo sem leitura e a que pede letra e algarismo ao mesmo
tempo ("l0"). O que o usuário confirmou e o texto nativo do PDF não mudam.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Collection, Dict, Iterator, Optional, Sequence

from abbychess import contexto, idioma, lexicos

_PARA_LETRA = {("0", "o"), ("1", "l")}
_PARA_ALGARISMO = {("l", "1"), ("I", "1"), ("|", "1"), ("o", "0"), ("O", "0")}
_ASPAS = ("'", "’", "‘")
_PARA_VIRGULA = {(aspa, ",") for aspa in _ASPAS}
_PARA_APOSTROFO = {(",", "'"), (",", "’")}
_FIGURINA = re.compile("[♔-♟]")
_ALGARISMO_OU_FIGURINA = re.compile(r"[\d♔-♟]")
_NUMERO_DO_LANCE = re.compile(r"^\W*\d+(?:\.|…|$)")
_POSSESSIVO = re.compile(r"^\W*[^\W\d]+'(?:s|t|d|m|re|ve|ll)\W*$")
#: O fim que o dicionário não traz: "shouldn't" se procura como "should".
_PONTUACAO = ".,;:!?…()[]{}\"'“”‘’«»–—-"
_CONTRACAO = re.compile(r"(?:n't|'(?:s|d|m|re|ve|ll))\W*$")
#: Só letras e zeros, com uma letra que não se confunde com algarismo: "0f", "t0", "tw0".
_LETRAS_E_ZEROS = re.compile(r"^\W*(?=\w*[^\W\doOlI])(?:[^\W\d]|0)+\W*$")
#: Nenhuma palavra começa por "l" e consoante, fora o "ll" do espanhol, o "lh" do português e as
#: abreviaturas, que são minúsculas no dicionário; o ordinal "1st" se lê "lst".
_I_INICIAL = re.compile(r"^\W*(?!l(?:st|ls|td|bs?)\b)l(?:[bcdfgjkmnpqrstvwxz]|l(?=l))[^\W\d]*\W*$")
_L_SOZINHO = re.compile(r"^[\"“'‘]?l$")
#: O que se conta: antes destas o `l` sozinho é o número ("1 point", "1 move"). O `p` inteiro,
#: porque o "point" do Yusupov chega também como "pOint" e "pTint".
_SE_CONTA = re.compile(r"^(?:p|(?:move|minute|hour|game|day|year|tempo|square|file|rank)s?\b)")


def corrigir_na_leitura(boxes: Sequence, fora: Collection[int] = ()) -> int:
    """Troca no lugar os glifos recém-lidos que a palavra desmente com segurança, menos os de
    `fora` (`id` dos confirmados), os manuais e os nativos. Devolve quantos trocou."""
    from abbychess import texto as tx

    pagina = tx.pagina_avulsa(list(boxes))
    char = tx.chars_dos_gids(pagina, pagina.boxes, [b.entry for b in pagina.boxes])
    sugestoes = contexto.sugestoes(pagina)
    linhas = tx.linhas_dos_gids(pagina)
    lingua = idioma.provavel((" ".join(_texto(p, char) for p in linha) for linha in linhas),
                             minimo=contexto.MINIMO_DO_ESPANHOL)
    trocas: Dict[int, str] = {}
    for linha in linhas:
        for palavra in linha:
            trocas.update(_na_palavra(palavra, char, sugestoes, lingua))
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
