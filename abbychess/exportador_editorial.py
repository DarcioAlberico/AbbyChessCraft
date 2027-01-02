"""Ponte do documento editorial para os escritores existentes."""
from __future__ import annotations
import html
import io
import re
import fitz
import base64
from dataclasses import replace
from pathlib import Path
from typing import Mapping
from core.pagina import Figura, PaginaExtraida, Paragrafo
from abbychess import exportar
from abbychess import campos_editoriais as ce
from abbychess import estilos_editoriais as es
from abbychess import formatacao_editorial as fe
from abbychess import listas_editorial as li
from abbychess import sumario_editorial as se
from abbychess import tabela_editorial as te
from abbychess.marcacao import trechos_marcados
from abbychess.escritor_docx import conferir as conferir_docx
from abbychess.validacao_do_epub import conferir as conferir_epub
from abbychess.relatorio_editorial import analisar
from abbychess.imagens_da_edicao import completar
from abbychess import gravacao as gv
from abbychess.modelo_editorial import abrir
from abbychess.paragrafos_da_edicao import com_linhas_juntas
from abbychess.importador_editorial import importar_paginas
from abbychess.layout_editorial import LayoutEditorial
from abbychess.modelo_editorial import (LINHAS_CORRIDAS, DocumentoEditorial, ElementoEditorial,
                                        documento_vazio)

PT_POR_CM = 72 / 2.54

def paginas_do_documento(documento: DocumentoEditorial,
                         recursos: Mapping[str, bytes] | None = None) -> list[PaginaExtraida]:
    """Materializa a árvore no intermediário comum dos exportadores atuais: cada página com o
    número do livro e os campos que a leitura deu (`paginas_de_origem`), e cada bloco como a
    leitura o deu, com o que o editor mudou por cima."""
    if not documento.elements:
        return []
    recursos = recursos or {}
    grupos, quebras = _grupos_por_pagina(documento)
    paginas = []
    for indice, elementos in enumerate(grupos):
        numero = _numero_da_pagina(indice, elementos, quebras)
        listas = li.itens(elementos)
        blocos = [bloco for bloco in (_bloco(e, recursos, listas.get(e.id), documento)
                                      for e in elementos)
                  if bloco is not None]
        campos = documento.paginas_de_origem.get(numero, {})
        paginas.append(ce.construir(PaginaExtraida, campos, numero=numero, blocos=blocos))
    return paginas


def _grupos_por_pagina(documento: DocumentoEditorial):
    """Os elementos de cada página, entre as quebras, e o pid que cada quebra fecha."""
    grupos: list[list[ElementoEditorial]] = [[]]
    quebras: list[int | None] = []
    for elemento in documento.elements:
        if elemento.tipo == "page_break":
            quebras.append(elemento.metadados.get("source_pid"))
            grupos.append([])
        else:
            grupos[-1].append(elemento)
    return grupos, quebras


def paginas_da_edicao(caminho: str | Path, manter_quebras: bool = False) -> list[PaginaExtraida]:
    """As páginas da edição gravada em `caminho`, com os recursos da pasta ao lado. As linhas do
    impresso se juntam, salvo com `manter_quebras`."""
    documento = abrir(caminho)
    if not manter_quebras:
        documento = com_linhas_juntas(documento)
    return paginas_do_documento(documento,
                                carregar_recursos(Path(caminho).parent / "recursos", documento))


def _numero_da_pagina(indice: int, elementos, quebras) -> int:
    """O pid da página: o da quebra que a fecha, senão o da origem de um elemento dela."""
    if indice < len(quebras) and quebras[indice] is not None:
        return int(quebras[indice])
    pids = [e.origem["pid"] for e in elementos if e.origem and e.origem.get("pid") is not None]
    if pids:
        return int(pids[0])
    anterior = quebras[indice - 1] if 0 < indice <= len(quebras) else None
    return int(anterior) + 1 if anterior is not None else indice

def paginas_do_projeto_editorial(projeto, fonte, *, caminho=None):
    """Único caminho de texto: usa o editorial salvo ou importa OCR em memória."""
    if caminho is not None and Path(caminho).is_file():
        documento = abrir(caminho)
    else:
        paginas_ocr = exportar.paginas_do_projeto(projeto, fonte)
        project_id = Path(projeto.pasta).name
        documento = importar_paginas(project_id, paginas_ocr)
    return paginas_do_documento(documento)

def _bloco_de_texto(elemento: ElementoEditorial, item, documento: DocumentoEditorial) -> Paragrafo:
    paragrafo = _paragrafo(elemento)
    paragrafo.item_de_lista = item
    paragrafo.estilo_da_edicao = es.estilo_do_elemento(elemento, documento.styles, documento.linhas)
    paragrafo.quebras_da_edicao = documento.linhas == LINHAS_CORRIDAS and "\n" in paragrafo.texto
    da_edicao = bool(documento.styles)          # sem estilos, é a leitura pura
    paragrafo.espacos_da_edicao = da_edicao
    paragrafo.linha_em_branco = da_edicao and fe.e_linha_em_branco(elemento)
    return paragrafo

def _bloco(elemento: ElementoEditorial, recursos: Mapping[str, bytes], item,
           documento: DocumentoEditorial):
    props = elemento.propriedades
    if elemento.tipo in {"paragraph", "heading", "note", "caption", "text_run"}:
        return _bloco_de_texto(elemento, item, documento)
    if elemento.tipo == "table":
        tabela = te.tabela_das_props(props, bool(documento.styles))
        tabela.estilo_da_edicao = es.estilo_do_elemento(elemento, documento.styles, documento.linhas)
        return tabela
    if elemento.tipo in {"diagram", "image"}:
        png = recursos.get(props.get("resource") or "") or recursos.get(elemento.id)
        if png is None:
            return None
        figura = _da_leitura(elemento, Figura, png=png, largura=int(props.get("largura", 1)),
                           altura=int(props.get("altura", 1)), fen=props.get("fen"),
                           origem=props.get("origem_imagem", "recorte"),
                           lado_a_jogar=props.get("lado_a_jogar"))
        figura.apresentacao = fe.apresentacao_das_props(props)
        return figura
    if elemento.tipo == "section":
        return None
    raise ValueError(f"tipo não exportável: {elemento.tipo}")

def _paragrafo(elemento: ElementoEditorial) -> Paragrafo:
    """O parágrafo com a formatação do editor: os trechos (negrito, itálico, sublinhado), a
    formatação direta (``formatos``) e a de parágrafo (``formato_do_paragrafo``)."""
    props = elemento.propriedades
    texto = str(props.get("text", ""))
    campos = elemento.metadados.get("campos") or {}
    paragrafo = _da_leitura(
        elemento, Paragrafo, sem=() if texto == campos.get("texto") else ce.DESLOCAMENTOS_DA_LEITURA,
        texto=texto, titulo=elemento.tipo == "heading", nivel=int(props.get("nivel", 2)),
        papel=str(props.get("papel", "")), negrito=[tuple(x) for x in props.get("negrito", [])],
        italico=[tuple(x) for x in props.get("italico", [])])
    paragrafo.sublinhado = [tuple(x) for x in props.get("sublinhado", [])]
    paragrafo.formatos = fe.formatos_das_props(props)
    paragrafo.formato_do_paragrafo = fe.paragrafo_das_props(props)
    return paragrafo

def _da_leitura(elemento: ElementoEditorial, padrao, sem=(), **do_editor):
    """O bloco como a leitura o deu (`metadados["campos"]`), com o que o editor decide por
    cima; sem os campos (o elemento criado no editor, ou de uma edição antiga), só o do editor."""
    campos = dict(elemento.metadados.get("campos") or {})
    for nome in sem:
        campos.pop(nome, None)
    classe = ce.classe_por_nome(elemento.metadados.get("classe", "")) or padrao
    if not issubclass(classe, padrao):
        classe = padrao
    return ce.construir(classe, campos, **do_editor)


def _html_formatado(elemento: ElementoEditorial) -> str:
    if fe.e_linha_em_branco(elemento):
        return "&#160;"
    paragrafo = _paragrafo(elemento)
    paragrafo.espacos_da_edicao = True
    return _html_do_paragrafo(paragrafo)


def _html_do_paragrafo(paragrafo: Paragrafo) -> str:
    """O texto em HTML, com negrito, itálico, sublinhado e a formatação direta."""
    saida = []
    for cru, marca, atributos in fe.com_formatos(trechos_marcados(
            fe.com_os_espacos(paragrafo.texto, paragrafo), "", paragrafo.negrito, paragrafo.italico, (), (), paragrafo.sublinhado),
            paragrafo.formatos):
        pedaco = fe.com_a_tabulacao(html.escape(cru), paragrafo)
        if marca[5]:
            pedaco = f"<u>{pedaco}</u>"
        if marca[1]:
            pedaco = f"<em>{pedaco}</em>"
        if marca[0]:
            pedaco = f"<strong>{pedaco}</strong>"
        saida.append(fe.com_css(pedaco, atributos))
    return "".join(saida)

def carregar_recursos(pasta: str | Path, documento: DocumentoEditorial) -> dict[str, bytes]:
    """Carrega somente recursos referenciados por ``resource`` no elemento."""
    raiz = Path(pasta)
    saida = {}
    for elemento in documento.elements:
        nome = elemento.propriedades.get("resource")
        if nome and Path(nome).name == nome:
            caminho = raiz / nome
            if caminho.is_file():
                saida[elemento.id] = caminho.read_bytes()
    return saida

def exportar_docx(documento: DocumentoEditorial, caminho: str | Path, *, titulo: str,
                  autor: str = "", recursos: Mapping[str, bytes] | None = None,
                  idioma: str = "pt-BR") -> Path:
    paginas = paginas_do_documento(com_linhas_juntas(documento), recursos)
    return exportar.exportar_docx(paginas, caminho, titulo=titulo, autor=autor, idioma=idioma)

def exportar_epub(documento: DocumentoEditorial, caminho: str | Path, *, titulo: str,
                  autor: str = "", recursos: Mapping[str, bytes] | None = None,
                  idioma: str = "pt-BR") -> Path:
    paginas = paginas_do_documento(com_linhas_juntas(documento), recursos)
    return exportar.exportar_epub(paginas, caminho, titulo=titulo, autor=autor, idioma=idioma)

def exportar_html(documento: DocumentoEditorial, *, titulo: str,
                  recursos: Mapping[str, bytes] | None = None, idioma: str = "pt-BR",
                  autor: str = "") -> str:
    if documento_vazio(documento):
        raise ValueError("documento editorial vazio")
    documento = com_linhas_juntas(documento)
    estilos = _css_do_corpo(documento.styles.get("Corpo") or {}) + es.css_do_documento(documento)
    partes = [f"<!doctype html><html lang='{html.escape(idioma, quote=True)}'><head><meta charset='utf-8'>",
              "<meta name='viewport' content='width=device-width, initial-scale=1'>",
              f"<title>{html.escape(titulo)}</title><meta name='author' content='{html.escape(autor, quote=True)}'><style>body{{font-family:Georgia}}"
              "h1,h2,h3{font-family:sans-serif}.sumario ol{list-style:none}table{border-collapse:collapse}"
              "td,th{border:1px solid #888;padding:4px}th{text-align:left}"
              f".editorial-style{{display:block}}{estilos}"
              "</style></head><body>", f"<meta name='description' content='{html.escape(titulo, quote=True)}'>",
              f"<h1>{html.escape(titulo)}</h1>", se.lista_html(documento, idioma)]
    partes += _html_dos_elementos(documento, recursos or {})
    partes.append("</body></html>")
    return "".join(partes)

def _html_dos_elementos(documento: DocumentoEditorial, recursos: Mapping[str, bytes]) -> list[str]:
    partes, pagina = [], 0
    listas = li.itens(documento.elements)
    molduras = li.molduras((e.id, listas.get(e.id)) for e in documento.elements)
    for elemento in documento.elements:
        antes, depois = molduras.get(elemento.id, ("", ""))
        if elemento.tipo == "page_break":
            pagina += 1
        partes.append(f"{antes}<div data-page='{pagina}'></div>" if elemento.tipo != "page_break" else "")
        corpo = _html_elemento(li.no_li(elemento) if antes else elemento, recursos)
        if documento.linhas == LINHAS_CORRIDAS and elemento.tipo in fe.TIPOS_COM_TEXTO:
            corpo = corpo.replace("\n", "<br>")     # só há as quebras postas no editor
        partes.append(corpo + depois)
    return partes

def _css_do_corpo(estilo: Mapping) -> str:
    """O alinhamento e o recuo do "Corpo", quando não são os de sempre (à esquerda, sem recuo)."""
    formato = {}
    if estilo.get("align", "left") != "left":
        formato["alinhamento"] = estilo["align"]
    if estilo.get("first_indent"):
        formato["recuo_primeira"] = estilo["first_indent"]
    return f"p[data-corpo]{{{fe.css_do_paragrafo(formato)}}}" if formato else ""

def gravar_html(documento: DocumentoEditorial, caminho: str | Path, *, titulo: str,
                recursos: Mapping[str, bytes] | None = None, idioma: str = "pt-BR",
                autor: str = "") -> Path:
    destino = Path(caminho)
    gv.gravar_por(destino, lambda temporario: temporario.write_text(
        exportar_html(documento, titulo=titulo, recursos=recursos, idioma=idioma, autor=autor), encoding="utf-8", newline="\n"))
    return destino

def exportar_pdf(documento: DocumentoEditorial, caminho: str | Path, *, titulo: str = "Documento editorial",
                 autor: str = "", recursos: Mapping[str, bytes] | None = None,
                 margem: float | None = None, cabecalho: str | None = None,
                 rodape: str | None = None, layout: LayoutEditorial | None = None,
                 idioma: str = "pt-BR") -> Path:
    """O PDF paginado sem interface (a CLI), composto do mesmo HTML dos elementos; o do modo
    de edição sai do motor da impressão (`Impressao.gravar_pdf`). A folha é a do documento;
    ``margem`` (os dois lados, em pontos), ``cabecalho`` e ``rodape`` a trocam só aqui."""
    if documento_vazio(documento):
        raise ValueError("documento editorial vazio")
    layout = _folha_do_pdf(layout or documento.folha, margem, cabecalho, rodape)
    folha = fitz.paper_rect("a4-l" if layout.orientacao == "paisagem" else "a4")
    esquerda, direita, superior, inferior = (cm * PT_POR_CM for cm in layout.margens)
    area = folha + (esquerda, superior, -direita, -inferior)
    corpo = io.BytesIO()
    escritor = fitz.DocumentWriter(corpo)
    numeros, lugares = [], {}
    css = _CSS_DO_PDF + es.css_do_documento(documento)
    grupos, quebras = _grupos_por_pagina(documento)
    for indice, elementos in enumerate(grupos):
        numero = _numero_da_pagina(indice, elementos, quebras) + 1
        numeros += [numero] * _escrever_folhas(escritor, folha, area, elementos, recursos or {},
                                                len(numeros), lugares, css)
    escritor.close()
    with fitz.open("pdf", corpo.getvalue()) as pdf:
        pdf.set_metadata({"title": titulo, "author": autor})
        pdf.set_language(idioma)
        for pagina, numero in zip(pdf, numeros):
            _margens_da_folha(pagina, numero, area, layout)
        se.marcar_pdf(pdf, se.pelas_ancoras(se.titulos(documento)), lugares)
        gv.gravar_por(caminho, lambda temporario: pdf.save(str(temporario)))
    return Path(caminho)

_CSS_DO_PDF = ("body{margin:0;font-family:serif;font-size:11pt} p,aside,figcaption{display:block;margin:0 0 6pt 0}"
               "aside{font-size:9.5pt} figure{display:block;margin:6pt 0;text-align:center}"
               "h1{font-size:20pt} h2{font-size:15pt} h3{font-size:12.5pt} table{border-collapse:collapse}"
               "td,th{border:1px solid #888;padding:4px} th{text-align:left}")

#: A largura máxima, em pontos, do diagrama e da imagem no PDF: as do editor.
_LARGURAS_NO_PDF = {"diagram": 250, "image": 420}

def _html_na_folha(elemento: ElementoEditorial, recursos: Mapping[str, bytes], area) -> str:
    """O HTML do elemento, com a imagem na medida do editor e menor que a folha: o MuPDF perde
    o que vem depois de uma imagem que ocupa a folha inteira."""
    saida = _html_elemento(elemento, recursos)
    dados = recursos.get(elemento.id)
    if dados is None or elemento.tipo not in _LARGURAS_NO_PDF:
        return saida
    imagem = fitz.Pixmap(dados)
    pedida = fe.apresentacao_das_props(elemento.propriedades).get("largura_pt")
    largura = pedida or min(imagem.width, _LARGURAS_NO_PDF[elemento.tipo])
    escala = min(largura / imagem.width, area.width / imagem.width,
                 0.85 * area.height / imagem.height)
    medida = f"width:{imagem.width * escala:.1f}pt;height:{imagem.height * escala:.1f}pt"
    return re.sub(r'<img( style="[^"]*")? ', f"<img style='{medida}' ", saida, count=1)

def _html_do_item(elemento: ElementoEditorial, item) -> str:
    """O item da lista com o número ou o marcador escrito logo depois da etiqueta que o abre."""
    return _html_elemento(li.na_folha(elemento, item), {}).replace(">", f">{li.rotulo(item)} ", 1)

def _escrever_folhas(escritor, folha, area, elementos, recursos, primeira: int, lugares: dict,
                     css: str) -> int:
    """Uma página do livro em quantas folhas o texto dela pedir; devolve quantas foram. O que
    não cabe passa para a folha seguinte: nada se corta. ``lugares`` ganha a folha (contada de
    ``primeira``) e a altura de cada título."""
    listas = li.itens(elementos)
    corpo = "".join(_html_do_item(e, listas[e.id]) if e.id in listas else _html_na_folha(e, recursos, area)
                    for e in elementos).replace("\n", "<br>")
    historia = fitz.Story(f"<html><body>{corpo}</body></html>", user_css=css)
    folhas, falta = 0, True

    def anotar(posicao):
        if posicao.heading and posicao.id:
            lugares.setdefault(posicao.id, (primeira + folhas, posicao.rect[1]))

    while falta:
        saida = escritor.begin_page(folha)
        falta, usado = historia.place(area)
        historia.element_positions(anotar)
        historia.draw(saida)
        escritor.end_page()
        folhas += 1
        if falta and fitz.Rect(usado).is_empty:
            raise ValueError("um elemento do documento não cabe na folha do PDF")
    return folhas

def _margens_da_folha(pagina, numero: int, area, layout: LayoutEditorial) -> None:
    """O cabeçalho, o rodapé e o número no meio das margens de cima e de baixo."""
    base = (area.y1 + pagina.rect.height) / 2 + 3
    fonte = "helv"
    if not (layout.cabecalho + layout.rodape).isascii():
        # A "helv" embutida no PyMuPDF só escreve o Latin-1: o cirílico saía "?".
        fonte = "margem"
        pagina.insert_font(fontname=fonte, fontbuffer=fitz.Font("helv").buffer)
    if layout.numerar:
        texto = str(numero)
        largura = fitz.get_text_length(texto, fontsize=9)
        pagina.insert_text((area.x1 - largura, base), texto, fontsize=9)
    if layout.cabecalho:
        pagina.insert_text((area.x0, area.y0 / 2 + 3), layout.cabecalho, fontname=fonte, fontsize=9)
    if layout.rodape:
        pagina.insert_text((area.x0, base), layout.rodape, fontname=fonte, fontsize=9)

def _folha_do_pdf(folha: LayoutEditorial, margem, cabecalho, rodape) -> LayoutEditorial:
    lados = {} if margem is None else dict.fromkeys(("margem_esquerda", "margem_direita"),
                                                    margem / PT_POR_CM)
    textos = {"cabecalho": cabecalho, "rodape": rodape}
    return replace(folha, **lados, **{k: v for k, v in textos.items() if v is not None})

def validar_exportacao(caminho: str | Path, formato: str) -> list[str]:
    caminho = Path(caminho)
    if formato == "docx":
        return conferir_docx(caminho)
    if formato == "epub":
        return conferir_epub(caminho)
    if formato in {"html", "pdf"}:
        return _validar_html(caminho) if formato == "html" else _validar_pdf(caminho)
    raise ValueError(f"formato editorial desconhecido: {formato}")

def _validar_html(caminho: Path) -> list[str]:
    if not caminho.is_file() or not caminho.stat().st_size:
        return ["arquivo vazio"]
    try:
        texto = caminho.read_text(encoding="utf-8")
    except UnicodeDecodeError as erro:
        return [f"HTML não está em UTF-8: {erro}"]
    return [] if "<html" in texto and "</html>" in texto else ["HTML sem estrutura"]

def _validar_pdf(caminho: Path) -> list[str]:
    if not caminho.is_file() or not caminho.stat().st_size:
        return ["arquivo vazio"]
    try:
        with fitz.open(caminho) as arquivo:
            return [] if arquivo.page_count else ["PDF sem páginas"]
    except Exception as erro:
        return [f"PDF ilegível: {erro}"]

def exportar_com_relatorio(documento: DocumentoEditorial, caminho: str | Path, *,
                           formato: str, titulo: str = "", autor: str = "",
                           recursos: Mapping[str, bytes] | None = None, idioma: str = "pt-BR"):
    if documento_vazio(documento):
        raise ValueError("documento editorial vazio")
    relatorio = analisar(documento)
    documento, recursos, faltas = completar(documento, recursos)
    relatorio.recursos_ausentes = [f"página {p}" for p in faltas.imagens + faltas.diagramas]
    avisos = relatorio.linhas() + faltas.avisos()
    comuns = {"titulo": titulo, "autor": autor, "recursos": recursos, "idioma": idioma}
    if formato == "docx":
        destino = exportar_docx(documento, caminho, **comuns)
    elif formato == "epub":
        destino = exportar_epub(documento, caminho, **comuns)
    elif formato == "pdf":
        destino = exportar_pdf(documento, caminho, **comuns)
    else:
        raise ValueError("HTML deve ser obtido por exportar_html, que retorna texto")
    return destino, avisos, validar_exportacao(destino, formato)

def exportar_todos(documento: DocumentoEditorial, pasta: str | Path, *, titulo: str,
                   autor: str = "", recursos: Mapping[str, bytes] | None = None,
                   idioma: str = "pt-BR") -> dict:
    """Entrega DOCX, EPUB, HTML e PDF pela mesma árvore editorial."""
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    documento, recursos, _faltas = completar(documento, recursos)
    caminhos = {formato: pasta / f"{titulo}.{formato}" for formato in ("docx", "epub", "html", "pdf")}
    comuns = {"autor": autor, "recursos": recursos, "idioma": idioma}
    exportar_docx(documento, caminhos["docx"], titulo=titulo, **comuns)
    exportar_epub(documento, caminhos["epub"], titulo=titulo, **comuns)
    gravar_html(documento, caminhos["html"], titulo=titulo, **comuns)
    exportar_pdf(documento, caminhos["pdf"], titulo=titulo, **comuns)
    problemas = {formato: validar_exportacao(caminho, formato)
                 for formato, caminho in caminhos.items()}
    return {"caminhos": caminhos, "problemas": problemas}

def _atributos_do_html(elemento: ElementoEditorial) -> str:
    corpo = " data-corpo" if (elemento.tipo, elemento.estilo or "Corpo") == ("paragraph", "Corpo") else ""
    nome = es.nome_do_estilo(elemento)
    do_formato = nome == es.CORPO or (elemento.tipo == "heading" and es.TITULO.fullmatch(nome))
    classe = "" if do_formato else f" {es.classe(nome)}"
    return f" class='editorial-style{classe}'{corpo}" + fe.atributo_style(fe.paragrafo_das_props(elemento.propriedades))

def _html_elemento(elemento: ElementoEditorial, recursos: Mapping[str, bytes]) -> str:
    props = elemento.propriedades
    texto = _html_formatado(elemento) if elemento.tipo in fe.TIPOS_COM_TEXTO else ""
    classe = _atributos_do_html(elemento)
    marcador = f"<span data-style='{html.escape(elemento.estilo or 'Corpo')}'></span>"
    if elemento.tipo in {"heading", "section"}:
        return _html_estrutura(elemento, classe, texto, marcador)
    if elemento.tipo in {"paragraph", "note", "caption", "text_run"}:
        return _html_textual(elemento, classe, texto, marcador)
    if elemento.tipo == "page_break":
        return "<hr class='page-break' data-page-break='true'>"
    if elemento.tipo == "table":
        return _html_tabela(te.tabela_das_props(props))
    if elemento.tipo == "diagram":
        return _html_diagrama(elemento, recursos)
    if elemento.tipo == "image":
        return _html_foto(elemento, recursos.get(elemento.id))
    return ""

def _html_estrutura(elemento: ElementoEditorial, classe: str, texto: str, marcador: str) -> str:
    if elemento.tipo == "section":
        return _html_secao(elemento)
    nivel = fe.nivel_do_titulo(elemento.propriedades.get("nivel", 1))
    return f"<h{nivel} id='{se.ancora(elemento.id)}'{classe} data-element-id='{html.escape(elemento.id)}'>{texto}{marcador}</h{nivel}>"

def _html_tabela(tabela) -> str:
    linhas = ["<tr>" + "".join(_html_celula(tabela, i, j, texto) for j, texto in enumerate(linha)) + "</tr>"
              for i, linha in enumerate(tabela.linhas)]
    return f"<table>{''.join(linhas)}</table>"

def _html_secao(elemento: ElementoEditorial) -> str:
    titulo = html.escape(str(elemento.propriedades.get("title", "")))
    return f"<section class='editorial-section' data-element-id='{html.escape(elemento.id)}' data-title='{titulo}'></section>"

def _html_celula(tabela, i: int, j: int, texto: str) -> str:
    """A célula com a formatação do editor; a de duas linhas continua com duas."""
    formatada = te.celula_de(tabela, i, j)
    corpo = html.escape(texto) if formatada is None else _html_do_paragrafo(formatada)
    estilo = "" if formatada is None else fe.atributo_style(formatada.formato_do_paragrafo)
    abre, fecha = ("th scope='col'", "th") if i == 0 and te.tem_cabecalho(tabela) else ("td", "td")
    return f"<{abre}{estilo}>" + corpo.replace("\n", "<br>") + f"</{fecha}>"

def _html_textual(elemento: ElementoEditorial, classe: str, texto: str, marcador: str) -> str:
    alvo = {"note": "aside", "caption": "figcaption"}.get(elemento.tipo, "p")
    return f"<{alvo}{classe} data-element-id='{html.escape(elemento.id)}'>{texto}{marcador}</{alvo}>"

def _html_imagem(elemento: ElementoEditorial, dados: bytes | None) -> str:
    props = elemento.propriedades
    if dados is None:
        return f"<p>[recurso ausente: {html.escape(str(props.get('resource', '')))}]</p>"
    alt = html.escape(str(props.get("alt", "Imagem")), quote=True)
    encoded = base64.b64encode(dados).decode()
    estilo = fe.estilo_da_imagem(fe.apresentacao_das_props(props))
    return f"<img{estilo} alt='{alt}' aria-label='{alt}' src='data:image/png;base64,{encoded}' data-element-id='{html.escape(elemento.id)}'>"

def _html_foto(elemento: ElementoEditorial, dados: bytes | None) -> str:
    """A imagem; com legenda ou alinhamento, dentro de uma figura."""
    imagem = _html_imagem(elemento, dados)
    apresentacao = fe.apresentacao_das_props(elemento.propriedades)
    if not {"legenda", "alinhamento"} & set(apresentacao):
        return imagem
    legenda = html.escape(apresentacao.get("legenda", ""))
    return (f"<figure{fe.estilo_da_figura(apresentacao)}>{imagem}"
            + (f"<figcaption>{legenda}</figcaption>" if legenda else "") + "</figure>")

def _html_diagrama(elemento: ElementoEditorial, recursos: Mapping[str, bytes]) -> str:
    props = elemento.propriedades
    legenda = html.escape(str(props.get("caption") or props.get("alt", "Diagrama")))
    figura = _html_imagem(elemento, recursos[elemento.id]) if elemento.id in recursos else ""
    estilo = fe.estilo_da_figura(fe.apresentacao_das_props(props))
    return (f"<figure{estilo} data-element-id='{html.escape(elemento.id)}'>{figura}"
            f"<figcaption>{legenda}</figcaption></figure>")
