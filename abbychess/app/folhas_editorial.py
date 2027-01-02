"""As folhas do modo editorial (SPEC-modo-edicao-texto §12, Dec-ED9): um desenho só para a vista
em folhas, a impressão e o PDF.

- ``Folhas``: o documento de impressão cortado em folhas, com as margens, o cabeçalho, o rodapé
  e o número que o documento pede (``LayoutEditorial``). ``desenhar`` pinta uma delas em
  qualquer lugar; ``escrever_em`` pinta todas na impressora ou no PDF.
- ``VisorDeFolhas``: as folhas uma embaixo da outra, só para ver.
- ``VistaEmFolhas``: põe o visor no lugar do editor e o acompanha.
- ``DialogoDaFolha``: a configuração.

As medidas são em pixels da tela na escala 1. O texto é composto uma vez, com as medidas de
projeto das fontes (``setUseDesignMetrics``), e só depois ampliado para a tela, a impressora ou
o PDF: a linha quebra no mesmo lugar nos três."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Dict, Iterator, List, Optional, Tuple

from PySide6.QtCore import QPointF, QRect, QRectF, QSizeF, Qt, Signal
from PySide6.QtGui import (QAbstractTextDocumentLayout, QColor, QFont, QFontMetricsF, QGuiApplication,
                           QPainter, QPalette, QTextCursor, QTextDocument)
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtWidgets import (QAbstractScrollArea, QApplication, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QDoubleSpinBox, QFormLayout, QFrame, QLabel,
                               QLineEdit)

from abbychess.app import editor_rico as er
from abbychess.app import estilo as tema
from abbychess.layout_editorial import MENOR_CORPO_CM, LayoutEditorial

CM_POR_POLEGADA = 2.54
#: O vão entre as folhas do visor, em pixels.
VAO = 16
#: A maior parte da altura do texto que uma imagem ocupa: o resto é da linha dela.
ALTURA_DA_IMAGEM = 0.9

#: O que se deixa de desenhar no pé do texto da folha, em pixels.
FOLGA_DO_CORTE = 0.5


def pontos_por_polegada() -> float:
    return QGuiApplication.primaryScreen().logicalDotsPerInchX()


# ---------------------------------------------------------------- as folhas

def _margens_no_papel(folha: LayoutEditorial, papel_cm: Tuple[float, float]) -> List[float]:
    """As margens da folha, em cm. No papel da impressora em que não caibam, encolhem com ele."""
    esquerda, direita, superior, inferior = folha.margens
    margens = []
    for (antes, depois), lado, pedido in zip(((esquerda, direita), (superior, inferior)),
                                             papel_cm, folha.papel_cm):
        fator = 1.0 if lado - antes - depois >= MENOR_CORPO_CM else min(1.0, lado / pedido)
        margens += [antes * fator, depois * fator]
    return margens


def _imagens(doc: QTextDocument) -> Iterator[tuple]:
    """Cada imagem do documento: o cursor que a seleciona e o formato dela."""
    bloco = doc.begin()
    while bloco.isValid():
        it = bloco.begin()
        while not it.atEnd():
            fragmento = it.fragment()
            if fragmento.charFormat().isImageFormat():
                cursor = QTextCursor(doc)
                cursor.setPosition(fragmento.position())
                cursor.setPosition(fragmento.position() + fragmento.length(),
                                   QTextCursor.MoveMode.KeepAnchor)
                yield cursor, fragmento.charFormat().toImageFormat()
            it += 1
        bloco = bloco.next()


def _encolher_imagens(doc: QTextDocument, largura: float, altura: float) -> None:
    """A imagem maior que o texto da folha encolhe até caber, na proporção dela."""
    for cursor, fmt in list(_imagens(doc)):
        fator = min(1.0, largura / max(1.0, fmt.width()), altura / max(1.0, fmt.height()))
        if fator < 1.0:
            fmt.setWidth(fmt.width() * fator)
            fmt.setHeight(fmt.height() * fator)
            cursor.setCharFormat(fmt)


def _fonte_da_margem(asp: er.Aspecto, dpi: float) -> QFont:
    fonte = QFont(asp.fonte)
    fonte.setPixelSize(max(1, round(asp.tamanho * dpi / 72)))   # em pontos, cresceria com o papel
    fonte.setBold(asp.negrito)
    fonte.setItalic(asp.italico)
    return fonte


class Folhas:
    """O documento de impressão (escala 1) em folhas do tamanho de ``papel`` (em pontos)."""

    def __init__(self, doc: QTextDocument, folha: LayoutEditorial, estilos, papel: Optional[QSizeF] = None):
        self.doc, self.folha = doc, folha
        self.dpi = pontos_por_polegada()
        por_cm = self.dpi / CM_POR_POLEGADA
        cm = folha.papel_cm if papel is None else tuple(
            lado * CM_POR_POLEGADA / 72 for lado in (papel.width(), papel.height()))
        esquerda, direita, superior, inferior = (m * por_cm for m in _margens_no_papel(folha, cm))
        self.papel = QSizeF(cm[0] * por_cm, cm[1] * por_cm)
        #: O lugar do texto na folha.
        self.corpo = QRectF(esquerda, superior, self.papel.width() - esquerda - direita,
                            self.papel.height() - superior - inferior)
        self._margens = {nome: er.aspecto(estilos, nome) for nome in ("Cabeçalho", "Rodapé")}
        _encolher_imagens(doc, self.corpo.width(), self.corpo.height() * ALTURA_DA_IMAGEM)
        doc.setUseDesignMetrics(True)
        doc.setDocumentMargin(0)
        doc.setPageSize(self.corpo.size())

    @property
    def quantas(self) -> int:
        return max(1, self.doc.pageCount())

    # ---- desenhar

    def desenhar(self, pintor: QPainter, n: int) -> None:
        """A folha ``n`` (de 0), com o canto do papel na origem do pintor."""
        area = QRectF(0, n * self.corpo.height(), self.corpo.width(), self.corpo.height())
        contexto = QAbstractTextDocumentLayout.PaintContext()
        # O que começa no corte é da folha seguinte: sem a folga, a borda dele risca o pé desta.
        area.setHeight(area.height() - FOLGA_DO_CORTE)
        contexto.clip = area
        paleta = QPalette()
        paleta.setColor(QPalette.ColorRole.Text, tema.TINTA)      # não a do tema escuro
        contexto.palette = paleta
        pintor.save()
        pintor.translate(self.corpo.topLeft() - area.topLeft())
        pintor.setClipRect(area, Qt.ClipOperation.IntersectClip)
        self.doc.documentLayout().draw(pintor, contexto)
        pintor.restore()
        self._desenhar_as_margens(pintor, n)

    def _desenhar_as_margens(self, pintor: QPainter, n: int) -> None:
        corpo, folha = self.corpo, self.folha
        cima = QRectF(corpo.left(), 0, corpo.width(), corpo.top())
        baixo = QRectF(corpo.left(), corpo.bottom(), corpo.width(), self.papel.height() - corpo.bottom())
        numero = 0.0
        if folha.numerar:
            numero = self._linha(pintor, baixo, "Rodapé", str(n + 1), "right") + 12
        self._linha(pintor, cima, "Cabeçalho", folha.cabecalho)
        self._linha(pintor, baixo.adjusted(0, 0, -numero, 0), "Rodapé", folha.rodape)

    def _linha(self, pintor: QPainter, onde: QRectF, estilo: str, texto: str, lado: str = "") -> float:
        """Uma linha no meio da altura da margem; a que não cabe acaba em reticências. Devolve a
        largura dela."""
        if not texto:
            return 0.0
        asp = self._margens[estilo]
        fonte = _fonte_da_margem(asp, self.dpi)
        medidas = QFontMetricsF(fonte)
        texto = medidas.elidedText(texto, Qt.TextElideMode.ElideRight, onde.width())
        horizontal = {"center": Qt.AlignmentFlag.AlignHCenter,
                      "right": Qt.AlignmentFlag.AlignRight}.get(lado or asp.alinhamento, Qt.AlignmentFlag.AlignLeft)
        pintor.save()
        pintor.setFont(fonte)
        pintor.setPen(QColor(asp.cor or er.COR_PADRAO))
        pintor.drawText(onde, int(horizontal | Qt.AlignmentFlag.AlignVCenter), texto)
        pintor.restore()
        return medidas.horizontalAdvance(texto)

    # ---- na impressora e no PDF

    def _sequencia(self, impressora: QPrinter) -> List[int]:
        """As folhas pedidas no diálogo, na ordem: o intervalo, a última primeiro, as cópias."""
        primeira = max(1, impressora.fromPage())
        ultima = min(self.quantas, impressora.toPage() or self.quantas)
        folhas = list(range(primeira - 1, ultima))
        if impressora.pageOrder() == QPrinter.PageOrder.LastPageFirst:
            folhas.reverse()
        copias = 1 if impressora.supportsMultipleCopies() else max(1, impressora.copyCount())
        if impressora.collateCopies():
            return folhas * copias
        return [n for n in folhas for _ in range(copias)]

    def escrever_em(self, impressora: QPrinter) -> bool:
        """Todas as folhas pedidas; falso se a impressora não aceitou o trabalho."""
        impressora.setFullPage(True)                    # as margens são as da folha
        pintor = QPainter()
        if not pintor.begin(impressora):
            return False
        pintor.scale(impressora.logicalDpiX() / self.dpi, impressora.logicalDpiY() / self.dpi)
        for k, n in enumerate(self._sequencia(impressora)):
            if k:
                impressora.newPage()
            self.desenhar(pintor, n)
        return pintor.end()

    # ---- do elemento à folha, e de volta

    def _topo_do_elemento(self, elemento_id: str) -> Optional[float]:
        composicao = self.doc.documentLayout()
        bloco = self.doc.begin()
        while bloco.isValid():
            if bloco.blockFormat().stringProperty(er.PROP_ID) == elemento_id:
                return composicao.blockBoundingRect(bloco).top()
            bloco = bloco.next()
        for quadro in self.doc.rootFrame().childFrames():
            if quadro.frameFormat().stringProperty(er.PROP_ID) == elemento_id:
                return composicao.frameBoundingRect(quadro).top()
        return None

    def lugares(self, ids) -> Dict[str, Tuple[int, float]]:
        """A folha (de 0) e a altura nela, em pontos, dos blocos de ``ids``, numa passada só."""
        composicao, achados = self.doc.documentLayout(), {}
        alto = self.corpo.height()
        bloco = self.doc.begin()
        while bloco.isValid():
            nome = bloco.blockFormat().stringProperty(er.PROP_ID)
            if nome in ids and nome not in achados:
                topo = composicao.blockBoundingRect(bloco).top()
                folha = min(self.quantas - 1, int((topo + 1) // alto))
                achados[nome] = folha, (self.corpo.top() + topo - folha * alto) * 72 / self.dpi
            bloco = bloco.next()
        return achados

    def folha_do_elemento(self, elemento_id: str) -> Optional[int]:
        topo = self._topo_do_elemento(elemento_id)
        return None if topo is None else min(self.quantas - 1, int((topo + 1) // self.corpo.height()))

    def elemento_em(self, n: int, ponto: QPointF) -> Tuple[str, int]:
        """O id do elemento mais perto do ponto da folha ``n`` e a letra dentro dele."""
        no_texto = QPointF(ponto.x() - self.corpo.x(),
                           min(max(0.0, ponto.y() - self.corpo.y()), self.corpo.height() - 1)
                           + n * self.corpo.height())
        posicao = max(0, self.doc.documentLayout().hitTest(no_texto, Qt.HitTestAccuracy.FuzzyHit))
        bloco = self.doc.findBlock(posicao)
        tabela = QTextCursor(bloco).currentTable()
        if tabela is not None:
            return tabela.format().stringProperty(er.PROP_ID), 0
        letra = posicao - bloco.position()
        while bloco.isValid() and not bloco.blockFormat().stringProperty(er.PROP_ID):
            bloco, letra = bloco.previous(), 0          # a legenda é do diagrama de cima
        return (bloco.blockFormat().stringProperty(er.PROP_ID) if bloco.isValid() else ""), letra


# ---------------------------------------------------------------- o visor

class VisorDeFolhas(QAbstractScrollArea):
    """As folhas uma embaixo da outra, na ordem, só para ver."""
    #: O clique duplo: o elemento e a letra dele, para editar ali.
    editar_pedido = Signal(str, int)
    zoom_pedido = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.folhas: Optional[Folhas] = None
        self.escala = 1.0
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAccessibleName("Folhas do livro, só para ver")
        self.viewport().setCursor(Qt.CursorShape.ArrowCursor)

    @property
    def quantas(self) -> int:
        return self.folhas.quantas if self.folhas is not None else 0

    def mostrar(self, folhas: Folhas, escala: float) -> None:
        self.folhas, self.escala = folhas, escala
        self._medir()
        self.viewport().update()

    def ir_a_folha(self, n: int) -> None:
        self.verticalScrollBar().setValue(round(n * self._passo()))

    @property
    def folha_atual(self) -> int:
        """A folha que está no alto do visor."""
        if not self.quantas:
            return 0
        return min(self.quantas - 1, int((self.verticalScrollBar().value() + self._passo() / 2) // self._passo()))

    # ---- medidas

    def _lados(self) -> Tuple[float, float]:
        papel = self.folhas.papel
        return papel.width() * self.escala, papel.height() * self.escala

    def _passo(self) -> float:
        return self._lados()[1] + VAO

    def retangulo_da_folha(self, n: int) -> QRectF:
        """Onde a folha está no visor, com a rolagem de agora."""
        largura, altura = self._lados()
        x = max(float(VAO), (self.viewport().width() - largura) / 2) - self.horizontalScrollBar().value()
        return QRectF(x, VAO + n * self._passo() - self.verticalScrollBar().value(), largura, altura)

    def _medir(self) -> None:
        if self.folhas is None:
            return
        area = self.viewport().size()
        total = VAO + self.quantas * self._passo()
        # A última folha também chega ao alto do visor.
        maximo = max(total - area.height(), (self.quantas - 1) * self._passo())
        vertical, horizontal = self.verticalScrollBar(), self.horizontalScrollBar()
        vertical.setRange(0, max(0, round(maximo)))
        vertical.setPageStep(area.height())
        vertical.setSingleStep(40)
        horizontal.setRange(0, max(0, round(self._lados()[0] + 2 * VAO - area.width())))
        horizontal.setPageStep(area.width())

    # ---- eventos

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self._medir()

    def _folhas_em(self, area: QRect) -> range:
        rolagem = self.verticalScrollBar().value()
        primeira = int((area.top() + rolagem - VAO) // self._passo())
        ultima = int((area.bottom() + rolagem - VAO) // self._passo())
        return range(max(0, primeira), min(self.quantas, ultima + 1))

    def paintEvent(self, evento):
        pintor = QPainter(self.viewport())
        pintor.fillRect(evento.rect(), tema.MESA_DO_EDITORIAL)
        if self.folhas is None:
            return
        pintor.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        for n in self._folhas_em(evento.rect()):
            r = self.retangulo_da_folha(n)
            pintor.setPen(tema.BORDA_DO_PAPEL)
            pintor.setBrush(tema.PAPEL)
            pintor.drawRect(r)
            pintor.save()
            pintor.translate(r.topLeft())
            pintor.scale(self.escala, self.escala)
            self.folhas.desenhar(pintor, n)
            pintor.restore()

    def mouseDoubleClickEvent(self, evento):
        if self.folhas is None:
            return
        ponto = evento.position()
        for n in self._folhas_em(QRect(ponto.toPoint(), ponto.toPoint())):
            r = self.retangulo_da_folha(n)
            if r.contains(ponto):
                elemento_id, letra = self.folhas.elemento_em(n, (ponto - r.topLeft()) / self.escala)
                if elemento_id:
                    self.editar_pedido.emit(elemento_id, letra)

    def wheelEvent(self, evento):
        if evento.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom_pedido.emit(1 if evento.angleDelta().y() > 0 else -1)
            evento.accept()
            return
        super().wheelEvent(evento)


# ---------------------------------------------------------------- a vista no lugar do editor

#: O que continua valendo com as folhas à vista. O resto mexe no texto do editor, que está
#: escondido, e fica desligado.
ACOES_NAS_FOLHAS = frozenset((
    "salvar", "desfazer", "refazer", "ir_para", "anterior", "proxima", "primeira", "ultima",
    "voltar_ocr", "reimportar_pagina", "reimportar_livro", "reimportar_impresso",
    "paragrafos_pagina", "paragrafos_livro",
    "exportar_docx", "exportar_epub", "exportar_html", "exportar_pdf",
    "imprimir", "imprimir_pagina", "visualizar", "visualizar_pagina", "configurar_folha",
    "ver_folhas", "ver_original", "ver_estrutura", "zoom_mais", "zoom_menos", "zoom_100"))


@contextmanager
def _ampulheta():
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        yield
    finally:
        QApplication.restoreOverrideCursor()


class VistaEmFolhas:
    """O livro em folhas no lugar do editor: é o que sai na impressão e no PDF."""

    def __init__(self, area):
        self.area = area
        self.ligada = False
        self.visor = VisorDeFolhas()
        self.visor.hide()
        self.visor.zoom_pedido.connect(area.passo_de_zoom_do_texto)
        self.visor.editar_pedido.connect(self.editar_em)
        area.documento_mudou.connect(self.refazer)
        area.pagina_mudou.connect(self.ir_a_pagina)

    def ligar(self, ligada: bool) -> None:
        if ligada == self.ligada:
            return
        if ligada and self.area.busca.isVisibleTo(self.area):
            self.area.busca.fechar()                    # ela troca texto no editor, que se esconde
        self.ligada = ligada
        self.area.mesa.setVisible(not ligada)
        self.visor.setVisible(ligada)
        self.area.acoes["ver_folhas"].setChecked(ligada)
        self._ligar_a_edicao(not ligada)
        self.area.atualizar_controles()
        if ligada:
            self.refazer()
            self.visor.setFocus()
            self.area.estado.setText(f"Em folhas: {self.visor.quantas}, como no PDF. "
                                     "Clique duplo para editar naquele ponto")
        else:
            self.area.editor.setFocus()
            self.area.estado.setText("De volta à edição")

    def _ligar_a_edicao(self, ligada: bool) -> None:
        for nome, acao in self.area.acoes.items():
            if nome not in ACOES_NAS_FOLHAS:
                acao.setEnabled(ligada)
        for controle in self.area.controles_da_edicao:
            controle.setEnabled(ligada)

    def refazer(self) -> None:
        """Compõe as folhas de novo, no lugar em que se estava."""
        if not self.ligada:
            return
        with _ampulheta():
            self.visor.mostrar(self.area.impressao.folhas(), self.area.escala)
        self.ir_a_pagina(self.area.pagina_atual)

    def mudar_zoom(self) -> None:
        if self.ligada:
            folha = self.visor.folha_atual
            self.visor.mostrar(self.visor.folhas, self.area.escala)
            self.visor.ir_a_folha(folha)

    def ir_a_pagina(self, pagina: int) -> None:
        primeiro = self.area.impressao.primeiro_da_pagina(pagina) if self.ligada else None
        if primeiro is not None:
            self.ir_ao_elemento(primeiro.id)

    def ir_ao_elemento(self, elemento_id: str) -> None:
        folha = self.visor.folhas.folha_do_elemento(elemento_id) if self.ligada else None
        if folha is not None:
            self.visor.ir_a_folha(folha)

    def editar_em(self, elemento_id: str, letra: int) -> None:
        """Volta ao editor, com o cursor na letra clicada."""
        self.ligar(False)
        self.area.selecionar_elemento(elemento_id)
        cursor = self.area.editor.textCursor()
        bloco = cursor.block()
        cursor.setPosition(bloco.position() + min(letra, bloco.length() - 1))
        self.area.editor.setTextCursor(cursor)
        self.area.editor.ensureCursorVisible()


# ---------------------------------------------------------------- a configuração

MARGENS = (("margem_superior", "Margem &superior:"), ("margem_inferior", "Margem &inferior:"),
           ("margem_esquerda", "Margem &esquerda:"), ("margem_direita", "Margem &direita:"))


def _caixa_de_cm(valor: float) -> QDoubleSpinBox:
    caixa = QDoubleSpinBox()
    caixa.setRange(0, 20)
    caixa.setDecimals(2)
    caixa.setSingleStep(0.25)
    caixa.setSuffix(" cm")
    caixa.setValue(valor)
    return caixa


class DialogoDaFolha(QDialog):
    def __init__(self, folha: LayoutEditorial, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configurar a folha")
        self.orientacao = QComboBox()
        for rotulo, chave in (("Em pé (retrato)", "retrato"), ("Deitada (paisagem)", "paisagem")):
            self.orientacao.addItem(rotulo, chave)
        self.orientacao.setCurrentIndex(self.orientacao.findData(folha.orientacao))
        self.margens = {chave: _caixa_de_cm(getattr(folha, chave)) for chave, _ in MARGENS}
        self.cabecalho = QLineEdit(folha.cabecalho)
        self.rodape = QLineEdit(folha.rodape)
        self.numerar = QCheckBox("&Numerar as folhas, no canto de baixo")
        self.numerar.setChecked(folha.numerar)
        self.aviso = QLabel()
        self.aviso.setWordWrap(True)
        tema.papel(self.aviso, "erro")
        onde = QLabel("Papel A4. Vale na vista em folhas, no modo Página, na impressão e no PDF; "
                      "não muda o DOCX, o EPUB nem o HTML.")
        onde.setWordWrap(True)
        tema.papel(onde, "dica")
        botoes = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.ok = botoes.button(QDialogButtonBox.StandardButton.Ok)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        forma = QFormLayout(self)
        forma.addRow("&Orientação:", self.orientacao)
        for chave, rotulo in MARGENS:
            forma.addRow(rotulo, self.margens[chave])
        forma.addRow("&Cabeçalho:", self.cabecalho)
        forma.addRow("&Rodapé:", self.rodape)
        forma.addRow("", self.numerar)
        for linha in (onde, self.aviso, botoes):
            forma.addRow(linha)
        self.orientacao.currentIndexChanged.connect(self._conferir)
        for caixa in self.margens.values():
            caixa.valueChanged.connect(self._conferir)
        self.setMinimumWidth(440)

    def _conferir(self) -> None:
        try:
            LayoutEditorial(**self.valores())
            problema = ""
        except ValueError as erro:
            problema = str(erro)
        self.aviso.setText(problema[:1].upper() + problema[1:])
        self.ok.setEnabled(not problema)

    def valores(self) -> dict:
        return {**{chave: caixa.value() for chave, caixa in self.margens.items()},
                "orientacao": self.orientacao.currentData(),
                "cabecalho": self.cabecalho.text().strip(), "rodape": self.rodape.text().strip(),
                "numerar": self.numerar.isChecked()}


def perguntar_folha(area) -> None:
    dialogo = DialogoDaFolha(area.documento.folha, area)
    if dialogo.exec() == QDialog.DialogCode.Accepted:
        area.configurar_folha(**dialogo.valores())
