"""Workspace mínimo do modo editorial (M4), isolado da janela OCR."""
from __future__ import annotations
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QComboBox, QLabel, QMainWindow, QPlainTextEdit, QPushButton,
                               QSpinBox, QSplitter, QToolBar, QVBoxLayout, QWidget)
from abbychess.modelo_editorial import (DocumentoEditorial, ElementoEditorial, HistoricoEditorial,
                                        aplicar_estilo, formatar, mudou_desde_origem)
from abbychess.layout_editorial import LayoutEditorial

class WorkspaceEdicaoTexto(QWidget):
    documento_mudou = Signal()
    salvar_solicitado = Signal()
    origem_solicitada = Signal(int, object)
    corrigir_na_origem_solicitada = Signal(int, object)
    zoom_mudou = Signal(int)
    salvamento_mudou = Signal(str)
    voltar_ocr_solicitado = Signal(int)
    visor_selecionou_origem = Signal(int, object)
    pagina_mudou = Signal(int)

    def __init__(self, documento: DocumentoEditorial, parent=None):
        super().__init__(parent)
        self.documento = documento
        self.historico = HistoricoEditorial(documento)
        self._indice = 0
        self._elemento_selecionado = None
        self.sujo = False
        self.layout_editorial = LayoutEditorial("fluxo")
        self._construir()
        self._carregar()

    def _construir(self):
        raiz = QVBoxLayout(self)
        barra = QToolBar()
        self.estilo = QComboBox()
        self.estilo.addItems(self.documento.styles)
        self.estilo.currentTextChanged.connect(self._aplicar_estilo)
        barra.addWidget(QLabel("Estilo: "))
        barra.addWidget(self.estilo)
        self.desfazer_btn = QPushButton("Desfazer")
        self.refazer_btn = QPushButton("Refazer")
        self.salvar_btn = QPushButton("Salvar")
        self.negrito_btn = QPushButton("B")
        self.italico_btn = QPushButton("I")
        self.negrito_btn.clicked.connect(lambda: self._formatar_direto(negrito=True))
        self.italico_btn.clicked.connect(lambda: self._formatar_direto(italico=True))
        self.negrito_btn.setShortcut(QKeySequence("Ctrl+B"))
        self.italico_btn.setShortcut(QKeySequence("Ctrl+I"))
        self.voltar_btn = QPushButton("Voltar ao OCR")
        self.zoom = QSpinBox()
        self.zoom.setRange(25, 300)
        self.zoom.setValue(100)
        self.zoom.setSuffix("%")
        self.zoom.valueChanged.connect(self._mudar_zoom)
        self.alinhamento = QComboBox()
        self.alinhamento.addItems(["left", "center", "right", "justify"])
        self.alinhamento.currentTextChanged.connect(self._mudar_alinhamento)
        self.recuo = QSpinBox()
        self.recuo.setRange(0, 200)
        self.recuo.setSuffix(" pt")
        self.recuo.valueChanged.connect(self._mudar_recuo)
        self.modo_layout = QComboBox()
        self.modo_layout.addItems(["fluxo", "pagina"])
        self.modo_layout.currentTextChanged.connect(self._mudar_layout)
        self.espacamento = QSpinBox()
        self.espacamento.setRange(1, 300)
        self.espacamento.setValue(100)
        self.espacamento.setSuffix("%")
        self.espacamento.valueChanged.connect(self._mudar_espacamento)
        self.desfazer_btn.clicked.connect(self.desfazer)
        self.refazer_btn.clicked.connect(self.refazer)
        self.desfazer_btn.setShortcut(QKeySequence("Ctrl+Z"))
        self.refazer_btn.setShortcut(QKeySequence("Ctrl+Y"))
        self.salvar_btn.clicked.connect(self._salvar)
        self.salvar_btn.setShortcut(QKeySequence("Ctrl+S"))
        self.salvar_btn.setToolTip("Salvar o documento editorial")
        self.voltar_btn.clicked.connect(self._voltar_ocr)
        barra.addWidget(self.desfazer_btn); barra.addWidget(self.refazer_btn); barra.addWidget(self.salvar_btn)
        barra.addWidget(self.voltar_btn)
        barra.addWidget(self.negrito_btn); barra.addWidget(self.italico_btn)
        barra.addWidget(QLabel("Zoom: ")); barra.addWidget(self.zoom)
        barra.addWidget(QLabel("Alinhamento: ")); barra.addWidget(self.alinhamento)
        barra.addWidget(QLabel("Recuo: ")); barra.addWidget(self.recuo)
        barra.addWidget(QLabel("Espaçamento: ")); barra.addWidget(self.espacamento)
        barra.addWidget(QLabel("Modo: ")); barra.addWidget(self.modo_layout)
        raiz.addWidget(barra)
        divisor = QSplitter(Qt.Horizontal)
        self.visor = QLabel("Página de referência\n(somente leitura)")
        self.visor.setAlignment(Qt.AlignCenter)
        self.visor.setMinimumWidth(180)
        divisor.addWidget(self.visor)
        self.editor = QPlainTextEdit()
        self.editor.textChanged.connect(self._texto_mudou)
        self.editor.cursorPositionChanged.connect(self._cursor_mudou)
        divisor.addWidget(self.editor)
        raiz.addWidget(divisor)
        self.estado = QLabel("Pronto para salvar")
        raiz.addWidget(self.estado)

    def selecionar_elemento(self, elemento_id: str) -> bool:
        elemento = next((e for e in self.documento.elements if e.id == elemento_id), None)
        if elemento is None:
            self.estado.setText("Elemento não encontrado")
            return False
        self._elemento_selecionado = elemento_id
        if mudou_desde_origem(elemento):
            self.estado.setText("Mudou desde a origem OCR")
        origem = elemento.origem
        if not origem or "pid" not in origem:
            self.estado.setText("Sem origem OCR")
            return False
        self.estado.setText(f"Origem: página {int(origem['pid']) + 1}")
        self.origem_solicitada.emit(int(origem["pid"]), origem)
        return True

    def selecionar_indice(self, indice: int) -> bool:
        if not 0 <= indice < len(self.documento.elements):
            self.estado.setText("Índice de elemento inválido")
            return False
        return self.selecionar_elemento(self.documento.elements[indice].id)

    def limpar_selecao(self):
        self._elemento_selecionado = None
        self.estado.setText("Nenhum elemento selecionado")

    def selecionar_origem_do_visor(self, pid: int, gid: int | None = None) -> bool:
        elemento = self.documento.elemento_por_origem(pid, gid)
        if elemento is None:
            self.estado.setText("Nenhum elemento editorial nesta origem")
            return False
        self._elemento_selecionado = elemento.id
        cursor = self.editor.textCursor()
        cursor.setPosition(self._posicao_do_elemento(elemento.id))
        self.editor.setTextCursor(cursor)
        self.visor_selecionou_origem.emit(pid, elemento)
        self.estado.setText(f"Elemento selecionado: página {pid + 1}")
        return True

    def origem_do_cursor(self, posicao: int | None = None):
        """Retorna a origem do bloco que contém a posição textual do cursor."""
        posicao = self.editor.textCursor().position() if posicao is None else max(0, posicao)
        restante = posicao
        for elemento in self._elementos_textuais():
            tamanho = len(str(elemento.propriedades.get("text", "")))
            if restante <= tamanho:
                return elemento.origem
            restante -= tamanho + 2
        return None

    def corrigir_na_origem(self, elemento_id: str) -> bool:
        elemento = next((e for e in self.documento.elements if e.id == elemento_id), None)
        origem = elemento.origem if elemento else None
        if not origem or "pid" not in origem:
            self.estado.setText("Sem origem OCR")
            return False
        self.corrigir_na_origem_solicitada.emit(int(origem["pid"]), origem)
        self.estado.setText(f"Correção na origem: página {int(origem['pid']) + 1}")
        return True

    def _carregar(self):
        textos = [e.propriedades.get("text", "") for e in self.documento.elements
                  if e.tipo in {"paragraph", "heading", "note", "caption", "text_run"}]
        self.editor.blockSignals(True)
        self.editor.setPlainText("\n\n".join(textos))
        self.editor.blockSignals(False)

    def _elementos_textuais(self):
        return [e for e in self.documento.elements
                if e.tipo in {"paragraph", "heading", "note", "caption", "text_run"}]

    def _posicao_do_elemento(self, elemento_id: str) -> int:
        posicao = 0
        for elemento in self._elementos_textuais():
            if elemento.id == elemento_id:
                return posicao
            posicao += len(str(elemento.propriedades.get("text", ""))) + 2
        return 0

    def _cursor_mudou(self):
        posicao = self.editor.textCursor().position()
        restante = posicao
        for elemento in self._elementos_textuais():
            texto = str(elemento.propriedades.get("text", ""))
            if restante <= len(texto):
                self._elemento_selecionado = elemento.id
                origem = elemento.origem
                if origem and "pid" in origem:
                    self._mostrar_origem(origem)
                    self.origem_solicitada.emit(int(origem["pid"]), origem)
                return
            restante -= len(texto) + 2

    def _mostrar_origem(self, origem):
        linha = origem.get("line", "?")
        gids = ""
        if "gid_inicio" in origem:
            gids = f"\nGIDs {origem['gid_inicio']}–{origem['gid_fim']}"
        self.visor.setText(f"Página {int(origem['pid']) + 1}\nLinha {linha}{gids}")

    def _texto_mudou(self):
        textos = self.editor.toPlainText().split("\n\n")
        self.historico.executar(_substituir_textos, textos)
        self.estado.setText("Alterado — salve o documento editorial")
        self.sujo = True
        self.salvamento_mudou.emit("alterado")
        self.documento_mudou.emit()

    def _salvar(self):
        self.salvar_solicitado.emit()
        self.marcar_salvo()

    def marcar_salvo(self):
        self.sujo = False
        self.salvamento_mudou.emit("salvo")
        self.estado.setText("Salvo")

    def solicitar_salvamento(self):
        self._salvar()

    def salvar_como(self):
        self.salvar_solicitado.emit()

    @property
    def estado_de_salvamento(self) -> str:
        return "alterado" if self.sujo else "salvo"

    @property
    def texto_status(self) -> str:
        return self.estado.text()

    def _aplicar_estilo(self, nome: str):
        if self._elemento_selecionado:
            try:
                self.historico.executar(aplicar_estilo, self._elemento_selecionado, nome)
                self.sujo = True
                self.documento_mudou.emit()
            except (KeyError, ValueError):
                pass
        self.estado.setText(f"Estilo selecionado: {nome}")

    def desfazer(self):
        if self.historico.desfazer():
            self._carregar(); self.sujo = True; self.salvamento_mudou.emit("alterado"); self.estado.setText("Desfeito")

    def refazer(self):
        if self.historico.refazer():
            self._carregar(); self.sujo = True; self.salvamento_mudou.emit("alterado"); self.estado.setText("Refeito")

    def limpar_historico(self):
        self.historico.limpar()
        self.estado.setText("Histórico limpo")

    def ir_para_pagina(self, numero: int):
        self._indice = max(0, numero)
        self.visor.setText(f"Página {self._indice + 1}\n(somente leitura)")
        self.pagina_mudou.emit(self._indice)

    @property
    def pagina_atual(self) -> int:
        return self._indice

    @property
    def elemento_selecionado(self) -> str | None:
        return self._elemento_selecionado

    @property
    def modo_atual(self) -> str:
        return self.layout_editorial.modo

    @property
    def zoom_percentual(self) -> int:
        return self.zoom.value()

    def definir_orientacao(self, orientacao: str):
        self.layout_editorial = LayoutEditorial(self.layout_editorial.modo, orientacao=orientacao)

    def definir_zoom(self, valor: int):
        self.zoom.setValue(max(25, min(300, valor)))

    def resetar_zoom(self):
        self.definir_zoom(100)

    def avancar_pagina(self):
        self.ir_para_pagina(self._indice + 1)

    def voltar_pagina(self):
        self.ir_para_pagina(max(0, self._indice - 1))

    def _mudar_zoom(self, valor: int):
        self.visor.setStyleSheet(f"font-size: {max(8, valor // 8)}pt;")
        self.zoom_mudou.emit(valor)

    def _formatar_direto(self, **propriedades):
        if self._elemento_selecionado:
            self.historico.executar(formatar, self._elemento_selecionado, **propriedades)
            self.sujo = True
            self.documento_mudou.emit()

    def _mudar_alinhamento(self, valor: str):
        self._formatar_direto(alinhamento=valor)

    def _mudar_recuo(self, valor: int):
        self._formatar_direto(recuo=valor)

    def _mudar_espacamento(self, valor: int):
        self._formatar_direto(espacamento=valor / 100)

    def _mudar_layout(self, modo: str):
        self.layout_editorial = LayoutEditorial(modo)  # type: ignore[arg-type]
        self.estado.setText(f"Modo de apresentação: {modo}")

    def alternar_layout(self):
        self.modo_layout.setCurrentText("pagina" if self.layout_editorial.modo == "fluxo" else "fluxo")

    def _voltar_ocr(self):
        self.voltar_ocr_solicitado.emit(self._indice)

class JanelaEdicaoTexto(QMainWindow):
    """Janela fina para integração futura no menu da aplicação."""
    def __init__(self, documento: DocumentoEditorial, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Modo de Edição de Texto")
        self.workspace = WorkspaceEdicaoTexto(documento, self)
        self.setCentralWidget(self.workspace)

def _substituir_textos(documento: DocumentoEditorial, textos):
    alvos = [e for e in documento.elements
             if e.tipo in {"paragraph", "heading", "note", "caption", "text_run"}]
    for elemento, texto in zip(alvos, textos):
        elemento.propriedades["text"] = texto
