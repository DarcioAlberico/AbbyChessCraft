"""A leitura improvável pela palavra: o glifo lido com confiança que a palavra desmente.

A rede e a base global leem cada glifo sozinho, e num livro escaneado elas trocam com
confiança alta o `o` por `0`, o `l` por `1`, o `s` por `S`: "c0l0ca", "dific11ltar",
"anteS". Com a confiança acima do limiar de revisão, esses glifos não iam para a fila, e a
propagação dos padrões do livro nunca os relia; no replay da fatia eram 48 dos 217 glifos
ensinados (`docs/revisoes/ca-f1-investigacao.md`).

Aqui a palavra decide. Um glifo é improvável quando:

- é um algarismo (ou uma série deles) entre letras, no começo de uma palavra seguido de duas
  letras ou mais, ou no fim depois de duas letras ou mais ("c0l0ca", "1ibera", "muit0");
- é uma maiúscula logo depois de uma minúscula, numa palavra mais minúscula do que
  maiúscula ("anteS", "CavaIo");
- é uma minúscula entre maiúsculas ("VITORlOSO").

Nada disso vale na palavra que é um lance ("Tae1+", "Cxh2", "12.h3+"), também na notação
descritiva ("P4R", "BxPB", "DxC3T+!", "C3AR"): ali algarismo e letra se misturam de propósito.
O glifo improvável vai para a revisão mesmo com confiança alta, inclusive o lido por um padrão
do livro (o padrão foi ensinado noutro contexto: um `1` de "1.e4" lendo o `l` de uma palavra).
Só o que o usuário confirmou (manual, revisado) e o texto nativo do PDF não voltam.

O contrário também (Mirkovic, *Chess School 1*, onde o `1` e o `l` da fonte quase não
diferem): **a letra onde o lance ou o número pede algarismo** — "l.♗h7!", "♕el", "♖adl",
"l0.f3", "l6l9" — é improvável, e a sugestão é o algarismo. Só quando a troca faz da palavra
um lance com figurina ou algarismo de verdade, ou um número: o "el" do espanhol fica.

E a linha decide o que a palavra não vê (`_pela_linha`), pelo desenho igual em dois tamanhos
ou em duas alturas, e pela palavra seguinte (o "l" solto antes de "...d3" é o número):

- **a vírgula no alto da linha é apóstrofo** ("pawn,s", "couldn,t"), e o apóstrofo encostado
  na base é vírgula ("Linares' 2005"): na fonte do Mirkovic os dois são o mesmo glifo;
- **a minúscula do tamanho das maiúsculas é maiúscula** ("white moves", "oPPOSITIoN"), e o
  contrário, nas letras de mesmo desenho nas duas caixas (c, o, s, v, w, x, z);
- **no espanhol, a casa seguida de prosa é o artigo** (`_artigos_do_espanhol`): as palavras
  mais comuns do idioma também são casas, e "e1 alfil", "a1 rey", "de1 centro" são "el", "al"
  e "del" com o `l` lido `1`. A casa de verdade fica: depois de "de", "a" ou "casilla" ("de
  a1 a e1"), com a pontuação colada ("en e1,"), antes de "y" ou "es" ("e1 es débil");
- **a letra entre dois lances é algarismo** (`_entre_lances`): "15.Tf1 Tel 16.Cf3" é o Te1,
  mas "Tel" e "Del" ao lado de um lance só ficam ("15.Tf1 Del mismo modo").

E a forma decide o l e o 1 onde a palavra fica entre prosa e número (`_pela_forma`): a
página mede a altura e a largura do l das palavras e do 1 dos números (no Grau, *Rudimentos*,
29×7 e 28×9 px), e o glifo com a forma do outro é improvável quando a troca faz da palavra o
que ela não era: "1a" é "la", "10s" é "los", "l" sozinho é "1", "''gl''" é a casa g1. A
palavra de letras não vira casa pela forma ("el" fica: quem decide é `_artigos_do_espanhol`),
nem o número vira palavra; e a página com as duas formas iguais (Mirkovic) não decide.

A página decide a figurina larga demais (`_figurinas_largas`): as figurinas de um livro têm
todas a mesma largura, e a que passa disso engoliu a letra colada nela ("♘f4" lido "♘4" na
p. 88 do Mirkovic, com confiança alta). Ela não tem sugestão: a revisão a divide.

Cada improvável traz a sugestão quando há uma (`sugestoes`): o painel a põe no campo e o
Enter a ensina.
"""

from __future__ import annotations

import re
import threading
from types import MappingProxyType
from typing import Collection, Dict, FrozenSet, List, Optional, Sequence, Tuple

from abbychess import captura
from abbychess import descritiva as dsc
from abbychess import idioma
from abbychess.modelo import LETRAS_DAS_PECAS

#: Um lance em SAN, com as letras das peças de todos os idiomas (`modelo.LETRAS_DAS_PECAS`, e
#: o P do peão; a figurina vira a letra antes, `core.notacao.FIGURINAS`), o número do lance
#: antes e a pontuação depois: a casa ("Cxh2", "a8=D", "exd6e.p."), a troca entre peças
#: ("NxN", "DxD+", "LxS") ou o roque. Basta reconhecer a palavra, não validar o lance.
_PECA, _PROMOCAO = f"[{LETRAS_DAS_PECAS}P]", f"[{LETRAS_DAS_PECAS}]"
_LANCE = re.compile(rf"^[(\[]?(\d+\.+)?({_PECA}?[a-h]?[1-8]?[x:]?[a-h][1-8](=?{_PROMOCAO})?"
                    rf"(e\.p\.)?|{_PECA}[x:]{_PECA}|[O0][-–—][O0]([-–—][O0])?)"
                    r"[+#‡†]*[!?]*[)\],.;:]*$")


#: Um lance na notação descritiva dos livros em português, espanhol e francês ("P4R", "C3BD",
#: "BxPB", "DxC3T+!", "R3R+desc.", "C3AR", "F4D"): a peça, e a casa com a fileira antes da
#: coluna (T, C, e o B do bispo, o A do alfil ou o F do fou, com o R ou a D do lado; ou D e R
#: sozinhas); a peça pode vir com o lado ("TR") ou com a coluna onde está ("TC"), e com a
#: casa de onde sai entre parênteses ("C(4)2R"); na tomada, com "x" ou "×", a peça tomada e a
#: casa dela, se o livro a dá. A casa sozinha ("4BR.")
#: também, como a "f7" do algébrico. Basta reconhecer: a legalidade e a fila Lances jogam a
#: descritiva por `descritiva`, que sabe o idioma; aqui, sem ele, o B, o A e o F valem juntos.
_COLUNA = r"(?:[TCBAF][RD]?|[RD])"
#: O número antes do lance descritivo: com ponto ou com travessão ("7—P4TD", do Fischer em
#: português); na inglesa, também sem ponto.
_NUMERO_DO_LANCE = r"(?:\d+(?:\.+|[—–]\.*))?"
_NUMERO_DO_LANCE_INGLES = r"(?:\d+(?:[—–]\.*|\.*))?"
_CASA = rf"[1-8]{_COLUNA}"
_PECA_DESCRITIVA = rf"(?:[TCBAF][TCBAF]?[RD]?|[RD]|P{_COLUNA}?)"
_ORIGEM = rf"(?:\((?:{_CASA}|[1-8])\))?"
_LANCE_DESCRITIVO = re.compile(
    rf"^[(\[]?{_NUMERO_DO_LANCE}({_PECA_DESCRITIVA}{_ORIGEM}[-–]?{_CASA}|{_PECA_DESCRITIVA}"
    rf"{_ORIGEM}[x:×]{_PECA_DESCRITIVA}(?:{_CASA})?|{_CASA})(=[DTBCAF])?[+#‡†]*[!?]*"
    r"(desc\.|[ea]\.p\.)?[)\],.;:]*$")
#: O lance na descritiva inglesa ("P-K4", "N-KB3", "Q-R5ch", "QBPxP", "N-B6dis.ch"): a coluna
#: antes da fileira, o hífen, o "Kt" do cavalo e o xeque por extenso (`descritiva`).
_LANCE_DESCRITIVO_INGLES = re.compile(
    rf"^[(\[]?{_NUMERO_DO_LANCE_INGLES}{dsc.NUCLEO_INGLES}{dsc.MARCA_INGLESA}[!?]*(?:e\.p\.)?[)\],.;:]*$")
#: A casa sozinha da descritiva inglesa, na prosa ("a pawn on QB4", "the knight on KB3"), como
#: a latina ("em 3CD") e a "c6" do algébrico.
_CASA_INGLESA_SOLTA = re.compile(rf"^[(\[]?{dsc.CASA_INGLESA}[)\],.;:]*$")


def _e_lance(chars: Sequence[str]) -> bool:
    from core.notacao import FIGURINAS

    return bool(_LANCE.match("".join(FIGURINAS.get(c, c) for c in chars)))


def _e_lance_descritivo(chars: Sequence[str]) -> bool:
    palavra = "".join(chars)
    return bool(_LANCE_DESCRITIVO.match(palavra) or _LANCE_DESCRITIVO_INGLES.match(palavra)
                or _CASA_INGLESA_SOLTA.match(palavra))


def _tipo(c: str) -> str:
    """'d' algarismo, 'M' maiúscula, 'm' minúscula, 'o' o resto (pontuação, vazio, símbolo)."""
    if c and c.isdigit():
        return "d"
    if c and c.isalpha():
        if c.isupper():
            return "M"
        if c.islower():
            return "m"
    return "o"


def _letras_seguidas(tipos: Sequence[str], inicio: int, passo: int) -> int:
    n, k = 0, inicio
    while 0 <= k < len(tipos) and tipos[k] in "Mm":
        n, k = n + 1, k + passo
    return n


#: A letra que um algarismo parece, para a sugestão do algarismo entre letras ("c0l0ca").
_LETRA_DO_ALGARISMO = {"0": "o", "1": "l", "5": "s"}
#: O algarismo que cada letra parece, para a letra onde o lance ou o número pede algarismo.
_ALGARISMO_DA_LETRA = {"l": "1", "I": "1", "|": "1", "O": "0", "o": "0"}
#: Um número solto: o ano ("1997", "1619"), o número do lance ("10."), entre parênteses.
_NUMERO = re.compile(r"^[(\[]?\d{1,4}[.,;:)\]]*$")


def _algarismos_pedidos(chars: Sequence[str]) -> List[Optional[str]]:
    """Para cada glifo, o algarismo que a palavra pede no lugar da letra lida, ou None: só
    quando trocar as letras-algarismo faz da palavra um lance com figurina ou algarismo de
    verdade ("l.♗h7!", "♕el", "l0.f3") ou um número com algarismo de verdade ("l997")."""
    trocas = [_ALGARISMO_DA_LETRA.get(c) for c in chars]
    nada = [None] * len(chars)
    if not any(trocas) or _e_lance(chars):
        return nada
    trocada = [t or c for t, c in zip(trocas, chars)]
    return trocas if _pede_algarismo(chars, trocada) else nada


def _pede_algarismo(chars: Sequence[str], trocada: Sequence[str]) -> bool:
    """Se a palavra `trocada` (as letras-algarismo de `chars` trocadas) é um lance e `chars`
    tem figurina ou algarismo de verdade, ou é um número e `chars` tem algarismo de verdade."""
    from core.notacao import FIGURINAS

    com_algarismo = any(c and c.isdigit() for c in chars)
    com_figurina = any(c in FIGURINAS for c in chars)
    if _e_lance(trocada) and (com_algarismo or com_figurina):
        return True
    return bool(com_algarismo and _NUMERO.match("".join(trocada)))


#: As trocas do OCR na descritiva inglesa (Eagan, *Chess Traps*, pelo Internet Archive): o Q
#: lido O, o 1 lido I, l, | ou i ("Kt-Ktich"), o 5 lido S.
_TROCAS_DA_INGLESA = {"O": "Q", "I": "1", "l": "1", "|": "1", "i": "1", "S": "5"}


def _trocas_da_inglesa(chars: Sequence[str]) -> List[Optional[str]]:
    """Para cada glifo, o que a descritiva inglesa pede no lugar dele ("O--Kt3", "R--BI",
    "Q-KS"), ou None: só quando as trocas fazem da palavra um lance inglês que ela não era. Na
    casa inglesa só cabem K, Q, R, N, B, Kt e um algarismo: a troca é quase certa. A casa
    sozinha só pede o Q no lugar do O ("OB4"): com o algarismo trocado, "OS" e "Ol" virariam
    casas."""
    trocas = [_TROCAS_DA_INGLESA.get(c) for c in chars]
    nada: List[Optional[str]] = [None] * len(chars)
    if not any(trocas) or _e_lance(chars) or _e_lance_descritivo(chars):
        return nada
    if _LANCE_DESCRITIVO_INGLES.match(_trocada(chars, trocas)):
        return trocas
    so_o_q = [t if c == "O" else None for t, c in zip(trocas, chars)]
    return so_o_q if _CASA_INGLESA_SOLTA.match(_trocada(chars, so_o_q)) else nada


def _trocada(chars: Sequence[str], trocas: Sequence[Optional[str]]) -> str:
    return "".join(t or c for t, c in zip(trocas, chars))


def _na_outra_caixa(c: str, maiuscula: bool) -> str:
    """A letra trocada de caixa, com o I e o l que se confundem pelo desenho."""
    if maiuscula:
        return "I" if c == "l" else c.upper()
    return "l" if c == "I" else c.lower()


def julgar_palavra(chars: Sequence[str]) -> List[Optional[str]]:
    """Para cada glifo da palavra: None se ele é provável; senão a sugestão ("" sem uma)."""
    if capturas := captura.maiusculas(chars):
        return captura.julgar(chars, capturas, julgar_palavra)
    saida: List[Optional[str]] = [None] * len(chars)
    algarismos = _algarismos_pedidos(chars)
    if any(algarismos):
        return algarismos
    inglesa = _trocas_da_inglesa(chars)
    if any(inglesa):
        return inglesa
    if _e_lance(chars) or _e_lance_descritivo(chars):
        return saida
    tipos = [_tipo(c) for c in chars]
    _algarismos_entre_letras(chars, tipos, saida)
    _caixas_trocadas(chars, tipos, saida)
    return saida


def _algarismos_entre_letras(chars: Sequence[str], tipos: Sequence[str],
                             saida: List[Optional[str]]) -> None:
    """Na `saida`, a letra que parece cada algarismo de uma série entre letras, no começo
    seguida de duas letras ou mais, ou no fim depois de duas ("c0l0ca", "1ibera", "muit0")."""
    maiuscula = tipos.count("M") > tipos.count("m")
    k = 0
    while k < len(tipos):
        if tipos[k] != "d":
            k += 1
            continue
        fim = _fim_da_serie(tipos, k)
        if _entre_letras(tipos, k, fim):
            for j in range(k, fim + 1):
                letra = _LETRA_DO_ALGARISMO.get(chars[j], "")
                saida[j] = _na_outra_caixa(letra, True) if letra and maiuscula else letra
        k = fim + 1


def _fim_da_serie(tipos: Sequence[str], k: int) -> int:
    """O índice do último algarismo da série que começa em `k`."""
    fim = k
    while fim + 1 < len(tipos) and tipos[fim + 1] == "d":
        fim += 1
    return fim


def _entre_letras(tipos: Sequence[str], k: int, fim: int) -> bool:
    """Se a série de algarismos de `k` a `fim` tem letras dos dois lados, ou duas letras ou
    mais depois dela no começo da palavra, ou antes dela no fim."""
    antes = _letras_seguidas(tipos, k - 1, -1)
    depois = _letras_seguidas(tipos, fim + 1, 1)
    return bool((antes and depois) or (k == 0 and depois >= 2)
                or (fim == len(tipos) - 1 and antes >= 2))


def _caixas_trocadas(chars: Sequence[str], tipos: Sequence[str],
                     saida: List[Optional[str]]) -> None:
    """Na `saida`, a maiúscula depois de uma minúscula numa palavra mais minúscula do que
    maiúscula ("anteS", e não "VITORlOSO") e a minúscula entre maiúsculas ("VITORlOSO")."""
    minuscula = tipos.count("m") > tipos.count("M")
    for k in range(1, len(tipos)):
        if minuscula and tipos[k] == "M" and tipos[k - 1] == "m":
            saida[k] = _na_outra_caixa(chars[k], False)
        elif (tipos[k] == "m" and tipos[k - 1] == "M" and k + 1 < len(tipos)
              and tipos[k + 1] == "M"):
            saida[k] = _na_outra_caixa(chars[k], True)


def improvaveis_na_palavra(chars: Sequence[str]) -> List[bool]:
    """Para cada glifo da palavra (o caractere de cada box, em ordem), se ele é improvável."""
    return [s is not None for s in julgar_palavra(chars)]


# ----------------------------------------------------------------------
# A linha: o mesmo desenho em dois tamanhos ou em duas alturas
# ----------------------------------------------------------------------

#: As letras de mesmo desenho nas duas caixas: só o tamanho diz qual é.
CAIXA_PELO_TAMANHO = frozenset("cosvwxzCOSVWXZ")
#: As letras cuja minúscula não tem haste: o tamanho delas diz a caixa, mesmo quando o
#: desenho também diria (a sugestão da palavra não troca a caixa que a altura confirma).
_CAIXA_NA_ALTURA = frozenset("acemnorsuvwxzACEMNORSUVWXZ")
#: As referências da altura das maiúsculas (sem as de desenho igual, que podem estar trocadas,
#: e sem as que descem) e a da altura do x (as minúsculas sem haste nem cauda).
_ALTAS = frozenset("ABDEFGHIKLMNPRTUYbdhkl")
_BAIXAS = frozenset("aemnru")
_QUE_DESCEM = frozenset("gjpqyQJ,;()[]{}")
#: Quantas linhas da página precisam medir as duas alturas para a razão entre elas valer.
LINHAS_DA_RAZAO = 3
#: Abaixo disto (maiúscula / x), a linha não separa as caixas pelo tamanho.
RAZAO_QUE_SEPARA = 1.2
_APOSTROFOS = frozenset("'’‘")


def _medidas(entries) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """(altura das maiúsculas, altura do x, linha de base) da linha, pelas letras dela."""
    altas = [e.y2 - e.y1 for e in entries if e.char in _ALTAS]
    baixas = [e.y2 - e.y1 for e in entries if e.char in _BAIXAS]
    return _mediana(altas), _mediana(baixas), _mediana(_bases(entries))


def _bases(entries) -> List[int]:
    """O pé das letras e algarismos que não descem."""
    return [e.y2 for e in entries if e.char and e.char[:1].isalnum()
            and e.char not in _QUE_DESCEM]


def _mediana(valores: Sequence[int]) -> Optional[float]:
    """A mediana de duas medidas ou mais; com menos, None."""
    from statistics import median

    return median(valores) if len(valores) >= 2 else None


def _pela_linha(linhas: Sequence[Sequence[Sequence[int]]], por_gid) -> Tuple[dict, dict]:
    """({gid: sugestão}, {gid: maiúscula pela altura}): os glifos que a linha desmente (a
    vírgula no alto e o apóstrofo na base, a letra de `CAIXA_PELO_TAMANHO` do tamanho da outra
    caixa) e, para as letras de `_CAIXA_NA_ALTURA`, a caixa que a altura delas diz."""
    medidas = _medidas_das_linhas(linhas, por_gid)
    razao = _razao_da_pagina(medidas)
    saida, alturas = {}, {}
    for pares, (maiuscula, x, base) in medidas:
        completas = _alturas_completas(maiuscula, x, razao)
        if completas is None:
            continue
        maiuscula, x = completas
        if base is not None and x:
            _virgulas_e_apostrofos(pares, base, x, saida)
        if maiuscula < RAZAO_QUE_SEPARA * x:
            continue
        _caixas_pela_altura(pares, maiuscula, x, alturas)
        _letras_da_outra_caixa(pares, alturas, saida)
    return saida, alturas


def _medidas_das_linhas(linhas: Sequence[Sequence[Sequence[int]]], por_gid) -> list:
    """Para cada linha, os pares (gid, `BoxEntry`) dela e as `_medidas` deles."""
    medidas = []
    for linha in linhas:
        pares = [(g, por_gid[g]) for p in linha for g in p if g in por_gid]
        medidas.append((pares, _medidas([e for _g, e in pares])))
    return medidas


def _razao_da_pagina(medidas: list) -> Optional[float]:
    """A razão x / maiúscula mediana das linhas que medem as duas alturas, se elas são
    `LINHAS_DA_RAZAO` ou mais: ela completa a linha que só mede uma ("oPPOSITIoN", sem
    minúscula de referência)."""
    razoes = sorted(x / m for _p, (m, x, _b) in medidas if m and x)
    return razoes[len(razoes) // 2] if len(razoes) >= LINHAS_DA_RAZAO else None


def _alturas_completas(maiuscula: Optional[float], x: Optional[float],
                       razao: Optional[float]) -> Optional[Tuple[float, float]]:
    """(maiúscula, x) da linha, a que ela não mede pela `razao` da página; None se ela não
    mede nenhuma das duas, ou só uma e a página não tem razão."""
    if (maiuscula is None or x is None) and (razao is None or (maiuscula, x) == (None, None)):
        return None
    maiuscula = maiuscula or x / razao
    return maiuscula, x or maiuscula * razao


def _virgulas_e_apostrofos(pares: list, base: float, x: float, saida: dict) -> None:
    """Na `saida`, o apóstrofo da vírgula no alto e a vírgula do apóstrofo na base."""
    for g, e in pares:
        if e.char == "," and e.y2 < base - 0.5 * x:
            saida[g] = "'"
        elif e.char in _APOSTROFOS and e.y2 > base - 0.25 * x:
            saida[g] = ","


def _caixas_pela_altura(pares: list, maiuscula: float, x: float, alturas: dict) -> None:
    """Em `alturas`, a caixa que a altura diz das letras de `_CAIXA_NA_ALTURA` (True:
    maiúscula); a do meio, entre 40 % e 60 % do caminho do x à maiúscula, fica sem."""
    alta, baixa = x + 0.6 * (maiuscula - x), x + 0.4 * (maiuscula - x)
    for g, e in pares:
        if e.char in _CAIXA_NA_ALTURA:
            altura = e.y2 - e.y1
            if altura >= alta:
                alturas[g] = True
            elif altura <= baixa:
                alturas[g] = False


def _letras_da_outra_caixa(pares: list, alturas: dict, saida: dict) -> None:
    """Na `saida`, a letra de `CAIXA_PELO_TAMANHO` com a altura da outra caixa, trocada."""
    for g, e in pares:
        caixa = alturas.get(g)
        if caixa is not None and e.char in CAIXA_PELO_TAMANHO and caixa != e.char.isupper():
            saida[g] = e.char.swapcase()


def _numeros_soltos(linhas: Sequence[Sequence[Sequence[int]]], char) -> Dict[int, str]:
    """{gid: algarismo} da letra solta que é o número do lance logo depois: separado das
    reticências ("l ...d3", `lances._NUMERO_SEPARADO`) ou partido pelo segmentador ("l
    8.Cg5+", "l .Ae3", "l 1. Ad7"; `_numero_partido`)."""
    saida = {}
    for linha in linhas:
        textos = ["".join(char[g] for g in p) for p in linha]
        for k, palavra in enumerate(linha[:-1]):
            chars = [char[g] for g in palavra]
            if _numero_de_letras(chars) and _lance_logo_depois(linha, textos, k, char):
                saida.update(_letras_algarismo(palavra, chars))
    return saida


def _numero_de_letras(chars: Sequence[str]) -> bool:
    """Se a palavra, com as letras que parecem algarismo trocadas, é um número que não começa
    por 0 ("o ...Cf6" é o artigo)."""
    numero = "".join(_ALGARISMO_DA_LETRA.get(c, c) for c in chars)
    return numero.isdigit() and not numero.startswith("0")


def _lance_logo_depois(linha: Sequence[Sequence[int]], textos: Sequence[str], k: int,
                       char) -> bool:
    """Se depois da palavra `k` vem o resto do número com o lance (`_numeros_soltos`)."""
    return (_lance_das_pretas(linha[k + 1], char)
            or _numero_partido(textos[k + 1], textos[k + 2:k + 3]))


#: O resto do número do lance partido: algarismos (ou nada) e o ponto, e o que vem colado.
_RESTO_DO_NUMERO = re.compile(r"^(\d*)(\.+|…)(.*)$")


def _numero_partido(seguinte: str, depois: Sequence[str]) -> bool:
    """Se a palavra seguinte é o resto do número do lance com o lance: colado ("8.Cg5+",
    ".Ae3,", "7...Rd7,") ou na palavra depois ("1. Ad7"). Sem o lance, "l 6." fica."""
    achado = _RESTO_DO_NUMERO.match(seguinte)
    if achado is None:
        return False
    lance = achado.group(3) or (depois[0] if depois else "")
    return _e_lance(list(lance.rstrip(".,;:!?)")))


def _lance_das_pretas(palavra: Sequence[int], char) -> bool:
    """Se a palavra é um lance depois das reticências ("...d3", "…d3")."""
    depois = "".join(char[g] for g in palavra)
    lance = depois.lstrip(".…")
    if len(depois) - len(lance) < 2 and not depois.startswith("…"):
        return False
    return bool(lance) and _e_lance(list(lance))


def _letras_algarismo(palavra: Sequence[int], chars: Sequence[str]) -> List[Tuple[int, str]]:
    """(gid, algarismo) das letras da palavra que parecem algarismo."""
    return [(g, _ALGARISMO_DA_LETRA[c]) for g, c in zip(palavra, chars)
            if c in _ALGARISMO_DA_LETRA]


#: As letras que o OCR lê no lugar do 1 (sem o "o" do 0: "15.Tf1 o 15.Cf3" é a conjunção).
_LETRAS_DO_UM = {"l": "1", "I": "1", "|": "1"}


def _entre_lances(linhas: Sequence[Sequence[Sequence[int]]], char) -> Dict[int, str]:
    """{gid: "1"} das letras da palavra entre dois lances que, trocadas pelo 1, fazem dela um
    lance ("15.Tf1 Tel 16.Cf3"). Com um lance só ao lado, a palavra pode começar a prosa
    ("15.Tf1 Del mismo modo"), e fica."""
    saida = {}
    for linha in linhas:
        palavras = [[char[g] for g in p] for p in linha]
        for k in range(1, len(linha) - 1):
            if _e_lance(palavras[k - 1]) and _e_lance(palavras[k + 1]):
                saida.update(_uns_da_palavra(linha[k], palavras[k]))
    return saida


def _uns_da_palavra(palavra: Sequence[int], chars: Sequence[str]) -> List[Tuple[int, str]]:
    """(gid, "1") das letras que, trocadas pelo 1, fazem da palavra um lance; nenhum se ela já
    é lance ou se a troca não a faz um."""
    trocas = [_LETRAS_DO_UM.get(c) for c in chars]
    if not any(trocas) or _e_lance(chars) or not _e_lance(_trocada(chars, trocas)):
        return []
    return [(g, t) for g, t in zip(palavra, trocas) if t]


#: As palavras do espanhol que viram casa com o `l` lido `1`, e o que elas são.
_ARTIGOS_DO_ESPANHOL = {"e1": "el", "a1": "al", "de1": "del", "E1": "El", "A1": "Al",
                        "De1": "Del"}
#: Antes delas, a casa é casa: "de el" e "a el" não existem (são "del" e "al").
_ANTES_DA_CASA = frozenset({"de", "a", "casilla", "casillas"})
#: As conjunções que ligam duas casas ("a1 y e1"): depois de uma casa, a outra também é.
_CONJUNCOES = frozenset({"y", "o", "u", "e"})
#: O que segue a casa e não segue o artigo: conjunção, preposição, verbo de ligação, outro
#: artigo ("en e1 la torre"). Na dúvida ("el no") a casa fica. O "que" e o "de" seguem o
#: artigo do relativo ("el que juega", "el de h4"): no Grau eram artigo todas as vezes.
_DEPOIS_DA_CASA = frozenset({
    "y", "o", "u", "e", "ni", "a", "al", "del", "en", "con", "sin", "por", "para",
    "hacia", "hasta", "desde", "sobre", "entre", "contra", "es", "está", "están", "era", "fue",
    "son", "será", "queda", "quedan", "se", "no", "ya", "la", "las", "los", "lo", "el",
    "un", "una", "le", "les", "pero", "como", "donde", "mientras", "si", "sí", "también"})
#: A pontuação em volta da palavra seguinte, que não a faz deixar de ser prosa; o hífen é o
#: da palavra partida no fim da linha ("e1 ca-").
_PONTUACAO = ".,;:!?()«»“”\"'¡¿-­"
#: Quantas palavras comuns do espanhol a página precisa (com o dobro das de outro idioma,
#: `idioma.VANTAGEM`) para o artigo valer. O livro precisa de `idioma.MINIMO`; aqui basta
#: que a prosa da página seja espanhol, e uma página de lances tem pouca prosa.
MINIMO_DO_ESPANHOL = 4


def _artigos_do_espanhol(linhas: Sequence[Sequence[Sequence[int]]], char) -> Dict[int, str]:
    """{gid: "l"} do `1` das casas que, numa página em espanhol, são o artigo lido errado:
    "e1 alfil", "a1 rey", "de1 centro", "De1 mismo modo"."""
    palavras_das_linhas = [["".join(char[g] for g in p) for p in linha] for linha in linhas]
    if not _em_espanhol(palavras_das_linhas):
        return {}
    saida = {}
    for linha, palavras, seguintes in zip(linhas, palavras_das_linhas,
                                          _seguintes(palavras_das_linhas)):
        for k, seguinte in enumerate(seguintes):
            if _e_artigo(palavras, k, seguinte):
                saida.update(_eles_do_artigo(linha[k], char))
    return saida


def _seguintes(palavras_das_linhas: Sequence[Sequence[str]]) -> List[List[str]]:
    """Para cada palavra de cada linha, a que vem depois dela: a da linha, ou a primeira da
    linha de baixo para a última ("" na última da página)."""
    saida = []
    for i, palavras in enumerate(palavras_das_linhas):
        de_baixo = next((ps[0] for ps in palavras_das_linhas[i + 1:] if ps), "")
        saida.append(list(palavras[1:]) + [de_baixo])
    return saida


def _eles_do_artigo(palavra: Sequence[int], char) -> Dict[int, str]:
    """{gid: "l"} dos `1` da palavra."""
    return {g: "l" for g in palavra if char[g] == "1"}


def _em_espanhol(palavras_das_linhas: Sequence[Sequence[str]]) -> bool:
    """Se a prosa da página é espanhol (`MINIMO_DO_ESPANHOL`)."""
    texto = " ".join(p for palavras in palavras_das_linhas for p in palavras)
    return idioma.provavel(texto, minimo=MINIMO_DO_ESPANHOL) == "es"


def _e_artigo(palavras: Sequence[str], k: int, seguinte: str) -> bool:
    """Se a palavra `k` da linha, com a `seguinte` depois dela, é o artigo lido como casa."""
    return (palavras[k] in _ARTIGOS_DO_ESPANHOL and _segue_o_artigo(seguinte)
            and not _casa_pelo_que_vem_antes(palavras, k))


def _segue_o_artigo(seguinte: str) -> bool:
    """Se a palavra seguinte é prosa que segue o artigo, e não a casa ("alfil", "Rey"). Ela
    pode vir com os algarismos que parecem letras ("b1anco", "caba11o"), mas não ser lance
    ("c1") nem só algarismos ("15"). Partida no fim da linha ("es-", "se-"), ela é o começo
    de uma palavra maior, e não o "es" ou o "se" de `_DEPOIS_DA_CASA`."""
    limpa = seguinte.strip(_PONTUACAO)
    if not any(c.isalpha() for c in limpa) or _e_lance(list(limpa)):
        return False
    letras = "".join(_LETRA_DO_ALGARISMO.get(c, c) for c in limpa)
    partida = seguinte.rstrip(".,;:").endswith(("-", "­"))
    return (len(letras) >= 2 and letras.isalpha()
            and (partida or letras.lower() not in _DEPOIS_DA_CASA))


def _casa_pelo_que_vem_antes(palavras: Sequence[str], k: int) -> bool:
    """Se o que vem antes da palavra `k` diz que ela é casa: "de", "a", "casilla", ou a
    conjunção depois de outra casa ("a1 y e1")."""
    if k == 0:
        return False
    anterior = palavras[k - 1].lower()
    if anterior in _ANTES_DA_CASA:
        return True
    return (anterior in _CONJUNCOES and k >= 2
            and _e_lance(list(palavras[k - 2].rstrip(_PONTUACAO))))


# ----------------------------------------------------------------------
# A forma do l e do 1: a altura e a largura que a página mede
# ----------------------------------------------------------------------

#: Quantos l das palavras e quantos 1 dos números a página precisa para medir as duas formas.
FORMAS_DA_PAGINA = 3
#: As letras sem cara de letra na troca do 1: o ordinal ("1º", "1ª") é número.
_ORDINAIS = frozenset("ºª")
#: A dimensão em que as duas formas da página são iguais: ela não vota.
_NAO_SEPARA = "não separa"


def _pela_forma(pagina, linhas: Sequence[Sequence[Sequence[int]]], char,
                julgados: Collection[int]) -> Dict[int, str]:
    """{gid: sugestão} do l e do 1 que a forma desmente: a altura e a largura do glifo, perto
    das do outro na página (`_formas_da_pagina`), onde a troca faz da palavra o que ela não
    era ("1a" é "la", "l" sozinho é "1"; `_troca_pela_forma`). Os já julgados ficam."""
    entry = {b.gid: b.entry for b in pagina.boxes if b.entry.char}
    palavras = [(p, "".join(char[g] for g in p)) for linha in linhas for p in linha]
    formas = _formas_da_pagina(palavras, entry, getattr(pagina, "forma_do_livro", None),
                               julgados)
    saida: Dict[int, str] = {}
    if formas is None:
        return saida
    for linha in linhas:
        saida.update(_pela_forma_na_linha(linha, char, entry, formas, julgados))
    return saida


def _pela_forma_na_linha(linha: Sequence[Sequence[int]], char, entry, formas,
                         julgados: Collection[int]) -> Dict[int, str]:
    """As sugestões de `_pela_forma` numa linha, com as palavras vizinhas de cada uma."""
    textos = ["".join(char[g] for g in p) for p in linha]
    saida: Dict[int, str] = {}
    for k, palavra in enumerate(linha):
        lido = _com_a_forma_do_outro(palavra, entry, formas, julgados)
        if lido:
            vizinhas = textos[max(0, k - 1):k] + textos[k + 1:k + 2]
            saida.update(_troca_pela_forma(palavra, textos[k], char, lido, julgados, vizinhas))
    return saida


def _com_a_forma_do_outro(palavra: Sequence[int], entry, formas,
                          julgados: Collection[int]) -> Optional[str]:
    """O caractere lido ("l" ou "1") do primeiro glifo da palavra com a forma do outro que
    nenhuma regra julgou ainda; None sem um."""
    for g in palavra:
        if g not in julgados and _forma_do_outro(entry.get(g), formas):
            return entry[g].char
    return None


def _dimensoes(e) -> Tuple[int, int]:
    return e.y2 - e.y1, e.x2 - e.x1


def _numero_ou_lance(texto: str) -> bool:
    return bool(_NUMERO.match(texto)) or _e_lance(list(texto))


def _formas_da_pagina(palavras, entry, do_livro=None, fora: Collection[int] = ()
                      ) -> Optional[Tuple[Tuple[float, float], ...]]:
    """((altura, largura) do l, (altura, largura) do 1): as medianas das referências da
    página (`_referencias_da_forma`). Com menos de `FORMAS_DA_PAGINA` de alguma delas, a forma
    do livro (`do_livro`, `resumo_do_livro.forma_do_livro`); None quando as duas formas são
    iguais (Mirkovic, *Chess School 1*): a página que mede e não separa não usa a do livro."""
    do_l, do_um = _referencias_da_forma(palavras, entry, fora)
    if min(len(do_l), len(do_um)) < FORMAS_DA_PAGINA:
        return do_livro
    formas = (_forma_mediana(do_l), _forma_mediana(do_um))
    return None if formas[0] == formas[1] else formas


def _referencias_da_forma(palavras, entry, fora: Collection[int] = ()
                          ) -> Tuple[List[Tuple[int, int]], ...]:
    """(as (altura, largura) do l, as do 1) que o contexto rotula: o l das palavras de três
    letras ou mais e o 1 dos números e lances, sem os glifos `fora`, que o juízo já marcou (o
    "e1" do artigo é lance, e o l dele era 13 das 16 referências do 1 na p. 136 do Grau)."""
    entry = {g: e for g, e in entry.items() if g not in fora}
    do_l: List[Tuple[int, int]] = []
    do_um: List[Tuple[int, int]] = []
    for palavra, texto in palavras:
        if texto.isalpha() and len(texto) >= 3:
            do_l += _dimensoes_dos(palavra, entry, "l")
        elif _numero_ou_lance(texto):
            do_um += _dimensoes_dos(palavra, entry, "1")
    return do_l, do_um


def _dimensoes_dos(palavra: Sequence[int], entry, lido: str) -> List[Tuple[int, int]]:
    """(altura, largura) dos glifos da palavra lidos como `lido`."""
    return [_dimensoes(entry[g]) for g in palavra if g in entry and entry[g].char == lido]


def _forma_mediana(medidas: Sequence[Tuple[int, int]]) -> Tuple[float, float]:
    """(altura, largura) medianas."""
    return _mediana([h for h, _w in medidas]), _mediana([w for _h, w in medidas])


def _forma_do_outro(e, formas) -> bool:
    """Se o l ou o 1 tem a forma do outro: cada dimensão em que as duas formas da página
    diferem vota, e todas concordam."""
    if e is None or e.char not in ("l", "1"):
        return False
    votos = {_voto(v, do_l, do_um) for v, do_l, do_um in zip(_dimensoes(e), *formas)}
    votos.discard(_NAO_SEPARA)
    return votos == {"1" if e.char == "l" else "l"}


def _voto(valor: int, do_l: float, do_um: float) -> Optional[str]:
    """A forma mais perto do valor, "l" ou "1"; None fora das duas (com 1 px de folga) ou no
    meio delas; `_NAO_SEPARA` se as duas são iguais nessa dimensão."""
    if abs(do_l - do_um) < 1:
        return _NAO_SEPARA
    if not min(do_l, do_um) - 1 <= valor <= max(do_l, do_um) + 1:
        return None
    ate_o_l, ate_o_um = abs(valor - do_l), abs(valor - do_um)
    return "l" if ate_o_l < ate_o_um else "1" if ate_o_um < ate_o_l else None


def _troca_pela_forma(palavra: Sequence[int], texto: str, char, lido: str,
                      julgados: Collection[int], vizinhas: Sequence[str]) -> Dict[int, str]:
    """{gid: sugestão} da palavra cujo `lido` tem a forma do outro, se a troca a faz palavra
    ou número (`_letras_pela_forma`, `_algarismos_pela_forma`); nada no número e no lance."""
    if _numero_ou_lance(texto.strip(_PONTUACAO)):
        return {}
    if lido == "1":
        trocas = _letras_pela_forma([g for g in palavra if char[g] not in _PONTUACAO], char)
    else:
        trocas = _algarismos_pela_forma(palavra, texto, char, vizinhas)
    return {g: s for g, s in trocas.items() if g not in julgados}


#: As vogais e o l, depois dos quais o 1 do começo é l ("la", "lo", "llama"); antes de
#: consoante ou de maiúscula ele é o I ("It", "If", "In", "II.").
_DEPOIS_DO_L = frozenset("aeiouáéíóúl")


def _letras_pela_forma(nucleo: Sequence[int], char) -> Dict[int, str]:
    """{gid: letra} dos algarismos da palavra (sem a pontuação), se eles a fazem de letras: o
    1 no começo antes de consoante ou maiúscula é o I ("It"; Aagaard), os
    outros pelo desenho ("1a" é "la", "10s" é "los"). Nada no ordinal ("1º") e na palavra com
    maiúscula depois de minúscula ("11," lido "11S" viraria "llS")."""
    letras = {g: _LETRA_DO_ALGARISMO[char[g]] for g in nucleo if char[g] in _LETRA_DO_ALGARISMO}
    if _e_o_i(nucleo, char):
        letras[nucleo[0]] = "I"
    trocada = "".join(letras.get(g, char[g]) for g in nucleo)
    return letras if _de_letras(trocada) else {}


def _e_o_i(nucleo: Sequence[int], char) -> bool:
    """Se o primeiro glifo é o 1 antes de consoante ou maiúscula: o I ("It", "If")."""
    return (len(nucleo) > 1 and char[nucleo[0]] == "1" and char[nucleo[1]].isalpha()
            and char[nucleo[1]] not in _DEPOIS_DO_L)


def _de_letras(trocada: str) -> bool:
    """Se a palavra trocada é de letras: sem ordinal e sem maiúscula depois de minúscula."""
    return (trocada.isalpha() and not _ORDINAIS & set(trocada)
            and not any(a.islower() and b.isupper() for a, b in zip(trocada, trocada[1:])))


def _algarismos_pela_forma(palavra: Sequence[int], texto: str, char,
                           vizinhas: Sequence[str]) -> Dict[int, str]:
    """{gid: algarismo} das letras da palavra, se elas a fazem número ao lado de outro
    algarismo ("9 l," é "91,", "l 5.♕g5+" é "15."; sem ele, o "l" sozinho pode ser o I do
    inglês: "As Black I would") e sem ser palavra de letras ("el" fica), ou lance com marca de
    lance ("''gl''", "...el+")."""
    limpa = texto.strip(_PONTUACAO)
    trocada = "".join(_ALGARISMO_DA_LETRA.get(c, c) for c in limpa)
    if not (_numero_ao_lado_de_numero(limpa, trocada, vizinhas)
            or _e_lance(list(trocada)) and not texto.strip(".,;:()").isalpha()):
        return {}
    return {g: _ALGARISMO_DA_LETRA[char[g]] for g in palavra if char[g] in _ALGARISMO_DA_LETRA}


def _numero_ao_lado_de_numero(limpa: str, trocada: str, vizinhas: Sequence[str]) -> bool:
    """Se a troca faz número da palavra que não é de letras ("l", e não "lo"), com uma vizinha
    que começa por algarismo ("9 l,", "l 5.♕g5+"; e não "g5-pawn. I am", Aagaard p. 507)."""
    return (trocada.isdigit() and not (limpa.isalpha() and len(limpa) >= 2)
            and any(v.strip(_PONTUACAO)[:1].isdigit() for v in vizinhas))


#: Quanto a figurina pode passar da largura das outras iguais da página, em frações da altura
#: dela: as do Mirkovic variam 2 px em 36, e uma letra colada acrescenta pelo menos um "l".
FOLGA_DA_FIGURINA = 0.2
#: Quantas figurinas iguais a página precisa ter para a mediana delas medir a largura; com
#: menos, a medida é a de todas as figurinas da página.
FIGURINAS_DA_MEDIDA = 3


def _figurinas_largas(pagina) -> FrozenSet[int]:
    """Os gids das figurinas mais largas que as outras da página (`FOLGA_DA_FIGURINA`)."""
    from core.notacao import FIGURINAS

    figurinas = [b for b in pagina.boxes if b.entry.char and b.entry.char in FIGURINAS]
    if len(figurinas) < FIGURINAS_DA_MEDIDA:
        return frozenset()
    medida = _largura_de_cada_figurina(figurinas)
    return frozenset(b.gid for b in figurinas
                     if b.entry.x2 - b.entry.x1
                     > medida[b.entry.char] + FOLGA_DA_FIGURINA * (b.entry.y2 - b.entry.y1))


def _largura_de_cada_figurina(figurinas) -> Dict[str, float]:
    """{figurina: a largura dela na página}: a mediana das iguais, ou a de todas as figurinas
    quando as iguais são menos de `FIGURINAS_DA_MEDIDA`."""
    from statistics import median

    larguras: Dict[str, List[int]] = {}
    for b in figurinas:
        larguras.setdefault(b.entry.char, []).append(b.entry.x2 - b.entry.x1)
    todas = median(w for ws in larguras.values() for w in ws)
    return {c: median(ws) if len(ws) >= FIGURINAS_DA_MEDIDA else todas
            for c, ws in larguras.items()}


#: As últimas páginas julgadas: chave -> {gid: sugestão}, a mais recente no fim. A fila da
#: janela pergunta várias vezes por ação (~2–3 ms cada numa página do livro); a chave custa
#: uma fração disso. Mais de uma: o resumo da página gravada (`improvaveis_da_lista`, com os
#: gids provisórios) julgava no meio, e a fila seguinte refazia a conta.
_JULGADAS: dict = {}
_GUARDADAS = 4
_TRAVA = threading.Lock()


def _chave(pagina) -> tuple:
    """O que a regra lê: o caractere e a caixa de cada glifo, e as decisões de palavra."""
    return (tuple((b.gid, b.entry.char, b.entry.x1, b.entry.y1, b.entry.x2, b.entry.y2,
                   getattr(b.entry, "angulo", 0)) for b in pagina.boxes), pagina.decisoes,
            getattr(pagina, "forma_do_livro", None))


def julgar(pagina) -> Dict[int, str]:
    """{gid: sugestão} dos glifos improváveis da página (`modelo.Pagina`), pelas palavras e
    pelas linhas do Documento (`texto.linhas_dos_gids`); a sugestão é "" quando não há uma."""
    chave = _chave(pagina)
    julgada = _guardada(chave)
    if julgada is None:
        julgada = MappingProxyType(_julgada(pagina))
        _guardar(chave, julgada)
    return julgada


def _guardada(chave: tuple):
    """A página julgada com essa chave, agora a mais recente; None se ela não está guardada."""
    with _TRAVA:
        if (julgada := _JULGADAS.pop(chave, None)) is not None:
            _JULGADAS[chave] = julgada
        return julgada


def _guardar(chave: tuple, julgada) -> None:
    """Guarda a página julgada como a mais recente, e esquece as mais antigas que sobram."""
    with _TRAVA:
        _JULGADAS[chave] = julgada
        while len(_JULGADAS) > _GUARDADAS:
            del _JULGADAS[next(iter(_JULGADAS))]


def _julgada(pagina) -> Dict[int, str]:
    """{gid: sugestão}: pela linha, pela palavra, os números soltos e as figurinas largas."""
    from abbychess import texto as tx

    char = _chars(pagina)
    linhas = tx.linhas_dos_gids(pagina)
    saida, alturas = _pela_linha(linhas, {b.gid: b.entry for b in pagina.boxes
                                          if b.entry.char})
    for linha in linhas:
        for palavra in linha:
            _pela_palavra(palavra, char, alturas, saida)
    saida.update(_numeros_soltos(linhas, char))
    saida.update(_entre_lances(linhas, char))
    saida.update(_artigos_do_espanhol(linhas, char))
    saida.update(_pela_forma(pagina, linhas, char, saida))
    saida.update((g, "") for g in _figurinas_largas(pagina) if g not in saida)
    return saida


def _chars(pagina) -> Dict[int, str]:
    """{gid: caractere} dos glifos e dos virtuais da página."""
    from abbychess import texto as tx

    return tx.chars_dos_gids(pagina, pagina.boxes, [b.entry for b in pagina.boxes])


def _pela_palavra(palavra: Sequence[int], char: Dict[int, str], alturas: dict,
                  saida: dict) -> None:
    """Na `saida`, as sugestões de `julgar_palavra`; a sem sugestão não apaga a da linha."""
    for gid, sugestao in zip(palavra, julgar_palavra([char[g] for g in palavra])):
        if sugestao is None or (gid in saida and not sugestao):
            continue
        if sugestao and _so_falta_o_espaco(sugestao, char[gid], alturas.get(gid)):
            sugestao = ""
        saida[gid] = sugestao


def _so_falta_o_espaco(sugestao: str, atual: str, maiuscula: Optional[bool]) -> bool:
    """"whereWhite": a sugestão só troca a caixa, e a altura da letra confirma a lida (o W
    tem a altura de maiúscula); o que falta é o espaço."""
    return (sugestao.lower() == atual.lower() and sugestao != atual
            and maiuscula == atual.isupper())


def improvaveis(pagina) -> FrozenSet[int]:
    """Os gids dos glifos improváveis da página (`julgar`)."""
    return frozenset(julgar(pagina))


def sugestoes(pagina) -> Dict[int, str]:
    """{gid: o caractere que o contexto sugere} dos improváveis que têm sugestão."""
    return {g: s for g, s in julgar(pagina).items() if s}


_DESENHOS_IGUAIS = ({",", "'", "’", "‘"}, {"l", "I", "|", "1"})


def mesmo_desenho(lido: str, sugestao: str) -> bool:
    """Se o caractere lido e o sugerido têm o mesmo desenho (a vírgula e o apóstrofo, as duas
    caixas de `CAIXA_PELO_TAMANHO`, o l e o 1): ensinar o padrão faria o livro ler
    todos os outros como a sugestão, e a troca é "só esta"."""
    if lido in CAIXA_PELO_TAMANHO and sugestao == lido.swapcase():
        return True
    return any(lido in grupo and sugestao in grupo for grupo in _DESENHOS_IGUAIS)


def volta_pelo_contexto(fonte: str) -> bool:
    """Se um glifo improvável dessa fonte vai para a revisão: tudo menos o confirmado pelo
    usuário e o texto nativo."""
    from abbychess.leitor import FONTE_MANUAL, FONTE_NATIVA

    return fonte not in (FONTE_MANUAL, FONTE_NATIVA)


def improvaveis_da_lista(boxes) -> List[bool]:
    """Para cada `BoxEntry` da lista (a página inteira), se a palavra o desmente e ele volta
    à revisão por isso (`volta_pelo_contexto`)."""
    from abbychess import texto as tx

    pagina = tx.pagina_avulsa(list(boxes))
    contra = improvaveis(pagina)
    return [b.gid in contra and volta_pelo_contexto(b.entry.source) for b in pagina.boxes]


def _pendentes(pagina, limiares, revisados: Sequence[bool]) -> List[bool]:
    from abbychess.leitor import precisa_revisao

    contra = improvaveis(pagina)
    return [not revisado and (precisa_revisao(b.entry.char, b.entry.source, b.entry.confidence,
                                              limiares)
                              or (b.gid in contra and volta_pelo_contexto(b.entry.source)))
            for b, revisado in zip(pagina.boxes, revisados)]


def pendentes(boxes, limiares, revisados: Optional[Sequence[bool]] = None) -> List[bool]:
    """Para cada `BoxEntry` da lista, se ele vai para a revisão: `precisa_revisao` ou
    improvável pela palavra. A lista é a página inteira (as palavras saem dela)."""
    from abbychess import texto as tx

    return _pendentes(tx.pagina_avulsa(list(boxes)), limiares,
                      revisados or [False] * len(boxes))


def pendentes_da_pagina(pagina, limiares) -> List[bool]:
    """`pendentes` para os `Box` da página do modelo, pelos gids dela (as linhas guardadas
    do Documento servem). O revisado nunca conta: decidido não volta (D-5)."""
    return _pendentes(pagina, limiares, [b.revisado for b in pagina.boxes])


def _do_lote(pagina, lidas: Collection[str], novo: str, fora: Collection[int]) -> List[bool]:
    candidatos = _candidatos_do_lote(pagina, lidas, novo, fora)
    if not candidatos:
        return [False] * len(pagina.boxes)
    provaveis = _provaveis_com_a_troca(pagina, candidatos, novo)
    return [b.gid in provaveis for b in pagina.boxes]


def _candidatos_do_lote(pagina, lidas: Collection[str], novo: str,
                        fora: Collection[int]) -> set:
    """Os gids lidos como um de `lidas` que a palavra desmente sem sugestão ou sugerindo
    `novo`, menos os de `fora`, os revisados e os que não voltam pelo contexto."""
    contra = _contra_o_lote(pagina, novo, fora)
    return {b.gid for b in pagina.boxes
            if b.gid in contra and b.entry.char and b.entry.char in lidas and not b.revisado
            and volta_pelo_contexto(b.entry.source)}


def _contra_o_lote(pagina, novo: str, fora: Collection[int]) -> set:
    """Os gids que a página julga improváveis sem sugestão ou sugerindo `novo`, menos os de
    `fora`."""
    return {g for g, sugestao in julgar(pagina).items()
            if g not in fora and (not sugestao or sugestao == novo)}


def _provaveis_com_a_troca(pagina, candidatos: set, novo: str) -> set:
    """Os candidatos que, trocados por `novo`, ficam prováveis na palavra: o "0" de "C0L0CA"
    não vira "o"."""
    from abbychess import texto as tx

    char = _chars(pagina)
    provaveis = set()
    for palavra in tx.palavras_dos_gids(pagina):
        if any(g in candidatos for g in palavra):
            provaveis.update(_provaveis_na_palavra(palavra, candidatos, novo, char))
    return provaveis


def _provaveis_na_palavra(palavra: Sequence[int], candidatos: set, novo: str,
                          char: Dict[int, str]) -> List[int]:
    """Os candidatos da palavra que ficam prováveis nela com todos eles trocados por `novo`."""
    na_palavra = improvaveis_na_palavra([novo if g in candidatos else char[g] for g in palavra])
    return [g for g, improvavel in zip(palavra, na_palavra) if g in candidatos and not improvavel]


def lote(pagina, lidas: Collection[str], novo: str, fora: Collection[int] = ()) -> List[int]:
    """A confusão do livro corrigida em lote (Ctrl+Enter no Glifo): os gids da página lidos
    como um dos caracteres de `lidas` que a palavra desmente e que, trocados por `novo`,
    deixam de ser improváveis; menos os de `fora` (os ensinados). Ficam de fora o que o
    usuário confirmou (manual, revisado) e o nativo: o "0" de "c0l0ca" entra; o de "1.e4",
    o de "10" e o de "C0L0CA" (com `novo` "o"), não."""
    return [b.gid for b, sim in zip(pagina.boxes, _do_lote(pagina, lidas, novo, set(fora)))
            if sim]


def lote_da_lista(boxes, lidas: Collection[str], novo: str,
                  fora: Collection[int] = ()) -> List[int]:
    """`lote` para a lista de `BoxEntry` da página inteira: os índices, e `fora` também."""
    from abbychess import texto as tx

    pagina = tx.pagina_avulsa(list(boxes))
    fora = {pagina.boxes[i].gid for i in fora}
    return [i for i, sim in enumerate(_do_lote(pagina, lidas, novo, fora)) if sim]
