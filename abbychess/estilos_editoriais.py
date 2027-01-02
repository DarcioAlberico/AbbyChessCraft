"""Os estilos de parágrafo do modo editorial (Nota, Legenda, Cabeçalho...) nas exportações.

O editor mostra cada parágrafo com a aparência do estilo dele e só guarda no elemento o que
difere dela (``editor_rico``). As saídas precisam então do estilo também: no DOCX ele é um
estilo do Word com o mesmo nome; no HTML, no EPUB e no PDF da CLI, uma classe do CSS.

No "Corpo", nos títulos e nas tabelas cada formato tem o desenho dele: desses, só sai o que o
usuário mudou no estilo ("Estilos do livro…"). O corpo da letra vale em relação ao do "Corpo" de
fábrica, o do texto de cada formato.
"""
from __future__ import annotations

import re
import unicodedata
import zlib
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Dict, Iterable, Mapping, Optional

from abbychess import formatacao_editorial as fe
from abbychess.modelo_editorial import (LINHAS_IMPRESSAS, DocumentoEditorial, ElementoEditorial,
                                        estilos_de_fabrica)

CORPO, TABELA = "Corpo", "Tabela"
TITULO = re.compile(r"Título (\d)")
#: O que uma definição sem a chave vale, como o editor a mostra.
PADRAO = {"font": "Georgia", "size": 11.0, "bold": False, "italic": False, "color": "", "align": "left",
          "first_indent": 0.0, "spacing": 1.0, "space_before": 0.0, "space_after": 6.0}
_ESTILO_DO_TIPO = {"note": "Nota", "caption": "Legenda", "table": "Tabela"}
_ESTILO_DO_PAPEL = {"header": "Cabeçalho", "footer": "Rodapé"}


@dataclass(frozen=True)
class Estilo:
    """O estilo como as saídas o escrevem. ``proporcao`` é o corpo da letra sobre o do texto do
    formato (``None``, o que o formato dá); ``letra`` e ``paragrafo`` têm as chaves da
    ``formatacao_editorial``; ``por_cima``, só o que muda o desenho que o formato já tem."""
    nome: str
    proporcao: Optional[float] = 1.0
    letra: Dict[str, Any] = field(default_factory=dict)
    paragrafo: Dict[str, Any] = field(default_factory=dict)
    por_cima: bool = False


def nome_do_estilo(elemento: ElementoEditorial) -> str:
    """O estilo do elemento; sem um escolhido, o que o tipo ou o papel dele implica."""
    if elemento.estilo:
        return elemento.estilo
    if elemento.tipo == "heading":
        return f"Título {fe.nivel_do_titulo(elemento.propriedades.get('nivel', 2) or 2)}"
    return (_ESTILO_DO_TIPO.get(elemento.tipo)
            or _ESTILO_DO_PAPEL.get(elemento.propriedades.get("papel")) or CORPO)


def completa(definicao: Mapping[str, Any]) -> Dict[str, Any]:
    """A definição com todas as chaves."""
    return {chave: padrao if definicao.get(chave) is None else type(padrao)(definicao[chave])
            for chave, padrao in PADRAO.items()}


@lru_cache(maxsize=None)
def _fabrica(linhas: str) -> Dict[str, Dict[str, Any]]:
    return {nome: completa(d) for nome, d in estilos_de_fabrica(linhas).items()}


def mudancas(nome: str, definicao: Mapping[str, Any], linhas: str) -> Dict[str, Any]:
    """O que a definição tem de diferente do estilo de fábrica; tudo, no estilo do usuário."""
    agora, fabrica = completa(definicao), _fabrica(linhas).get(nome, {})
    return {chave: valor for chave, valor in agora.items()
            if chave not in fabrica or fabrica[chave] != valor}


def com_os_do_usuario(antigo: DocumentoEditorial, novo: DocumentoEditorial) -> Dict[str, Dict[str, Any]]:
    """Os estilos do documento ``novo`` com o que o usuário mudou e criou no ``antigo``."""
    saida = {nome: dict(definicao) for nome, definicao in novo.styles.items()}
    for nome, definicao in antigo.styles.items():
        mudou = mudancas(nome, definicao, antigo.linhas)
        if mudou:
            saida[nome] = {**saida.get(nome, {}), **mudou}
    return saida


def _inteiro(nome: str, d: Mapping[str, Any]) -> Estilo:
    letra: Dict[str, Any] = {chave: True for chave, campo in (("negrito", "bold"), ("italico", "italic"))
                             if d[campo]}
    if d["font"] != PADRAO["font"]:
        letra["fonte"] = d["font"]
    if d["color"]:
        letra["cor"] = d["color"]
    paragrafo = {"alinhamento": d["align"], "recuo_primeira": d["first_indent"],
                 "espaco_antes": d["space_before"], "espaco_depois": d["space_after"]}
    if d["spacing"] != 1.0:
        paragrafo["espacamento"] = d["spacing"]
    return Estilo(nome, d["size"] / PADRAO["size"], letra, paragrafo)


_LETRA = {"bold": "negrito", "italic": "italico", "font": "fonte", "color": "cor"}
_PARAGRAFO = {"align": "alinhamento", "first_indent": "recuo_primeira", "spacing": "espacamento",
              "space_before": "espaco_antes", "space_after": "espaco_depois"}
_DA_TABELA = {*_LETRA, "size", "align"}


def _com_as_chaves(nomes: Mapping[str, str], valores: Mapping[str, Any]) -> Dict[str, Any]:
    return {nomes[chave]: valor for chave, valor in valores.items() if chave in nomes}


def _so_o_que_mudou(nome: str, mudou: Mapping[str, Any]) -> Optional[Estilo]:
    """As mudanças por cima do desenho do formato. Na tabela, o editor só mostra a letra e o
    alinhamento do estilo."""
    if nome == TABELA:
        mudou = {c: v for c, v in mudou.items() if c in _DA_TABELA}
    if not mudou:
        return None
    letra, paragrafo = _com_as_chaves(_LETRA, mudou), _com_as_chaves(_PARAGRAFO, mudou)
    proporcao = mudou["size"] / PADRAO["size"] if "size" in mudou else None
    return Estilo(nome, proporcao, letra, paragrafo, por_cima=True)


def _tem_desenho_no_formato(elemento: ElementoEditorial, nome: str) -> bool:
    if elemento.tipo == "heading":
        return nome == CORPO or TITULO.fullmatch(nome) is not None
    return nome == (TABELA if elemento.tipo == "table" else CORPO)


def estilo_do_elemento(elemento: ElementoEditorial, styles: Mapping[str, Mapping[str, Any]],
                       linhas: str = LINHAS_IMPRESSAS) -> Optional[Estilo]:
    """O estilo que as saídas aplicam; ``None`` no que fica com o desenho do formato, no que não
    tem texto e no estilo que o documento não tem (o editor o mostra como "Corpo")."""
    nome = nome_do_estilo(elemento)
    definicao = styles.get(nome)
    if definicao is None or (elemento.tipo not in fe.TIPOS_COM_TEXTO and elemento.tipo != "table"):
        return None
    if not _tem_desenho_no_formato(elemento, nome):
        return _inteiro(nome, completa(definicao))
    if nome == CORPO and elemento.tipo == "heading":
        return None
    return _so_o_que_mudou(nome, mudancas(nome, definicao, linhas))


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


def _seletor_da_classe(estilo: Estilo) -> str:
    nome = f".{classe(estilo.nome)}"
    return f"{nome} td,{nome} th" if estilo.por_cima and estilo.nome == TABELA else nome


def _seletor_do_elemento(estilo: Estilo) -> str:
    """No HTML da edição, onde o "Corpo", os títulos e as tabelas não levam classe."""
    if not estilo.por_cima:
        return f".{classe(estilo.nome)}"
    titulo = TITULO.fullmatch(estilo.nome)
    if titulo:
        return f"h{titulo.group(1)}[class='editorial-style']"
    return "p[data-corpo]" if estilo.nome == CORPO else "table td,table th"


def css(estilos: Iterable[Optional[Estilo]], corpo_pt: float = 0.0, seletor=_seletor_da_classe) -> str:
    """Uma regra para cada estilo usado, na ordem do nome. O corpo sai em relação ao do texto;
    com ``corpo_pt`` (o do texto), em pontos: o Qt, que mostra a prévia, não lê ``em``."""
    regras = []
    for _nome, estilo in sorted({e.nome: e for e in estilos if e is not None}.items()):
        partes = [fe.css_do_trecho(estilo.letra), fe.css_do_paragrafo(estilo.paragrafo)]
        if estilo.proporcao is not None:
            partes.insert(0, "font-size:" + (f"{estilo.proporcao * corpo_pt:.3g}pt" if corpo_pt
                                             else f"{estilo.proporcao:.3g}em"))
        regras.append(f"{seletor(estilo)}{{{';'.join(p for p in partes if p)}}}\n")
    return "".join(regras)


def css_das_paginas(paginas: Iterable[Any], corpo_pt: float = 0.0) -> str:
    return css((estilo_de(b) for p in paginas for b in p.blocos), corpo_pt)


def css_do_documento(documento: DocumentoEditorial) -> str:
    return css((estilo_do_elemento(e, documento.styles, documento.linhas) for e in documento.elements),
               seletor=_seletor_do_elemento)
