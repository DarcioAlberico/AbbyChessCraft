"""A página cuja leitura mudou depois que a edição a importou (roadmap M6).

A edição guarda, por página, a revisão do texto que ela importou (`source_revision`). Quando
a leitura de agora dá outra revisão, a página mudou: o usuário mantém a edição como está
(a revisão nova passa a ser a dela) ou recria a página a partir da leitura."""

from __future__ import annotations

from typing import Optional

from core.pagina import PaginaExtraida

from abbychess.edicao_fase_zero import revisoes_das_paginas
from abbychess.modelo_editorial import DocumentoEditorial


def revisao_da_leitura(pagina: PaginaExtraida) -> str:
    """A revisão da página como a leitura a dá agora, na mesma conta da importação."""
    return revisoes_das_paginas([pagina])[pagina.numero]


def pagina_mudou(documento: DocumentoEditorial, pid: Optional[int],
                 revisao: Optional[str]) -> bool:
    """Se a leitura da página `pid` mudou desde a edição. A página que a edição não tem, ou
    sem a revisão de agora, não mudou: não há com o que comparar."""
    if pid is None or revisao is None or pid not in documento.source_revision:
        return False
    return documento.source_revision[pid] != revisao


def manter_pagina(documento: DocumentoEditorial, pid: int, revisao: str) -> None:
    """A edição da página fica como está, e a revisão de agora passa a ser a dela."""
    documento.source_revision[pid] = revisao
