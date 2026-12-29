"""Configuração de layout editorial sem alterar a árvore de conteúdo."""
from __future__ import annotations
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, Mapping

if TYPE_CHECKING:                          # o modelo guarda a folha: importá-lo daria um ciclo
    from abbychess.modelo_editorial import DocumentoEditorial

ModoLayout = Literal["fluxo", "pagina"]
#: A folha A4 em pé e o menor lado do texto entre as margens, em centímetros.
A4_CM = (21.0, 29.7)
MENOR_CORPO_CM = 3.0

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
    numerar: bool = True

    def __post_init__(self):
        if self.modo not in ("fluxo", "pagina"):
            raise ValueError("modo de layout deve ser fluxo ou pagina")
        if self.orientacao not in ("retrato", "paisagem"):
            raise ValueError("orientação deve ser retrato ou paisagem")
        if any(valor < 0 or not math.isfinite(valor) for valor in self.margens):
            raise ValueError("margens não podem ser negativas")
        largura, altura = self.papel_cm
        if (largura - self.margem_esquerda - self.margem_direita < MENOR_CORPO_CM
                or altura - self.margem_superior - self.margem_inferior < MENOR_CORPO_CM):
            raise ValueError("as margens não deixam lugar para o texto")

    def to_dict(self) -> dict:
        return {"modo": self.modo, "margem_esquerda": self.margem_esquerda,
                "margem_direita": self.margem_direita, "margem_superior": self.margem_superior,
                "margem_inferior": self.margem_inferior, "cabecalho": self.cabecalho,
                "rodape": self.rodape, "orientacao": self.orientacao, "numerar": self.numerar}

    @property
    def papel_cm(self) -> tuple[float, float]:
        """A largura e a altura da folha, na orientação dela."""
        return A4_CM if self.orientacao == "retrato" else (A4_CM[1], A4_CM[0])

    @property
    def margens(self) -> tuple[float, float, float, float]:
        return (self.margem_esquerda, self.margem_direita,
                self.margem_superior, self.margem_inferior)

    @classmethod
    def from_dict(cls, dados: dict) -> "LayoutEditorial":
        return cls(**{chave: dados[chave] for chave in cls.__dataclass_fields__ if chave in dados})

_TIPO_DO_CAMPO = {"numerar": bool}

def folha_gravada(dados: Any) -> LayoutEditorial:
    """A folha do arquivo da edição. O que não serve levanta ``ValueError`` com o porquê."""
    if not isinstance(dados, Mapping):
        raise ValueError("a folha do documento editorial deve ser objeto")
    try:
        return LayoutEditorial.from_dict({
            chave: _TIPO_DO_CAMPO.get(chave, float if chave.startswith("margem_") else str)(valor)
            for chave, valor in dados.items()})
    except (TypeError, ValueError) as erro:
        raise ValueError(f"folha do documento editorial inválida: {erro}") from erro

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
