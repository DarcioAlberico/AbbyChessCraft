"""O léxico de um idioma, com o dicionário do livro. Sem Qt e sem mais nada do programa: a
verificação e a montagem das linhas (`capitular`) usam o mesmo."""

from __future__ import annotations

import os
import re
from itertools import chain
from pathlib import Path
from typing import Dict, Iterable, Iterator, Optional, Sequence

from core import afixos, lexico

from abbychess import vocabulario_russo
from abbychess.log_em_arquivo import pasta_de_dados

#: Os dicionários Hunspell que o PyBoxEditor não traz: `ferramentas/instalar_modelos.py` os baixa,
#: como foram publicados, para `pasta_do_dicionario`.
BAIXADOS = {"ru": "ru_RU"}


def pasta_do_dicionario(idioma: str) -> Path:
    return pasta_de_dados() / "lexicos" / idioma


def falta_o_dicionario(idioma: str) -> bool:
    """Se o idioma tem dicionário para baixar, e ele não está instalado."""
    return idioma in BAIXADOS and caminho_do_lexico_do_idioma(idioma) is None


def caminho_do_lexico_do_idioma(idioma: str) -> Optional[str]:
    """A lista do idioma em `assets/lexico/` do PyBoxEditor, ou o `.dic` baixado, ou `None`."""
    pasta = os.path.dirname(lexico.CAMINHO_PADRAO)
    idioma = (idioma or "").split("-")[0].lower()
    for nome in (f"{idioma}.txt.gz", f"{idioma}.hunspell.gz"):
        caminho = os.path.join(pasta, nome)
        if idioma and os.path.exists(caminho):
            return caminho
    if idioma in BAIXADOS:
        baixado = pasta_do_dicionario(idioma) / f"{BAIXADOS[idioma]}.dic"
        if baixado.is_file() and baixado.with_suffix(".aff").is_file():
            return str(baixado)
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
    if not (caminho and caminho.endswith((".hunspell.gz", ".dic"))):
        return lexico.carregar(caminho=caminho or nenhum, caminho_usuario=usuario,
                               idioma=idioma, nomes=False)
    flexoes = (_do_hunspell(Path(caminho)) if caminho.endswith(".dic")
               else afixos.Afixos.carregar(caminho))
    lex = lexico.carregar(caminho=nenhum, caminho_usuario=usuario, idioma=idioma, nomes=False)
    lex.palavras.update(flexoes.raizes)
    lex.flexoes = flexoes
    return lex


def _do_hunspell(dic: Path) -> afixos.Afixos:
    """O par `.aff` e `.dic` como foi publicado, mais o vocabulário do xadrez."""
    with dic.with_suffix(".aff").open(encoding="utf-8") as regras, \
            dic.open(encoding="utf-8") as raizes:
        return afixos.Afixos.ler(chain(
            _sem_o_yo(regras), [afixos.SEPARADOR],
            _sem_o_yo(chain(raizes, vocabulario_russo.entradas()))))


def _sem_o_yo(linhas: Iterable[str]) -> Iterator[str]:
    """As linhas, e de novo sem o `ё` as que o têm: os livros imprimem `е` ("еще", "ребенок")."""
    for linha in linhas:
        yield linha
        if "ё" in linha.lower():
            yield linha.replace("ё", "е").replace("Ё", "Е")


def metades_no_fim_da_linha(linhas: Sequence[Sequence[str]], lex) -> Dict[int, str]:
    """As palavras partidas pelo hífen no fim da linha: `{k: palavra inteira}`, para a última da
    linha `k` e a primeira da seguinte, se juntas o léxico as conhece (o critério do core). O
    hífen que a leitura trocou por travessão vale."""
    com_hifen = [[*linha[:-1], re.sub("[–—]$", "-", linha[-1])] if linha else linha
                 for linha in linhas]
    return {j.linha: j.texto for j in lexico.juntar_hifenizadas(com_hifen, lex)}
