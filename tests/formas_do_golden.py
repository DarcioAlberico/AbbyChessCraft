"""As páginas sintéticas do golden da exportação (CA-12.1) e as formas normalizadas de cada
formato, para o `test_golden_exportacao` e para o caminho único pela árvore editorial (Dec-ED6)."""

from __future__ import annotations

import re
import zipfile
from dataclasses import replace
from pathlib import Path
from xml.etree import ElementTree

from PIL import Image

from core.box_model import BoxEntry

from abbychess import exportar as ex
from abbychess import montagem as mo
from abbychess import texto as tx
from abbychess.leitor import FONTE_MANUAL, Limiares
from abbychess.modelo import Decisoes, Estilo
from abbychess.zonas import Zona

from tests.ajudantes import _lido

_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
_DIAGRAMA = (300, 420, 700, 820)


def _linha(texto: str, y: int, x: int = 40, fonte: str = FONTE_MANUAL, confianca: float = 1.0):
    boxes, cursor = [], x
    for char in texto:
        if char != " ":
            boxes.append(BoxEntry(char, cursor, y, cursor + 10, y + 20, confianca, fonte))
        cursor += 14
    return boxes


def _pagina():
    """Cabeçalho, título, um parágrafo com negrito e o hífen de quebra, uma palavra duvidosa
    e um diagrama conferido com o parágrafo de depois."""
    linhas = [("XADREZ VITORIOSO 23", 10), ("Capitulo um", 100),
              ("O texto vai em negrito e o hi-", 200), ("Fen termina aqui.", 240)]
    entries = [b for texto, y in linhas for b in _linha(texto, y)]
    entries += _linha("Uma", 300) + _linha("duvida", 300, x=40 + 14 * 4, fonte="rede",
                                           confianca=0.2)
    entries += _linha("Depois do diagrama.", 900)
    zonas = [Zona("texto", 0, 0, 1000, 40, funcao="cabecalho"),
             Zona("texto", 0, 90, 1000, 130, funcao="titulo"),
             Zona("texto", 0, 190, 1000, 330), Zona("texto", 0, 890, 1000, 930)]
    diagrama = replace(_lido(caixa=_DIAGRAMA), conferido=True, lado="w", lado_origem="usuario",
                       id="d0")
    pagina = tx.pagina_avulsa(entries, [diagrama], zonas=zonas)
    pagina.tabuleiros = [_DIAGRAMA]
    linha200 = [b for b in pagina.boxes if b.entry.y1 == 200]
    alvo = {b.gid for b in linha200[len("Otextovaiem"):len("Otextovaiemnegrito")]}
    pagina.boxes = [replace(b, estilo=Estilo(negrito=True)) if b.gid in alvo else b
                    for b in pagina.boxes]
    pagina.decisoes = Decisoes(hifen_de_quebra=frozenset({linha200[-1].gid}))
    return pagina


def _extraida(opcoes: ex.Opcoes):
    pagina = _pagina()
    limiares = Limiares() if opcoes.realcar_duvidosos else None
    entries, estrutura = mo.Estrutura.da_pagina(pagina, limiares)
    return [mo.pagina_extraida(0, entries, pagina.tabuleiros, Image.new("L", (1000, 1400), 255),
                               pagina.diagramas, estrutura=estrutura,
                               manter_margens=opcoes.manter_margens,
                               desenhar_diagramas=opcoes.desenhar_diagramas,
                               manter_quebras=opcoes.manter_quebras,
                               reconhecer_paragrafos=opcoes.reconhecer_paragrafos)]


# ----------------------------------------------------------------------
# As formas normalizadas
# ----------------------------------------------------------------------

def _sem_rsid(xml: bytes) -> str:
    raiz = ElementTree.fromstring(xml)
    for elemento in raiz.iter():
        for nome in [n for n in elemento.attrib if n.split("}")[-1].startswith("rsid")]:
            del elemento.attrib[nome]
    return ElementTree.canonicalize(ElementTree.tostring(raiz, encoding="unicode"))


def forma_do_docx(caminho: Path) -> str:
    with zipfile.ZipFile(caminho) as z:
        raiz = ElementTree.fromstring(_sem_rsid(z.read("word/document.xml")))
    linhas = []
    for p in raiz.iter(f"{{{_W}}}p"):
        estilo = p.find(f"{{{_W}}}pPr/{{{_W}}}pStyle")
        partes = []
        for r in p.iter(f"{{{_W}}}r"):
            texto = "".join("⏎" if f.tag == f"{{{_W}}}br" else (f.text or "")
                            for f in r if f.tag in (f"{{{_W}}}t", f"{{{_W}}}br"))
            propriedades = r.find(f"{{{_W}}}rPr")
            if texto and propriedades is not None:
                if propriedades.find(f"{{{_W}}}highlight") is not None:
                    texto = f"[[{texto}]]"
                if propriedades.find(f"{{{_W}}}i") is not None:
                    texto = f"_{texto}_"
                if propriedades.find(f"{{{_W}}}b") is not None:
                    texto = f"**{texto}**"
            partes.append(texto)
        for figura in p.iter(f"{{{_WP}}}docPr"):
            partes.append(f"[figura: {figura.get('descr')}]")
        if "".join(partes):
            nome = estilo.get(f"{{{_W}}}val") if estilo is not None else "Normal"
            linhas.append(f"{nome}: {''.join(partes)}")
    return "\n".join(linhas)


def _em_blocos(c14n: str) -> str:
    c14n = re.sub(r"imagens/[0-9a-f]{20}\.(png|jpg|gif|webp)", r"imagens/IMG.\1", c14n)
    return re.sub(r"(<(?:p|h1|h2|figure|li|section|nav|span epub:type|meta|dc:|item|itemref)\b)",
                  r"\n\1", c14n).strip()


def forma_do_epub(caminho: Path) -> str:
    with zipfile.ZipFile(caminho) as z:
        opf_bruto = z.read("OEBPS/content.opf")
        opf = ElementTree.fromstring(opf_bruto)
        ns = {"opf": "http://www.idpf.org/2007/opf", "dc": "http://purl.org/dc/elements/1.1/"}
        metadados = opf.find("opf:metadata", ns)
        for filho in list(metadados):
            if filho.tag == f"{{{ns['dc']}}}identifier" or filho.get("property") == "dcterms:modified":
                metadados.remove(filho)
        manifesto = {i.get("id"): i.get("href") for i in opf.iter(f"{{{ns['opf']}}}item")}
        partes = ["== content.opf ==",
                  _em_blocos(ElementTree.canonicalize(ElementTree.tostring(opf, encoding="unicode")))]
        for item in opf.iter(f"{{{ns['opf']}}}itemref"):
            href = manifesto[item.get("idref")]
            partes += [f"== {href} ==",
                       _em_blocos(ElementTree.canonicalize(z.read(f"OEBPS/{href}").decode("utf-8")))]
    return "\n".join(partes)


def forma_do_txt(caminho: Path) -> str:
    return "\n".join(linha for linha in caminho.read_text(encoding="utf-8").splitlines() if linha)
