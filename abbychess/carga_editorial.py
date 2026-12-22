"""Planejamento de carga do editor para livros editoriais grandes (M4)."""
from __future__ import annotations

import time
from dataclasses import dataclass

from abbychess.modelo_editorial import DocumentoEditorial


@dataclass(frozen=True)
class ResultadoCargaEditorial:
    """Resultado observável da abertura e da estratégia escolhida."""

    documentos: tuple[DocumentoEditorial, ...]
    tempo_ms: float
    por_secao: bool


def carregar_editorial(documento: DocumentoEditorial, *, meta_ms: float = 250.0,
                       tamanho_secao: int = 500) -> ResultadoCargaEditorial:
    """Abre inteiro dentro da meta; fora dela, prepara seções independentes."""
    if meta_ms < 0 or tamanho_secao < 1:
        raise ValueError("meta e tamanho da seção devem ser positivos")
    inicio = time.perf_counter()
    inteiro = documento.clonar()
    tempo_ms = round((time.perf_counter() - inicio) * 1000, 3)
    if tempo_ms <= meta_ms:
        return ResultadoCargaEditorial((inteiro,), tempo_ms, False)
    secoes = dividir_em_secoes(documento, tamanho_secao)
    return ResultadoCargaEditorial(tuple(secoes), tempo_ms, True)


def dividir_em_secoes(documento: DocumentoEditorial,
                      tamanho: int = 500) -> list[DocumentoEditorial]:
    """Divide sem perder estilos, origem, ordem ou identidade dos elementos."""
    if tamanho < 1:
        raise ValueError("tamanho da seção deve ser positivo")
    if not documento.elements:
        return [documento.clonar()]
    return [_secao(documento, inicio, inicio + tamanho)
            for inicio in range(0, len(documento.elements), tamanho)]


def _secao(documento: DocumentoEditorial, inicio: int, fim: int) -> DocumentoEditorial:
    parte = documento.clonar()
    # ElementoEditorial é mutável; recarregar pelo dicionário evita compartilhar estado.
    parte.elements = [type(documento.elements[0]).from_dict(elemento.to_dict())
                      for elemento in documento.elements[inicio:fim]]
    return parte
