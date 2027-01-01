"""A formatação do editor do modo editorial no DOCX (``formatacao_editorial``): a direta em
cada run (fonte, tamanho, cor, realce de qualquer cor, tachado, sobrescrito, subscrito) e a de
parágrafo (alinhamento, recuos, espaços). O ``escritor_docx`` importa este módulo só quando
escreve, como faz com o python-docx."""
from __future__ import annotations

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from abbychess.formatacao_editorial import com_formatos, cor_valida, fonte_valida

__all__ = ["OxmlElement", "RGBColor", "celula_de_cabecalho", "com_formatos", "formato_do_paragrafo",
           "formato_do_run", "qn"]

ALINHAMENTOS = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
                "right": WD_ALIGN_PARAGRAPH.RIGHT, "justify": WD_ALIGN_PARAGRAPH.JUSTIFY}
_RECUOS_E_ESPACOS = (("recuo", "left_indent"), ("recuo_direita", "right_indent"),
                     ("recuo_primeira", "first_line_indent"), ("espaco_antes", "space_before"),
                     ("espaco_depois", "space_after"))


def _letra(fonte, atributos: dict) -> None:
    if fonte_valida(atributos.get("fonte")):
        fonte.name = atributos["fonte"]
    if float(atributos.get("tamanho") or 0) > 0:
        fonte.size = Pt(float(atributos["tamanho"]))
    for chave, campo in (("negrito", "bold"), ("italico", "italic")):
        if atributos.get(chave) is not None:
            setattr(fonte, campo, bool(atributos[chave]))


def _tracos(fonte, atributos: dict) -> None:
    if cor_valida(atributos.get("cor")):
        fonte.color.rgb = RGBColor.from_string(atributos["cor"][1:])
    if atributos.get("tachado"):
        fonte.strike = True
    if atributos.get("va") == "super":
        fonte.superscript = True
    elif atributos.get("va") == "sub":
        fonte.subscript = True


def _fundo(run, cor: str) -> None:
    """O realce de qualquer cor: o sombreamento do run (o realce do Word tem 16 cores só)."""
    sombra = OxmlElement("w:shd")
    sombra.set(qn("w:val"), "clear")
    sombra.set(qn("w:color"), "auto")
    sombra.set(qn("w:fill"), cor[1:].upper())
    run.element.get_or_add_rPr().append(sombra)


def formato_do_run(run, atributos: dict) -> None:
    """A formatação direta do editor no run."""
    if not atributos:
        return
    _letra(run.font, atributos)
    _tracos(run.font, atributos)
    if cor_valida(atributos.get("fundo")):
        _fundo(run, atributos["fundo"])


def celula_de_cabecalho(paragrafo) -> None:
    """O parágrafo em negrito (salvo onde o editor o tirou), e a linha da tabela dele marcada
    como cabeçalho: o Word a repete em cada página."""
    for run in paragrafo.runs:
        if run.bold is None:
            run.bold = True
    linha = paragrafo.paragraph_format.element.getparent().getparent()
    if linha.find(qn("w:trPr")) is None:
        props = OxmlElement("w:trPr")
        props.append(OxmlElement("w:tblHeader"))
        linha.insert(0, props)


def formato_do_paragrafo(paragrafo, formato: dict) -> None:
    """Alinhamento, recuos e espaços do editor no parágrafo do Word."""
    if not formato:
        return
    pf = paragrafo.paragraph_format
    if formato.get("alinhamento") in ALINHAMENTOS:
        pf.alignment = ALINHAMENTOS[formato["alinhamento"]]
    for chave, campo in _RECUOS_E_ESPACOS:
        if chave in formato:
            setattr(pf, campo, Pt(float(formato[chave])))
    if float(formato.get("espacamento") or 0) > 0:
        pf.line_spacing = float(formato["espacamento"])
