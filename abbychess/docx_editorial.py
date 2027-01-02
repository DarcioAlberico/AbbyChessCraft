"""A formatação do editor do modo editorial no DOCX (``formatacao_editorial``): os estilos de
parágrafo como estilos do Word (``estilos_editoriais``), a direta em
cada run (fonte, tamanho, cor, realce de qualquer cor, tachado, sobrescrito, subscrito) e a de
parágrafo (alinhamento, recuos, espaços). O ``escritor_docx`` importa este módulo só quando
escreve, como faz com o python-docx."""
from __future__ import annotations

from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from abbychess.estilos_editoriais import Estilo
from abbychess.formatacao_editorial import com_formatos, cor_valida, fonte_valida
from abbychess.listas_editorial import MARCADORES, RECUO_DO_MARCADOR, RECUO_DO_NIVEL, Item

__all__ = ["Estilos", "Numeracao", "OxmlElement", "RGBColor", "celula_de_cabecalho", "com_formatos", "formato_do_paragrafo",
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


def nao_esticar_a_linha_quebrada(paragrafo) -> None:
    """No texto justificado, o Word estica a linha que acaba numa quebra (Shift+Enter); esta
    opção do documento a deixa como o editor a mostra."""
    compat = paragrafo.part.document.settings.element.find(qn("w:compat"))
    if compat is not None and compat.find(qn("w:doNotExpandShiftReturn")) is None:
        compat.insert(0, OxmlElement("w:doNotExpandShiftReturn"))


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
    """Alinhamento, recuos e espaços do editor no parágrafo (ou no estilo) do Word."""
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


class Estilos:
    """Os estilos do editor como estilos de parágrafo do Word, criados quando usados: mudar a
    "Nota" no Word muda todas as notas."""

    def __init__(self, doc):
        self.doc = doc
        self.criados: dict = {}                     # (nome no editor, base) -> estilo do Word

    def do_word(self, estilo: Estilo | None):
        """O estilo do Word para o parágrafo; ``None``, o normal do documento."""
        if estilo is None:
            return None
        return self._sobre(estilo, "Normal")

    def do_titulo(self, estilo: Estilo | None, nivel: int):
        """O título do Word, com o que o usuário mudou nele; o estilo que ele criou sai por cima
        do título, que continua na navegação e no sumário do Word."""
        nome = f"Heading {nivel}"
        if estilo is None:
            return nome
        if not estilo.por_cima:
            return self._sobre(estilo, nome)
        if (nome, nome) not in self.criados:
            self.criados[nome, nome] = self._desenhar(self.doc.styles[nome], estilo)
        return nome

    def _sobre(self, estilo: Estilo, base: str):
        if (estilo.nome, base) not in self.criados:
            self.criados[estilo.nome, base] = self._criar(estilo, base)
        return self.criados[estilo.nome, base]

    def _criar(self, estilo: Estilo, base: str):
        estilos = self.doc.styles
        nome, n = estilo.nome, 1
        while nome in estilos:                      # um estilo do próprio Word com esse nome
            n += 1
            nome = f"{estilo.nome} {n}"
        novo = estilos.add_style(nome, WD_STYLE_TYPE.PARAGRAPH)
        novo.base_style, novo.quick_style = estilos[base], True
        return self._desenhar(novo, estilo)

    def _desenhar(self, do_word, estilo: Estilo):
        if estilo.proporcao is not None:
            corpo = self.doc.styles["Normal"].font.size.pt
            do_word.font.size = Pt(round(corpo * estilo.proporcao * 2) / 2)
        _letra(do_word.font, estilo.letra)
        _tracos(do_word.font, estilo.letra)
        if "fonte" in estilo.letra:                 # a do tema, nos títulos do Word, ganharia dela
            fontes = do_word.element.rPr.rFonts
            for atributo in [a for a in fontes.attrib if a.endswith("Theme")]:
                del fontes.attrib[atributo]
        formato_do_paragrafo(do_word, estilo.paragrafo)
        return do_word


#: Os níveis de uma lista no Word.
_NIVEIS = 9
_FORMATOS_DE_NUMERO = {"decimal": "decimal", "lower-alpha": "lowerLetter", "upper-alpha": "upperLetter",
                       "lower-roman": "lowerRoman", "upper-roman": "upperRoman"}


def _com_valor(pai, nome: str, valor) -> None:
    filho = OxmlElement(nome)
    filho.set(qn("w:val"), str(valor))
    pai.append(filho)


class Numeracao:
    """As listas do editor como listas do Word: uma definição por estilo, e uma numeração por
    lista, que começa no número do primeiro item dela."""

    def __init__(self, doc):
        self.doc = doc
        self.definicoes: dict = {}                  # estilo -> id da definição
        self.listas: dict = {}                      # grupo -> (id da numeração, último número)

    @property
    def raiz(self):
        return self.doc.part.numbering_part.element

    def _definicao(self, estilo: str) -> int:
        if estilo in self.definicoes:
            return self.definicoes[estilo]
        existentes = self.raiz.findall(qn("w:abstractNum"))
        ident = 1 + max((int(a.get(qn("w:abstractNumId"))) for a in existentes), default=-1)
        definicao = OxmlElement("w:abstractNum")
        definicao.set(qn("w:abstractNumId"), str(ident))
        _com_valor(definicao, "w:multiLevelType", "hybridMultilevel")
        for n in range(_NIVEIS):
            definicao.append(self._nivel(estilo, n))
        primeira = self.raiz.find(qn("w:num"))      # as definições vêm antes das numerações
        if primeira is None:
            self.raiz.append(definicao)
        else:
            primeira.addprevious(definicao)
        self.definicoes[estilo] = ident
        return ident

    @staticmethod
    def _nivel(estilo: str, n: int):
        nivel = OxmlElement("w:lvl")
        nivel.set(qn("w:ilvl"), str(n))
        _com_valor(nivel, "w:start", 1)
        _com_valor(nivel, "w:numFmt", _FORMATOS_DE_NUMERO.get(estilo, "bullet"))
        _com_valor(nivel, "w:lvlText", MARCADORES.get(estilo, f"%{n + 1}."))
        _com_valor(nivel, "w:lvlJc", "left")
        props, recuo = OxmlElement("w:pPr"), OxmlElement("w:ind")
        recuo.set(qn("w:left"), str(int(RECUO_DO_NIVEL * (n + 1) * 20)))
        recuo.set(qn("w:hanging"), str(int(RECUO_DO_MARCADOR * 20)))
        props.append(recuo)
        nivel.append(props)
        return nivel

    def _lista(self, item: Item, ilvl: int) -> int:
        """O id da numeração do item: a da lista dele, ou uma nova se ela não o continua."""
        ident, ultimo = self.listas.get(item.grupo, (None, 0))
        if ident is None or item.numero != ultimo + 1:
            num = self.raiz.add_num(self._definicao(item.estilo))
            num.add_lvlOverride(ilvl).add_startOverride(item.numero)
            ident = num.numId
        self.listas[item.grupo] = (ident, item.numero)
        return ident

    def aplicar(self, paragrafo, item: Item, recuo=None) -> None:
        ilvl = min(item.nivel, _NIVEIS) - 1
        props = paragrafo.paragraph_format.element.get_or_add_pPr().get_or_add_numPr()
        props.get_or_add_ilvl().val = ilvl
        props.get_or_add_numId().val = self._lista(item, ilvl)
        formato = paragrafo.paragraph_format        # o recuo é o do nível, mais o do editor
        formato.first_line_indent = None
        formato.left_indent = Pt(RECUO_DO_NIVEL * (ilvl + 1) + float(recuo)) if recuo else None
