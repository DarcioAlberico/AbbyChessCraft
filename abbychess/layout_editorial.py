"""Configuração de layout editorial sem alterar a árvore de conteúdo."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Literal
from abbychess.modelo_editorial import DocumentoEditorial

ModoLayout = Literal["fluxo", "pagina"]

@dataclass(frozen=True)
class LayoutEditorial:
    modo: ModoLayout = "fluxo"
    margem_esquerda: float = 2.2
    margem_direita: float = 2.2
    margem_superior: float = 2.0
    margem_inferior: float = 2.0
    cabecalho: str = ""
    rodape: str = ""
    orientacao: str = "retrato"

    def __post_init__(self):
        if self.modo not in ("fluxo", "pagina"):
            raise ValueError("modo de layout deve ser fluxo ou pagina")
        if self.orientacao not in ("retrato", "paisagem"):
            raise ValueError("orientação deve ser retrato ou paisagem")
        if any(valor < 0 for valor in (self.margem_esquerda, self.margem_direita,
                                       self.margem_superior, self.margem_inferior)):
            raise ValueError("margens não podem ser negativas")

    def to_dict(self) -> dict:
        return {"modo": self.modo, "margem_esquerda": self.margem_esquerda,
                "margem_direita": self.margem_direita, "margem_superior": self.margem_superior,
                "margem_inferior": self.margem_inferior, "cabecalho": self.cabecalho,
                "rodape": self.rodape, "orientacao": self.orientacao}

    @property
    def margens(self) -> tuple[float, float, float, float]:
        return (self.margem_esquerda, self.margem_direita,
                self.margem_superior, self.margem_inferior)

    @classmethod
    def from_dict(cls, dados: dict) -> "LayoutEditorial":
        return cls(**{chave: dados[chave] for chave in cls.__dataclass_fields__ if chave in dados})

def elementos_para_layout(documento: DocumentoEditorial, layout: LayoutEditorial):
    """Retorna a mesma ordem e identidade; paginação é responsabilidade do renderizador."""
    return tuple(documento.elements)

def renderizar(documento: DocumentoEditorial, layout: LayoutEditorial) -> list[dict]:
    """Produz uma representação de apresentação sem alterar texto ou elementos."""
    saida = []
    pagina = 0
    for elemento in documento.elements:
        if elemento.tipo == "page_break":
            pagina += 1
            continue
        saida.append({"pagina": pagina, "id": elemento.id, "tipo": elemento.tipo,
                      "estilo": elemento.estilo, "modo": layout.modo,
                      "margens": layout.margens, "cabecalho": layout.cabecalho,
                      "rodape": layout.rodape})
    return saida

def renderizar_fluxo(documento: DocumentoEditorial) -> list[dict]:
    return renderizar(documento, LayoutEditorial("fluxo"))

def renderizar_pagina(documento: DocumentoEditorial, layout: LayoutEditorial | None = None) -> list[dict]:
    return renderizar(documento, layout or LayoutEditorial("pagina"))
