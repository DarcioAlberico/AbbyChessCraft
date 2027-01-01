"""A tabela do modo editorial: o texto em ``rows``, a formatação das células em ``celulas``
(``"linha,coluna"`` -> os trechos de negrito, itálico e sublinhado, os ``formatos`` e o
``alinhamento``; só as que têm alguma) e ``cabecalho``, se a primeira linha é o cabeçalho.

O exportador põe as duas últimas na ``core.pagina.Tabela``, como faz com a apresentação da
figura; a tabela da leitura não as tem, e sai como sempre saiu."""
from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

from core.pagina import Paragrafo, Tabela

from abbychess import formatacao_editorial as fe

TRECHOS = ("negrito", "italico", "sublinhado")
#: O que uma célula guarda além do texto.
PROPS_DA_CELULA = (*TRECHOS, "formatos", "alinhamento")
#: O que a tabela guarda além das linhas.
PROPS_DA_TABELA = ("celulas", "cabecalho")


def chave(linha: int, coluna: int) -> str:
    return f"{linha},{coluna}"


def props_da_celula(props: Mapping[str, Any], linha: int, coluna: int, texto: str) -> Dict[str, Any]:
    """A célula como as propriedades de um parágrafo."""
    celulas = props.get("celulas")
    formato = celulas.get(chave(linha, coluna)) if isinstance(celulas, dict) else None
    return {**(formato if isinstance(formato, dict) else {}), "text": texto}


def tabela_das_props(props: Mapping[str, Any]) -> Tabela:
    """A tabela para os escritores, com as células formatadas e as do cabeçalho como parágrafos."""
    tabela = Tabela([list(map(str, linha)) for linha in props.get("rows") or []])
    tabela.cabecalho = bool(props.get("cabecalho"))
    tabela.celulas = {}
    for i, linha in enumerate(tabela.linhas):
        for j, texto in enumerate(linha):
            celula = props_da_celula(props, i, j, texto)
            if len(celula) > 1 or (tabela.cabecalho and i == 0):
                tabela.celulas[i, j] = _paragrafo(celula)
    return tabela


def _paragrafo(celula: Mapping[str, Any]) -> Paragrafo:
    trechos = {nome: [tuple(x) for x in celula.get(nome) or ()] for nome in TRECHOS}
    paragrafo = Paragrafo(texto=celula["text"], negrito=trechos["negrito"], italico=trechos["italico"])
    paragrafo.sublinhado = trechos["sublinhado"]
    paragrafo.formatos = fe.formatos_das_props(celula)
    alinhamento = celula.get("alinhamento")
    paragrafo.formato_do_paragrafo = {"alinhamento": alinhamento} if alinhamento else {}
    return paragrafo


def celula_de(tabela: Tabela, linha: int, coluna: int) -> Optional[Paragrafo]:
    """A célula com formatação (ou do cabeçalho); ``None`` na que é só texto."""
    return getattr(tabela, "celulas", {}).get((linha, coluna))


def tem_cabecalho(tabela: Tabela) -> bool:
    return bool(getattr(tabela, "cabecalho", False))
