"""A pré-visualização da exportação (SPEC §12.2, passo J): um HTML só, antes de gravar.

Sai do mesmo caminho da exportação (`exportar.paginas_do_projeto`, com as mesmas opções), e
não de uma montagem à parte: o texto de cada parágrafo é o mesmo do DOCX e do EPUB
(CA-12.4), com a marcação do EPUB (`epub.xhtml_do_texto`), e o relatório é o mesmo que a
exportação levaria a Resultados (CA-12.5). As imagens dos diagramas vão dentro do HTML
(`data:`), para a janela da prévia não depender de arquivo nenhum.

Num livro grande a prévia mostra as primeiras `LIMITE` páginas e diz quantas faltam; o
relatório cobre todas.
"""

from __future__ import annotations

import base64
import html
from typing import Sequence

from core.pagina import Figura, PaginaExtraida, Paragrafo, Tabela

from abbychess import epub
from abbychess import estilos_editoriais as es
from abbychess import formatacao_editorial as fe
from abbychess import links_de_analise

#: Quantas páginas a prévia mostra (o relatório cobre todas).
LIMITE = 30

#: A prévia é o livro: papel e tinta nos dois temas, como o Documento (§13: o livro não
#: inverte). Os cinzas têm 4,5:1 ou mais sobre o branco e sobre o fundo do relatório.
CSS = """
body { font-family: Georgia, serif; margin: 12px 16px; background: #ffffff; color: #111111; }
h1.previa { font-family: 'Segoe UI', sans-serif; font-size: 13pt; color: #444444; }
div.relatorio { font-family: 'Segoe UI', sans-serif; font-size: 9pt; color: #222222;
                background: #f2f2f2; padding: 6px 10px; }
div.pagina { font-family: 'Segoe UI', sans-serif; font-size: 8pt; color: #595959;
             border-top: 1px solid #bbbbbb; margin-top: 14px; padding-top: 2px; }
p.alt { font-family: 'Segoe UI', sans-serif; font-size: 8pt; color: #595959; }
p.resto { font-style: italic; color: #595959; }
a { color: #0b57a4; }
"""


#: O corpo do texto na prévia, em pontos: o da letra da janela.
CORPO_PT = 9.0


def _cabeca(titulo: str, idioma: str, css: str = "") -> str:
    return (f'<!DOCTYPE html><html lang="{html.escape(idioma, quote=True)}"><head>'
            f'<meta charset="utf-8"><title>{html.escape(titulo)}</title>'
            f"<style>{CSS}{css}</style></head><body>"
            f'<h1 class="previa">Pré-visualização: {html.escape(titulo)}</h1>')


def _relatorio(linhas: Sequence[str]) -> str:
    itens = "".join(f"<li>{html.escape(linha)}</li>" for linha in linhas[1:])
    resumo = html.escape(linhas[0]) if linhas else ""
    return (f'<div class="relatorio"><p><b>Relatório:</b> {resumo}</p>'
            + (f"<ul>{itens}</ul>" if itens else "") + "</div>")


def html_do_livro(paginas: Sequence[PaginaExtraida], linhas_do_relatorio: Sequence[str],
                  titulo: str, idioma: str = "pt-BR", limite: int = LIMITE,
                  quebras: bool = False, realce: bool = False,
                  analise: str = "nenhum") -> str:
    """O HTML da prévia: o relatório, e as páginas com os títulos, os parágrafos (negrito e
    itálico como no EPUB) e os diagramas com o texto alternativo do EPUB embaixo, e o link
    de análise do `analise` (`links_de_analise`), como o EPUB e o DOCX o escrevem."""
    msg = epub.mensagens(idioma)
    partes = [_cabeca(titulo, idioma, es.css_das_paginas(paginas[:limite], CORPO_PT)), _relatorio(linhas_do_relatorio)]
    for pagina in paginas[:limite]:
        partes.append(f'<div class="pagina">{html.escape(msg["pagina"])} '
                      f"{pagina.numero + 1}</div>")
        for bloco in pagina.blocos:
            if isinstance(bloco, Figura):
                partes.append(_html_da_figura(bloco, msg, idioma, analise))
            elif isinstance(bloco, Tabela):
                partes.append(epub.xhtml_da_tabela(bloco))
            elif isinstance(bloco, Paragrafo) and fe.tem_o_que_escrever(bloco):
                partes.append(_html_do_paragrafo(bloco, quebras, realce))
    if len(paginas) > limite:
        partes.append(f'<p class="resto">… e mais {len(paginas) - limite} página(s), que a '
                      "exportação inclui.</p>")
    partes.append("</body></html>")
    return "".join(partes)


def _html_da_figura(bloco: Figura, msg, idioma: str, analise: str) -> str:
    """A imagem dentro do HTML, o texto alternativo embaixo e o link de análise, se há."""
    tipo, _ = epub.tipo_da_imagem(bloco.png)
    dados = base64.b64encode(bloco.png).decode("ascii")
    alt = epub.alternativo(bloco, msg, idioma)
    escolhido = fe.apresentacao_de(bloco)
    lado, medida = fe.estilo_da_figura(escolhido), fe.estilo_da_imagem(escolhido) or ' width="220"'
    legenda = f"<p{lado}>{html.escape(escolhido['legenda'])}</p>" if "legenda" in escolhido else ""
    figura = (f'<p{lado}><img src="data:{tipo};base64,{dados}"{medida} '
              f'alt="{html.escape(alt, quote=True)}"></p>{legenda}'
              f'<p class="alt">{html.escape(alt)}</p>')
    endereco = links_de_analise.link_da_figura(bloco, analise)
    if endereco:
        figura += (f'<p class="alt"><a href="{html.escape(endereco, quote=True)}">'
                   f"{html.escape(links_de_analise.rotulo(analise, idioma))}</a></p>")
    return figura


def _html_do_paragrafo(bloco: Paragrafo, quebras: bool, realce: bool) -> str:
    corpo = epub.xhtml_do_texto(bloco, "", quebras=quebras, realce=realce)
    estilo = fe.atributo_style(getattr(bloco, "formato_do_paragrafo", {}))
    if bloco.titulo:
        nivel = fe.nivel_do_titulo(bloco.nivel)
        return f"<h{nivel + 1}{es.atributo_class(bloco)}{estilo}>{corpo}</h{nivel + 1}>"
    return f"<p{es.atributo_class(bloco)}{estilo}>{corpo}</p>"


def html_do_texto(texto: str, linhas_do_relatorio: Sequence[str], titulo: str,
                  idioma: str = "pt-BR") -> str:
    """A prévia de um arquivo de texto puro (o PGN): o relatório e o texto como sairá."""
    return (_cabeca(titulo, idioma) + _relatorio(linhas_do_relatorio)
            + f"<pre>{html.escape(texto)}</pre></body></html>")
