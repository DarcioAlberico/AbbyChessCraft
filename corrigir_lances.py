"""Correção de lances deformados por OCR.

- Números de lance: 'lo5...' -> '105...'
- Casas dentro dos lances: 'al=♘' -> 'a1=♘'
- 'i' lido como '1' nas palavras (comum em negrito): 'ra1se' -> 'raise'
"""

import re

# Caracteres que o OCR costuma trocar por dígitos nos números de lance
_CONFUSOES = str.maketrans({
    "l": "1", "I": "1", "i": "1", "|": "1",
    "o": "0", "O": "0",
    "S": "5", "B": "8", "Z": "2",
})

# Confusões aceitas quando o "número" não tem nenhum dígito real (ex.: 'lo.')
_SO_LETRAS = set("lIi|oO")

# Confusões na fileira de uma casa (não existe fileira 0, então 'o' fica de fora)
_CONFUSOES_FILEIRA = str.maketrans({
    "l": "1", "I": "1", "i": "1", "|": "1",
    "S": "5", "B": "8", "Z": "2",
})
_FILEIRA = "1-8lIi|SBZ"

_FIGURINAS = "♔♕♖♗♘♙♚♛♜♝♞♟"
_PECAS = _FIGURINAS + "KQRBN"

_RE_NUM_LANCE = re.compile(
    rf"""
    (?<![\w{_PECAS}])                         # início de palavra
    (?P<num>[0-9lIi|oOSBZ]+)                  # número, possivelmente com erro de OCR
    (?P<pontos>\.{{3}}|\.|…)                  # '.', '...' ou '…'
    (?P<esp>\s?)
    (?=[{_PECAS}]|[a-h][{_FILEIRA}x]|[O0]-[O0])  # seguido de um lance
    """,
    re.VERBOSE,
)

_RE_LANCE = re.compile(
    rf"""
    (?<![\w{_PECAS}])
    (?P<peca>[{_PECAS}]?)
    (?P<origem>[a-h]?[{_FILEIRA}]?)           # desambiguação (ex.: ♘bd7, ♖1e2)
    (?P<captura>x?)
    (?P<destino>[a-h][{_FILEIRA}])
    (?P<promo>(?:=[{_PECAS}])?)
    (?P<sufixo>[+#]?[!?]*)
    (?![\w{_PECAS}])
    """,
    re.VERBOSE,
)

# O que vem imediatamente antes de um lance: um número de lance ou outro lance já limpo
_RE_ANTES_DE_LANCE = re.compile(
    rf"(?:\d+(?:\.{{3}}|\.|…)\s?|(?:[a-h][1-8]|O-O(?:-O)?)(?:=[{_PECAS}])?[+#]?[!?]*\s+)$"
)


# Sequência de letras/dígitos contendo um '1' (ex.: 'ra1se', 'a1', '1st')
_RE_PALAVRA_COM_1 = re.compile(r"(?<![^\W_])[^\W_]*1[^\W_]*")
_RE_ORDINAL = re.compile(r"\d+(?:st|nd|rd|th|º|ª)")
_RE_UCI = re.compile(r"(?:[a-h][1-8]){2}[qrbn]?")  # ex.: 'b1c3'


def _corrigir_numero(m: re.Match) -> str:
    bruto = m.group("num")
    if bruto.isdigit():
        return m.group(0)

    if not any(c.isdigit() for c in bruto):
        # Sem nenhum dígito real: só corrige se for claramente um número
        # colado no lance (ex.: 'lo.♔c2'), para não mexer em palavras do texto.
        if m.group("esp") or not set(bruto) <= _SO_LETRAS:
            return m.group(0)

    return bruto.translate(_CONFUSOES) + m.group("pontos") + m.group("esp")


def _corrigir_casa(m: re.Match) -> str:
    origem, destino = m.group("origem"), m.group("destino")
    origem_ok = origem.translate(_CONFUSOES_FILEIRA)
    destino_ok = destino.translate(_CONFUSOES_FILEIRA)
    if origem_ok == origem and destino_ok == destino:
        return m.group(0)

    # Só corrige o que é claramente um lance, para não mexer em palavras
    # como 'al' (et al.) ou 'hi': precisa de uma figurina, captura, promoção
    # ou xeque, ou vir logo depois de um número de lance ou de outro lance.
    peca, sufixo = m.group("peca"), m.group("sufixo")
    tem_marca = ((peca and peca in _FIGURINAS) or m.group("captura")
                 or m.group("promo") or sufixo.startswith(("+", "#")))
    antes = m.string[max(0, m.start() - 15):m.start()]
    if not tem_marca and not _RE_ANTES_DE_LANCE.search(antes):
        return m.group(0)

    return (m.group("peca") + origem_ok + m.group("captura") + destino_ok
            + m.group("promo") + m.group("sufixo"))


def _corrigir_palavra(m: re.Match) -> str:
    palavra = m.group(0)
    # Precisa ter letras, nenhum outro dígito (lances como 'Rf1xf7', '1e4')
    # e não ser ordinal ('1st', '21st') nem lance no formato UCI ('b1c3').
    if (not any(c.isalpha() for c in palavra)
            or any(c.isdigit() and c != "1" for c in palavra)
            or _RE_ORDINAL.fullmatch(palavra) or _RE_UCI.fullmatch(palavra)):
        return palavra

    letras = list(palavra)
    for i, c in enumerate(palavra):
        proxima = palavra[i + 1:i + 2]
        # Só troca o '1' seguido de letra: no fim da palavra ele costuma ser
        # a fileira de uma casa ('a1', '♖e1', 'Kh1').
        if c != "1" or not proxima.isalpha():
            continue
        anterior = palavra[i - 1:i] if i else ""
        maiuscula = proxima.isupper() and (not anterior or anterior.isupper())
        letras[i] = "I" if maiuscula else "i"
    return "".join(letras)


def corrigir_numeros_lances(texto: str) -> str:
    """Corrige números de lances com letras no lugar de dígitos.

    >>> corrigir_numeros_lances("lo5...al=♘! 106.b4 ♘b3+ lo7.♔c2 ♘c5! 1o8.bxc5 ♔xc5")
    '105...al=♘! 106.b4 ♘b3+ 107.♔c2 ♘c5! 108.bxc5 ♔xc5'
    """
    return _RE_NUM_LANCE.sub(_corrigir_numero, texto)


def corrigir_casas_lances(texto: str) -> str:
    """Corrige casas dentro dos lances com letras no lugar da fileira.

    >>> corrigir_casas_lances("105...al=♘! 107.♔c2 ♘cS")
    '105...a1=♘! 107.♔c2 ♘c5'
    """
    return _RE_LANCE.sub(_corrigir_casa, texto)


def corrigir_lances_ocr(texto: str) -> str:
    """Aplica todas as correções: primeiro os números, depois as casas.

    >>> corrigir_lances_ocr("lo5...al=♘!")
    '105...a1=♘!'
    """
    return corrigir_casas_lances(corrigir_numeros_lances(texto))


def corrigir_i_em_palavras(texto: str) -> str:
    """Troca por 'i' o '1' que o OCR leu dentro de palavras (comum em negrito).

    >>> corrigir_i_em_palavras("exerc1se, TH1S 1s a1 ♖e1 1st b1c3")
    'exercise, THIS is a1 ♖e1 1st b1c3'
    """
    return _RE_PALAVRA_COM_1.sub(_corrigir_palavra, texto)


def corrigir_ocr(texto: str) -> str:
    """Aplica todas as correções: lances e 'i' lido como '1' nas palavras.

    >>> corrigir_ocr("lo5...al=♘! Wh1te ra1ses")
    '105...a1=♘! White raises'
    """
    return corrigir_i_em_palavras(corrigir_lances_ocr(texto))


if __name__ == "__main__":
    exemplo = (
        "or to avoid a knight fork.\n"
        "lo5...al=♘!\n"
        "The only move. Black draws.\n"
        "106.b4 ♘b3+ lo7.♔c2 ♘c5! 1o8.bxc5 ♔xc5"
    )
    esperado = (
        "or to avoid a knight fork.\n"
        "105...a1=♘!\n"
        "The only move. Black draws.\n"
        "106.b4 ♘b3+ 107.♔c2 ♘c5! 108.bxc5 ♔xc5"
    )
    resultado = corrigir_lances_ocr(exemplo)
    print(resultado)
    assert resultado == esperado

    # Casos que não devem ser alterados
    for intocado in ["also. e4 is good", "Black draws.", "i.e. the king", "106.b4",
                     "Solo. 12.e4", "Smith et al. 2005", "hi there", "Bal is a name",
                     "1.e4 e5 2.♘f3 ♘c6 3.♗b5 a6"]:
        assert corrigir_lances_ocr(intocado) == intocado, intocado

    # Outras variações de número
    assert corrigir_lances_ocr("I2.♘f3") == "12.♘f3"
    assert corrigir_lances_ocr("2O... ♖e8") == "20... ♖e8"
    assert corrigir_lances_ocr("l5.O-O") == "15.O-O"

    # Outras variações de casa
    assert corrigir_lances_ocr("♖al") == "♖a1"
    assert corrigir_lances_ocr("12.Kgl") == "12.Kg1"
    assert corrigir_lances_ocr("bxcS") == "bxc5"
    assert corrigir_lances_ocr("1.e4 eS") == "1.e4 e5"
    assert corrigir_lances_ocr("♘lc3") == "♘1c3"
    assert corrigir_lances_ocr("hl=♕+") == "h1=♕+"
    assert corrigir_lances_ocr("Bxh7+ Kxh7 Qhl+") == "Bxh7+ Kxh7 Qh1+"

    # 'i' lido como '1' nas palavras
    assert corrigir_ocr("exerc1se") == "exercise"
    assert corrigir_ocr("Wh1te's ra1se 1s 1nev1table.") == "White's raise is inevitable."
    assert corrigir_ocr("TH1S EXERC1SE") == "THIS EXERCISE"
    assert corrigir_ocr("1t") == "it"
    for intocado in ["a1", "♖e1", "Kh1", "Rae1", "e1=♕+", "1.e4 e5", "11.♘f3", "1-0",
                     "1/2-1/2", "1st", "21st", "b1c3", "Nb1d2", "Rf1xf7", "1e4", "105...a1=♘!",
                     "♘1c3", "page 1"]:
        assert corrigir_ocr(intocado) == intocado, intocado
    print("OK")
