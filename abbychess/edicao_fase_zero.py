"""Contratos sem Qt da fase zero do modo de edição editorial."""
from __future__ import annotations
import hashlib
import io
from dataclasses import dataclass
from typing import Mapping, Sequence
from core.pagina import Figura, PaginaExtraida, Paragrafo, Tabela
from PIL import Image

@dataclass(frozen=True)
class DecisoesFaseZero:
    documento_por: str = "livro"
    permite_edicao: bool = True
    layout_inicial: str = "fluxo"
    permite_sem_origem: bool = True
    arquivo_no_projeto: bool = True
    caminho_unico_de_texto: bool = True
    correcao_na_origem: bool = True
    inclui_nao_revisadas: bool = True
    motor_pdf: str = "QTextDocument"
    validacao_docx: str = "escritor_docx.conferir"

DECISOES_PADRAO = DecisoesFaseZero()

def source_revision(texto_corrigido: str) -> str:
    """Hash estável do texto corrigido de uma página (SHA-256/UTF-8)."""
    if not isinstance(texto_corrigido, str):
        raise TypeError("o texto corrigido precisa ser str")
    return hashlib.sha256(texto_corrigido.encode("utf-8")).hexdigest()

def source_revisions(paginas: Mapping[int, str] | Sequence[str]) -> dict[int, str]:
    itens = paginas.items() if isinstance(paginas, Mapping) else enumerate(paginas)
    return {int(numero): source_revision(texto) for numero, texto in itens}

def texto_da_pagina(pagina: PaginaExtraida) -> str:
    partes = []
    for bloco in pagina.blocos:
        texto = getattr(bloco, "texto", None)
        if texto is not None:
            partes.append(texto)
        elif isinstance(bloco, Tabela):
            partes.extend(celula for linha in bloco.linhas for celula in linha)
    return "\n".join(partes)

def revisoes_das_paginas(paginas: Sequence[PaginaExtraida]) -> dict[int, str]:
    return source_revisions({p.numero: texto_da_pagina(p) for p in paginas})

def casos_sinteticos() -> list[PaginaExtraida]:
    """Livro mínimo que cobre os papéis obrigatórios do M0."""
    png = io.BytesIO()
    Image.new("RGB", (16, 16), "white").save(png, format="PNG")
    return [PaginaExtraida(numero=0, blocos=[
        Paragrafo("Capítulo sintético", titulo=True, nivel=1),
        Paragrafo("Parágrafo corrigido.", inicios=[101], registros=[101], papel="corpo"),
        Paragrafo("Nota de teste", papel="nota"),
        Paragrafo("Legenda do diagrama", papel="legenda"),
        Figura(png.getvalue(), 16, 16, fen="8/8/8/8/8/8/8/8 w - - 0 1", origem="recorte"),
        Tabela([["A", "B"], ["1", "2"]]),
    ]), PaginaExtraida(numero=1, blocos=[
        Paragrafo("Cabeçalho", papel="cabecalho"),
        Paragrafo("Rodapé", papel="rodape"),
        Paragrafo("Elemento manual sem origem", papel="corpo"),
    ])]
