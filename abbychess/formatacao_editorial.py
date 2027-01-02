"""A formatação feita no editor do modo editorial, levada aos exportadores.

O editor grava, além dos trechos de negrito, itálico e sublinhado, a **formatação direta**
(``formatos``: ``[início, fim, {"cor", "fundo", "fonte", "tamanho", "tachado", "va",
"negrito", "italico"}]``) e a **de parágrafo** (``alinhamento``, ``recuo``, ``recuo_direita``,
``recuo_primeira``, ``espacamento``, ``espaco_antes``, ``espaco_depois``). O exportador põe
as duas no ``Paragrafo`` (``formatos`` e ``formato_do_paragrafo``); daqui saem os cortes dos
trechos e o CSS do HTML e do EPUB. O DOCX aplica as mesmas chaves (``escritor_docx``).
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, Iterator, List, Mapping, Sequence, Tuple

Formato = Dict[str, Any]
Trecho = Tuple[int, int, Formato]

TIPOS_COM_TEXTO = frozenset({"paragraph", "heading", "note", "caption", "text_run"})
PROPS_DE_PARAGRAFO = ("alinhamento", "recuo", "recuo_direita", "recuo_primeira", "espacamento",
                      "espaco_antes", "espaco_depois")
#: A maior largura e a maior altura de um diagrama ou imagem, em pontos: cabem na folha A4.
LARGURA_MAXIMA_PT, ALTURA_MAXIMA_PT = 480.0, 640.0
ALINHAMENTOS = {"left": "left", "center": "center", "right": "right", "justify": "justify"}
_COR = re.compile(r"^#[0-9a-fA-F]{6}$")
_FONTE = re.compile(r"^[\w .\-]{1,60}$")


def cor_valida(valor: Any) -> str:
    """A cor ``#rrggbb``, ou vazio (o que não for cor não chega ao arquivo)."""
    return str(valor) if isinstance(valor, str) and _COR.match(valor) else ""


def fonte_valida(valor: Any) -> str:
    return str(valor) if isinstance(valor, str) and _FONTE.match(valor) else ""


def _numero(valor: Any) -> float:
    try:
        return float(valor)
    except (TypeError, ValueError):
        return 0.0


def formatos_das_props(props: Mapping[str, Any]) -> List[Trecho]:
    """Os ``formatos`` do elemento, conferidos: trechos crescentes com atributos."""
    saida: List[Trecho] = []
    for item in props.get("formatos") or ():
        if isinstance(item, (list, tuple)) and len(item) == 3 and isinstance(item[2], dict):
            inicio, fim = int(_numero(item[0])), int(_numero(item[1]))
            if fim > inicio:
                saida.append((inicio, fim, dict(item[2])))
    return saida


def paragrafo_das_props(props: Mapping[str, Any]) -> Formato:
    return {chave: props[chave] for chave in PROPS_DE_PARAGRAFO if props.get(chave) not in (None, "")}


def alternativo_automatico(props: Mapping[str, Any]) -> str:
    return f"Diagrama de xadrez: {props.get('fen')}"


def alternativo_das_props(props: Mapping[str, Any]) -> str:
    """O texto alternativo escrito à mão; o que o editor pôs sozinho no diagrama não conta."""
    alt = str(props.get("alt") or "")
    return "" if alt == alternativo_automatico(props) else alt


def apresentacao_das_props(props: Mapping[str, Any]) -> Formato:
    """O que o editor escolheu para o diagrama ou a imagem: ``alinhamento`` (sem ele, no
    centro), ``largura_pt`` (na medida da folha), ``legenda`` e ``alt``. Só o que foi escolhido."""
    saida: Formato = {}
    if props.get("alinhamento") in ("left", "right"):
        saida["alinhamento"] = props["alinhamento"]
    largura = _numero(props.get("largura_pt"))
    if largura > 0:
        w, h = _numero(props.get("largura")), _numero(props.get("altura"))
        pela_altura = ALTURA_MAXIMA_PT * w / h if w > 0 and h > 0 else LARGURA_MAXIMA_PT
        saida["largura_pt"] = min(largura, LARGURA_MAXIMA_PT, pela_altura)
    for chave, texto in (("legenda", str(props.get("caption") or "")), ("alt", alternativo_das_props(props))):
        if texto:
            saida[chave] = texto
    return saida


def apresentacao_de(figura) -> Formato:
    """A apresentação que o exportador editorial pôs na ``Figura``; vazia na da leitura."""
    return getattr(figura, "apresentacao", {})


def estilo_da_figura(apresentacao: Formato) -> str:
    """`` style="..."`` do bloco da figura, ou vazio (fica como a folha de estilo manda)."""
    lado = apresentacao.get("alinhamento")
    return f' style="text-align:{lado}"' if lado else ""


def estilo_da_imagem(apresentacao: Formato) -> str:
    largura = apresentacao.get("largura_pt")
    return f' style="width:{largura:g}pt;max-width:100%;height:auto"' if largura else ""


def quebras_da_edicao(bloco) -> bool:
    """As quebras de linha do parágrafo foram postas no editor (o texto corrido não tem
    outras): as saídas as escrevem, mesmo sem as linhas do impresso."""
    return getattr(bloco, "quebras_da_edicao", False)


def linha_em_branco(bloco) -> bool:
    """O parágrafo vazio que o usuário pôs no editor: as saídas o escrevem."""
    return getattr(bloco, "linha_em_branco", False)


def e_linha_em_branco(elemento) -> bool:
    """O parágrafo vazio criado no editor. O que veio do OCR e ficou vazio é texto apagado, e o
    título e o item de lista vazios não têm o que mostrar: esses não saem."""
    return (elemento.tipo in TIPOS_COM_TEXTO and elemento.tipo != "heading" and not elemento.origem
            and not elemento.propriedades.get("lista") and not elemento.texto.strip())


def tem_o_que_escrever(bloco) -> bool:
    """O parágrafo que vai ao arquivo: o que tem texto e a linha em branco do editor."""
    return bool(bloco.texto.strip()) or linha_em_branco(bloco)


#: O espaço que não quebra, e o que o HTML mostra no lugar de uma tabulação.
ESPACO_FIXO, TABULACAO = chr(0xA0), "&#8195;&#8195;"
_ESPACOS_A_MAIS = re.compile(r"^ +| +(?= )", re.M)


def tem_espacos_a_mais(texto: str) -> bool:
    return "\t" in texto or _ESPACOS_A_MAIS.search(texto) is not None


def com_os_espacos(texto: str, bloco) -> str:
    """O texto para o HTML, que junta os espaços seguidos e tira os do começo da linha: esses
    viram espaços que não quebram. O comprimento fica, e com ele os trechos de formatação. Só no
    bloco da edição; o da leitura não muda."""
    if not getattr(bloco, "espacos_da_edicao", False):
        return texto
    return _ESPACOS_A_MAIS.sub(lambda m: ESPACO_FIXO * len(m[0]), texto)


def com_a_tabulacao(pedaco: str, bloco) -> str:
    return pedaco.replace("\t", TABULACAO) if getattr(bloco, "espacos_da_edicao", False) else pedaco


def atributos_em(formatos: Sequence[Trecho], posicao: int) -> Formato:
    saida: Formato = {}
    for inicio, fim, atributos in formatos:
        if inicio <= posicao < fim:
            saida.update(atributos)
    return saida


def com_formatos(trechos: Iterable[Tuple[str, Any]], formatos: Sequence[Trecho]
                 ) -> Iterator[Tuple[str, Any, Formato]]:
    """Os pedaços ``(texto, marca)`` cortados também nos limites dos ``formatos``, cada um
    com os atributos que valem nele. O texto dos pedaços, somado, é o do parágrafo."""
    cortes = sorted({x for inicio, fim, _a in formatos for x in (inicio, fim)})
    posicao = 0
    for pedaco, marca in trechos:
        fim = posicao + len(pedaco)
        inicio = posicao
        for corte in [c for c in cortes if posicao < c < fim] + [fim]:
            yield pedaco[inicio - posicao:corte - posicao], marca, atributos_em(formatos, inicio)
            inicio = corte
        posicao = fim


# ---------------------------------------------------------------- CSS (HTML e EPUB)

#: O corpo do sobrescrito e do subscrito em relação ao do texto (o ``smaller`` do CSS).
_MENOR = 1 / 1.2


def _elevado(atributos: Formato) -> bool:
    return atributos.get("va") in ("super", "sub")


def _css_da_letra(atributos: Formato) -> List[str]:
    regras = []
    if fonte_valida(atributos.get("fonte")):
        regras.append(f"font-family:'{atributos['fonte']}'")
    if _numero(atributos.get("tamanho")) > 0 and not _elevado(atributos):
        regras.append(f"font-size:{_numero(atributos['tamanho']):g}pt")
    if atributos.get("negrito") is not None:
        regras.append("font-weight:" + ("bold" if atributos["negrito"] else "normal"))
    if atributos.get("italico") is not None:
        regras.append("font-style:" + ("italic" if atributos["italico"] else "normal"))
    return regras


def _css_da_cor(atributos: Formato) -> List[str]:
    regras = []
    if cor_valida(atributos.get("cor")):
        regras.append(f"color:{atributos['cor']}")
    if cor_valida(atributos.get("fundo")):
        regras.append(f"background-color:{atributos['fundo']}")
    if atributos.get("tachado"):
        regras.append("text-decoration:line-through")
    if _elevado(atributos):
        tamanho = _numero(atributos.get("tamanho")) * _MENOR
        regras.append(f"vertical-align:{atributos['va']};font-size:" + (f"{tamanho:.4g}pt" if tamanho > 0 else "smaller"))
    return regras


def css_do_trecho(atributos: Formato) -> str:
    return ";".join(_css_da_letra(atributos) + _css_da_cor(atributos))


def css_do_paragrafo(formato: Formato) -> str:
    regras = []
    if formato.get("alinhamento") in ALINHAMENTOS:
        regras.append(f"text-align:{ALINHAMENTOS[formato['alinhamento']]}")
    for chave, propriedade in (("recuo", "margin-left"), ("recuo_direita", "margin-right"),
                               ("recuo_primeira", "text-indent"), ("espaco_antes", "margin-top"),
                               ("espaco_depois", "margin-bottom")):
        if chave in formato:
            regras.append(f"{propriedade}:{_numero(formato[chave]):g}pt")
    if _numero(formato.get("espacamento")) > 0:
        regras.append(f"line-height:{_numero(formato['espacamento']):g}")
    return ";".join(regras)


def com_css(pedaco: str, atributos: Formato) -> str:
    """O pedaço (já escapado) num ``<span style>``, quando há formatação."""
    css = css_do_trecho(atributos)
    return f'<span style="{css}">{pedaco}</span>' if css else pedaco


def atributo_style(formato: Formato) -> str:
    """`` style="..."`` do parágrafo, ou vazio."""
    css = css_do_paragrafo(formato)
    return f' style="{css}"' if css else ""


#: O último nível de título (`<h3>`, Heading 3).
NIVEL_MAXIMO = 3


def nivel_do_titulo(nivel: int) -> int:
    """O nível de título que as saídas escrevem: 1 (capítulo), 2 (seção) ou 3 (subtítulo no
    livro com capítulo marcado)."""
    return min(max(int(nivel), 1), NIVEL_MAXIMO)
