"""As figurinas no texto digitado (§6.4): a letra da peça vira a figurina nos lances que o
usuário mudou, no livro que as imprime."""

from __future__ import annotations

import difflib
import re

from abbychess.modelo import FIGURINAS, letras_das_pecas

#: O lance estrito do core (`core.notacao.RE_LANCE_ESTRITO`) só conhece as letras do inglês;
#: aqui a forma é a mesma, com as letras do idioma do livro (`modelo.PECAS`).
FIGURINAS_BRANCAS = "♔♕♖♗♘"
#: A pontuação colada ao lance na prosa: "(Cf3)", "Cf3,", "Cf3." (a de `core.notacao`).
PONTUACAO_DE_BORDA = ",;:.)(\"'“”‘’[]"


def lance(idioma: str):
    pecas = "|".join(letras_das_pecas(idioma))
    return re.compile(rf"^(\d{{1,3}}\.(?:\.\.)?)?({pecas})([a-h]?[1-8]?[x:]?[a-h][1-8])"
                      rf"(=(?:{pecas}))?([+#]?[!?]{{0,2}}[±∓⩱⩲=∞⯹⇄⇆↑→⟳○⨀⨁]?)$")


def figurinas(token: str, idioma: str) -> str:
    """O token de lance com a letra da peça (e a da promoção) como figurina; os outros
    tokens como vieram. A pontuação de borda fica onde estava."""
    pecas = letras_das_pecas(idioma)
    nucleo = token.lstrip(PONTUACAO_DE_BORDA)
    antes = token[:len(token) - len(nucleo)]
    nucleo = nucleo.rstrip(PONTUACAO_DE_BORDA)
    depois = token[len(antes) + len(nucleo):]
    casou = lance(idioma).match(nucleo)
    if casou is None:
        return token
    numero, peca, resto, promocao, sinais = casou.groups()
    figura = FIGURINAS_BRANCAS[pecas.index(peca)]
    if promocao:
        promocao = "=" + FIGURINAS_BRANCAS[pecas.index(promocao[1:])]
    return f"{antes}{numero or ''}{figura}{resto}{promocao or ''}{sinais}{depois}"


def modo_da_pagina(modo: str, chars) -> str:
    """O modo do livro (§6.4) para a página: "livro" vira "figurinas" se algum glifo dela foi
    lido como figurina, e "letras" se nenhum; os outros modos ficam."""
    if modo != "livro":
        return modo
    return "figurinas" if any(c in FIGURINAS for c in chars) else "letras"


def com_figurinas(novo: str, original: str, idioma: str, modo: str) -> str:
    """O texto da sessão com as figurinas nos tokens de lance que o usuário mudou ou
    digitou (§6.4), se o livro é de figurinas; no modo letras, como foi digitado. Os tokens
    que ficaram iguais e no mesmo lugar não mudam (o "Cf3" que o livro imprime assim)."""
    if modo != "figurinas":
        return novo
    tokens = list(re.finditer(r"\S+", novo))
    iguais = set()
    blocos = difflib.SequenceMatcher(None, original.split(),
                                     [t.group(0) for t in tokens], autojunk=False)
    for bloco in blocos.get_matching_blocks():
        iguais.update(range(bloco.b, bloco.b + bloco.size))
    partes, fim = [], 0
    for k, t in enumerate(tokens):
        partes.append(novo[fim:t.start()])
        partes.append(t.group(0) if k in iguais else figurinas(t.group(0), idioma))
        fim = t.end()
    partes.append(novo[fim:])
    return "".join(partes)
