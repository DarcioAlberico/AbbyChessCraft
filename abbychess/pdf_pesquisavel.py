"""O PDF pesquisável (§12.1): a página original como está, com a camada de texto invisível tirada
dos boxes do projeto (o que o livro ensinou e o que o usuário corrigiu), o FEN de cada diagrama
confiável sobre o tabuleiro, os marcadores pelos títulos e os rótulos pelos números impressos.
As peças vêm de `core.searchable_pdf`. À parte de `exportar.py` (SPEC-qualidade Q-E6,
CA-Q-A1)."""

from __future__ import annotations

import io
import logging
import os
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, List, NamedTuple, Optional, Sequence

from core.box_model import BoxEntry

from abbychess import gravacao as gv
from abbychess import pagina as pg
from abbychess import sequencia as sq
from abbychess.diagramas import DiagramaLido
from abbychess.margens import _funcoes_dos_candidatos, numeros_impressos
from abbychess.montagem import DPI_DA_LEITURA, Estrutura, palavras, titulos_das_paginas
from abbychess.pedido import (NadaParaExportar, Progresso, idioma_do_arquivo,
                              idioma_do_livro)
from abbychess.projeto import ProjetoDeLivro
from abbychess.verificacao import caixa_da_palavra

log = logging.getLogger(__name__)


#: Quando ler a página da camada de texto do PDF: "auto" (quando a régua do
#: `core.pdf_nativo` aceita a página) ou "nunca" (sempre dos boxes do projeto).
CAMADA = ("auto", "nunca")


@dataclass
class ResumoDoPdf:
    paginas: int = 0
    caracteres: int = 0
    #: Páginas em que a camada invisível que o PDF já trazia foi trocada pela nossa.
    camadas_trocadas: int = 0
    #: Páginas com texto visível próprio (PDF nascido digital): ficam sem a nossa
    #: camada, que duplicaria a busca.
    com_texto_proprio: List[int] = field(default_factory=list)
    sem_glifo: int = 0
    #: Diagramas com o FEN na camada de texto.
    fens: int = 0
    #: Os marcadores (o sumário do PDF) pelos títulos do Documento, e os que o PDF original
    #: já tinha e ficaram (o sumário do editor vale mais que o nosso).
    marcadores: int = 0
    marcadores_do_original: int = 0
    #: As páginas ganharam o número impresso como rótulo (o "23" que o leitor mostra).
    rotulos: bool = False

    def resumo(self) -> str:
        """Uma linha, para a barra de status (o relatório da exportação, `exportar`)."""
        partes = [f"{self.paginas} página(s), {self.caracteres} caracteres na camada"]
        if self.camadas_trocadas:
            partes.append(f"camada antiga trocada em {self.camadas_trocadas}")
        if self.com_texto_proprio:
            partes.append(f"{len(self.com_texto_proprio)} com texto próprio ficaram sem camada")
        if self.fens:
            partes.append(f"{self.fens} diagrama(s) com o FEN pesquisável")
        if self.sem_glifo:
            partes.append(f"{self.sem_glifo} sem glifo na fonte")
        if self.marcadores:
            partes.append(f"{self.marcadores} marcador(es) pelos títulos")
        if self.marcadores_do_original:
            partes.append(f"o sumário do PDF original ficou ({self.marcadores_do_original} "
                          "marcadores)")
        if self.rotulos:
            partes.append("páginas com o número impresso como rótulo")
        return "; ".join(partes) + "."


def _texto_visivel(page) -> bool:
    """A página tem texto que aparece, e não só uma camada de OCR invisível."""
    try:
        return any(traco.get("type") != 3 for traco in page.get_texttrace())
    except Exception as erro:  # PDF estranho: na dúvida, é texto de verdade
        log.debug("o rastro do texto não saiu (%s)", erro, exc_info=True)
        return bool(page.get_text("text").strip())


def _tirar_camada_invisivel(page) -> bool:
    """Apaga a camada de OCR que o PDF já trazia, sem tocar em imagem nem traço.

    Os PDFs digitalizados costumam vir com o OCR de fábrica, e no Darcy Lima é
    essa camada que lê "hb7" onde está impresso "♗b7". Somar a nossa a ela
    faria a busca achar as duas leituras.
    """
    import fitz

    if not page.get_text("text").strip():
        return False
    page.add_redact_annot(page.rect)
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE,
                          graphics=fitz.PDF_REDACT_LINE_ART_NONE)
    return True


def _escrever_camada(page, boxes: Sequence[BoxEntry], escala: float, fontes, resumo) -> None:
    """A leitura do projeto como texto invisível, uma palavra por vez.

    **Por palavra, e não por caractere** como em `core.searchable_pdf`: com um
    caractere em cada posição, o vão entre os boxes de uma palavra vira espaço
    na extração, e no Darcy Lima a busca por "abertura" não achava nada ("abertu
    ra"). A palavra entra inteira no retângulo dos seus boxes, com o corpo que a
    faz ocupar essa largura. A palavra girada, ou com caractere que a fonte
    principal não desenha, cai para o caminho de lá, caractere a caractere.
    """
    _inserir_as_fontes(page, fontes)
    lidos = [b for b in boxes if b.char]
    for linha in palavras(lidos):
        _escrever_linha(page, linha, lidos, escala, fontes, resumo)


def _inserir_as_fontes(page, fontes) -> None:
    for fonte in fontes:
        page.insert_font(fontname=fonte.nome, **fonte.origem)


def _escrever_linha(page, linha, lidos: Sequence[BoxEntry], escala: float, fontes, resumo) -> None:
    """Cada palavra da linha inteira no retângulo dos boxes dela, ou caractere a caractere."""
    for texto, indices in linha:
        grupo = [lidos[i] for i in indices]
        fonte = _a_que_cabe_inteira(texto, grupo, fontes)
        if fonte is not None:
            caixa = BoxEntry(texto, *caixa_da_palavra(lidos, indices))
            _escrever(page, caixa, texto, fonte.nome, fonte.metrica, escala)
            resumo.caracteres += len(texto)
            continue
        for b in grupo:
            _escrever_box(page, b, escala, fontes, resumo)


def _a_que_cabe_inteira(texto: str, grupo: Sequence[BoxEntry], fontes) -> Optional["_Fonte"]:
    """A fonte que desenha todo caractere da palavra, se ela não está girada; a dos símbolos,
    que não tem letras, não conta."""
    if any((b.angulo or 0) % 360 for b in grupo):
        return None
    return _a_que_desenha(texto, fontes[:2])


def _a_que_desenha(texto: str, fontes) -> Optional["_Fonte"]:
    return next((f for f in fontes if texto and all(f.metrica.has_glyph(ord(c)) for c in texto)),
                None)


def _escrever_fens(page, diagramas: Sequence[DiagramaLido], escala: float, fontes,
                   resumo) -> None:
    """O FEN dos diagramas confiáveis, invisível no alto do tabuleiro, e o lado a jogar.

    O FEN fica sozinho na faixa de cima, para a busca achá-lo inteiro; na faixa
    de baixo dela vai a marca do lado, como no texto alternativo do DOCX e do
    EPUB: o `w` que ninguém disse sai "assumido", e o diagrama que ninguém
    conferiu, "não revisado".
    """
    from core import lado_a_jogar

    nome, fonte = fontes[0].nome, fontes[0].metrica
    for d in diagramas:
        if not d.confiavel:
            continue
        x1, y1, x2, y2 = d.caixa
        altura = max(10, (y2 - y1) // 8)
        faixa = BoxEntry(d.fen, x1, y1, x2, y1 + altura)
        _escrever(page, faixa, d.fen, nome, fonte, escala)
        marca = d.marca_do_lado() + ("" if d.conferido else f"; {lado_a_jogar.NAO_REVISADO}")
        _escrever(page, BoxEntry(marca, x1, y1 + altura, x2, y1 + 2 * altura), marca,
                  nome, fonte, escala)
        resumo.fens += 1


def _escrever_box(page, b: BoxEntry, escala: float, fontes, resumo) -> None:
    from abbychess import texto as tx

    char = tx.normalizar(b.char, tx.IMPRESSO)          # a ligadura sai "fi": a busca acha
    if not char:
        return
    fonte = _a_que_desenha(char, fontes)
    if fonte is None:
        resumo.sem_glifo += 1
        return
    _escrever(page, b, char, fonte.nome, fonte.metrica, escala)
    resumo.caracteres += len(char)


def _origem_do_texto(angulo: int, x1: float, y1: float, x2: float, y2: float):
    """Onde a linha de base começa, para cada ângulo do box: a 90° o texto sobe da base,
    a 270° desce do topo. A regra de `core.searchable_pdf`, aqui para não depender de um
    privado do core."""
    import fitz

    if angulo % 360 == 90:
        return fitz.Point(x2, y2)
    if angulo % 360 == 270:
        return fitz.Point(x1, y1)
    return fitz.Point(x1, y2)


def _corpo_que_preenche(fonte, texto: str, largura_alvo: float, altura_alvo: float) -> float:
    """O corpo que faz o texto ocupar a largura do box (a seleção no leitor de PDF cai
    sobre o caractere certo). A regra de `core.searchable_pdf`, aqui para não depender de
    um privado do core."""
    corpo = max(altura_alvo, 1.0)
    largura = fonte.text_length(texto, fontsize=corpo)
    if largura > 0 and largura_alvo > 0:
        corpo *= largura_alvo / largura
    return max(1.0, min(corpo, altura_alvo * 3.0))


def _escrever(page, b: BoxEntry, texto: str, nome: str, metrica, escala: float) -> None:

    x1, y1, x2, y2 = b.x1 * escala, b.y1 * escala, b.x2 * escala, b.y2 * escala
    angulo = (b.angulo or 0) % 360
    if angulo in (90, 270):
        corpo = _corpo_que_preenche(metrica, texto, y2 - y1, x2 - x1)
    else:
        corpo = _corpo_que_preenche(metrica, texto, x2 - x1, y2 - y1)
    page.insert_text(_origem_do_texto(angulo, x1, y1, x2, y2), texto, fontname=nome,
                     fontsize=corpo, render_mode=3, rotate=angulo)


class _Fonte(NamedTuple):
    nome: str
    metrica: object
    #: De onde o `insert_font` a tira: o arquivo ou os bytes.
    origem: dict


#: O nome, no PDF, da fonte das letras que a das peças não tem.
FONTE_DAS_LETRAS = "abbytexto"


def _fontes() -> List[_Fonte]:
    """A das peças, a das letras e a dos símbolos, na ordem em que são tentadas. A primeira
    (Segoe UI Symbol) não tem o cirílico: sem a segunda, a que o PyMuPDF traz, o livro russo
    saía sem as letras na camada e a busca do leitor de PDF não achava nada."""
    import fitz

    from core.chess_pdf_processor import FONTES_DE_SIMBOLO, resolve_chess_font
    from core.searchable_pdf import FONTE_OCR, FONTE_SIMBOLOS

    caminho, letras = resolve_chess_font(), fitz.Font("helv")
    fontes = [_Fonte(FONTE_OCR, fitz.Font(fontfile=caminho), {"fontfile": caminho}),
              _Fonte(FONTE_DAS_LETRAS, letras, {"fontbuffer": letras.buffer})]
    simbolos = next((p for p in FONTES_DE_SIMBOLO if os.path.exists(p)), "")
    if simbolos:
        fontes.append(_Fonte(FONTE_SIMBOLOS, fitz.Font(fontfile=simbolos), {"fontfile": simbolos}))
    return fontes


def _na_original(caixa, angulo: float, largura: int, altura: int):
    """O box da página endireitada levado ao lugar dele na página do PDF original.

    Só translada, sem girar o box: a inclinação é de no máximo três graus, e a
    camada invisível precisa estar onde a palavra está, para a seleção e a
    busca acertarem. `caixa` é um `BoxEntry` ou uma tupla x1, y1, x2, y2.
    """
    x1, y1, x2, y2 = ((caixa.x1, caixa.y1, caixa.x2, caixa.y2) if isinstance(caixa, BoxEntry)
                      else caixa)
    cx, cy = pg.ponto_original((x1 + x2) / 2, (y1 + y2) / 2, angulo, largura, altura)
    dx, dy = round(cx - (x1 + x2) / 2), round(cy - (y1 + y2) / 2)
    movida = (x1 + dx, y1 + dy, x2 + dx, y2 + dy)
    if isinstance(caixa, BoxEntry):
        return replace(caixa, x1=movida[0], y1=movida[1], x2=movida[2], y2=movida[3])
    return movida


def exportar_pdf_pesquisavel(projeto: ProjetoDeLivro, caminho: str | Path,
                             indices: Optional[Iterable[int]] = None, *,
                             progresso: Optional[Progresso] = None) -> ResumoDoPdf:
    """O PDF com as páginas reconhecidas e a leitura do projeto como texto invisível.

    A página do PDF do livro sem quadro nem giro sai do original, sem rasterizar; as outras
    (as inseridas, as cortadas e as giradas, §12.4 CA-12.16, as com borracha, CA-12.17, e
    toda página de fonte em imagem) viram uma página de PDF com a imagem da entrada a 300 dpi, a que se vê no
    programa, e a camada casa com ela sem conta nenhuma.

    O projeto que endireita as páginas tem os boxes nas coordenadas da página
    endireitada; no PDF original eles voltam ao lugar da página torta.
    """
    lidas = set(projeto.resumo.paginas_lidas())
    alvo = sorted(lidas if indices is None else lidas.intersection(indices))
    if not alvo:
        raise NadaParaExportar("Nenhuma página reconhecida para exportar.")
    resumo = ResumoDoPdf()
    fontes = _fontes()
    fonte = pg.fonte_do_projeto(projeto)
    doc, imagens, tinha_rotulos = _abrir_o_pdf(projeto, fonte, alvo)
    escala = 72.0 / DPI_DA_LEITURA
    try:
        for feitas, (page, indice) in enumerate(zip(doc, alvo), start=1):
            _camada_da_pagina(page, projeto, fonte, indice, indice not in imagens, escala,
                              fontes, resumo)
            resumo.paginas += 1
            if progresso:
                progresso(feitas, len(alvo))
        doc.set_language(idioma_do_arquivo(idioma_do_livro(projeto)))
        _marcar_reduzir_e_gravar(doc, projeto, alvo, resumo, tinha_rotulos, Path(caminho))
    finally:
        doc.close()
    return resumo


def _abrir_o_pdf(projeto: ProjetoDeLivro, fonte: pg.FonteDePaginas, alvo: Sequence[int]):
    """(o PDF das páginas do alvo, as posições que saem como imagem, se o original tinha
    rótulos de página). A posição no livro -> a página do PDF (§12.4); a que não sai do
    original, a imagem."""
    entradas = [projeto.sequencia.entrada_em(i) for i in alvo]
    imagens = {i for i, e in zip(alvo, entradas)
               if not projeto.origem.e_pdf or not e.do_livro_sem_geometria or e.borrachas}
    if imagens:
        return _pdf_com_imagens(projeto, fonte, alvo, entradas, imagens), imagens, False
    doc, tinha_rotulos = _pdf_do_original(projeto, [e.pagina for e in entradas])
    return doc, imagens, tinha_rotulos


def _pdf_do_original(projeto: ProjetoDeLivro, paginas_do_pdf: List[int]):
    """(o PDF original só com as páginas do alvo, se ele tinha rótulos de página)."""
    import fitz

    #: O livro na ordem do PDF: o sumário e os rótulos do original ainda servem. Reordenado,
    #: eles saem e são refeitos pelos títulos e pelos números impressos do Documento.
    na_ordem = paginas_do_pdf == sorted(paginas_do_pdf)
    doc = fitz.open(projeto.fonte)
    # O `select` apaga os rótulos de página do original: o que ele tinha é lido antes.
    tinha_rotulos = na_ordem and bool(doc.get_page_labels())
    todas = len(paginas_do_pdf) >= doc.page_count
    doc.select(paginas_do_pdf)                  # o `select` aceita qualquer ordem
    if not todas:
        # As etiquetas de acessibilidade apontam para as páginas que saíram, e as levariam
        # todas: quatro páginas do Kasparov davam um arquivo de 30 MB.
        for chave in ("StructTreeRoot", "MarkInfo"):
            doc.xref_set_key(doc.pdf_catalog(), chave, "null")
    if not na_ordem:
        doc.set_toc([])                         # o sumário do original, fora de ordem
    return doc, tinha_rotulos


def _camada_da_pagina(page, projeto: ProjetoDeLivro, fonte: pg.FonteDePaginas, indice: int,
                      do_original: bool, escala: float, fontes, resumo: ResumoDoPdf) -> None:
    """A camada invisível e os FEN da página; a do original com texto visível próprio fica
    como está, e a camada de OCR que ela trazia sai."""
    if do_original and _texto_visivel(page):
        resumo.com_texto_proprio.append(indice)
        return
    if do_original and _tirar_camada_invisivel(page):
        resumo.camadas_trocadas += 1
    boxes, diagramas = _leitura_no_lugar(page, projeto, fonte, indice, do_original, escala)
    _escrever_camada(page, boxes, escala, fontes, resumo)
    _escrever_fens(page, diagramas, escala, fontes, resumo)


def _leitura_no_lugar(page, projeto: ProjetoDeLivro, fonte: pg.FonteDePaginas, indice: int,
                      do_original: bool, escala: float):
    """Os boxes e os diagramas da página, no lugar deles na página do PDF."""
    boxes = projeto.carregar_pagina(indice) or []
    diagramas = projeto.carregar_diagramas(indice)
    # A imagem da entrada já é a endireitada; a página do original, não.
    angulo = fonte.inclinacao(indice) if do_original else 0.0
    if not angulo:
        return boxes, diagramas
    largura = round(page.rect.width / escala)
    altura = round(page.rect.height / escala)
    return ([_na_original(b, angulo, largura, altura) for b in boxes],
            [replace(d, caixa=_na_original(d.caixa, angulo, largura, altura))
             for d in diagramas])


def _marcar_reduzir_e_gravar(doc, projeto: ProjetoDeLivro, alvo: Sequence[int],
                             resumo: ResumoDoPdf, tinha_rotulos: bool, caminho: Path) -> None:
    try:
        _marcar_o_pdf(doc, projeto, alvo, resumo, tinha_rotulos)
    except Exception as erro:  # noqa: BLE001 — sem marcadores o PDF continua bom
        log.warning("os marcadores e os rótulos do PDF não saíram (%s)", erro, exc_info=True)
    try:
        doc.subset_fonts()
    except Exception as erro:  # sem subset o arquivo só fica maior
        log.info("as fontes do PDF não foram reduzidas (%s)", erro, exc_info=True)
    _gravar_pdf(doc, caminho)


def _pdf_com_imagens(projeto: ProjetoDeLivro, fonte: pg.FonteDePaginas, alvo: Sequence[int],
                     entradas: Sequence[sq.Entrada], imagens: set):
    """O PDF novo, página a página: a do original (`insert_pdf`, sem rasterizar) ou a imagem
    da entrada (as posições de `imagens`). O sumário do original não vem: os marcadores saem
    dos títulos do Documento."""
    import fitz

    doc = fitz.open()
    original = None
    escala = 72.0 / DPI_DA_LEITURA
    try:
        if projeto.origem.e_pdf:
            original = fitz.open(projeto.fonte)
        for indice, entrada in zip(alvo, entradas):
            if indice not in imagens:
                doc.insert_pdf(original, from_page=entrada.pagina, to_page=entrada.pagina,
                               links=False, annots=False)
                continue
            imagem = fonte.pagina(indice)
            dados = io.BytesIO()
            imagem.save(dados, format="PNG", optimize=True)
            pagina = doc.new_page(width=imagem.width * escala, height=imagem.height * escala)
            pagina.insert_image(pagina.rect, stream=dados.getvalue())
        doc.set_toc([])
    except BaseException:
        doc.close()
        raise
    finally:
        if original is not None:
            original.close()
    return doc


def _marcar_o_pdf(doc, projeto: ProjetoDeLivro, alvo: Sequence[int], resumo: ResumoDoPdf,
                  tinha_rotulos: bool = False) -> None:
    """Os marcadores pelos títulos do Documento e os rótulos pelo número impresso.

    O sumário e os rótulos que o PDF original já trazia ficam: são do editor, e um
    sumário refeito pelo OCR seria pior. Sem título nenhum, o PDF sai sem marcadores. Os
    modelos são carregados uma vez só para as duas coisas."""
    posicao = {indice: k for k, indice in enumerate(alvo)}
    lidos = {indice: Estrutura.da_pagina(projeto.carregar_modelo(indice)) for indice in alvo}
    _marcadores(doc, projeto, alvo, posicao, lidos, resumo)
    if not tinha_rotulos:
        _rotulos(doc, alvo, posicao, lidos, resumo)


def _marcadores(doc, projeto: ProjetoDeLivro, alvo: Sequence[int], posicao: dict, lidos: dict,
                resumo: ResumoDoPdf) -> None:
    """O sumário do original, se ele tinha; senão, um marcador por título do Documento."""
    # Depois do `select`, os marcadores das páginas que ficaram de fora já saíram.
    original = [m for m in doc.get_toc() if m[2] > 0]
    if original:
        resumo.marcadores_do_original = len(original)
        return
    titulos = titulos_das_paginas(projeto, alvo, lidos)
    if titulos:
        doc.set_toc([[1, titulo, posicao[indice] + 1] for indice, titulo in titulos])
        resumo.marcadores = len(titulos)


def _rotulos(doc, alvo: Sequence[int], posicao: dict, lidos: dict, resumo: ResumoDoPdf) -> None:
    """Os rótulos de página pelo número impresso, quando o livro diz algum."""
    # A altura de cada página sai do próprio PDF aberto (a 300 dpi, como os boxes).
    funcoes = _funcoes_dos_candidatos(
        {i: (lidos[i][0], round(doc[posicao[i]].rect.height * DPI_DA_LEITURA / 72))
         for i in alvo})
    numeros = numeros_impressos(lidos, funcoes, alvo)
    if not numeros:
        return
    doc.set_page_labels(_regras_dos_rotulos(alvo, posicao, numeros))
    resumo.rotulos = True


def _regras_dos_rotulos(alvo: Sequence[int], posicao: dict, numeros: dict) -> List[dict]:
    """Uma regra por trecho de números seguidos; as páginas sem número, em romanos."""
    regras: List[dict] = []
    anterior: Optional[int] = None
    for indice in alvo:
        numero = numeros.get(indice)
        if numero is None:
            # Sem número (as páginas de rosto, antes do 1): romanos, a partir do i. A
            # primeira regra tem de estar na página 0, ou o rótulo do PDF fica inválido.
            if anterior is not None or not regras:
                regras.append({"startpage": posicao[indice], "prefix": "", "style": "r",
                               "firstpagenum": 1})
            anterior = None
            continue
        if anterior is None or numero != anterior + 1:
            regras.append({"startpage": posicao[indice], "prefix": "", "style": "D",
                           "firstpagenum": numero})
        anterior = numero
    return regras


#: Até quantos objetos o PDF é gravado comparando-os entre si, para juntar os repetidos. O tempo
#: cresce com o quadrado: com 145 mil (o Kasparov, etiquetado), passava de 15 minutos.
OBJETOS_PARA_COMPARAR = 20_000


def _gravar_pdf(doc, caminho: Path) -> None:
    """Grava ao lado e troca no fim. Com `SOURCE_DATE_EPOCH`, os mesmos bytes (CA-12.6): as
    datas do arquivo são a dela, e o identificador do original fica (o PyMuPDF sorteia a
    segunda metade do `/ID` a cada gravação)."""
    epoca = os.environ.get("SOURCE_DATE_EPOCH", "").strip()
    if epoca.isdigit():
        quando = datetime.fromtimestamp(int(epoca), timezone.utc).strftime("D:%Y%m%d%H%M%S+00'00'")
        doc.set_metadata({**(doc.metadata or {}), "creationDate": quando, "modDate": quando})

    limpeza = 3 if doc.xref_length() <= OBJETOS_PARA_COMPARAR else 2

    def escrever(temporario: Path) -> None:
        if epoca.isdigit():
            doc.save(str(temporario), garbage=limpeza, deflate=True, no_new_id=True)
        else:
            doc.save(str(temporario), garbage=limpeza, deflate=True)

    gv.gravar_por(caminho, escrever)
