"""Mais comandos do editor do modo editorial, sobre a área (``WorkspaceEdicaoTexto``):

- ``Impressao``: imprimir o livro ou a página, e visualizar a impressão; com uma
  ``AreaForaDaTela``, o PDF sai em qualquer thread;
- ``Pincel``: o pincel de formatação (copia a formatação do cursor e a aplica na seleção);
- ``mudar_corpo``: aumentar e diminuir a fonte, trecho a trecho (Ctrl+] e Ctrl+[);
- ``Tabelas``: linhas e colunas novas, apagar linha, coluna ou a tabela;
- ``inserir_imagem``: uma imagem de arquivo, guardada como recurso do documento.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterator, Mapping, Optional, Set, Tuple

import fitz
from PySide6.QtCore import QMarginsF, QSizeF, Qt
from PySide6.QtGui import (QImage, QPageLayout, QPageSize, QTextBlockFormat, QTextCharFormat, QTextCursor,
                           QTextDocument, QTextFormat)
from PySide6.QtPrintSupport import QPrintDialog, QPrinter, QPrintPreviewDialog

from abbychess import gravacao as gv
from abbychess import sumario_editorial as se
from abbychess.app import editor_rico as er
from abbychess.app import pagina_editorial as pe
from abbychess.app.comandos_editorial import selecao_ou_palavra
from abbychess.app.folhas_editorial import Folhas
from abbychess.exportador_editorial import validar_exportacao
from abbychess.modelo_editorial import DocumentoEditorial, ElementoEditorial

#: Os passos de Ctrl+] e Ctrl+[, em pontos (os do Word).
PASSOS_DO_CORPO = (8, 9, 10, 10.5, 11, 12, 14, 16, 18, 20, 22, 24, 28, 32, 36, 48, 72)
TIPOS_IMPRESSOS = er.TIPOS_TEXTO | er.TIPOS_OBJETO | {"table"}


# ---------------------------------------------------------------- imprimir

def _primeiro_impresso(documento: DocumentoEditorial, pagina: int) -> Optional[ElementoEditorial]:
    ini, fim = pe.faixa_da_pagina(documento, pagina)
    return next((e for e in documento.elements[ini:fim] if e.tipo in TIPOS_IMPRESSOS), None)


def inicios_das_paginas(documento: DocumentoEditorial) -> Set[str]:
    """Os ids dos primeiros elementos impressos de cada página, da segunda em diante."""
    primeiros = (_primeiro_impresso(documento, pagina) for pagina in range(1, documento.paginas))
    return {primeiro.id for primeiro in primeiros if primeiro is not None}


def _quebrar_antes(doc: QTextDocument, ids: Set[str]) -> None:
    """Cada página do editorial começa numa folha nova."""
    bloco = doc.begin()
    while bloco.isValid():
        fmt = bloco.blockFormat()
        if fmt.stringProperty(er.PROP_ID) in ids:
            fmt.setPageBreakPolicy(QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore)
            QTextCursor(bloco).setBlockFormat(fmt)
        bloco = bloco.next()
    for quadro in doc.rootFrame().childFrames():
        fmt = quadro.frameFormat()
        if fmt.stringProperty(er.PROP_ID) in ids:
            fmt.setPageBreakPolicy(QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore)
            quadro.setFrameFormat(fmt)


def imagem_do_recurso(elemento: ElementoEditorial,
                      ler: Callable[[str], Optional[bytes]]) -> Optional[QImage]:
    """A imagem do recurso, que ``ler`` dá pelo nome; o diagrama com FEN é desenhado do FEN
    (``None`` aqui)."""
    recurso = str(elemento.propriedades.get("resource") or "")
    if not recurso or (elemento.tipo == "diagram" and elemento.propriedades.get("fen")):
        return None
    dados = ler(recurso)
    imagem = QImage()
    return imagem if dados and imagem.loadFromData(dados) else None


class AreaForaDaTela:
    """O que a ``Impressao`` usa da área para o PDF, sem nenhum widget: um documento que ninguém
    mais muda e os recursos dele, pelo nome ou pelo id do elemento."""

    def __init__(self, documento: DocumentoEditorial, recursos: Mapping[str, bytes]):
        self.documento, self.recursos = documento, recursos

    def imagem_do_objeto(self, elemento: ElementoEditorial) -> Optional[QImage]:
        return imagem_do_recurso(
            elemento, lambda nome: self.recursos.get(nome) or self.recursos.get(elemento.id))


class Impressao:
    """O livro (ou uma página) num ``QTextDocument`` de impressão, em escala 1."""

    def __init__(self, area):
        self.area = area

    def documento(self, pagina: Optional[int] = None) -> QTextDocument:
        livro = self.area.documento
        doc = QTextDocument()           # sem dono: nasce e morre na thread de quem pediu
        if pagina is None:
            elementos = [e for e in livro.elements if e.tipo != "page_break"]
            inicios = inicios_das_paginas(livro)
        else:
            elementos, inicios = pe.elementos_da_pagina(livro, pagina), set()
        pe.escrever_pagina(doc, elementos, livro.styles, 1.0, self.area.imagem_do_objeto,
                           para_imprimir=True)
        _quebrar_antes(doc, inicios)
        return doc

    def primeiro_da_pagina(self, pagina: int) -> Optional[ElementoEditorial]:
        """O primeiro elemento que se imprime da página, ou ``None`` na página vazia."""
        return _primeiro_impresso(self.area.documento, pagina)

    def folhas(self, livro: bool = True, papel: Optional[QSizeF] = None) -> Folhas:
        """O livro (ou a página atual) em folhas, com a configuração do documento; ``papel``, em
        pontos, é o da impressora."""
        documento = self.area.documento
        return Folhas(self.documento(None if livro else self.area.pagina_atual), documento.folha,
                      documento.styles, papel)

    def _impressora(self, pdf: bool = False) -> QPrinter:
        """Uma impressora em A4, na orientação da folha. O formato vem antes do papel: com a
        impressora padrão do Windows de recibo, ela recusa o A4 e o PDF saía com 72 mm."""
        impressora = QPrinter(QPrinter.PrinterMode.HighResolution)
        if pdf:
            impressora.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        deitada = self.area.documento.folha.orientacao == "paisagem"
        impressora.setPageLayout(QPageLayout(
            QPageSize(QPageSize.PageSizeId.A4),
            QPageLayout.Orientation.Landscape if deitada else QPageLayout.Orientation.Portrait, QMarginsF()))
        return impressora

    def _folhas_no_papel(self, impressora: QPrinter, livro: bool) -> Folhas:
        """As folhas no papel que a impressora tem."""
        return self.folhas(livro, impressora.pageLayout().fullRect(QPageLayout.Unit.Point).size())

    def imprimir_em(self, impressora: QPrinter, livro: bool = True) -> bool:
        """Falso se a impressora não aceitou."""
        return self._folhas_no_papel(impressora, livro).escrever_em(impressora)

    def imprimir(self, livro: bool = True) -> None:
        impressora = self._impressora()
        dialogo = QPrintDialog(impressora, self.area)
        dialogo.setWindowTitle("Imprimir o livro" if livro else "Imprimir esta página")
        if dialogo.exec() == QPrintDialog.DialogCode.Accepted:
            aceito = self.imprimir_em(impressora, livro)
            self.area.estado.setText("Enviado para a impressora" if aceito
                                     else "A impressora não aceitou o trabalho")

    def visualizar(self, livro: bool = True) -> None:
        dialogo = QPrintPreviewDialog(self._impressora(), self.area)
        dialogo.setWindowTitle("Visualizar impressão")
        dialogo.paintRequested.connect(lambda impressora: self.imprimir_em(impressora, livro))
        dialogo.resize(1000, 900)
        dialogo.exec()

    def gravar_pdf(self, caminho: str, livro: bool = True, titulo: str = "",
                   idioma: str = "") -> None:
        """O PDF pelo motor da impressão (Dec-ED9), com os marcadores dos títulos. O Qt não diz quando não consegue gravar:
        o PDF é conferido antes de trocar com o de antes, e a falha levanta."""
        def conferir(temporario):
            problemas = validar_exportacao(temporario, "pdf")
            if problemas:
                raise OSError("o PDF não foi gravado: " + "; ".join(problemas))
        gv.gravar_por(caminho, lambda temporario: self._escrever_pdf(temporario, livro, titulo, idioma),
                      conferir)

    def _escrever_pdf(self, caminho, livro: bool, titulo: str, idioma: str) -> None:
        impressora = self._impressora(pdf=True)
        impressora.setOutputFileName(str(caminho))
        impressora.setDocName(titulo)
        folhas = self._folhas_no_papel(impressora, livro)
        if not folhas.escrever_em(impressora):
            return                                      # a conferência diz que não gravou
        titulos = se.titulos(self.area.documento)
        lugares = folhas.lugares({t.id for t in titulos})
        if lugares or idioma:
            with fitz.open(caminho) as pdf:
                if lugares:
                    se.marcar_pdf(pdf, titulos, lugares)
                if idioma:
                    pdf.set_language(idioma)
                pdf.saveIncr()


# ---------------------------------------------------------------- pincel de formatação

_PROPS_DO_DESTINO = (er.PROP_ID, er.PROP_ESTILO, er.PROP_OBJETO)


class Pincel:
    """Copia a formatação de caractere e de parágrafo do cursor; aplica na seleção."""

    def __init__(self, area):
        self.area = area
        self.caractere: Optional[QTextCharFormat] = None
        self.paragrafo: Optional[QTextBlockFormat] = None

    def copiar(self) -> bool:
        editor = self.area.editor
        fmt = editor.currentCharFormat()
        if fmt.isImageFormat():
            self.area.estado.setText("O cursor está num objeto: ponha-o no texto para copiar a formatação")
            return False
        self.caractere = QTextCharFormat(fmt)
        self.paragrafo = QTextBlockFormat(editor.textCursor().blockFormat())
        editor.viewport().setCursor(Qt.CursorShape.CrossCursor)
        self.area.estado.setText("Formatação copiada: selecione o texto que vai recebê-la")
        return True

    def soltar(self) -> None:
        self.area.editor.viewport().setCursor(Qt.CursorShape.IBeamCursor)

    def _formato_do_bloco(self, bloco) -> QTextBlockFormat:
        fmt = QTextBlockFormat(self.paragrafo)
        destino = bloco.blockFormat()
        for prop in _PROPS_DO_DESTINO:
            fmt.setProperty(prop, destino.property(prop))
        return fmt

    def colar(self) -> bool:
        cursor = self.area.editor.textCursor()
        if self.caractere is None or not cursor.hasSelection():
            self.area.estado.setText("Copie uma formatação e selecione o texto que vai recebê-la")
            return False
        with self.area.comando():
            cursor.setCharFormat(self.caractere)
            for bloco in list(self.area.paragrafos.blocos_da_selecao()):
                if not bloco.blockFormat().stringProperty(er.PROP_OBJETO):
                    QTextCursor(bloco).setBlockFormat(self._formato_do_bloco(bloco))
        self.area.estado.setText("Formatação aplicada")
        self.area.atualizar_controles()
        return True


# ---------------------------------------------------------------- tamanho da fonte

def proximo_corpo(atual: float, direcao: int) -> float:
    if direcao > 0:
        return next((p for p in PASSOS_DO_CORPO if p > atual + 0.01), PASSOS_DO_CORPO[-1])
    return next((p for p in reversed(PASSOS_DO_CORPO) if p < atual - 0.01), PASSOS_DO_CORPO[0])


def _trechos_da_selecao(doc, ini: int, fim: int) -> Iterator[Tuple[int, int, QTextCharFormat]]:
    """Os pedaços de formato igual entre ``ini`` e ``fim``."""
    bloco = doc.findBlock(ini)
    while bloco.isValid() and bloco.position() < fim:
        it = bloco.begin()
        while not it.atEnd():
            fragmento = it.fragment()
            a = max(ini, fragmento.position())
            b = min(fim, fragmento.position() + fragmento.length())
            if a < b:
                yield a, b, fragmento.charFormat()
            it += 1
        bloco = bloco.next()


def _corpo_do_formato(fmt: QTextCharFormat, area) -> float:
    tamanho = fmt.fontPointSize()
    if tamanho <= 0:
        tamanho = er.aspecto_do_bloco(area.documento.styles, area.editor.textCursor().block()).tamanho * area.escala
    return tamanho / area.escala


def mudar_corpo(area, direcao: int) -> None:
    """Ctrl+] e Ctrl+[: cada trecho da seleção (ou a palavra) sobe ou desce um passo."""
    editor = area.editor
    cursor = selecao_ou_palavra(editor)
    with area.comando():
        if cursor.hasSelection():
            doc = editor.document()
            for a, b, fmt in list(_trechos_da_selecao(doc, cursor.selectionStart(), cursor.selectionEnd())):
                novo = QTextCharFormat()
                novo.setFontPointSize(proximo_corpo(_corpo_do_formato(fmt, area), direcao) * area.escala)
                trecho = QTextCursor(doc)
                trecho.setPosition(a)
                trecho.setPosition(b, QTextCursor.MoveMode.KeepAnchor)
                trecho.mergeCharFormat(novo)
        else:                       # sem texto em volta: vale para o que se digitar
            novo = QTextCharFormat()
            novo.setFontPointSize(proximo_corpo(_corpo_do_formato(editor.currentCharFormat(), area), direcao)
                                  * area.escala)
            editor.mergeCurrentCharFormat(novo)
    area.atualizar_controles()


# ---------------------------------------------------------------- tabelas

class Tabelas:
    """Linhas e colunas da tabela do cursor."""

    def __init__(self, area):
        self.area = area

    def tabela(self):
        return self.area.editor.textCursor().currentTable()

    def _onde(self):
        tabela = self.tabela()
        if tabela is None:
            self.area.estado.setText("O cursor não está numa tabela")
            return None, None
        return tabela, tabela.cellAt(self.area.editor.textCursor())

    def linha(self, depois: bool) -> bool:
        tabela, celula = self._onde()
        if tabela is None:
            return False
        with self.area.comando():
            tabela.insertRows(celula.row() + int(depois), 1)
        return True

    def coluna(self, depois: bool) -> bool:
        tabela, celula = self._onde()
        if tabela is None:
            return False
        with self.area.comando():
            tabela.insertColumns(celula.column() + int(depois), 1)
        return True

    def com_cabecalho(self) -> bool:
        tabela = self.tabela()
        return tabela is not None and tabela.format().headerRowCount() > 0

    def cabecalho(self, ligado: bool) -> bool:
        """A primeira linha como cabeçalho: em negrito, e repetida em cada folha impressa."""
        tabela, _celula = self._onde()
        if tabela is None:
            return False
        props = self.area.documento.elemento(tabela.format().stringProperty(er.PROP_ID)).propriedades

        def mudar():
            props.pop("cabecalho", None)
            if ligado:
                props["cabecalho"] = True
        self.area.mudar_modelo("A primeira linha é o cabeçalho da tabela" if ligado
                               else "A tabela ficou sem cabeçalho", mudar)
        return True

    def apagar_linha(self) -> bool:
        tabela, celula = self._onde()
        if tabela is None:
            return False
        with self.area.comando():
            tabela.removeRows(celula.row(), 1)
        return True

    def apagar_coluna(self) -> bool:
        tabela, celula = self._onde()
        if tabela is None:
            return False
        with self.area.comando():
            tabela.removeColumns(celula.column(), 1)
        return True

    def apagar(self) -> bool:
        tabela, _celula = self._onde()
        if tabela is None:
            return False
        # Pelo modelo, e não pelo editor: os blocos vazios que o Qt punha em volta vão com ela.
        self.area.sincronizar_pagina()
        documento = self.area.documento
        elemento = documento.elemento(tabela.format().stringProperty(er.PROP_ID))
        self.area.mudar_modelo("Tabela apagada", lambda: documento.elements.remove(elemento))
        return True


# ---------------------------------------------------------------- imagem

def png_do_arquivo(caminho) -> Optional[Tuple[bytes, int, int]]:
    """A imagem do arquivo em PNG, com a largura e a altura; ``None`` se não for imagem."""
    imagem = QImage(str(caminho))
    if imagem.isNull():
        return None
    return pe.png_da_imagem(imagem), imagem.width(), imagem.height()


def inserir_imagem(area, caminho) -> Optional[str]:
    """A imagem do arquivo depois do parágrafo do cursor; o PNG vira recurso do documento."""
    lido = png_do_arquivo(caminho)
    if lido is None:
        area.estado.setText("O arquivo não é uma imagem que dê para abrir")
        return None
    dados, largura, altura = lido
    elemento = ElementoEditorial("image", propriedades={
        "alt": Path(caminho).stem, "largura": largura, "altura": altura, "origem_imagem": "arquivo"})
    elemento.propriedades["resource"] = f"{elemento.id}.png"
    area.guardar_recurso(elemento.propriedades["resource"], dados)
    indice = area.insercao.indice_depois_do_cursor()
    area.mudar_modelo("Imagem inserida", lambda: area.documento.inserir(elemento, indice))
    return elemento.id
