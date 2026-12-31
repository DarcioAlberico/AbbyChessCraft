"""A formatação do editor rico do modo editorial: estilos, formatos de caractere e de
parágrafo, e a tradução entre eles e as propriedades do modelo.

- **Um elemento, um parágrafo do Qt.** O id do elemento mora no formato do bloco
  (``PROP_ID``), com o nome do estilo (``PROP_ESTILO``). As quebras de linha impressas
  (``\\n`` no texto do modelo) são o separador de linha do Qt (U+2028, o Shift+Enter): o
  parágrafo continua um só.
- **A formatação direta** fica no modelo como trechos ``[início, fim]`` do texto: ``negrito``,
  ``italico`` e ``sublinhado`` (os que os exportadores já leem), e ``formatos`` com o resto
  (tachado, sobrescrito, subscrito, fonte, corpo, cor e realce). O que o estilo do parágrafo
  já dá não é gravado como formatação direta: trocar o estilo muda a aparência inteira.
- **A escala** (o zoom do texto) multiplica os corpos e os recuos ao escrever e divide ao
  ler: o modelo guarda sempre pontos.

A página inteira (escrever, ler e aplicar ao modelo) está em ``pagina_editorial``.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Sequence, Tuple

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QTextBlockFormat, QTextCharFormat, QTextFormat, QTextListFormat

from abbychess import formatacao_editorial as fe
from abbychess.app import estilo as tema
from abbychess.modelo_editorial import ElementoEditorial

TIPOS_TEXTO = frozenset({"paragraph", "heading", "note", "caption", "text_run"})
TIPOS_OBJETO = frozenset({"diagram", "image"})
_BASE = int(QTextFormat.Property.UserProperty.value)
PROP_ID = _BASE + 1
PROP_ESTILO = _BASE + 2
PROP_OBJETO = _BASE + 3
SEPARADOR_DE_LINHA = chr(0x2028)
SEPARADOR_DE_PARAGRAFO = chr(0x2029)
OBJETO = chr(0xFFFC)

ALINHAMENTOS = {"left": Qt.AlignmentFlag.AlignLeft, "center": Qt.AlignmentFlag.AlignHCenter,
                "right": Qt.AlignmentFlag.AlignRight, "justify": Qt.AlignmentFlag.AlignJustify}
ESTILOS_DE_LISTA = {
    "disc": QTextListFormat.Style.ListDisc, "circle": QTextListFormat.Style.ListCircle,
    "square": QTextListFormat.Style.ListSquare, "decimal": QTextListFormat.Style.ListDecimal,
    "lower-alpha": QTextListFormat.Style.ListLowerAlpha,
    "upper-alpha": QTextListFormat.Style.ListUpperAlpha,
    "lower-roman": QTextListFormat.Style.ListLowerRoman,
    "upper-roman": QTextListFormat.Style.ListUpperRoman,
}
#: As propriedades de parágrafo que a leitura grava (ou tira, quando iguais às do estilo).
PROPS_DE_BLOCO = ("alinhamento", "recuo", "recuo_primeira", "recuo_direita", "espacamento",
                  "espaco_antes", "espaco_depois", "lista", "nivel_lista")
TRECHOS = ("negrito", "italico", "sublinhado")
COR_PADRAO = tema.TINTA_DO_EDITORIAL.name()
_VA = {"super": QTextCharFormat.VerticalAlignment.AlignSuperScript,
       "sub": QTextCharFormat.VerticalAlignment.AlignSubScript}
_NOME_DO_VA = {v: k for k, v in _VA.items()}


@dataclass(frozen=True)
class Aspecto:
    """A aparência de um estilo de parágrafo, em pontos."""
    fonte: str = "Georgia"
    tamanho: float = 11.0
    negrito: bool = False
    italico: bool = False
    alinhamento: str = "left"
    espacamento: float = 1.0
    antes: float = 0.0
    depois: float = 6.0
    cor: str = ""
    primeira: float = 0.0


def _numero(d: Dict[str, Any], chave: str, padrao: float) -> float:
    valor = d.get(chave)
    return padrao if valor is None else float(valor)


def aspecto(estilos: Dict[str, Dict[str, Any]], nome: str) -> Aspecto:
    d = estilos.get(nome) or estilos.get("Corpo") or {}
    return Aspecto(fonte=str(d.get("font") or "Georgia"), tamanho=_numero(d, "size", 11.0),
                   negrito=bool(d.get("bold")), italico=bool(d.get("italic")),
                   alinhamento=str(d.get("align") or "left"),
                   espacamento=_numero(d, "spacing", 1.0), antes=_numero(d, "space_before", 0.0),
                   depois=_numero(d, "space_after", 6.0), cor=str(d.get("color") or ""),
                   primeira=_numero(d, "first_indent", 0.0))


def aspecto_do_bloco(estilos: Dict[str, Dict[str, Any]], bloco) -> Aspecto:
    return aspecto(estilos, bloco.blockFormat().stringProperty(PROP_ESTILO) or "Corpo")


# ---------------------------------------------------------------- estilo <-> tipo do elemento

_ESTILO_DO_TIPO = {"note": "Nota", "caption": "Legenda", "table": "Tabela"}
_ESTILO_DO_PAPEL = {"header": "Cabeçalho", "footer": "Rodapé"}
_TIPO_DO_ESTILO = {"Nota": "note", "Legenda": "caption", "Corpo": "paragraph",
                   "Cabeçalho": "paragraph", "Rodapé": "paragraph", "Tabela": "paragraph"}
_PAPEL_DO_ESTILO = {"Cabeçalho": "header", "Rodapé": "footer"}


def estilo_do_elemento(e: ElementoEditorial) -> str:
    if e.estilo:
        return e.estilo
    if e.tipo == "heading":
        return f"Título {fe.nivel_do_titulo(e.propriedades.get('nivel', 2) or 2)}"
    return (_ESTILO_DO_TIPO.get(e.tipo) or _ESTILO_DO_PAPEL.get(e.propriedades.get("papel"))
            or "Corpo")


def aplicar_estilo_ao_elemento(e: ElementoEditorial, nome: str) -> None:
    """O estilo e o tipo que ele implica: Título N é heading, Nota é note, Legenda é caption,
    Cabeçalho e Rodapé são parágrafos de margem; um estilo criado pelo usuário só muda o
    estilo."""
    e.estilo = nome
    if e.tipo not in TIPOS_TEXTO or e.tipo == "text_run":
        return
    titulo = re.fullmatch(r"Título (\d)", nome)
    if titulo:
        e.tipo = "heading"
        e.propriedades["nivel"] = int(titulo.group(1))
    elif nome in _TIPO_DO_ESTILO:
        e.tipo = _TIPO_DO_ESTILO[nome]
    papel = _PAPEL_DO_ESTILO.get(nome)
    if papel:
        e.propriedades["papel"] = papel
    elif e.propriedades.get("papel") in _ESTILO_DO_PAPEL:
        e.propriedades["papel"] = "corpo"


# ---------------------------------------------------------------- formatos de caractere

def formato_base(asp: Aspecto, escala: float) -> QTextCharFormat:
    f = QTextCharFormat()
    f.setFontFamilies([asp.fonte])
    f.setFontPointSize(max(1.0, asp.tamanho * escala))
    f.setFontWeight(QFont.Weight.Bold if asp.negrito else QFont.Weight.Normal)
    f.setFontItalic(asp.italico)
    f.setFontUnderline(False)
    f.setFontStrikeOut(False)
    f.setVerticalAlignment(QTextCharFormat.VerticalAlignment.AlignNormal)
    f.setForeground(QColor(asp.cor or COR_PADRAO))
    return f


_APLICADORES = {
    "negrito": lambda f, v, _e: f.setFontWeight(QFont.Weight.Bold if v else QFont.Weight.Normal),
    "italico": lambda f, v, _e: f.setFontItalic(bool(v)),
    "sublinhado": lambda f, v, _e: f.setFontUnderline(bool(v)),
    "tachado": lambda f, v, _e: f.setFontStrikeOut(bool(v)),
    "va": lambda f, v, _e: f.setVerticalAlignment(
        _VA.get(v, QTextCharFormat.VerticalAlignment.AlignNormal)),
    "fonte": lambda f, v, _e: f.setFontFamilies([str(v)]),
    "tamanho": lambda f, v, e: f.setFontPointSize(max(1.0, float(v) * e)),
    "cor": lambda f, v, _e: f.setForeground(QColor(str(v))),
    "fundo": lambda f, v, _e: f.setBackground(QColor(str(v))),
}


def formato_com(base: QTextCharFormat, atributos: Dict[str, Any], escala: float) -> QTextCharFormat:
    f = QTextCharFormat(base)
    for chave, valor in atributos.items():
        aplicar = _APLICADORES.get(chave)
        if aplicar is not None and valor is not None and valor != "":
            aplicar(f, valor, escala)
    return f


def _peso(fmt, asp, _escala):
    negrito = fmt.fontWeight() >= 600
    return {"negrito": negrito} if negrito != asp.negrito else {}


def _inclinacao(fmt, asp, _escala):
    return {"italico": fmt.fontItalic()} if fmt.fontItalic() != asp.italico else {}


def _tracos(fmt, _asp, _escala):
    saida = {}
    if fmt.fontUnderline():
        saida["sublinhado"] = True
    if fmt.fontStrikeOut():
        saida["tachado"] = True
    return saida


def _altura(fmt, _asp, _escala):
    nome = _NOME_DO_VA.get(fmt.verticalAlignment())
    return {"va": nome} if nome else {}


def _familia(fmt, asp, _escala):
    familias = fmt.fontFamilies()
    if isinstance(familias, (list, tuple)) and familias and familias[0] != asp.fonte:
        return {"fonte": str(familias[0])}
    return {}


def _tamanho(fmt, asp, escala):
    if fmt.fontPointSize() <= 0:
        return {}
    real = round(fmt.fontPointSize() / escala * 2) / 2
    return {"tamanho": real} if abs(real - asp.tamanho) >= 0.25 else {}


def _cor(fmt, asp, _escala):
    if not fmt.hasProperty(QTextFormat.Property.ForegroundBrush):
        return {}
    cor = fmt.foreground().color().name().lower()
    return {"cor": cor} if cor != (asp.cor or COR_PADRAO).lower() else {}


def _fundo(fmt, _asp, _escala):
    if not fmt.hasProperty(QTextFormat.Property.BackgroundBrush):
        return {}
    pincel = fmt.background()
    if pincel.style() == Qt.BrushStyle.NoBrush or pincel.color().alpha() == 0:
        return {}
    return {"fundo": pincel.color().name().lower()}


_EXTRATORES = (_peso, _inclinacao, _tracos, _altura, _familia, _tamanho, _cor, _fundo)


def atributos_do_formato(fmt: QTextCharFormat, asp: Aspecto, escala: float) -> Dict[str, Any]:
    """A formatação direta de um fragmento: o que difere do estilo do parágrafo."""
    saida: Dict[str, Any] = {}
    for extrair in _EXTRATORES:
        saida.update(extrair(fmt, asp, escala))
    return saida


# ---------------------------------------------------------------- segmentos <-> propriedades

def _somar(trechos: List[List[int]], ini: int, fim: int) -> None:
    if trechos and trechos[-1][1] == ini:
        trechos[-1][1] = fim
    else:
        trechos.append([ini, fim])


def _somar_formato(formatos: List[list], ini: int, fim: int, resto: Dict[str, Any]) -> None:
    if formatos and formatos[-1][1] == ini and formatos[-1][2] == resto:
        formatos[-1][1] = fim
    else:
        formatos.append([ini, fim, resto])


def _anotar(trechos, formatos, ini: int, fim: int, atributos: Dict[str, Any]) -> None:
    """Negrito, itálico e sublinhado viram trechos; o resto (cor, fonte...), formatos."""
    for chave in TRECHOS:
        if atributos.get(chave) is True:
            _somar(trechos[chave], ini, fim)
    resto = {k: v for k, v in atributos.items() if not (k in TRECHOS and v is True)}
    if resto:
        _somar_formato(formatos, ini, fim, resto)


def props_dos_segmentos(segmentos: Sequence[Tuple[str, Dict[str, Any]]]) -> Dict[str, Any]:
    """O texto e os trechos de formatação de uma lista de (texto, atributos)."""
    texto = ""
    trechos: Dict[str, List[List[int]]] = {k: [] for k in TRECHOS}
    formatos: List[list] = []
    for pedaco, atributos in segmentos:
        if pedaco:
            ini = len(texto)
            texto += pedaco
            _anotar(trechos, formatos, ini, len(texto), atributos)
    return {"text": texto, **trechos, "formatos": formatos}


def _marcas(props: Dict[str, Any]) -> List[Tuple[int, int, Dict[str, Any]]]:
    marcas = [(int(t[0]), int(t[1]), {chave: True})
              for chave in TRECHOS for t in (props.get(chave) or [])]
    marcas += [(int(t[0]), int(t[1]), dict(t[2])) for t in (props.get("formatos") or [])
               if len(t) >= 3 and isinstance(t[2], dict)]
    return marcas


def _atributos_entre(marcas, ini: int, fim: int) -> Dict[str, Any]:
    saida: Dict[str, Any] = {}
    for a, b, atributos in marcas:
        if a <= ini and fim <= b:
            saida.update(atributos)
    return saida


def segmentos_das_props(props: Dict[str, Any]) -> List[Tuple[str, Dict[str, Any]]]:
    """O inverso de ``props_dos_segmentos``: o texto partido onde a formatação muda."""
    texto = str(props.get("text", ""))
    n = len(texto)
    marcas = _marcas(props)
    cortes = sorted({0, n} | {max(0, min(n, p)) for a, b, _ in marcas for p in (a, b)})
    saida = [(texto[i:f], _atributos_entre(marcas, i, f)) for i, f in zip(cortes, cortes[1:])]
    return saida or [("", {})]


# ---------------------------------------------------------------- formatos de parágrafo

def formato_do_bloco(asp: Aspecto, props: Dict[str, Any], escala: float, eid: str,
                     estilo: str) -> QTextBlockFormat:
    b = QTextBlockFormat()
    b.setProperty(PROP_ID, eid)
    b.setProperty(PROP_ESTILO, estilo)
    b.setAlignment(ALINHAMENTOS.get(str(props.get("alinhamento") or asp.alinhamento),
                                    Qt.AlignmentFlag.AlignLeft))
    b.setLeftMargin(_numero(props, "recuo", 0.0) * escala)
    b.setRightMargin(_numero(props, "recuo_direita", 0.0) * escala)
    b.setTextIndent(_numero(props, "recuo_primeira", asp.primeira) * escala)
    espacamento = _numero(props, "espacamento", asp.espacamento) or 1.0
    b.setLineHeight(espacamento * 100, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
    b.setTopMargin(_numero(props, "espaco_antes", asp.antes) * escala)
    b.setBottomMargin(_numero(props, "espaco_depois", asp.depois) * escala)
    return b


def nome_do_alinhamento(alinhamento) -> str:
    valor = int(alinhamento.value if hasattr(alinhamento, "value") else alinhamento)
    for nome in ("justify", "center", "right"):
        if valor & int(ALINHAMENTOS[nome].value) == int(ALINHAMENTOS[nome].value):
            return nome
    return "left"


def _alinhamento_e_recuos(fmt, asp: Aspecto, escala: float) -> Dict[str, Any]:
    saida: Dict[str, Any] = {}
    alinhamento = nome_do_alinhamento(fmt.alignment())
    if alinhamento != asp.alinhamento:
        saida["alinhamento"] = alinhamento
    for chave, valor, padrao in (("recuo", fmt.leftMargin(), 0.0),
                                 ("recuo_direita", fmt.rightMargin(), 0.0),
                                 ("recuo_primeira", fmt.textIndent(), asp.primeira)):
        real = round(valor / escala, 1)
        if abs(real - padrao) >= 0.5:
            saida[chave] = real
    return saida


def _espacos(fmt, asp: Aspecto, escala: float) -> Dict[str, Any]:
    saida: Dict[str, Any] = {}
    if fmt.lineHeightType() == QTextBlockFormat.LineHeightTypes.ProportionalHeight.value:
        espacamento = round(fmt.lineHeight() / 100, 2)
        if abs(espacamento - asp.espacamento) >= 0.01:
            saida["espacamento"] = espacamento
    for chave, valor, padrao in (("espaco_antes", fmt.topMargin(), asp.antes),
                                 ("espaco_depois", fmt.bottomMargin(), asp.depois)):
        real = round(valor / escala, 1)
        if abs(real - padrao) >= 0.5:
            saida[chave] = real
    return saida


def _lista(bloco) -> Dict[str, Any]:
    lista = bloco.textList()
    if lista is None:
        return {}
    estilo = lista.format().style()
    nome = next((k for k, v in ESTILOS_DE_LISTA.items() if v == estilo), "disc")
    return {"lista": nome, "nivel_lista": max(1, lista.format().indent())}


def props_do_bloco(bloco, asp: Aspecto, escala: float) -> Dict[str, Any]:
    """As propriedades de parágrafo do bloco que diferem do estilo (as outras ficam fora)."""
    fmt = bloco.blockFormat()
    return {**_alinhamento_e_recuos(fmt, asp, escala), **_espacos(fmt, asp, escala),
            **_lista(bloco)}


def contar_palavras(texto: str) -> int:
    return len(re.findall(r"\S+", texto))
