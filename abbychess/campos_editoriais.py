"""Os campos do intermediário comum (`PaginaExtraida` e os blocos dela) guardados na árvore
editorial, em JSON, para a árvore devolver aos escritores o mesmo que a leitura daria (Dec-ED6).

O JSON não tem tupla, `array` nem dataclass: cada um vai marcado e volta como era. O PNG não
entra (vai a `edicao/recursos/`), nem outro binário. Só classes de `core.` e `abbychess.` voltam
a ser instanciadas: o arquivo é dado, não código."""

from __future__ import annotations

import importlib
import math
from array import array
from dataclasses import fields, is_dataclass
from typing import Any, Iterable

_TUPLA, _ARRAY, _CLASSE = "__tupla__", "__array__", "__classe__"
_MODULOS = ("core.", "abbychess.")
#: Os campos do parágrafo que apontam para o texto lido: saem quando ele muda.
DESLOCAMENTOS_DA_LEITURA = ("inicios", "registros", "pesos", "lacunas", "juncoes", "duvidosos")


def campos_de(objeto, sem: Iterable[str] = ()) -> dict[str, Any]:
    """Os campos da dataclass `objeto` em JSON, menos os de `sem` e os binários."""
    fora = set(sem)
    saida = {}
    for campo in fields(objeto):
        valor = getattr(objeto, campo.name)
        if campo.name not in fora and not isinstance(valor, (bytes, bytearray)):
            saida[campo.name] = _codificar(valor)
    return saida


def classe_de(objeto) -> str:
    tipo = type(objeto)
    return f"{tipo.__module__}.{tipo.__qualname__}"


def valores_de(campos: dict[str, Any]) -> dict[str, Any]:
    """O inverso de `campos_de`: os valores prontos para o construtor."""
    return {nome: _decodificar(valor) for nome, valor in campos.items()}


def classe_por_nome(nome: str):
    """A classe gravada em `nome`, se ela é do projeto; senão None."""
    if not isinstance(nome, str) or not nome.startswith(_MODULOS):
        return None
    modulo, _, qual = nome.rpartition(".")
    try:
        classe = getattr(importlib.import_module(modulo), qual)
    except (ImportError, AttributeError):
        return None
    return classe if is_dataclass(classe) else None


def construir(classe, campos: dict[str, Any], **por_cima):
    """`classe(**campos)` só com os campos que ela tem, e `por_cima` por cima."""
    nomes = {campo.name for campo in fields(classe)}
    valores = {nome: valor for nome, valor in valores_de(campos).items() if nome in nomes}
    valores.update({nome: valor for nome, valor in por_cima.items() if nome in nomes})
    return classe(**valores)


def _sem_nan(valor):
    return None if isinstance(valor, float) and math.isnan(valor) else valor


_CODIFICADORES = (
    (array, lambda v: {_ARRAY: v.typecode, "v": [_sem_nan(x) for x in v]}),
    (tuple, lambda v: {_TUPLA: [_codificar(x) for x in v]}),
    (list, lambda v: [_codificar(x) for x in v]),
    (dict, lambda v: {str(k): _codificar(x) for k, x in v.items()}),
)


def _codificar(valor):
    if is_dataclass(valor) and not isinstance(valor, type):
        return {_CLASSE: classe_de(valor), "campos": campos_de(valor)}
    for tipo, codificar in _CODIFICADORES:
        if isinstance(valor, tipo):
            return codificar(valor)
    return _sem_nan(valor)


def _array(valor):
    nulo = float("nan") if valor[_ARRAY] in "fd" else 0
    return array(valor[_ARRAY], (nulo if x is None else x for x in valor["v"]))


def _objeto(valor):
    classe = classe_por_nome(valor[_CLASSE])
    return None if classe is None else construir(classe, valor.get("campos", {}))


_DECODIFICADORES = (
    (_TUPLA, lambda v: tuple(_decodificar(x) for x in v[_TUPLA])),
    (_ARRAY, _array),
    (_CLASSE, _objeto),
)


def _decodificar(valor):
    if isinstance(valor, list):
        return [_decodificar(x) for x in valor]
    if not isinstance(valor, dict):
        return valor
    for marca, decodificar in _DECODIFICADORES:
        if marca in valor:
            return decodificar(valor)
    return {k: _decodificar(v) for k, v in valor.items()}
