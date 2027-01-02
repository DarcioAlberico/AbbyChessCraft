"""Os lances do livro russo que imprime a letra da peça ("Крe8", "Фc3–c7+", "c8Ф") no lugar da
figurina. R7 do `plans/plano-russo.md`.

A rede de glifos não conhece as letras russas e lê "Kpe8" ou "□c3". O leitor de linha as conhece,
mas mistura os alfabetos: "Kpa7", "Φc7" com o fi grego, "Jf7", "Ла5хеб". Aqui o lance fica com a
peça em cirílico e a casa em latino, sem mudar de tamanho (`acertar`).

No livro de figurinas a linha também põe uma letra no lugar delas, e ali vale a rede: quem diz de
qual dos dois é a página é a contagem dos lances (`e_de_letras`)."""

from __future__ import annotations

import re
from typing import Iterable, Optional

_PECA = "(?:[КK][рp]|[ФΦЛJLСCКK])"
_COLUNA, _FILEIRA = "[a-hасеьбдгф]", "[1-8зб]"
_TOMA = "[:x×хX]"
_FIM = r"[+#!?.,;:)\]»\"–—-]*"
#: O que vem antes do lance: a abertura, o número e os pontos ("12.", "...").
_ANTES = r"[(\[«\"]*(?:\d{0,3}\.{1,3})?"
_LANCE = re.compile(
    rf"(?P<antes>{_ANTES})(?P<peca>{_PECA}?)"
    rf"(?P<casas>(?:{_COLUNA}?{_FILEIRA}?{_TOMA}?|{_COLUNA}{_FILEIRA}[–—-]){_COLUNA}{_FILEIRA})"
    rf"(?P<vira>=?[ФΦЛJLСCКK]|)(?P<fim>{_FIM})")
_DA_PECA = str.maketrans("KpΦJLC", "КрФЛЛС")
#: O "д" itálico tem o desenho do "g": só é "d" quando a rede leu "d" (`pela_rede`).
_DA_CASA = str.maketrans("асеьбдгфхX×", "acebbggfxxx")
_DA_FILEIRA = str.maketrans("зб", "36")
_CASA = re.compile(rf"({_COLUNA}?)({_FILEIRA}?)")
#: A casa, com ou sem a letra da peça, como a rede a lê.
_CASA_DA_REDE = re.compile(rf"[(\[«\"]*(?:{_PECA}|[□c])?[a-h][1-8]{_FIM}")
_SO_CASAS = re.compile(rf"[(\[«\"]*[a-h][1-8](?:[–—-][a-h][1-8])?{_FIM}")
_FIGURINA = re.compile(r"[♔-♟][a-h1-8]?[:x]?[a-h][1-8]")


def acertar(palavra: str) -> Optional[str]:
    """O lance com a letra da peça, ou a captura do peão, cada letra no alfabeto dela; `None` se
    a palavra não é isso. Do tamanho da palavra dada."""
    achado = _LANCE.fullmatch(palavra)
    if achado is None or not any(c in "12345678" for c in achado["casas"]):
        return None
    if not (achado["peca"] or achado["vira"] or re.search(_TOMA, achado["casas"])):
        return None
    casas = _CASA.sub(lambda m: m[1].translate(_DA_CASA) + m[2].translate(_DA_FILEIRA),
                      achado["casas"]).translate(_DA_CASA)
    return (achado["antes"] + achado["peca"].translate(_DA_PECA) + casas
            + achado["vira"].translate(_DA_PECA) + achado["fim"])


def tem_letra(palavra: str) -> bool:
    """O lance com a letra da peça, já acertado."""
    return acertar(palavra) == palavra and any(c in "КФЛС" for c in palavra)


def e_de_letras(da_rede: Iterable[str], da_linha: Iterable[str]) -> bool:
    """A página imprime as letras das peças: a linha lê bem mais lances com letra do que a rede
    com figurina. No livro de figurinas, a linha lê uma letra falsa em cada uma delas."""
    letras = sum(tem_letra(acertar(p) or "") for p in da_linha)
    return letras >= 2 and letras > 2 * sum(bool(_FIGURINA.search(p)) for p in da_rede)


def casa_so_na_rede(da_rede: str, da_linha: str) -> bool:
    """A rede leu uma casa ("a6;"), e a linha, duas letras ("аб;")."""
    return (_CASA_DA_REDE.fullmatch(da_rede) is not None
            and not any(c.isdigit() for c in da_linha))


def da_rede(palavra: str) -> Optional[str]:
    """O lance que ficou com a leitura da rede ("Kpc6", "□pd8", "cc3"), acertado."""
    certo = re.sub(rf"^({_ANTES})□p(?=[a-h])", r"\1Kp", palavra)
    return acertar(re.sub(rf"^({_ANTES})c(?=[a-h][1-8])", r"\1C", certo))


def e_casa(palavra: str) -> bool:
    """A casa sozinha, ou o caminho de uma a outra ("f4", "h8-f8;")."""
    return _SO_CASAS.fullmatch(palavra) is not None


def pela_rede(lida: str, certa: str, da_rede: str) -> str:
    """A letra que a linha leu e a que ela vale no lance: o "д" é "d" se a rede leu "d"."""
    return "d" if (lida, certa, da_rede) == ("д", "g", "d") else certa
