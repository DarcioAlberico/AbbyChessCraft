"""As imagens da edição na hora de exportar: o diagrama cuja imagem sumiu é desenhado de novo da
posição dele, e o que não tem jeito fica anotado, com a página. Sem isto o DOCX e o EPUB saíam
sem a figura e sem dizer nada."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Iterable, Mapping, Optional

from core import render_diagrama as rd

from abbychess import formatacao_editorial as fe
from abbychess.modelo_editorial import DocumentoEditorial, ElementoEditorial

#: Dos campos da leitura, os que descrevem a imagem perdida e não valem para a redesenhada.
_DA_IMAGEM_PERDIDA = ("largura", "altura", "casas_de_largura", "linhas", "linhas_emolduradas",
                      "fonte", "origem", "aviso")


@dataclass
class Faltas:
    """O que a exportação não achou, por página do arquivo (a primeira é 1)."""

    redesenhados: list[int] = field(default_factory=list)
    diagramas: list[int] = field(default_factory=list)
    imagens: list[int] = field(default_factory=list)

    def perdas(self) -> list[str]:
        """Uma frase por tipo de figura que ficou fora do arquivo."""
        return [f"{len(paginas)} {nome} sem o arquivo da imagem {_nas_paginas(paginas)}"
                for nome, paginas in (("imagem(ns)", self.imagens),
                                      ("diagrama(s)", self.diagramas)) if paginas]

    def avisos(self) -> list[str]:
        """As perdas e os diagramas desenhados de novo."""
        if not self.redesenhados:
            return self.perdas()
        return self.perdas() + [f"{len(self.redesenhados)} diagrama(s) desenhado(s) de novo da "
                                f"posição {_nas_paginas(self.redesenhados)}"]


def _nas_paginas(paginas: Iterable[int]) -> str:
    numeros = sorted(set(paginas))
    lista = ", ".join(map(str, numeros[:10])) + ("…" if len(numeros) > 10 else "")
    return f"({'página' if len(numeros) == 1 else 'páginas'} {lista} da edição)"


def completar(documento: DocumentoEditorial, recursos: Optional[Mapping[str, bytes]]
              ) -> tuple[DocumentoEditorial, dict[str, bytes], Faltas]:
    """O documento e as imagens prontos para exportar, cada imagem pelo id do elemento, e as
    faltas. O `documento` de quem chama não muda: só os elementos redesenhados são trocados."""
    dadas = recursos or {}
    saida, faltas = dict(dadas), Faltas()
    elementos, pagina = [], 1
    for elemento in documento.elements:
        pagina += elemento.tipo == "page_break"
        if elemento.tipo in {"diagram", "image"}:
            elemento = _com_imagem(elemento, dadas, saida, faltas, pagina)
        elementos.append(elemento)
    return replace(documento, elements=elementos), saida, faltas


def _com_imagem(elemento: ElementoEditorial, dadas: Mapping[str, bytes], saida: dict,
                faltas: Faltas, pagina: int) -> ElementoEditorial:
    dados = dadas.get(elemento.propriedades.get("resource") or "") or dadas.get(elemento.id)
    if dados:
        saida[elemento.id] = dados
        return elemento
    if elemento.tipo == "image":
        faltas.imagens.append(pagina)
        return elemento
    desenho = _desenhar(elemento)
    if desenho is None:
        faltas.diagramas.append(pagina)
        return elemento
    faltas.redesenhados.append(pagina)
    redesenhado, saida[elemento.id] = desenho
    return redesenhado


def _desenhar(elemento: ElementoEditorial) -> Optional[tuple[ElementoEditorial, bytes]]:
    """O diagrama com a imagem feita da posição, ou ``None`` se ela não dá um tabuleiro."""
    fen = str(elemento.propriedades.get("fen") or "").strip()
    campos = dict(elemento.metadados.get("campos") or {})
    if not fen:
        return None
    # O sinal de quem joga, só se o livro diz quem é (DEC-06).
    sabido = campos.get("lado_origem", "convencao") != "convencao"
    lado = elemento.propriedades.get("lado_a_jogar") if sabido else None
    try:
        png, largura, altura = rd.desenhar(
            fen, orientacao=campos.get("orientacao") or "branca", lado_a_jogar=lado)
    except (ValueError, rd.FonteDesconhecida, rd.FonteIncompleta):
        return None
    for nome in _DA_IMAGEM_PERDIDA:
        campos.pop(nome, None)
    campos["casas_de_largura"] = largura * 8.0 / rd.lado_efetivo(rd.LADO_PADRAO)
    return replace(
        elemento, metadados={**elemento.metadados, "campos": campos},
        propriedades={**elemento.propriedades, "largura": largura, "altura": altura,
                      "origem_imagem": "render"}), png


def fontes_escolhidas(documento: DocumentoEditorial) -> list[str]:
    """As fontes que o usuário pôs em trechos do texto, em ordem alfabética."""
    return sorted({nome for elemento in documento.elements
                   for _inicio, _fim, atributos in fe.formatos_das_props(elemento.propriedades)
                   if (nome := fe.fonte_valida(atributos.get("fonte")))})
