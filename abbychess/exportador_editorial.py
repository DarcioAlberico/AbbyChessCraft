"""Ponte do documento editorial para os escritores existentes."""
from __future__ import annotations
import html
import fitz
import base64
from pathlib import Path
from typing import Mapping
from core.pagina import Figura, PaginaExtraida, Paragrafo, Tabela
from abbychess import exportar
from abbychess import campos_editoriais as ce
from abbychess import formatacao_editorial as fe
from abbychess.marcacao import trechos_marcados
from abbychess.escritor_docx import conferir as conferir_docx
from abbychess.validacao_do_epub import conferir as conferir_epub
from abbychess.relatorio_editorial import analisar
from abbychess import gravacao as gv
from abbychess.modelo_editorial import abrir
from abbychess.importador_editorial import importar_paginas
from abbychess.layout_editorial import LayoutEditorial
from abbychess.modelo_editorial import DocumentoEditorial, ElementoEditorial, documento_vazio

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
        blocos = [bloco for bloco in (_bloco(e, recursos) for e in elementos) if bloco is not None]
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


def paginas_da_edicao(caminho: str | Path) -> list[PaginaExtraida]:
    """As páginas da edição gravada em `caminho`, com os recursos da pasta ao lado."""
    documento = abrir(caminho)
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

def _bloco(elemento: ElementoEditorial, recursos: Mapping[str, bytes]):
    props = elemento.propriedades
    if elemento.tipo in {"paragraph", "heading", "note", "caption", "text_run"}:
        return _paragrafo(elemento)
    if elemento.tipo == "table":
        return Tabela([list(linha) for linha in props.get("rows", [])])
    if elemento.tipo in {"diagram", "image"}:
        png = recursos.get(props.get("resource") or "") or recursos.get(elemento.id)
        if png is None:
            return None
        return _da_leitura(elemento, Figura, png=png, largura=int(props.get("largura", 1)),
                           altura=int(props.get("altura", 1)), fen=props.get("fen"),
                           origem=props.get("origem_imagem", "recorte"),
                           lado_a_jogar=props.get("lado_a_jogar"))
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
        elemento, Paragrafo, sem=() if texto == campos.get("texto") else _DESLOCAMENTOS_DA_LEITURA,
        texto=texto, titulo=elemento.tipo == "heading", nivel=int(props.get("nivel", 2)),
        papel=str(props.get("papel", "")), negrito=[tuple(x) for x in props.get("negrito", [])],
        italico=[tuple(x) for x in props.get("italico", [])])
    paragrafo.sublinhado = [tuple(x) for x in props.get("sublinhado", [])]
    paragrafo.formatos = fe.formatos_das_props(props)
    paragrafo.formato_do_paragrafo = fe.paragrafo_das_props(props)
    return paragrafo

#: O que aponta para os glifos lidos: sai quando o texto do parágrafo mudou no editor.
_DESLOCAMENTOS_DA_LEITURA = ("inicios", "registros", "pesos", "lacunas", "juncoes", "duvidosos")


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
    """O texto do elemento em HTML, com negrito, itálico, sublinhado e a formatação direta."""
    paragrafo = _paragrafo(elemento)
    saida = []
    for cru, marca, atributos in fe.com_formatos(trechos_marcados(
            paragrafo.texto, "", paragrafo.negrito, paragrafo.italico, (), (), paragrafo.sublinhado),
            paragrafo.formatos):
        pedaco = html.escape(cru)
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
                  autor: str = "", recursos: Mapping[str, bytes] | None = None) -> Path:
    paginas = paginas_do_documento(documento, recursos)
    return exportar.exportar_docx(paginas, caminho, titulo=titulo, autor=autor)

def exportar_epub(documento: DocumentoEditorial, caminho: str | Path, *, titulo: str,
                  autor: str = "", recursos: Mapping[str, bytes] | None = None) -> Path:
    paginas = paginas_do_documento(documento, recursos)
    return exportar.exportar_epub(paginas, caminho, titulo=titulo, autor=autor)

def exportar_html(documento: DocumentoEditorial, *, titulo: str,
                  recursos: Mapping[str, bytes] | None = None, idioma: str = "pt-BR",
                  autor: str = "") -> str:
    if documento_vazio(documento):
        raise ValueError("documento editorial vazio")
    estilos = "".join(f".estilo-{html.escape(nome)}{{font-size:{valor.get('size', 11)}pt;}}"
                       for nome, valor in documento.styles.items() if nome != "Corpo")
    estilos += _css_do_corpo(documento.styles.get("Corpo") or {})
    partes = [f"<!doctype html><html lang='{html.escape(idioma, quote=True)}'><head><meta charset='utf-8'>",
              "<meta name='viewport' content='width=device-width, initial-scale=1'>",
              f"<title>{html.escape(titulo)}</title><meta name='author' content='{html.escape(autor, quote=True)}'><style>body{{font-family:Georgia}}"
              "h1,h2{font-family:sans-serif}table{border-collapse:collapse}td{border:1px solid #888;padding:4px}"
              f".editorial-style{{display:block}}{estilos}"
              "</style></head><body>", f"<meta name='description' content='{html.escape(titulo, quote=True)}'>",
              f"<h1>{html.escape(titulo)}</h1>"]
    pagina = 0
    for elemento in documento.elements:
        if elemento.tipo == "page_break":
            pagina += 1
        partes.append(f"<div data-page='{pagina}'></div>" if elemento.tipo != "page_break" else "")
        partes.append(_html_elemento(elemento, recursos or {}))
    partes.append("</body></html>")
    return "".join(partes)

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
                 margem: float = 54, cabecalho: str = "", rodape: str = "",
                 layout: LayoutEditorial | None = None) -> Path:
    """Escreve um PDF paginado inicial a partir do mesmo intermediário editorial."""
    if documento_vazio(documento):
        raise ValueError("documento editorial vazio")
    if margem < 0 or margem * 2 >= 595:
        raise ValueError("margem PDF inválida")
    margem, cabecalho, rodape = _configurar_layout(layout, margem, cabecalho, rodape)
    paginas = paginas_do_documento(documento, recursos)
    pdf = fitz.open()
    pdf.set_metadata({"title": titulo, "author": autor})
    for pagina in paginas:
        folha = _nova_folha(pdf, layout)
        y = 54
        for bloco in pagina.blocos:
            y = _pdf_bloco(folha, bloco, y, margem)
            if y > folha.rect.height - 60:
                break
        folha.insert_text((folha.rect.width - 80, folha.rect.height - 24),
                          str(pagina.numero + 1), fontsize=9)
        if cabecalho:
            folha.insert_text((margem, 28), cabecalho, fontsize=9)
        if rodape:
            folha.insert_text((margem, folha.rect.height - 24), rodape, fontsize=9)
    destino = Path(caminho)
    pdf.save(str(destino))
    pdf.close()
    return destino

def _configurar_layout(layout, margem, cabecalho, rodape):
    if layout is None:
        return margem, cabecalho, rodape
    margem = layout.margem_esquerda * 20
    if margem < 0 or margem * 2 >= 595:
        raise ValueError("margem PDF inválida")
    return margem, layout.cabecalho, layout.rodape

def _nova_folha(pdf, layout):
    return pdf.new_page(width=842, height=595) if layout and layout.orientacao == "paisagem" else pdf.new_page()

def _pdf_bloco(folha, bloco, y: int, margem: float = 54) -> int:
    figura = getattr(bloco, "png", None)
    if figura:
        folha.insert_image(fitz.Rect(54, y, 220, y + 120), stream=figura)
        return y + 128
    texto = getattr(bloco, "texto", None)
    if texto is None and hasattr(bloco, "linhas"):
        texto = "\n".join("\t".join(linha) for linha in bloco.linhas)
    folha.insert_textbox(fitz.Rect(margem, y, folha.rect.width - margem, y + 50),
                         str(texto if texto is not None else "[objeto editorial]"),
                         fontsize=14 if getattr(bloco, "titulo", False) else 11,
                         fontname="hebo" if getattr(bloco, "titulo", False) else "heit")
    return y + 58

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
                           recursos: Mapping[str, bytes] | None = None):
    if documento_vazio(documento):
        raise ValueError("documento editorial vazio")
    avisos = analisar(documento).linhas()
    if formato == "docx":
        destino = exportar_docx(documento, caminho, titulo=titulo, autor=autor, recursos=recursos)
    elif formato == "epub":
        destino = exportar_epub(documento, caminho, titulo=titulo, autor=autor, recursos=recursos)
    elif formato == "pdf":
        destino = exportar_pdf(documento, caminho, titulo=titulo, autor=autor, recursos=recursos)
    else:
        raise ValueError("HTML deve ser obtido por exportar_html, que retorna texto")
    return destino, avisos, validar_exportacao(destino, formato)

def exportar_todos(documento: DocumentoEditorial, pasta: str | Path, *, titulo: str,
                   autor: str = "", recursos: Mapping[str, bytes] | None = None) -> dict:
    """Entrega DOCX, EPUB, HTML e PDF pela mesma árvore editorial."""
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    caminhos = {formato: pasta / f"{titulo}.{formato}" for formato in ("docx", "epub", "html", "pdf")}
    exportar_docx(documento, caminhos["docx"], titulo=titulo, autor=autor, recursos=recursos)
    exportar_epub(documento, caminhos["epub"], titulo=titulo, autor=autor, recursos=recursos)
    gravar_html(documento, caminhos["html"], titulo=titulo, autor=autor, recursos=recursos)
    exportar_pdf(documento, caminhos["pdf"], titulo=titulo, autor=autor, recursos=recursos)
    problemas = {formato: validar_exportacao(caminho, formato)
                 for formato, caminho in caminhos.items()}
    return {"caminhos": caminhos, "problemas": problemas}

def _atributos_do_html(elemento: ElementoEditorial) -> str:
    corpo = " data-corpo" if (elemento.tipo, elemento.estilo or "Corpo") == ("paragraph", "Corpo") else ""
    return f" class='editorial-style'{corpo}" + fe.atributo_style(fe.paragrafo_das_props(elemento.propriedades))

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
        return _html_tabela(props.get("rows", []))
    if elemento.tipo == "diagram":
        return _html_diagrama(elemento, recursos)
    if elemento.tipo == "image":
        return _html_imagem(elemento, recursos.get(elemento.id))
    return ""

def _html_estrutura(elemento: ElementoEditorial, classe: str, texto: str, marcador: str) -> str:
    if elemento.tipo == "section":
        return _html_secao(elemento)
    nivel = 1 if int(elemento.propriedades.get("nivel", 1)) == 1 else 2
    return f"<h{nivel}{classe} data-element-id='{html.escape(elemento.id)}'>{texto}{marcador}</h{nivel}>"

def _html_tabela(linhas) -> str:
    partes = []
    for i, linha in enumerate(linhas):
        celulas = "".join(_html_celula(c, i == 0) for c in linha)
        partes.append(f"<tr>{celulas}</tr>")
    corpo = "".join(partes)
    return f"<table>{corpo}</table>"

def _html_secao(elemento: ElementoEditorial) -> str:
    titulo = html.escape(str(elemento.propriedades.get("title", "")))
    return f"<section class='editorial-section' data-element-id='{html.escape(elemento.id)}' data-title='{titulo}'></section>"

def _html_celula(valor, cabecalho: bool) -> str:
    if cabecalho:
        return f"<th scope='col'>{html.escape(str(valor))}</th>"
    return f"<td>{html.escape(str(valor))}</td>"

def _html_textual(elemento: ElementoEditorial, classe: str, texto: str, marcador: str) -> str:
    alvo = {"note": "aside", "caption": "figcaption"}.get(elemento.tipo, "p")
    return f"<{alvo}{classe} data-element-id='{html.escape(elemento.id)}'>{texto}{marcador}</{alvo}>"

def _html_imagem(elemento: ElementoEditorial, dados: bytes | None) -> str:
    props = elemento.propriedades
    if dados is None:
        return f"<p>[recurso ausente: {html.escape(str(props.get('resource', '')))}]</p>"
    alt = html.escape(str(props.get("alt", "Imagem")), quote=True)
    encoded = base64.b64encode(dados).decode()
    return f"<img alt='{alt}' aria-label='{alt}' src='data:image/png;base64,{encoded}' data-element-id='{html.escape(elemento.id)}'>"

def _html_diagrama(elemento: ElementoEditorial, recursos: Mapping[str, bytes]) -> str:
    props = elemento.propriedades
    legenda = html.escape(str(props.get("caption") or props.get("alt", "Diagrama")))
    figura = _html_imagem(elemento, recursos[elemento.id]) if elemento.id in recursos else ""
    return (f"<figure data-element-id='{html.escape(elemento.id)}'>{figura}"
            f"<figcaption>{legenda}</figcaption></figure>")
