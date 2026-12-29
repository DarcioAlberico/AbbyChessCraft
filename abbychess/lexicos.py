"""O léxico de um idioma, com o dicionário do livro. Sem Qt e sem mais nada do programa: a
verificação e a montagem das linhas (`capitular`) usam o mesmo."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable, Optional

from core import afixos, lexico


def caminho_do_lexico_do_idioma(idioma: str) -> Optional[str]:
    """A lista do idioma em `assets/lexico/` do PyBoxEditor, ou `None`."""
    pasta = os.path.dirname(lexico.CAMINHO_PADRAO)
    idioma = (idioma or "").split("-")[0].lower()
    for nome in (f"{idioma}.txt.gz", f"{idioma}.hunspell.gz"):
        caminho = os.path.join(pasta, nome)
        if idioma and os.path.exists(caminho):
            return caminho
    return None


def carregar_lexico(idioma: str = "pt", usuario: Optional[Path] = None,
                    extras: Iterable[Path] = ()):
    """O `core.lexico.Lexico` do idioma, com o dicionário do livro.

    `usuario` é o `lexico.txt` do projeto, que `adicionar` reescreve. `extras`
    são listas só de leitura, como o `.lexico.txt` que o PyBoxEditor guarda ao
    lado do PDF: as palavras delas valem, mas não são copiadas para o projeto.
    Um idioma sem lista dá o léxico vazio, que não sinaliza nada.
    """
    usuario_str = str(usuario) if usuario else None
    lex = _lexico_do_idioma(idioma, usuario_str)
    if lex.palavras and os.path.exists(lexico.CAMINHO_NOMES):
        lex.palavras.update(lexico._ler(lexico.CAMINHO_NOMES))
    for extra in extras:
        if extra and Path(extra).is_file():
            lex.palavras.update(lexico._ler(str(extra)))
    return lex


def _lexico_do_idioma(idioma: str, usuario: Optional[str]):
    """O léxico da lista do idioma (o pacote Hunspell, com as flexões, ou a lista de
    palavras) e do dicionário do livro; sem lista, só o do livro."""
    nenhum = os.path.join(os.path.dirname(lexico.CAMINHO_PADRAO), "nenhum")
    caminho = caminho_do_lexico_do_idioma(idioma)
    if not (caminho and caminho.endswith(".hunspell.gz")):
        return lexico.carregar(caminho=caminho or nenhum, caminho_usuario=usuario,
                               idioma=idioma, nomes=False)
    flexoes = afixos.Afixos.carregar(caminho)
    lex = lexico.carregar(caminho=nenhum, caminho_usuario=usuario, idioma=idioma, nomes=False)
    lex.palavras.update(flexoes.raizes)
    lex.flexoes = flexoes
    return lex
