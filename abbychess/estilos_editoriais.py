"""Os estilos de parágrafo do modo editorial (Nota, Legenda, Cabeçalho...) nas exportações.

O editor mostra cada parágrafo com a aparência do estilo dele e só guarda no elemento o que
difere dela (``editor_rico``). As saídas precisam então do estilo também: no DOCX ele é um
estilo do Word com o mesmo nome; no HTML, no EPUB e no PDF da CLI, uma classe do CSS.

O "Corpo" e os títulos ficam de fora: cada formato tem o desenho dele para o texto corrido e
para a hierarquia dos títulos. A fonte e o corpo valem em relação aos do "Corpo".
"""
from __future__ import annotations

import re
import unicodedata
import zlib
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, Mapping, Optional

from abbychess import formatacao_editorial as fe
from abbychess.modelo_editorial import DocumentoEditorial, ElementoEditorial

CORPO = "Corpo"
_ESTILO_DO_TIPO = {"note": "Nota", "caption": "Legenda", "table": "Tabela"}
_ESTILO_DO_PAPEL = {"header": "Cabeçalho", "footer": "Rodapé"}


@dataclass(frozen=True)
class Estilo:
    """O estilo como as saídas o escrevem. ``proporcao`` é o corpo dele sobre o do "Corpo";
    ``letra`` e ``paragrafo`` têm as chaves da ``formatacao_editorial``."""
    nome: str
    proporcao: float = 1.0
    letra: Dict[str, Any] = field(default_factory=dict)
    paragrafo: Dict[str, Any] = field(default_factory=dict)


def nome_do_estilo(elemento: ElementoEditorial) -> str:
    """O estilo do elemento; sem um escolhido, o que o tipo ou o papel dele implica."""
    if elemento.estilo:
        return elemento.estilo
    if elemento.tipo == "heading":
        return f"Título {fe.nivel_do_titulo(elemento.propriedades.get('nivel', 2) or 2)}"
    return (_ESTILO_DO_TIPO.get(elemento.tipo)
            or _ESTILO_DO_PAPEL.get(elemento.propriedades.get("papel")) or CORPO)


def _numero(definicao: Mapping[str, Any], chave: str, padrao: float) -> float:
    valor = definicao.get(chave)
    return padrao if valor is None else float(valor)


def _letra(definicao: Mapping[str, Any], corpo: Mapping[str, Any]) -> Dict[str, Any]:
    saida: Dict[str, Any] = {nome: True for nome, chave in (("negrito", "bold"), ("italico", "italic"))
                             if definicao.get(chave)}
    if (definicao.get("font") or "Georgia") != (corpo.get("font") or "Georgia"):
        saida["fonte"] = definicao.get("font") or "Georgia"
    if definicao.get("color"):
        saida["cor"] = definicao["color"]
    return saida


def estilo_do_elemento(elemento: ElementoEditorial,
                       styles: Mapping[str, Mapping[str, Any]]) -> Optional[Estilo]:
    """O estilo que as saídas aplicam; ``None`` no "Corpo", nos títulos, no que não é texto e
    no estilo que o documento não tem (o editor o mostra como "Corpo")."""
    nome = nome_do_estilo(elemento)
    definicao = styles.get(nome)
    if (elemento.tipo == "heading" or elemento.tipo not in fe.TIPOS_COM_TEXTO or nome == CORPO
            or definicao is None):
        return None
    corpo = styles.get(CORPO) or {}
    paragrafo = {"alinhamento": definicao.get("align") or "left",
                 "recuo_primeira": _numero(definicao, "first_indent", 0.0),
                 "espaco_antes": _numero(definicao, "space_before", 0.0),
                 "espaco_depois": _numero(definicao, "space_after", 6.0)}
    if _numero(definicao, "spacing", 1.0) != 1.0:
        paragrafo["espacamento"] = _numero(definicao, "spacing", 1.0)
    proporcao = _numero(definicao, "size", 11.0) / (_numero(corpo, "size", 11.0) or 11.0)
    return Estilo(nome, proporcao, _letra(definicao, corpo), paragrafo)


def estilo_de(bloco) -> Optional[Estilo]:
    """O estilo que o exportador editorial pôs no bloco; ``None`` no da leitura."""
    return getattr(bloco, "estilo_da_edicao", None)


# ---------------------------------------------------------------- CSS (HTML, EPUB e PDF da CLI)

def classe(nome: str) -> str:
    """A classe do estilo, só com letras sem acento, números e hífen; quando o nome não é
    assim, com uma marca dele, para dois nomes parecidos não darem a mesma classe."""
    simples = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    simples = re.sub(r"[^A-Za-z0-9]+", "-", simples).strip("-")
    return f"estilo-{simples}" if simples == nome else f"estilo-{simples}-{zlib.crc32(nome.encode()):08x}"


def atributo_class(bloco) -> str:
    """`` class="..."`` do parágrafo com estilo, ou vazio."""
    estilo = estilo_de(bloco)
    return f' class="{classe(estilo.nome)}"' if estilo is not None else ""


def css(estilos: Iterable[Optional[Estilo]], corpo_pt: float = 0.0) -> str:
    """Uma regra para cada estilo usado, na ordem do nome. O corpo sai em relação ao do texto;
    com ``corpo_pt`` (o do texto), em pontos: o Qt, que mostra a prévia, não lê ``em``."""
    regras = []
    for nome, estilo in sorted({e.nome: e for e in estilos if e is not None}.items()):
        corpo = f"{estilo.proporcao * corpo_pt:.3g}pt" if corpo_pt else f"{estilo.proporcao:.3g}em"
        partes = [f"font-size:{corpo}", fe.css_do_trecho(estilo.letra),
                  fe.css_do_paragrafo(estilo.paragrafo)]
        regras.append(f".{classe(nome)}{{{';'.join(p for p in partes if p)}}}\n")
    return "".join(regras)


def css_das_paginas(paginas: Iterable[Any], corpo_pt: float = 0.0) -> str:
    return css((estilo_de(b) for p in paginas for b in p.blocos), corpo_pt)


def css_do_documento(documento: DocumentoEditorial) -> str:
    return css(estilo_do_elemento(e, documento.styles) for e in documento.elements)
