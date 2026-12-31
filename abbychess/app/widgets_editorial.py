"""As peças visuais do Modo de Edição de Texto: o editor rico, a página original com zoom, a
estrutura do livro e a barra de localizar e substituir."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QPixmap, QTextDocument
from PySide6.QtWidgets import (QCheckBox, QGridLayout, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QSpinBox, QTextEdit, QToolBar, QToolButton,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from abbychess.app import editor_rico as er
from abbychess.app import estilo as tema
from abbychess.app.colagem_editorial import FORMATO
from abbychess.app.formato_ao_corrigir import formato_mantido
from abbychess.app.icones import icone

FUNDO_DA_MESA = tema.MESA_DO_EDITORIAL.name()


class EditorRico(QTextEdit):
    """O ``QTextEdit`` do modo editorial: o desfazer vai para o modelo (Ctrl+Z e Ctrl+Y viram
    sinais), Ctrl+roda dá zoom, o Enter no fim de um título pede um parágrafo de Corpo."""
    desfazer_pedido = Signal()
    refazer_pedido = Signal()
    zoom_pedido = Signal(int)
    #: O QMenu de contexto, para a área juntar as ações dela.
    menu_pedido = Signal(object)
    #: O Enter acabou de abrir um parágrafo depois de um título.
    paragrafo_depois_de_titulo = Signal()
    #: O botão do mouse soltou (o fim de uma seleção, para o pincel de formatação).
    mouse_solto = Signal()
    #: Acabou de colar (ou de soltar um arraste): os objetos que vieram junto, ou ``None``.
    colado = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        #: Dá os objetos da seleção (``Colagem.empacotar``), para a cópia os levar.
        self.empacotar = None
        self._soltando = False
        self._colados = []

    def createMimeDataFromSelection(self):
        mime = super().createMimeDataFromSelection()
        dados = self.empacotar(self.textCursor()) if self.empacotar is not None else None
        if dados:
            mime.setData(FORMATO, dados)
        return mime

    def insertFromMimeData(self, mime):
        super().insertFromMimeData(mime)
        dados = bytes(mime.data(FORMATO).data()) if mime.hasFormat(FORMATO) else None
        if self._soltando:
            self._colados.append(dados)
        else:
            self.colado.emit(dados)

    def dropEvent(self, evento):
        # O Qt solta o arraste num bloco de edição só: a página é acertada depois dele.
        self._soltando = True
        try:
            super().dropEvent(evento)
        finally:
            self._soltando = False
        colados, self._colados = self._colados, []
        for dados in colados:
            self.colado.emit(dados)

    def mouseReleaseEvent(self, evento):
        super().mouseReleaseEvent(evento)
        self.mouse_solto.emit()

    def keyPressEvent(self, evento):
        if evento.matches(QKeySequence.StandardKey.Undo):
            self.desfazer_pedido.emit()
        elif _e_refazer(evento):
            self.refazer_pedido.emit()
        elif _e_enter_simples(evento):
            cursor = self.textCursor()
            depois_de_titulo = (cursor.atBlockEnd() and not cursor.hasSelection() and
                                cursor.blockFormat().stringProperty(er.PROP_ESTILO).startswith("Título"))
            super().keyPressEvent(evento)
            if depois_de_titulo:
                self.paragrafo_depois_de_titulo.emit()
        else:
            with formato_mantido(self, evento):
                super().keyPressEvent(evento)

    def wheelEvent(self, evento):
        if evento.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom_pedido.emit(1 if evento.angleDelta().y() > 0 else -1)
            evento.accept()
            return
        super().wheelEvent(evento)

    def contextMenuEvent(self, evento):
        menu = self.createStandardContextMenu(evento.pos())
        self.menu_pedido.emit(menu)
        menu.exec(evento.globalPos())
        menu.deleteLater()


def _e_refazer(evento) -> bool:
    return evento.matches(QKeySequence.StandardKey.Redo) or (
        evento.key() == Qt.Key.Key_Y and evento.modifiers() == Qt.KeyboardModifier.ControlModifier)


def _e_enter_simples(evento) -> bool:
    return (evento.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            and evento.modifiers() == Qt.KeyboardModifier.NoModifier)


class _FiltroDoVisor(QObject):
    """Ctrl+roda no visor: zoom; o tamanho mudou: o ajuste refeito."""

    def __init__(self, painel: "PainelDaPagina"):
        super().__init__(painel)
        self.painel = painel

    def eventFilter(self, obj, evento):
        if evento.type() == QEvent.Type.Wheel and evento.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.painel.zoom_livre(10 if evento.angleDelta().y() > 0 else -10)
            return True
        if evento.type() == QEvent.Type.Resize:
            QTimer.singleShot(0, self.painel.mostrar_pixmap)
        return False


class PainelDaPagina(QWidget):
    """A página do PDF ao lado do editor, somente leitura: zoom, ajustar à página e à largura."""
    zoom_mudou = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pixmap_da_pagina = QPixmap()
        self.ajuste = "pagina"
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(0)
        coluna.addWidget(self._barra())
        self.visor = QLabel("Página de referência\n(somente leitura)")
        self.visor.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.visor.setMinimumSize(1, 1)
        self.area = QScrollArea()
        self.area.setWidgetResizable(False)
        self.area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.area.setWidget(self.visor)
        self.area.setStyleSheet(f"QScrollArea {{ background: {FUNDO_DA_MESA}; border: none; }}")
        self.area.viewport().installEventFilter(_FiltroDoVisor(self))
        coluna.addWidget(self.area, 1)

    def _barra(self) -> QToolBar:
        barra = QToolBar()
        barra.setIconSize(QSize(16, 16))
        rotulo = QLabel(" Página original ")
        rotulo.setStyleSheet("font-weight: 600;")
        barra.addWidget(rotulo)
        barra.addSeparator()
        barra.addAction(icone("zoom-out"), "Diminuir").triggered.connect(lambda: self.zoom_livre(-10))
        self.zoom = QSpinBox()
        self.zoom.setRange(25, 300)
        self.zoom.setValue(100)
        self.zoom.setSuffix("%")
        self.zoom.setToolTip("Zoom da página original (Ctrl+roda)")
        self.zoom.valueChanged.connect(self._zoom_mudou)
        barra.addWidget(self.zoom)
        barra.addAction(icone("zoom-in"), "Aumentar").triggered.connect(lambda: self.zoom_livre(10))
        barra.addAction(icone("maximize"), "Ajustar à página").triggered.connect(lambda: self.ajustar("pagina"))
        largura = barra.addAction("↔")
        largura.setToolTip("Ajustar à largura")
        largura.triggered.connect(lambda: self.ajustar("largura"))
        return barra

    def _zoom_mudou(self, valor: int):
        self.mostrar_pixmap()
        self.zoom_mudou.emit(valor)

    def zoom_livre(self, passo: int):
        self.zoom.setValue(self.zoom.value() + passo)

    def ajustar(self, modo: str):
        self.ajuste = modo
        if self.zoom.value() != 100:
            self.zoom.setValue(100)
        else:
            self.mostrar_pixmap()

    def mostrar_texto(self, texto: str):
        self.pixmap_da_pagina = QPixmap()
        self.visor.setPixmap(QPixmap())
        self.visor.setText(texto)
        self.visor.adjustSize()

    def mostrar(self, pixmap: Optional[QPixmap]) -> bool:
        if pixmap is None or pixmap.isNull():
            return False
        self.pixmap_da_pagina = pixmap
        self.mostrar_pixmap()
        return True

    def mostrar_pixmap(self):
        if self.pixmap_da_pagina.isNull():
            return
        largura = self.area.viewport().width() - 16
        altura = self.area.viewport().height() - 16
        if largura < 100 or altura < 100:
            largura, altura = 640, 900
        tamanho = self.pixmap_da_pagina.size()
        ajuste = largura / tamanho.width()
        if self.ajuste != "largura":
            ajuste = min(ajuste, altura / tamanho.height())
        escala = ajuste * self.zoom.value() / 100
        exibicao = self.pixmap_da_pagina.scaled(
            max(1, round(tamanho.width() * escala)), max(1, round(tamanho.height() * escala)),
            Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self.visor.resize(exibicao.size())
        self.visor.setPixmap(exibicao)


class PainelDaEstrutura(QTreeWidget):
    """Os títulos do livro, com a página de cada um; o clique leva ao título."""
    elemento_escolhido = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderLabels(["Estrutura", "p."])
        self.setColumnWidth(0, 150)
        self.setMinimumWidth(120)
        self.itemClicked.connect(self._escolhido)
        self.itemActivated.connect(self._escolhido)

    def _escolhido(self, item, _coluna=0):
        eid = item.data(0, Qt.ItemDataRole.UserRole)
        if eid:
            self.elemento_escolhido.emit(eid)

    def atualizar(self, documento, pagina_atual: int):
        self.clear()
        pagina, capitulo, atual = 0, None, None
        for e in documento.elements:
            pagina += e.tipo == "page_break"
            if e.tipo == "heading" and e.texto.strip():
                item = self._item(e, pagina)
                capitulo = self._pendurar(item, _nivel(e), capitulo)
                atual = atual or (item if pagina == pagina_atual else None)
        self.expandAll()
        if atual is not None:
            self.setCurrentItem(atual)

    def _pendurar(self, item, nivel: int, capitulo):
        """O capítulo no topo; o título debaixo do último capítulo. Devolve o capítulo."""
        if capitulo is not None and nivel > 1:
            capitulo.addChild(item)
            return capitulo
        self.addTopLevelItem(item)
        return item if nivel <= 1 else capitulo

    @staticmethod
    def _item(e, pagina: int) -> QTreeWidgetItem:
        texto = e.texto.replace("\n", " ").strip()
        item = QTreeWidgetItem([texto, str(pagina + 1)])
        item.setData(0, Qt.ItemDataRole.UserRole, e.id)
        item.setToolTip(0, texto)
        fonte = item.font(0)
        fonte.setBold(_nivel(e) <= 1)
        item.setFont(0, fonte)
        return item


def _nivel(e) -> int:
    return int(e.propriedades.get("nivel", 2) or 2)


class BarraDeBusca(QWidget):
    """Localizar e substituir, embaixo do editor (Ctrl+F, Ctrl+H)."""
    localizar = Signal(str, bool)
    substituir = Signal(str, str)
    substituir_tudo = Signal(str, str, bool)
    fechada = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        grade = QGridLayout(self)
        grade.setContentsMargins(6, 4, 6, 4)
        self.campo = QLineEdit()
        self.campo.setPlaceholderText("Localizar")
        self.campo.setClearButtonEnabled(True)
        self.troca = QLineEdit()
        self.troca.setPlaceholderText("Substituir por")
        self.maiusculas = QCheckBox("Diferenciar maiúsculas")
        self.palavra = QCheckBox("Palavra inteira")
        self.no_livro = QCheckBox("No livro todo")
        self.no_livro.setChecked(True)
        self.resultado = QLabel()
        botoes = {nome: QPushButton(nome) for nome in ("Anterior", "Próximo", "Substituir", "Substituir tudo")}
        fechar = QToolButton()
        fechar.setText("✕")
        fechar.setAutoRaise(True)
        fechar.setToolTip("Fechar (Esc)")
        for linha, widgets in enumerate(((QLabel("Localizar:"), self.campo, botoes["Anterior"],
                                          botoes["Próximo"], self.maiusculas, self.palavra),
                                         (QLabel("Substituir:"), self.troca, botoes["Substituir"],
                                          botoes["Substituir tudo"], self.no_livro, self.resultado))):
            for coluna, widget in enumerate(widgets):
                grade.addWidget(widget, linha, coluna)
        grade.addWidget(fechar, 0, 7)
        grade.setColumnStretch(1, 1)
        self.campo.returnPressed.connect(lambda: self.localizar.emit(self.campo.text(), True))
        botoes["Próximo"].clicked.connect(lambda: self.localizar.emit(self.campo.text(), True))
        botoes["Anterior"].clicked.connect(lambda: self.localizar.emit(self.campo.text(), False))
        botoes["Substituir"].clicked.connect(lambda: self.substituir.emit(self.campo.text(), self.troca.text()))
        botoes["Substituir tudo"].clicked.connect(lambda: self.substituir_tudo.emit(
            self.campo.text(), self.troca.text(), self.no_livro.isChecked()))
        fechar.clicked.connect(self.fechar)

    def fechar(self):
        self.hide()
        self.fechada.emit()

    def keyPressEvent(self, evento):
        if evento.key() == Qt.Key.Key_Escape:
            self.fechar()
            return
        super().keyPressEvent(evento)

    def flags(self) -> QTextDocument.FindFlag:
        f = QTextDocument.FindFlag(0)
        if self.maiusculas.isChecked():
            f |= QTextDocument.FindFlag.FindCaseSensitively
        if self.palavra.isChecked():
            f |= QTextDocument.FindFlag.FindWholeWords
        return f

    def mostrar(self, substituir: bool, selecionado: str = ""):
        self.show()
        if selecionado and er.SEPARADOR_DE_PARAGRAFO not in selecionado:
            self.campo.setText(selecionado)
        (self.troca if substituir and self.campo.text() else self.campo).setFocus()
        self.campo.selectAll()
