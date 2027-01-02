"""O Modo de Edição de Texto (SPEC-modo-edicao-texto §3): um editor de texto rico ao lado da
página original.

- **À esquerda**, a estrutura do livro (os títulos, clicáveis) e a página do PDF, com zoom e
  ajuste; **à direita**, o editor, em modo Fluxo (largura da janela) ou Página (a folha
  branca de largura fixa sobre fundo cinza).
- **O editor** é um ``QTextEdit`` rico (``widgets_editorial.EditorRico``), com as barras e os
  menus de ``barras_editorial`` e os comandos de ``comandos_editorial``: estilos de parágrafo,
  fonte, corpo, negrito, itálico, sublinhado, tachado, sobrescrito, subscrito, cor, realce,
  alinhamento, recuos, espaçamento, listas, maiúsculas, limpar formatação, símbolos de
  xadrez, tabelas, diagramas e quebras de página; localizar e substituir na página ou no
  livro; contagem de palavras; marcas de formatação.
- **O modelo** é a árvore editorial (``modelo_editorial``): cada mudança do editor é lida de
  volta na hora (``pagina_editorial.ler_pagina``/``atualizar_pagina``). O desfazer é o do
  modelo, em passos: cada rajada de digitação, cada comando de formatação.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import replace
from typing import List, Optional
from uuid import uuid4

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QTextCursor, QTextOption
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QMainWindow, QMessageBox, QSplitter,
                               QStatusBar, QTextEdit, QVBoxLayout, QWidget)

from abbychess.app import barras_editorial as barras
from abbychess.app import editor_rico as er
from abbychess.app import estilo as tema
from abbychess.app import pagina_editorial as pe
from abbychess.app.aviso_pagina_mudada import AvisoDePaginaMudada
from abbychess.app.colagem_editorial import Colagem
from abbychess.app.comandos_editorial import Busca, Caracteres, Insercao, Paragrafos
from abbychess.app.estrutura_editorial import PainelDaEstrutura, mudar_titulos
from abbychess.app.extras_editorial import Impressao, Pincel, Tabelas, imagem_do_recurso
from abbychess.app.folhas_editorial import CM_POR_POLEGADA, VistaEmFolhas
from abbychess.app.objetos_editorial import Objetos
from abbychess.app.widgets_editorial import (FUNDO_DA_MESA, BarraDeBusca, EditorRico,
                                             PainelDaPagina)
from abbychess.estilos_editoriais import com_os_do_usuario
from abbychess.layout_editorial import LayoutEditorial
from abbychess.modelo_editorial import (DocumentoEditorial, ElementoEditorial, HistoricoEditorial,
                                        formatar, mudou_desde_origem, normalizar_estilos)

PIXELS_POR_CM = 96 / CM_POR_POLEGADA    # na escala 1
MARGEM_DO_FLUXO = 28
MARCAS = QTextOption.Flag.ShowTabsAndSpaces | QTextOption.Flag.ShowLineAndParagraphSeparators


def _elemento(documento: DocumentoEditorial, elemento_id: Optional[str]) -> Optional[ElementoEditorial]:
    if not elemento_id:
        return None
    return next((e for e in documento.elements if e.id == elemento_id), None)


def _origem_de(elemento: Optional[ElementoEditorial]):
    """A origem OCR do elemento; o parágrafo partido herda a do pai."""
    if elemento is None:
        return None
    if elemento.origem and "pid" in elemento.origem:
        return elemento.origem
    return elemento.metadados.get("origem_do_pai")


def _bloco_do_elemento(doc, elemento_id: str):
    bloco = doc.begin()
    while bloco.isValid():
        if bloco.blockFormat().stringProperty(er.PROP_ID) == elemento_id:
            return bloco
        bloco = bloco.next()
    return None


def _gravar_id(item, eid: str) -> None:
    """O id dado pelo modelo ao parágrafo ou à tabela nova, gravado no editor."""
    if "bloco" in item:
        fmt = item.get("formato") or item["bloco"].blockFormat()
        fmt.setProperty(er.PROP_ID, eid)
        QTextCursor(item["bloco"]).setBlockFormat(fmt)
    elif "tabela" in item:
        fmt = item["tabela"].format()
        fmt.setProperty(er.PROP_ID, eid)
        item["tabela"].setFormat(fmt)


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
    #: Recriar do OCR: um inteiro é a página do editorial; ``"corridas"`` ou ``"impressas"``, o
    #: livro todo com as linhas assim; ``None``, o livro todo como está.
    reimportar_solicitado = Signal(object)
    #: Reconhecer os parágrafos e tirar as quebras: a página do editorial, ou ``None``, o livro.
    paragrafos_solicitados = Signal(object)
    #: "docx", "epub", "html" ou "pdf".
    exportar_solicitado = Signal(str)
    #: Um recurso novo (o nome e os bytes: a imagem inserida de um arquivo), para gravar.
    recurso_criado = Signal(str, object)

    def __init__(self, documento: DocumentoEditorial, parent=None, renderizar_pagina=None,
                 carregar_recurso=None):
        super().__init__(parent)
        self.documento = documento
        normalizar_estilos(documento)
        self.historico = HistoricoEditorial(documento)
        self._indice = 0
        self._elemento_selecionado: Optional[str] = None
        self._renderizar_pagina = renderizar_pagina
        self._carregar_recurso = carregar_recurso
        self._pid_do_pixmap: Optional[int] = None
        self._escala = 1.0
        self._carregando = self._sincronizando = self._rajada_aberta = self._no_passo = False
        self._pronto = False
        self._ultima_origem = None
        self.sujo = False
        self._modo = "fluxo"
        #: O que se desliga com as folhas no lugar do editor, além das ações.
        self.controles_da_edicao: List[QWidget] = []
        self._rajada = QTimer(self, singleShot=True, interval=900)
        self._rajada.timeout.connect(self._fechar_rajada)
        self._relogio_lento = QTimer(self, singleShot=True, interval=500)
        self._relogio_lento.timeout.connect(self._atualizar_paineis)
        self.caracteres = Caracteres(self)
        self.paragrafos = Paragrafos(self)
        self.localizador = Busca(self)
        self.insercao = Insercao(self)
        self.colagem = Colagem(self)
        self.impressao = Impressao(self)
        self.pincel = Pincel(self)
        self.tabelas = Tabelas(self)
        self.objetos = Objetos(self)
        self.folhas = VistaEmFolhas(self)
        self.recursos_novos: dict = {}
        #: `ler_revisao(pid, gravada, linhas, chegou)`, de quem abre o modo: pede a revisão da
        #: leitura de agora (ver `AvisoDePaginaMudada`); sem ela, a página mudada não ganha aviso.
        self.ler_revisao = None
        self._construir()
        self._carregar()
        self._atualizar_paineis()
        self.estado.setText("Pronto para salvar")

    # ================================================================ construção

    def _construir(self):
        self.estrutura = PainelDaEstrutura()
        self.painel = PainelDaPagina()
        self.zoom = self.painel.zoom
        self.visor = self.painel.visor
        editor = self._painel_do_editor()
        self.acoes = barras.Acoes(self).criar()
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)
        raiz.addWidget(barras.barra_padrao(self))
        self.controles_da_edicao.append(barras.barra_de_formatacao(self))
        raiz.addWidget(self.controles_da_edicao[0])
        self.divisor = QSplitter(Qt.Orientation.Horizontal)
        for n, (painel, peso) in enumerate(((self.estrutura, 0), (self.painel, 2), (editor, 3))):
            self.divisor.addWidget(painel)
            self.divisor.setStretchFactor(n, peso)
        self.divisor.setSizes([210, 620, 900])
        raiz.addWidget(self.divisor, 1)
        raiz.addWidget(self._barra_de_estado())
        self._ligar_sinais()
        self._pronto = True
        self.atualizar_controles()

    def _painel_do_editor(self) -> QWidget:
        painel = QWidget()
        coluna = QVBoxLayout(painel)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(0)
        self.mesa = QWidget()
        self.mesa.setObjectName("mesa")
        self.mesa.setStyleSheet(f"QWidget#mesa {{ background: {FUNDO_DA_MESA}; }}")
        self._linha_da_mesa = QHBoxLayout(self.mesa)
        self._linha_da_mesa.setContentsMargins(0, 0, 0, 0)
        self.editor = EditorRico()
        self.editor.setAcceptRichText(True)
        self.editor.setFrameShape(QTextEdit.Shape.NoFrame)
        self.editor.setStyleSheet(
            f"QTextEdit {{ background: {tema.PAPEL.name()}; color: {er.COR_PADRAO}; "
            f"selection-background-color: {tema.SELECAO_DO_EDITORIAL.name()}; "
            f"selection-color: {tema.TINTA.name()}; }}")
        self.editor.document().setUndoRedoEnabled(False)
        self.editor.document().setDocumentMargin(MARGEM_DO_FLUXO)
        self._linha_da_mesa.addStretch(0)
        self._linha_da_mesa.addWidget(self.editor, 1)
        self._linha_da_mesa.addStretch(0)
        self.aviso_de_origem = AvisoDePaginaMudada(self)
        coluna.addWidget(self.aviso_de_origem)
        coluna.addWidget(self.mesa, 1)
        coluna.addWidget(self.folhas.visor, 1)
        self.busca = BarraDeBusca(self)
        self.busca.hide()
        coluna.addWidget(self.busca)
        return painel

    def _barra_de_estado(self) -> QStatusBar:
        barra = QStatusBar()
        barra.setSizeGripEnabled(False)
        self.estado = QLabel("Pronto para salvar")
        self.rotulo_origem = QLabel()
        self.rotulo_palavras = QLabel()
        self.rotulo_salvo = QLabel("Salvo")
        barra.addWidget(self.estado, 1)
        for rotulo in (self.rotulo_origem, self.rotulo_palavras, self.rotulo_salvo):
            rotulo.setContentsMargins(10, 0, 10, 0)
            barra.addPermanentWidget(rotulo)
        self.barra_de_estado = barra
        return barra

    def _ligar_sinais(self):
        e = self.editor
        e.textChanged.connect(self._texto_mudou)
        e.cursorPositionChanged.connect(self._cursor_mudou)
        e.currentCharFormatChanged.connect(lambda _f: self.atualizar_controles())
        e.desfazer_pedido.connect(self.desfazer)
        e.refazer_pedido.connect(self.refazer)
        e.zoom_pedido.connect(self.passo_de_zoom_do_texto)
        e.empacotar = self.colagem.empacotar
        e.colado.connect(self.colagem.acolher)
        e.menu_pedido.connect(lambda menu: barras.completar_menu_de_contexto(self, menu))
        e.paragrafo_depois_de_titulo.connect(lambda: self.estilo_do_bloco_atual("Corpo"))
        e.mouse_solto.connect(self._pincel_no_mouse)
        self.busca.localizar.connect(self.localizador.localizar)
        self.busca.substituir.connect(self.localizador.substituir)
        self.busca.substituir_tudo.connect(self.localizador.substituir_tudo)
        self.busca.fechada.connect(self.localizador.limpar_realce)
        self.busca.fechada.connect(self.editor.setFocus)
        self.painel.zoom_mudou.connect(self.zoom_mudou)
        self.estrutura.elemento_escolhido.connect(self._ir_ao_elemento)
        self.estrutura.estilo_pedido.connect(lambda ids, estilo: mudar_titulos(self, ids, estilo))

    # ================================================================ página <-> editor

    def imagem_do_objeto(self, elemento: ElementoEditorial) -> Optional[QImage]:
        """A imagem do recurso; o diagrama com FEN é desenhado do FEN (``None`` aqui)."""
        return imagem_do_recurso(
            elemento, lambda nome: self.recursos_novos.get(nome) or self._ler_recurso(nome))

    def _ler_recurso(self, nome: str) -> Optional[bytes]:
        if self._carregar_recurso is None:
            return None
        try:
            return self._carregar_recurso(nome)
        except OSError:
            return None

    def _carregar(self, posicao: Optional[int] = None, ancora: Optional[int] = None):
        """Escreve a página atual no editor (sem passar pelo modelo de novo)."""
        self._carregando = True
        rolagem = self.editor.verticalScrollBar().value() if posicao is not None else 0
        self.editor.blockSignals(True)
        try:
            pe.escrever_pagina(self.editor.document(), pe.elementos_da_pagina(self.documento, self._indice),
                               self.documento.styles, self._escala, self.imagem_do_objeto)
            self._aplicar_largura_da_folha()        # o documento reescrito volta à margem do Fluxo
            self.editor.setExtraSelections([])
            fim = self.editor.document().characterCount() - 1
            cursor = self.editor.textCursor()
            cursor.setPosition(max(0, min(fim, ancora if ancora is not None else (posicao or 0))))
            if ancora is not None and posicao is not None:
                cursor.setPosition(max(0, min(fim, posicao)), QTextCursor.MoveMode.KeepAnchor)
            self.editor.setTextCursor(cursor)
        finally:
            self.editor.blockSignals(False)
            self._carregando = False
        self.editor.verticalScrollBar().setValue(rolagem)
        self._atualizar_pagina()
        self.atualizar_controles()
        self._atualizar_contagem()
        self.aviso_de_origem.conferir()
        self._relogio_lento.start()

    def guardar_recurso(self, nome: str, dados: bytes):
        """Um recurso novo do documento: fica na memória e vai para quem grava."""
        self.recursos_novos[nome] = dados
        self.recurso_criado.emit(nome, dados)

    def recarregar(self):
        """Reescreve a página, com o cursor e a seleção onde estavam."""
        cursor = self.editor.textCursor()
        self._carregar(posicao=cursor.position(), ancora=cursor.anchor())

    def sincronizar_pagina(self):
        """Lê o editor e atualiza os elementos da página no modelo."""
        if self._sincronizando:
            return
        self._sincronizando = True
        try:
            itens = pe.ler_pagina(self.editor.document(), self.documento.styles, self._escala)
            atribuidos = pe.atualizar_pagina(self.documento, self._indice, itens)
            with self._sem_sinais_do_editor():
                for n, eid in atribuidos.items():
                    _gravar_id(itens[n], eid)
        finally:
            self._sincronizando = False

    def _contexto(self):
        return (self._indice, self.editor.textCursor().position())

    def _texto_mudou(self):
        if self._carregando or self._sincronizando:
            return
        if not self._rajada_aberta and not self._no_passo:
            self.historico.marcar(self._contexto())
            self._rajada_aberta = True
        self._rajada.start()
        self.sincronizar_pagina()
        self.marcar_alterado("Alterado — salve o documento editorial")

    def _fechar_rajada(self):
        self._rajada.stop()
        self._rajada_aberta = False

    @contextmanager
    def comando(self):
        """Um passo de desfazer só para o que se fizer dentro (formatação, troca...)."""
        self._fechar_rajada()
        try:
            yield
        finally:
            self._fechar_rajada()

    @contextmanager
    def passo_unico(self):
        """Um passo de desfazer para tudo o que se fizer dentro, mesmo mudando de página."""
        self._fechar_rajada()
        self.historico.marcar(self._contexto())
        self._no_passo = True
        try:
            yield
        finally:
            self._no_passo = False
            self._fechar_rajada()

    def marcar_alterado(self, mensagem: str = ""):
        self.sujo = True
        self.rotulo_salvo.setText("● Não salvo")
        self.salvamento_mudou.emit("alterado")
        self.documento_mudou.emit()
        if mensagem:
            self.estado.setText(mensagem)
        self._relogio_lento.start()

    def mudar_modelo(self, mensagem: str, mudanca, recarregar: bool = True):
        """Uma mudança feita direto no modelo (estilo, quebra de página, inserção), num passo
        de desfazer, com o editor reescrito depois."""
        self._fechar_rajada()
        self.historico.marcar(self._contexto())
        resultado = mudanca()
        if recarregar:
            self.recarregar()
        self.marcar_alterado(mensagem)
        return resultado

    # ================================================================ seleção e origem

    def ids_da_selecao(self) -> List[str]:
        ids: List[str] = []
        for bloco in self.paragrafos.blocos_da_selecao():
            eid = bloco.blockFormat().stringProperty(er.PROP_ID)
            if eid and eid not in ids:
                ids.append(eid)
        return ids

    def _por_o_cursor_em(self, elemento_id: str, sem_sinais: bool = False):
        """Vai à página do elemento e põe o cursor no começo dele."""
        pagina = pe.pagina_do_elemento(self.documento, elemento_id)
        if pagina != self._indice:
            self.ir_para_pagina(pagina)
        bloco = _bloco_do_elemento(self.editor.document(), elemento_id)
        cursor = self.editor.textCursor()
        cursor.setPosition(bloco.position() if bloco is not None else 0)
        anterior = self.editor.blockSignals(sem_sinais)
        self.editor.setTextCursor(cursor)
        self.editor.blockSignals(anterior)
        self.editor.ensureCursorVisible()
        self.folhas.ir_ao_elemento(elemento_id)

    def selecionar_elemento(self, elemento_id: str) -> bool:
        elemento = _elemento(self.documento, elemento_id)
        if elemento is None:
            self.estado.setText("Elemento não encontrado")
            return False
        self._por_o_cursor_em(elemento_id, sem_sinais=True)
        self._elemento_selecionado = elemento_id
        origem = elemento.origem
        if not origem or "pid" not in origem:
            self.estado.setText("Sem origem OCR")
            return False
        editado = " (mudou desde a origem OCR)" if mudou_desde_origem(elemento) else ""
        self.estado.setText(f"Origem: página {int(origem['pid']) + 1}{editado}")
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

    def selecionar_origem_do_visor(self, pid: int, gid: Optional[int] = None) -> bool:
        elemento = self.documento.elemento_por_origem(pid, gid)
        if elemento is None:
            self.estado.setText("Nenhum elemento editorial nesta origem")
            return False
        self._por_o_cursor_em(elemento.id)
        self._elemento_selecionado = elemento.id
        self.visor_selecionou_origem.emit(pid, elemento)
        self.estado.setText(f"Elemento selecionado: página {pid + 1}")
        return True

    def origem_do_cursor(self, posicao: Optional[int] = None):
        """A origem do bloco que contém a posição textual (a do cursor, sem ``posicao``)."""
        posicao = self.editor.textCursor().position() if posicao is None else max(0, posicao)
        bloco = self.editor.document().findBlock(posicao)
        if not bloco.isValid():
            return None
        return _origem_de(_elemento(self.documento, bloco.blockFormat().stringProperty(er.PROP_ID)))

    def corrigir_na_origem(self, elemento_id: str) -> bool:
        elemento = _elemento(self.documento, elemento_id)
        origem = elemento.origem if elemento else None
        if not origem or "pid" not in origem:
            self.estado.setText("Sem origem OCR")
            return False
        self.corrigir_na_origem_solicitada.emit(int(origem["pid"]), origem)
        self.estado.setText(f"Correção na origem: página {int(origem['pid']) + 1}")
        return True

    def corrigir_no_cursor(self):
        ids = self.ids_da_selecao()
        if ids:
            self.corrigir_na_origem(ids[0])

    def mostrar_origem_do_cursor(self):
        origem = self.origem_do_cursor()
        if origem and "pid" in origem:
            self.origem_solicitada.emit(int(origem["pid"]), origem)
        else:
            self.estado.setText("Sem origem OCR")

    def _cursor_mudou(self):
        if self._carregando:
            return
        elemento = _elemento(self.documento, self.editor.textCursor().block().blockFormat().stringProperty(er.PROP_ID))
        if elemento is not None:
            self._elemento_selecionado = elemento.id
        origem = _origem_de(elemento)
        self._mostrar_origem(origem, elemento)
        if origem and "pid" in origem and origem is not self._ultima_origem:
            self._ultima_origem = origem
            self.origem_solicitada.emit(int(origem["pid"]), origem)
        self.atualizar_controles()

    def _mostrar_origem(self, origem, elemento=None):
        if not origem or "pid" not in origem:
            self.rotulo_origem.setText("Texto manual (sem origem OCR)" if elemento is not None else "")
            return
        linha = origem.get("line", "?")
        editado = " · editado" if elemento is not None and mudou_desde_origem(elemento) else ""
        self.rotulo_origem.setText(f"Origem: p. {int(origem['pid']) + 1}, linha {linha}{editado}")
        if self.painel.pixmap_da_pagina.isNull():
            gids = f"\nGIDs {origem['gid_inicio']}–{origem['gid_fim']}" if "gid_inicio" in origem else ""
            self.painel.mostrar_texto(f"Página {int(origem['pid']) + 1}\nLinha {linha}{gids}")

    # ================================================================ salvar, desfazer

    def solicitar_salvamento(self):
        self._fechar_rajada()
        self.marcar_salvo()                 # quem grava chama marcar_falha_ao_salvar se falhar
        self.salvar_solicitado.emit()

    def marcar_salvo(self):
        self.sujo = False
        self.salvamento_mudou.emit("salvo")
        self.estado.setText("Salvo")
        self.rotulo_salvo.setText("Salvo")

    def marcar_falha_ao_salvar(self, mensagem: str):
        self.sujo = True
        self.salvamento_mudou.emit("alterado")
        self.rotulo_salvo.setText("● Não salvo")
        self.estado.setText(f"Falha ao salvar: {mensagem}")

    def salvar_como(self):
        self.salvar_solicitado.emit()

    @property
    def estado_de_salvamento(self) -> str:
        return "alterado" if self.sujo else "salvo"

    @property
    def texto_status(self) -> str:
        return self.estado.text()

    @property
    def pode_desfazer(self) -> bool:
        return self.historico.tem_desfazer or self._rajada_aberta

    def desfazer(self):
        self._fechar_rajada()
        if self.historico.desfazer(self._contexto()):
            self._depois_do_historico("Desfeito")

    def refazer(self):
        self._fechar_rajada()
        if self.historico.refazer(self._contexto()):
            self._depois_do_historico("Refeito")

    def _depois_do_historico(self, mensagem: str):
        contexto = self.historico.contexto
        posicao = None
        if contexto:
            pagina, posicao = contexto
            self._indice = max(0, min(pagina, self.documento.paginas - 1))
        barras.preencher_estilos(self)
        self._carregar(posicao=posicao)
        self.pagina_mudou.emit(self._indice)
        self.marcar_alterado(mensagem)

    def limpar_historico(self):
        self.historico.limpar()
        self.estado.setText("Histórico limpo")

    # ================================================================ páginas

    def ir_para_pagina(self, numero: int):
        # A API aceita índices pedidos pelo OCR; os botões já impedem sair do livro.
        self._fechar_rajada()
        self._indice = max(0, numero)
        self._ultima_origem = None
        self._carregar()
        self.pagina_mudou.emit(self._indice)

    #: Mostrar uma página sem fechar o passo do desfazer aberto (substituir no livro).
    mostrar_pagina = ir_para_pagina

    def avancar_pagina(self):
        self.ir_para_pagina(self._indice + 1)

    def voltar_pagina(self):
        self.ir_para_pagina(max(0, self._indice - 1))

    def pid_da_pagina(self, pagina: int) -> Optional[int]:
        """O índice da página do projeto que a página ``pagina`` do editorial reproduz."""
        return pe.pid_da_pagina(self.documento, pagina)

    def _atualizar_pagina(self):
        total = self.documento.paginas
        self.pagina_label.setText(f" de {total} ")
        self.numero_da_pagina.blockSignals(True)
        self.numero_da_pagina.setRange(1, max(1, total, self._indice + 1))
        self.numero_da_pagina.setValue(self._indice + 1)
        self.numero_da_pagina.blockSignals(False)
        for nome, ligada in (("anterior", self._indice > 0), ("primeira", self._indice > 0),
                             ("proxima", self._indice + 1 < total), ("ultima", self._indice + 1 < total)):
            self.acoes[nome].setEnabled(ligada)
        self._mostrar_o_original()

    def _mostrar_o_original(self):
        """A página do PDF que esta página do editorial reproduz, ao lado."""
        if self._renderizar_pagina is None:
            self.painel.mostrar_texto(f"Página {self._indice + 1}\n(somente leitura)")
            return
        pid = self.pid_da_pagina(self._indice)
        alvo = pid if pid is not None else self._indice
        if alvo == self._pid_do_pixmap:
            return
        try:
            pixmap = self._renderizar_pagina(alvo)
        except (OSError, ValueError, IndexError):
            pixmap = None
        self._pid_do_pixmap = alvo if self.painel.mostrar(pixmap) else None
        if self._pid_do_pixmap is None:
            self.painel.mostrar_texto(f"Página {self._indice + 1}\n(não disponível)")

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self._aplicar_largura_da_folha()

    # ================================================================ zoom e layout

    @property
    def pagina_atual(self) -> int:
        return self._indice

    @property
    def elemento_selecionado(self) -> Optional[str]:
        return self._elemento_selecionado

    @property
    def layout_editorial(self) -> LayoutEditorial:
        """A folha do documento no modo em que o editor está."""
        return replace(self.documento.folha, modo=self._modo)

    @property
    def modo_atual(self) -> str:
        return self._modo

    @property
    def zoom_percentual(self) -> int:
        return self.zoom.value()

    @property
    def zoom_do_texto(self) -> int:
        return round(self._escala * 100)

    @property
    def escala(self) -> float:
        """O zoom do texto: os pontos do modelo vezes ``escala`` no editor."""
        return self._escala

    def configurar_estilos(self, estilos) -> bool:
        """Os estilos do livro trocados pelos dados, num passo do desfazer."""
        if estilos == self.documento.styles:
            return False

        def mudar():
            self.documento.styles = {nome: dict(definicao) for nome, definicao in estilos.items()}
            barras.preencher_estilos(self)
        self.mudar_modelo("Estilos do livro alterados (Ctrl+Z desfaz)", mudar)
        return True

    def configurar_folha(self, **campos) -> bool:
        """As margens, a orientação, o cabeçalho, o rodapé e o número, num passo do desfazer."""
        folha = replace(self.documento.folha, **campos)
        if folha == self.documento.folha:
            return False

        def mudar():
            self.documento.folha = folha
        self.mudar_modelo("Folha configurada", mudar)
        return True

    def definir_orientacao(self, orientacao: str):
        self.configurar_folha(orientacao=orientacao)

    def definir_zoom(self, valor: int):
        self.zoom.setValue(max(25, min(300, valor)))

    def resetar_zoom(self):
        self.definir_zoom(100)

    def definir_zoom_do_texto(self, valor: int):
        valor = max(30, min(400, int(valor)))
        self.zoom_texto.blockSignals(True)
        self.zoom_texto.setCurrentText(f"{valor}%")
        self.zoom_texto.blockSignals(False)
        if valor == round(self._escala * 100):
            return
        self._fechar_rajada()
        self._escala = valor / 100
        self.recarregar()
        self.folhas.mudar_zoom()

    def passo_de_zoom_do_texto(self, direcao: int):
        valores = [int(z.rstrip("%")) for z in barras.ZOOMS_DO_TEXTO]
        atual = round(self._escala * 100)
        if direcao > 0:
            proximo = next((v for v in valores if v > atual), valores[-1])
        else:
            proximo = next((v for v in reversed(valores) if v < atual), valores[0])
        self.definir_zoom_do_texto(proximo)

    def mudar_layout(self, modo: str):
        self._modo = LayoutEditorial(modo).modo  # type: ignore[arg-type]
        acao = self.acoes.get("modo_pagina")
        if acao is not None:
            acao.setChecked(modo == "pagina")
        self._aplicar_largura_da_folha()
        self.estado.setText("Modo de apresentação: " + ("Página" if modo == "pagina" else "Fluxo"))

    @contextmanager
    def _sem_sinais_do_editor(self):
        """Mudanças só de apresentação (margem, marcas, ids): não são edição do texto."""
        anterior = self.editor.blockSignals(True)
        try:
            yield
        finally:
            self.editor.blockSignals(anterior)

    def _aplicar_largura_da_folha(self):
        if not self._pronto:
            return
        linha = self._linha_da_mesa
        pagina = self._modo == "pagina"
        folha = self.documento.folha
        with self._sem_sinais_do_editor():
            if pagina:
                por_cm = PIXELS_POR_CM * self._escala
                self.editor.setFixedWidth(min(round(folha.papel_cm[0] * por_cm), max(300, self.mesa.width() - 40)))
                self._margens_do_texto(*(margem * por_cm for margem in folha.margens))
                linha.setContentsMargins(20, 16, 20, 0)
            else:
                self.editor.setMinimumWidth(0)
                self.editor.setMaximumWidth(16777215)
                self._margens_do_texto(*[MARGEM_DO_FLUXO] * 4)
                linha.setContentsMargins(0, 0, 0, 0)
        for coluna, peso in enumerate((1, 0, 1) if pagina else (0, 1, 0)):
            linha.setStretch(coluna, peso)

    def _margens_do_texto(self, esquerda: float, direita: float, superior: float, inferior: float):
        quadro = self.editor.document().rootFrame()
        fmt = quadro.frameFormat()
        fmt.setLeftMargin(esquerda)
        fmt.setRightMargin(direita)
        fmt.setTopMargin(superior)
        fmt.setBottomMargin(inferior)
        if fmt != quadro.frameFormat():
            quadro.setFrameFormat(fmt)

    def alternar_layout(self):
        self.modo_layout.setCurrentText("pagina" if self._modo == "fluxo" else "fluxo")

    def mostrar_marcas(self, ligado: bool):
        opcao = self.editor.document().defaultTextOption()
        opcao.setFlags(MARCAS if ligado else QTextOption.Flag(0))
        with self._sem_sinais_do_editor():
            self.editor.document().setDefaultTextOption(opcao)

    def voltar_ao_ocr(self):
        self.voltar_ocr_solicitado.emit(self._indice)

    _voltar_ocr = voltar_ao_ocr

    # ================================================================ estado dos controles

    def atualizar_controles(self):
        if self._pronto:
            barras.atualizar_controles(self)

    def _atualizar_paineis(self):
        """O que pode esperar a digitação parar: a estrutura e a contagem de palavras."""
        if self.estrutura.isVisible() or not self.estrutura.topLevelItemCount():
            self.estrutura.atualizar(self.documento, self._indice)
        self._atualizar_contagem()

    def _atualizar_contagem(self):
        pagina = er.contar_palavras(pe.texto_da_pagina(self.documento, self._indice))
        livro = sum(er.contar_palavras(pe.texto_do_elemento(e)) for e in self.documento.elements
                    if e.tipo in er.TIPOS_TEXTO or e.tipo == "table")
        caracteres = len(self.editor.toPlainText())
        self.rotulo_palavras.setText(f"Palavras: {pagina} na página · {livro} no livro · "
                                     f"{caracteres} caracteres")
        self.acoes["desfazer"].setEnabled(self.pode_desfazer)
        self.acoes["refazer"].setEnabled(self.historico.tem_refazer)

    def _ir_ao_elemento(self, elemento_id: str):
        self._por_o_cursor_em(elemento_id)
        self.editor.setFocus()

    def ligar_pincel(self, ligado: bool):
        """O botão do pincel: ligado, copia a formatação do cursor; a seleção seguinte a recebe."""
        if not ligado or not self.pincel.copiar():
            self.pincel.soltar()
            self.acoes["pincel"].setChecked(False)

    def _pincel_no_mouse(self):
        if self.acoes["pincel"].isChecked() and self.editor.textCursor().hasSelection():
            self.pincel.colar()
            self.ligar_pincel(False)

    def mostrar_busca(self, substituir: bool):
        self.busca.mostrar(substituir, self.editor.textCursor().selectedText())

    # ================================================================ estilos

    def estilo_do_bloco_atual(self, nome: str):
        """O estilo do bloco do cursor, só no editor (o Enter depois de um título)."""
        cursor = self.editor.textCursor()
        asp = er.aspecto(self.documento.styles, nome)
        base = er.formato_base(asp, self._escala)
        cursor.setBlockFormat(er.formato_do_bloco(asp, {}, self._escala,
                                                  cursor.blockFormat().stringProperty(er.PROP_ID), nome))
        cursor.setBlockCharFormat(base)
        self.editor.setCurrentCharFormat(base)
        self.atualizar_controles()

    def aplicar_estilo(self, nome: str):
        """O estilo de parágrafo nos parágrafos da seleção (no elemento selecionado, sem ela)."""
        if nome not in self.documento.styles:
            self.estado.setText(f"Estilo inexistente: {nome}")
            return
        ids = self.ids_da_selecao() or ([self._elemento_selecionado] if self._elemento_selecionado else [])
        if not ids:
            # O parágrafo ainda vazio, sem elemento: o estilo fica no bloco.
            self.estilo_do_bloco_atual(nome)
            self.estado.setText(f"Estilo selecionado: {nome}")
            return
        alvos = [e for e in (_elemento(self.documento, eid) for eid in ids)
                 if e is not None and e.tipo in er.TIPOS_TEXTO]

        def mudar():
            for e in alvos:
                er.aplicar_estilo_ao_elemento(e, nome)
        self.mudar_modelo(f"Estilo aplicado: {nome}", mudar)
        self.editor.setFocus()

    _aplicar_estilo = aplicar_estilo

    # Os nomes da API de antes, que formatam o elemento selecionado inteiro.
    def _formatar_direto(self, **propriedades):
        if self._elemento_selecionado:
            self.mudar_modelo("Formatado", lambda: formatar(
                self.documento, self._elemento_selecionado, **propriedades))

    def _mudar_recuo(self, valor: int):
        self._formatar_direto(recuo=valor)

    def _mudar_espacamento(self, valor: int):
        self._formatar_direto(espacamento=valor / 100)

    # ================================================================ trocar conteúdo de fora

    def substituir_pagina(self, pagina: int, elementos: List[ElementoEditorial],
                          revisao: Optional[str] = None, dados: Optional[dict] = None):
        """Os elementos da página trocados pelos de ``elementos`` (recriar do OCR); com a
        ``revisao`` da leitura e os ``dados`` dela (`paginas_de_origem`), eles passam a ser os
        da página. Com outra página na tela, ela e o cursor ficam onde estão."""
        pid = self.pid_da_pagina(pagina)

        def mudar():
            if revisao is not None and pid is not None:
                self.documento.source_revision[pid] = revisao
            if dados is not None and pid is not None:
                self.documento.paginas_de_origem[pid] = dados
            ini, fim = pe.faixa_da_pagina(self.documento, pagina)
            fora = {e.id for k, e in enumerate(self.documento.elements) if not ini <= k < fim}
            for e in elementos:
                if e.id in fora:
                    e.id = str(uuid4())
            self.documento.elements[ini:fim] = list(elementos)
        na_tela = pagina == self._indice
        self.mudar_modelo(f"Página {pagina + 1} recriada a partir do OCR", mudar,
                          recarregar=not na_tela)
        if na_tela:
            self._pid_do_pixmap = None
            self._carregar()

    def substituir_documento(self, documento: DocumentoEditorial):
        """O livro todo trocado (recriar do OCR), com os estilos que o usuário mudou ou criou; o
        desfazer volta ao de antes."""
        estilos = com_os_do_usuario(self.documento, documento)

        def mudar():
            self.documento.source_revision = documento.source_revision
            self.documento.styles = estilos
            self.documento.paginas_de_origem = documento.paginas_de_origem
            self.documento.linhas = documento.linhas
            self.documento.elements = documento.elements
        self.mudar_modelo("Livro recriado a partir do OCR", mudar, recarregar=False)
        self._indice = min(self._indice, self.documento.paginas - 1)
        self._pid_do_pixmap = None
        barras.preencher_estilos(self)
        self._carregar()


class JanelaEdicaoTexto(QMainWindow):
    """A janela do modo editorial: os menus (com as ações do workspace) e a área."""

    #: Fechou de vez (salva, descartada ou sem alteração).
    fechada = Signal()

    def __init__(self, documento: DocumentoEditorial, parent=None, renderizar_pagina=None,
                 carregar_recurso=None):
        super().__init__(parent)
        self.setWindowTitle("Modo de Edição de Texto")
        self.workspace = WorkspaceEdicaoTexto(documento, self, renderizar_pagina, carregar_recurso)
        self.setCentralWidget(self.workspace)
        barras.menus_da_janela(self, self.workspace)
        self.workspace.salvamento_mudou.connect(self._titulo)
        self.resize(1500, 950)

    def event(self, evento):
        """De volta ao foco, a leitura pode ter mudado na janela do OCR: a página é relida."""
        if evento.type() == QEvent.Type.WindowActivate:
            self.workspace.aviso_de_origem.esquecer()
            self.workspace.aviso_de_origem.conferir()
        return super().event(evento)

    def _titulo(self, estado: str):
        marca = "● " if estado == "alterado" else ""
        self.setWindowTitle(f"{marca}Modo de Edição de Texto")

    def closeEvent(self, evento):
        if self.workspace.sujo and not self._pode_fechar():
            evento.ignore()
            return
        self.fechada.emit()
        super().closeEvent(evento)

    def _pode_fechar(self) -> bool:
        botoes = QMessageBox.StandardButton
        resposta = QMessageBox.question(
            self, "Modo de Edição de Texto",
            "O documento editorial tem alterações não salvas. Salvar antes de fechar?",
            botoes.Save | botoes.Discard | botoes.Cancel, botoes.Save)
        if resposta == botoes.Cancel:
            return False
        if resposta == botoes.Save:
            self.workspace.solicitar_salvamento()
            return not self.workspace.sujo
        return True


def _substituir_textos(documento: DocumentoEditorial, textos, pagina=0):
    """Troca os textos dos blocos textuais da página, na ordem (a API de antes)."""
    alvos = [e for e in pe.elementos_da_pagina(documento, pagina) if e.tipo in er.TIPOS_TEXTO]
    for elemento, texto in zip(alvos, textos):
        elemento.propriedades["text"] = texto
