"""As ações, as barras de ferramentas e os menus do Modo de Edição de Texto, e o estado dos
botões (negrito ligado, alinhamento, estilo, fonte e corpo do cursor).

As ações moram em ``area.acoes`` (o nome -> ``QAction``): a barra e o menu da janela usam as
mesmas, com o mesmo atalho e o mesmo estado.
"""
from __future__ import annotations

from typing import Callable, Dict, Optional

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QIcon, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (QColorDialog, QComboBox, QDialog, QDialogButtonBox, QFontComboBox,
                               QFileDialog, QFormLayout, QGridLayout, QInputDialog, QLabel, QMenu, QMessageBox,
                               QSizePolicy, QSpinBox, QToolBar, QToolButton, QWidget, QWidgetAction)

from abbychess.app import editor_rico as er
from abbychess.app import estilo as tema
from abbychess.app import extras_editorial as extras
from abbychess.app import folhas_editorial as folhas
from abbychess.app.estilos_na_edicao import perguntar_estilos
from abbychess.app.icones import icone
from abbychess.app.objetos_editorial import perguntar_objeto
from abbychess.modelo_editorial import LINHAS_CORRIDAS, LINHAS_IMPRESSAS

TAMANHOS = ("8", "9", "9.5", "10", "10.5", "11", "12", "14", "16", "18", "20", "22", "24",
            "28", "32", "36", "48", "72")
ZOOMS_DO_TEXTO = ("50%", "75%", "90%", "100%", "110%", "125%", "150%", "175%", "200%", "250%",
                  "300%")
ESPACAMENTOS = (("1,0", 1.0), ("1,15", 1.15), ("1,5", 1.5), ("2,0", 2.0), ("2,5", 2.5),
                ("3,0", 3.0))
#: Os símbolos do menu Inserir: figurinas e a notação dos livros de xadrez.
SIMBOLOS = (
    ("Figurinas brancas", "♔♕♖♗♘♙"),
    ("Figurinas pretas", "♚♛♜♝♞♟"),
    ("Avaliação", ["+−", "−+", "±", "∓", "⩲", "⩱", "=", "∞", "+=", "=+"]),
    ("Lances", ["!", "?", "!!", "??", "!?", "?!", "□", "△", "⌓", "→", "↑", "⇆", "⊥",
                "N", "#", "+", "×", "⨁", "○", "◎", "⟳"]),
    ("Tipografia", ["—", "–", "…", "“", "”", "‘", "’", "«", "»", "©", "°", "½", "§", "¶",
                    "•", "·", chr(0xA0)]),
)
ALINHAMENTOS = (("esquerda", "Alinhar à esquerda", "Ctrl+L", "alinhar_esquerda"),
                ("centro", "Centralizar", "Ctrl+E", "alinhar_centro"),
                ("direita", "Alinhar à direita", "Ctrl+R", "alinhar_direita"),
                ("justificar", "Justificar", "Ctrl+J", "justificar"))


def amostra_de_cor(cor: str, lado: int = 14) -> QIcon:
    pixmap = QPixmap(lado, lado)
    pixmap.fill(QColor(cor) if cor else tema.TRANSPARENTE)
    if not cor:
        pintor = QPainter(pixmap)
        pintor.setPen(tema.VERMELHAO)
        pintor.drawLine(0, lado, lado, 0)
        pintor.end()
    return QIcon(pixmap)


class Acoes:
    """Cria as ações na área; ``nova`` liga cada uma ao comando."""

    def __init__(self, area):
        self.area = area
        self.acoes: Dict[str, QAction] = {}

    def nova(self, nome: str, texto: str, gatilho: Callable, atalho=None, nome_do_icone: str = "",
             checavel: bool = False, dica: str = "") -> QAction:
        acao = QAction(texto, self.area)
        if nome_do_icone:
            acao.setIcon(icone(nome_do_icone))
        sequencias = [atalho] if isinstance(atalho, str) else list(atalho or [])
        if sequencias:
            acao.setShortcuts([QKeySequence(s) for s in sequencias])
            acao.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        acao.setCheckable(checavel)
        dica = dica or texto.replace("&", "")
        if sequencias:
            dica += f" ({QKeySequence(sequencias[0]).toString(QKeySequence.SequenceFormat.NativeText)})"
        acao.setToolTip(dica)
        acao.setStatusTip(dica)
        acao.triggered.connect(gatilho if checavel else (lambda _=False: gatilho()))
        self.area.addAction(acao)
        self.acoes[nome] = acao
        return acao

    def criar(self) -> Dict[str, QAction]:
        self._arquivo_e_edicao()
        self._caracteres()
        self._paragrafos()
        self._inserir_e_exibir()
        self._impressao_e_tabelas()
        return self.acoes

    def _arquivo_e_edicao(self):
        a, w = self.nova, self.area
        a("salvar", "&Salvar", w.solicitar_salvamento, "Ctrl+S", "editor/salvar", dica="Salvar o documento editorial")
        a("desfazer", "&Desfazer", w.desfazer, "Ctrl+Z", "undo-2")
        a("refazer", "&Refazer", w.refazer, ["Ctrl+Y", "Ctrl+Shift+Z"], "redo-2")
        a("recortar", "Recor&tar", lambda: w.editor.cut(), "Ctrl+X", "scissors")
        a("copiar", "&Copiar", lambda: w.editor.copy(), "Ctrl+C", "editor/copiar")
        a("colar", "C&olar", lambda: w.editor.paste(), "Ctrl+V", "editor/colar")
        a("colar_texto", "Colar sem formatação", w.insercao.colar_sem_formatacao, "Ctrl+Shift+V")
        a("selecionar_tudo", "Selecionar tudo", lambda: w.editor.selectAll(), "Ctrl+A")
        a("localizar", "&Localizar…", lambda: w.mostrar_busca(False), "Ctrl+F", "search")
        a("substituir", "Su&bstituir…", lambda: w.mostrar_busca(True), "Ctrl+H", "replace")
        a("ir_para", "Ir para a página…", lambda: perguntar_pagina(w), "Ctrl+G")
        a("anterior", "Página anterior", w.voltar_pagina, "Ctrl+PgUp", "chevron-left")
        a("proxima", "Próxima página", w.avancar_pagina, "Ctrl+PgDown", "chevron-right")
        a("primeira", "Primeira página", lambda: w.ir_para_pagina(0), None, "chevrons-left")
        a("ultima", "Última página", lambda: w.ir_para_pagina(w.documento.paginas - 1), None, "chevrons-right")
        a("voltar_ocr", "Voltar ao OCR", w.voltar_ao_ocr, None, "editor/voltar",
          dica="Fechar o modo de edição e voltar à revisão OCR nesta página")
        a("reimportar_pagina", "Recriar esta página a partir do OCR…",
          lambda: w.reimportar_solicitado.emit(w.pagina_atual), None, "refresh-cw")
        a("reimportar_livro", "Recriar o livro todo em texto corrido…",
          lambda: w.reimportar_solicitado.emit(LINHAS_CORRIDAS),
          dica="Do OCR, com as linhas de cada parágrafo juntas, justificado e com recuo")
        a("reimportar_impresso", "Recriar o livro todo com as linhas do impresso…",
          lambda: w.reimportar_solicitado.emit(LINHAS_IMPRESSAS),
          dica="Do OCR, com uma quebra no fim de cada linha do livro")
        for formato in ("docx", "epub", "html", "pdf"):
            a(f"exportar_{formato}", f"Exportar {formato.upper()}…",
              lambda f=formato: w.exportar_solicitado.emit(f))
        a("corrigir_origem", "Corrigir na origem (OCR)", w.corrigir_no_cursor)
        a("ir_origem", "Mostrar a origem no OCR", w.mostrar_origem_do_cursor)

    def _caracteres(self):
        a, c = self.nova, self.area.caracteres
        a("negrito", "&Negrito", c.negrito, "Ctrl+B", "editor/negrito", True)
        a("italico", "&Itálico", c.italico, "Ctrl+I", "editor/italico", True)
        a("sublinhado", "&Sublinhado", c.sublinhado, "Ctrl+U", "editor/sublinhado", True)
        a("tachado", "&Tachado", c.tachado, "Ctrl+Shift+X", "editor/tachado", True)
        a("sobrescrito", "Sobrescrito", lambda ligado: c.altura("super", ligado), None, "editor/sobrescrito", True)
        a("subscrito", "Subscrito", lambda ligado: c.altura("sub", ligado), None, "editor/subscrito", True)
        a("limpar", "Limpar formatação", c.limpar, "Ctrl+Space", "editor/limpar_formatacao")
        a("maiusculas", "MAIÚSCULAS", lambda: c.caixa("maiusculas"), "Ctrl+Shift+U")
        a("minusculas", "minúsculas", lambda: c.caixa("minusculas"))
        a("iniciais", "Iniciais Maiúsculas", lambda: c.caixa("iniciais"))
        a("frase", "Primeira letra da frase", lambda: c.caixa("frase"))

    def _paragrafos(self):
        a, p, w = self.nova, self.area.paragrafos, self.area
        grupo = QActionGroup(self.area)
        for nome, texto, atalho, nome_do_icone in ALINHAMENTOS:
            grupo.addAction(a(f"alinhar_{nome}", texto, lambda _=False, n=nome: p.alinhar(n), atalho,
                              f"editor/{nome_do_icone}", True))
        a("lista", "Lista com marcadores", lambda _=False: p.lista("disc"), "Ctrl+Shift+L", "editor/lista", True)
        a("lista_numerada", "Lista numerada", lambda _=False: p.lista("decimal"), "Ctrl+Shift+N",
          "editor/lista_numerada", True)
        a("recuo_menos", "Diminuir recuo", lambda: p.recuo(-1), "Ctrl+Shift+M", "editor/recuo_menos")
        a("recuo_mais", "Aumentar recuo", lambda: p.recuo(1), "Ctrl+M", "editor/recuo_mais")
        a("primeira_linha", "Recuo da primeira linha", p.recuo_da_primeira_linha)
        a("espaco_antes", "Espaço antes do parágrafo", lambda: p.espaco("antes"))
        a("espaco_depois", "Espaço depois do parágrafo", lambda: p.espaco("depois"))
        a("juntar_linhas", "Juntar as linhas do parágrafo", p.juntar_linhas, "Ctrl+Shift+J",
          "editor/juntar_linhas", dica="Tira as quebras de linha do impresso (e o hífen de quebra) "
                                       "na seleção ou no parágrafo")
        a("paragrafos_pagina", "Reconhecer parágrafos e tirar as quebras: esta página",
          lambda: w.paragrafos_solicitados.emit(w.pagina_atual), "Ctrl+Shift+P", "editor/juntar_linhas",
          dica="Separa os parágrafos pelo recuo e pela linha curta do impresso e junta as linhas "
               "de cada um. O que você editou fica")
        a("paragrafos_livro", "Reconhecer parágrafos e tirar as quebras: o livro todo",
          lambda: w.paragrafos_solicitados.emit(None),
          dica="O mesmo em todas as páginas, num passo só do desfazer, com o corpo justificado")
        a("titulo1", "Título 1", lambda: w.aplicar_estilo("Título 1"), "Ctrl+Alt+1")
        a("titulo2", "Título 2", lambda: w.aplicar_estilo("Título 2"), "Ctrl+Alt+2")
        a("titulo3", "Título 3", lambda: w.aplicar_estilo("Título 3"), "Ctrl+Alt+3")
        a("corpo", "Corpo", lambda: w.aplicar_estilo("Corpo"), "Ctrl+Alt+0")
        a("configurar_estilos", "Estilos do livro…", lambda: perguntar_estilos(w),
          dica="Mudar a aparência de cada estilo, no livro todo, e criar os seus")

    def _inserir_e_exibir(self):
        a, w, i = self.nova, self.area, self.area.insercao
        a("quebra_linha", "Quebra de linha", lambda: i.texto(er.SEPARADOR_DE_LINHA), "Shift+Return")
        a("quebra_pagina", "Quebra de página", i.quebra_de_pagina, "Ctrl+Return", "editor/quebra_de_pagina")
        a("tabela", "Tabela…", lambda: perguntar_tabela(w), None, "editor/tabela")
        a("diagrama", "Diagrama (FEN)…", lambda: perguntar_diagrama(w), None, "grid-3x3")
        a("objeto", "Propriedades do diagrama ou da imagem…", lambda: perguntar_objeto(w))
        a("marcas", "Marcas de formatação", w.mostrar_marcas, "Ctrl+Shift+8", "editor/marcas", True)
        a("modo_pagina", "Modo Página", lambda ligado: w.modo_layout.setCurrentText("pagina" if ligado else "fluxo"),
          None, "editor/folha", True, "Alternar entre Fluxo (largura da janela) e Página (a folha)")
        a("ver_folhas", "Ver em folhas", w.folhas.ligar, None, "editor/ver_folhas", True,
          "O livro nas folhas em que sai na impressão e no PDF, só para ver")
        a("ver_original", "Página original", lambda ligado: _mostrar_original(w, ligado), None, "editor/pagina_original", True,
          "Mostrar ou ocultar a página do PDF ao lado")
        a("ver_estrutura", "Estrutura do livro", lambda ligado: w.estrutura.setVisible(ligado), None, "editor/estrutura", True,
          "Mostrar ou ocultar a lista de títulos do livro")
        a("zoom_mais", "Aumentar o texto", lambda: w.passo_de_zoom_do_texto(1), "Ctrl++", "zoom-in")
        a("zoom_menos", "Diminuir o texto", lambda: w.passo_de_zoom_do_texto(-1), "Ctrl+-", "zoom-out")
        a("zoom_100", "Texto em 100%", lambda: w.definir_zoom_do_texto(100), "Ctrl+0")
        a("imagem", "Imagem de um arquivo…", lambda: perguntar_imagem(w), None, "editor/imagem")
        a("pincel", "Pincel de formatação", w.ligar_pincel, "Ctrl+Shift+C", "editor/pincel", True,
          "Copia a formatação do cursor; a próxima seleção feita com o mouse a recebe")
        a("colar_formato", "Colar formatação", w.pincel.colar, "Ctrl+Alt+V")
        a("fonte_maior", "Aumentar a fonte", lambda: extras.mudar_corpo(w, 1), "Ctrl+]", "editor/fonte_maior")
        a("fonte_menor", "Diminuir a fonte", lambda: extras.mudar_corpo(w, -1), "Ctrl+[", "editor/fonte_menor")
        self.acoes["ver_original"].setChecked(True)
        self.acoes["ver_estrutura"].setChecked(True)

    def _impressao_e_tabelas(self):
        a, w, t = self.nova, self.area, self.area.tabelas
        a("configurar_folha", "Configurar a folha…", lambda: folhas.perguntar_folha(w),
          dica="As margens, a orientação, o cabeçalho, o rodapé e o número das folhas")
        a("imprimir", "&Imprimir o livro…", lambda: w.impressao.imprimir(True), "Ctrl+P", "editor/imprimir")
        a("imprimir_pagina", "Imprimir esta página…", lambda: w.impressao.imprimir(False))
        a("visualizar", "Visualizar impressão do livro…", lambda: w.impressao.visualizar(True))
        a("visualizar_pagina", "Visualizar impressão desta página…", lambda: w.impressao.visualizar(False))
        a("linha_acima", "Inserir linha acima", lambda: t.linha(False))
        a("linha_abaixo", "Inserir linha abaixo", lambda: t.linha(True))
        a("coluna_esquerda", "Inserir coluna à esquerda", lambda: t.coluna(False))
        a("coluna_direita", "Inserir coluna à direita", lambda: t.coluna(True))
        a("cabecalho_da_tabela", "Primeira linha é cabeçalho", t.cabecalho, checavel=True,
          dica="A primeira linha em negrito, repetida em cada folha em que a tabela continua")
        a("apagar_linha", "Apagar a linha", t.apagar_linha)
        a("apagar_coluna", "Apagar a coluna", t.apagar_coluna)
        a("apagar_tabela", "Apagar a tabela", t.apagar)


# ---------------------------------------------------------------- diálogos

FEN_INICIAL = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def perguntar_pagina(area) -> None:
    total = max(1, area.documento.paginas)
    numero, ok = QInputDialog.getInt(area, "Ir para a página", f"Página (1 a {total}):",
                                     area.pagina_atual + 1, 1, total)
    if ok:
        area.ir_para_pagina(numero - 1)


def _caixa_de_numero(minimo: int, maximo: int, valor: int) -> QSpinBox:
    caixa = QSpinBox()
    caixa.setRange(minimo, maximo)
    caixa.setValue(valor)
    return caixa


def perguntar_tabela(area) -> None:
    dialogo = QDialog(area)
    dialogo.setWindowTitle("Inserir tabela")
    forma = QFormLayout(dialogo)
    linhas, colunas = _caixa_de_numero(1, 200, 3), _caixa_de_numero(1, 30, 3)
    forma.addRow("Linhas:", linhas)
    forma.addRow("Colunas:", colunas)
    botoes = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    botoes.accepted.connect(dialogo.accept)
    botoes.rejected.connect(dialogo.reject)
    forma.addRow(botoes)
    if dialogo.exec() == QDialog.DialogCode.Accepted:
        area.insercao.tabela(linhas.value(), colunas.value())


def perguntar_diagrama(area) -> None:
    fen, ok = QInputDialog.getText(area, "Inserir diagrama", "FEN da posição:", text=FEN_INICIAL)
    if ok and fen.strip() and area.insercao.diagrama(fen) is None:
        QMessageBox.warning(area, "Inserir diagrama", "O FEN não é válido.")


def escolher_cor(area, realce: bool) -> None:
    cor = QColorDialog.getColor(parent=area, title="Cor do realce" if realce else "Cor do texto")
    if cor.isValid():
        (area.caracteres.realce if realce else area.caracteres.cor)(cor.name())


def perguntar_imagem(area) -> None:
    caminho, _ = QFileDialog.getOpenFileName(area, "Inserir imagem", "",
                                             "Imagens (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tif *.tiff)")
    if caminho:
        extras.inserir_imagem(area, caminho)


def _mostrar_original(area, ligado: bool) -> None:
    area.painel.setVisible(ligado)
    if ligado:
        QTimer.singleShot(0, area.painel.mostrar_pixmap)


def _zoom_digitado(area, texto: str) -> None:
    try:
        valor = int(float(texto.replace("%", "").replace(",", ".").strip()))
    except ValueError:
        return
    area.definir_zoom_do_texto(valor)


ACOES_DE_TABELA = ("linha_acima", "linha_abaixo", "coluna_esquerda", "coluna_direita",
                   "cabecalho_da_tabela", "apagar_linha", "apagar_coluna", "apagar_tabela")


# ---------------------------------------------------------------- botões e menus

def botao(acao_ou_texto, menu: Optional[QMenu] = None, nome_do_icone: str = "", dica: str = "") -> QToolButton:
    b = QToolButton()
    if isinstance(acao_ou_texto, QAction):
        b.setDefaultAction(acao_ou_texto)
    else:
        b.setText(acao_ou_texto)
        if nome_do_icone:
            b.setIcon(icone(nome_do_icone))
        b.setToolTip(dica or acao_ou_texto)
    if menu is not None:
        b.setMenu(menu)
        b.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup if isinstance(acao_ou_texto, QAction)
                       else QToolButton.ToolButtonPopupMode.InstantPopup)
    b.setAutoRaise(True)
    return b


def nova_barra(nome: str) -> QToolBar:
    barra = QToolBar(nome)
    barra.setIconSize(QSize(18, 18))
    barra.setMovable(False)
    barra.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
    barra.setStyleSheet("QToolBar { spacing: 2px; padding: 2px 4px; }")
    return barra


def menu_de_acoes(pai, acoes, nomes, titulo: str = "") -> QMenu:
    menu = QMenu(titulo, pai)
    for nome in nomes:
        if nome is None:
            menu.addSeparator()
        elif isinstance(nome, QMenu):
            menu.addMenu(nome)
        else:
            menu.addAction(acoes[nome])
    return menu


def menu_de_cores(area, realce: bool) -> QMenu:
    menu = QMenu(area)
    paleta = QWidget()
    grade = QGridLayout(paleta)
    grade.setContentsMargins(6, 6, 6, 6)
    grade.setSpacing(3)
    aplicar = area.caracteres.realce if realce else area.caracteres.cor
    cores = tema.CORES_DO_REALCE_EDITORIAL if realce else tema.CORES_DO_TEXTO_EDITORIAL
    borda, tinta = tema.BORDA_DO_PAPEL.name(), tema.TINTA.name()
    for n, cor in enumerate(cores):
        b = QToolButton()
        b.setFixedSize(22, 22)
        b.setStyleSheet(f"QToolButton {{ background: {cor}; border: 1px solid {borda}; }}"
                        f"QToolButton:hover {{ border: 2px solid {tinta}; }}")
        b.setToolTip(cor)
        b.clicked.connect(lambda _=False, c=cor: (menu.close(), aplicar(c)))
        grade.addWidget(b, n // 8, n % 8)
    acao = QWidgetAction(menu)
    acao.setDefaultWidget(paleta)
    menu.addAction(acao)
    menu.addSeparator()
    if realce:
        menu.addAction(amostra_de_cor(""), "Sem realce", lambda: aplicar(""))
    else:
        menu.addAction(amostra_de_cor(er.COR_PADRAO), "Automática (a do estilo)", lambda: aplicar(""))
    menu.addAction("Mais cores…", lambda: escolher_cor(area, realce))
    return menu


def menu_de_espacamento(area) -> QMenu:
    menu = QMenu(area)
    grupo = QActionGroup(menu)
    area.acoes_de_espacamento = {}
    for rotulo, valor in ESPACAMENTOS:
        acao = menu.addAction(f"Entre linhas {rotulo}")
        acao.setCheckable(True)
        grupo.addAction(acao)
        acao.triggered.connect(lambda _=False, v=valor: area.paragrafos.espacamento(v))
        area.acoes_de_espacamento[valor] = acao
    menu.addSeparator()
    for nome in ("espaco_antes", "espaco_depois", "primeira_linha"):
        menu.addAction(area.acoes[nome])
    return menu


def menu_de_simbolos(area, titulo: str = "") -> QMenu:
    menu = QMenu(titulo, area)
    fonte = QFont("Segoe UI Symbol", 12)
    for grupo, simbolos in SIMBOLOS:
        sub = menu.addMenu(grupo)
        for s in simbolos:
            acao = sub.addAction("espaço inseparável" if s == chr(0xA0) else s)
            acao.setFont(fonte)
            acao.triggered.connect(lambda _=False, t=s: area.insercao.texto(t))
    return menu


# ---------------------------------------------------------------- as duas barras

def barra_padrao(area) -> QToolBar:
    acoes = area.acoes
    barra = nova_barra("Padrão")
    for nome in ("salvar", "imprimir", None, "desfazer", "refazer", None, "recortar", "copiar"):
        barra.addSeparator() if nome is None else barra.addAction(acoes[nome])
    barra.addWidget(botao(acoes["colar"], menu_de_acoes(area, acoes, ["colar", "colar_texto", "colar_formato"])))
    barra.addAction(acoes["pincel"])
    barra.addSeparator()
    for nome in ("localizar", "substituir", None, "primeira", "anterior"):
        barra.addSeparator() if nome is None else barra.addAction(acoes[nome])
    _navegacao(area, barra)
    barra.addAction(acoes["proxima"])
    barra.addAction(acoes["ultima"])
    barra.addSeparator()
    _zoom_do_texto(area, barra)
    barra.addSeparator()
    for nome in ("ver_estrutura", "ver_original", "modo_pagina", "ver_folhas", "marcas"):
        barra.addAction(acoes[nome])
    area.modo_layout = QComboBox()
    area.modo_layout.addItems(["fluxo", "pagina"])
    area.modo_layout.currentTextChanged.connect(area.mudar_layout)
    espaco = QWidget()
    espaco.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    barra.addWidget(espaco)
    barra.addWidget(botao("Recriar do OCR", menu_de_acoes(area, acoes, ["reimportar_pagina", "reimportar_livro",
                                                              "reimportar_impresso"]),
                          "refresh-cw", "Recriar a página ou o livro a partir do texto do OCR"))
    exportar = menu_de_acoes(area, acoes, [f"exportar_{f}" for f in ("docx", "epub", "html", "pdf")])
    barra.addWidget(botao("Exportar", exportar, "editor/exportar", "Exportar o documento editorial"))
    voltar = botao(acoes["voltar_ocr"])
    voltar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    barra.addWidget(voltar)
    area.anterior_btn = barra.widgetForAction(acoes["anterior"])
    area.proxima_btn = barra.widgetForAction(acoes["proxima"])
    return barra


def _navegacao(area, barra: QToolBar) -> None:
    area.numero_da_pagina = QSpinBox()
    area.numero_da_pagina.setRange(1, max(1, area.documento.paginas))
    area.numero_da_pagina.setKeyboardTracking(False)
    area.numero_da_pagina.setToolTip("A página do livro (Ctrl+G)")
    area.numero_da_pagina.valueChanged.connect(lambda valor: area.ir_para_pagina(valor - 1))
    barra.addWidget(QLabel(" Página "))
    barra.addWidget(area.numero_da_pagina)
    area.pagina_label = QLabel()
    barra.addWidget(area.pagina_label)


def _zoom_do_texto(area, barra: QToolBar) -> None:
    barra.addAction(area.acoes["zoom_menos"])
    area.zoom_texto = QComboBox()
    area.zoom_texto.setEditable(True)
    area.zoom_texto.addItems(ZOOMS_DO_TEXTO)
    area.zoom_texto.setCurrentText("100%")
    area.zoom_texto.setToolTip("Zoom do texto (Ctrl+roda no editor)")
    area.zoom_texto.setMinimumContentsLength(5)
    area.zoom_texto.currentTextChanged.connect(lambda texto: _zoom_digitado(area, texto))
    barra.addWidget(area.zoom_texto)
    barra.addAction(area.acoes["zoom_mais"])


def barra_de_formatacao(area) -> QToolBar:
    acoes = area.acoes
    barra = nova_barra("Formatação")
    _fonte_e_estilo(area, barra)
    barra.addSeparator()
    area.negrito_btn = botao(acoes["negrito"])
    area.italico_btn = botao(acoes["italico"])
    barra.addWidget(area.negrito_btn)
    barra.addWidget(area.italico_btn)
    for nome in ("sublinhado", "tachado", "sobrescrito", "subscrito"):
        barra.addAction(acoes[nome])
    barra.addWidget(botao("Cor do texto", menu_de_cores(area, False), "editor/cor_do_texto"))
    barra.addWidget(botao("Realce", menu_de_cores(area, True), "editor/realce"))
    caixa = menu_de_acoes(area, acoes, ["maiusculas", "minusculas", "iniciais", "frase"])
    barra.addWidget(botao("Maiúsculas e minúsculas", caixa, "editor/maiusculas"))
    for nome in ("limpar", None, "alinhar_esquerda", "alinhar_centro", "alinhar_direita",
                 "alinhar_justificar", None, "lista", "lista_numerada", "recuo_menos", "recuo_mais"):
        barra.addSeparator() if nome is None else barra.addAction(acoes[nome])
    barra.addWidget(botao("Espaçamento", menu_de_espacamento(area), "editor/espacamento",
                          "Espaçamento entre linhas e entre parágrafos"))
    barra.addWidget(botao("Parágrafos", menu_de_acoes(area, acoes, [
        "paragrafos_pagina", "paragrafos_livro", None, "juntar_linhas"]), "editor/juntar_linhas",
        "Reconhecer os parágrafos e tirar as quebras de linha do impresso"))
    barra.addSeparator()
    simbolos = botao("♘ Símbolos", menu_de_simbolos(area))
    simbolos.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
    simbolos.setToolTip("Inserir figurinas e símbolos de xadrez")
    barra.addWidget(simbolos)
    barra.addWidget(botao(acoes["tabela"], menu_de_tabela(area, acoes)))
    for nome in ("imagem", "diagrama", "quebra_pagina"):
        barra.addAction(acoes[nome])
    return barra


def menu_de_tabela(pai, acoes, titulo: str = "") -> QMenu:
    return menu_de_acoes(pai, acoes, ["tabela", None, "linha_acima", "linha_abaixo", "coluna_esquerda",
                                      "coluna_direita", None, "cabecalho_da_tabela", None, "apagar_linha", "apagar_coluna",
                                      "apagar_tabela"], titulo)


def _fonte_e_estilo(area, barra: QToolBar) -> None:
    area.estilo = QComboBox()
    area.estilo.setToolTip("Estilo do parágrafo")
    area.estilo.setMinimumContentsLength(11)
    preencher_estilos(area)
    area.estilo.activated.connect(lambda i: area.aplicar_estilo(area.estilo.itemText(i)))
    barra.addWidget(area.estilo)
    area.fonte = QFontComboBox()
    area.fonte.setToolTip("Fonte")
    area.fonte.setMaximumWidth(190)
    area.fonte.activated.connect(lambda _i: area.caracteres.fonte(area.fonte.currentFont().family()))
    barra.addWidget(area.fonte)
    area.tamanho = QComboBox()
    area.tamanho.setEditable(True)
    area.tamanho.addItems(TAMANHOS)
    area.tamanho.setToolTip("Tamanho da fonte (pt)")
    area.tamanho.setMinimumContentsLength(4)
    area.tamanho.lineEdit().returnPressed.connect(lambda: area.caracteres.tamanho(area.tamanho.currentText()))
    area.tamanho.activated.connect(lambda i: area.caracteres.tamanho(area.tamanho.itemText(i)))
    barra.addWidget(area.tamanho)
    barra.addAction(area.acoes["fonte_maior"])
    barra.addAction(area.acoes["fonte_menor"])


def preencher_estilos(area) -> None:
    atual = area.estilo.currentText()
    area.estilo.blockSignals(True)
    area.estilo.clear()
    area.estilo.addItems(list(area.documento.styles))
    if atual:
        area.estilo.setCurrentText(atual)
    area.estilo.blockSignals(False)


def menus_da_janela(janela, area) -> None:
    acoes = area.acoes
    barra = janela.menuBar()
    exportar = menu_de_acoes(janela, acoes, [f"exportar_{f}" for f in ("docx", "epub", "html", "pdf")], "Exportar")
    arquivo = barra.addMenu(menu_de_acoes(janela, acoes, [
        "salvar", None, exportar, None, "configurar_folha", "imprimir", "imprimir_pagina", "visualizar", "visualizar_pagina", None,
        "reimportar_pagina", "reimportar_livro", "reimportar_impresso", None, "voltar_ocr"], "&Arquivo"))
    arquivo.menu().addAction("Fechar", janela.close, QKeySequence("Ctrl+W"))
    barra.addMenu(menu_de_acoes(janela, acoes, ["desfazer", "refazer", None, "recortar", "copiar", "colar",
                                                "colar_texto", "pincel", "colar_formato", "selecionar_tudo",
                                                None, "localizar",
                                                "substituir", None, "ir_origem", "corrigir_origem"], "&Editar"))
    barra.addMenu(menu_de_acoes(janela, acoes, ["ver_estrutura", "ver_original", "modo_pagina", "ver_folhas", "marcas",
                                                None, "zoom_mais", "zoom_menos", "zoom_100"], "E&xibir"))
    simbolos = menu_de_simbolos(area, "Símbolo")
    area.controles_da_edicao.append(simbolos)
    barra.addMenu(menu_de_acoes(janela, acoes, ["quebra_linha", "quebra_pagina", None, "tabela", "imagem",
                                                "diagrama", "objeto", None, simbolos], "&Inserir"))
    barra.addMenu(_menu_formatar(janela, area))
    barra.addMenu(menu_de_tabela(janela, acoes, "&Tabela"))
    barra.addMenu(menu_de_acoes(janela, acoes, ["primeira", "anterior", "proxima", "ultima", "ir_para"], "&Página"))


def _acoes_dos_estilos(area, menu: QMenu) -> None:
    for nome in area.documento.styles:
        menu.addAction(nome.replace("&", "&&"), lambda n=nome: area.aplicar_estilo(n))


def _menu_formatar(janela, area) -> QMenu:
    acoes = area.acoes
    estilos = QMenu("Estilo do parágrafo", janela)
    area.controles_da_edicao.append(estilos)

    def encher():
        estilos.clear()
        _acoes_dos_estilos(area, estilos)
        estilos.addSeparator()
        for nome in ("titulo1", "titulo2", "titulo3", "corpo"):
            estilos.addAction(acoes[nome])
    encher()
    estilos.aboutToShow.connect(encher)             # os estilos do livro mudam
    caixa = menu_de_acoes(janela, acoes, ["maiusculas", "minusculas", "iniciais", "frase"], "Maiúsculas e minúsculas")
    return menu_de_acoes(janela, acoes, [
        estilos, "configurar_estilos", None, "negrito", "italico", "sublinhado", "tachado", "sobrescrito", "subscrito",
        "fonte_maior", "fonte_menor", caixa,
        "limpar", None, "alinhar_esquerda", "alinhar_centro", "alinhar_direita", "alinhar_justificar", None,
        "lista", "lista_numerada", "recuo_menos", "recuo_mais", "primeira_linha", "espaco_antes",
        "espaco_depois", None, "juntar_linhas", "paragrafos_pagina", "paragrafos_livro"], "F&ormatar")


def completar_menu_de_contexto(area, menu: QMenu) -> None:
    acoes = area.acoes
    primeira = menu.actions()[0] if menu.actions() else None
    estilo = QMenu("Estilo do parágrafo", menu)
    _acoes_dos_estilos(area, estilo)
    estilo.addSeparator()
    estilo.addAction(acoes["configurar_estilos"])
    extras_do_menu = [acoes["colar_texto"], None, estilo.menuAction(), acoes["juntar_linhas"],
                      acoes["paragrafos_pagina"], acoes["limpar"],
                      None, acoes["ir_origem"], acoes["corrigir_origem"], None]
    if area.tabelas.tabela() is not None:
        extras_do_menu[2:2] = [menu_de_tabela(menu, acoes, "Tabela").menuAction()]
    if area.objetos.do_cursor() is not None:
        extras_do_menu[2:2] = [acoes["objeto"]]
    for acao in extras_do_menu:
        if acao is None:
            menu.insertSeparator(primeira)
        else:
            menu.insertAction(primeira, acao)


# ---------------------------------------------------------------- o estado dos botões

def _estados_de_caractere(fmt) -> Dict[str, bool]:
    altura = fmt.verticalAlignment()
    return {"negrito": fmt.fontWeight() >= 600, "italico": fmt.fontItalic(),
            "sublinhado": fmt.fontUnderline(), "tachado": fmt.fontStrikeOut(),
            "sobrescrito": altura == fmt.VerticalAlignment.AlignSuperScript,
            "subscrito": altura == fmt.VerticalAlignment.AlignSubScript}


def _estados_de_paragrafo(bloco) -> Dict[str, bool]:
    alinhamento = er.nome_do_alinhamento(bloco.blockFormat().alignment())
    estados = {f"alinhar_{nome}": alinhamento == chave for nome, chave in
               (("esquerda", "left"), ("centro", "center"), ("direita", "right"), ("justificar", "justify"))}
    lista = bloco.textList()
    estilo = lista.format().style() if lista is not None else None
    numerada = estilo == er.ESTILOS_DE_LISTA["decimal"]
    estados["lista"] = estilo is not None and not numerada
    estados["lista_numerada"] = numerada
    return estados


def _combos(area, fmt, estilo: str) -> None:
    for widget in (area.estilo, area.fonte, area.tamanho):
        widget.blockSignals(True)
    if area.estilo.findText(estilo) < 0:
        preencher_estilos(area)
    area.estilo.setCurrentText(estilo)
    familias = fmt.fontFamilies()
    if isinstance(familias, (list, tuple)) and familias:
        area.fonte.setCurrentFont(QFont(str(familias[0])))
    if fmt.fontPointSize() > 0:
        area.tamanho.setCurrentText(f"{round(fmt.fontPointSize() / area.escala * 2) / 2:g}")
    for widget in (area.estilo, area.fonte, area.tamanho):
        widget.blockSignals(False)


def atualizar_controles(area) -> None:
    """Os botões e as listas mostram o formato do cursor. Com as folhas no lugar do editor, não
    há cursor à vista: ficam desligados."""
    if area.folhas.ligada:
        area.acoes["desfazer"].setEnabled(area.pode_desfazer)
        area.acoes["refazer"].setEnabled(area.historico.tem_refazer)
        return
    cursor = area.editor.textCursor()
    fmt = area.editor.currentCharFormat()
    bloco = cursor.block()
    _combos(area, fmt, bloco.blockFormat().stringProperty(er.PROP_ESTILO) or "Corpo")
    for nome, ligado in {**_estados_de_caractere(fmt), **_estados_de_paragrafo(bloco)}.items():
        acao = area.acoes[nome]
        acao.blockSignals(True)
        acao.setChecked(bool(ligado))
        acao.blockSignals(False)
    formato = bloco.blockFormat()
    altura = round(formato.lineHeight() / 100, 2) if formato.lineHeightType() else 1.0
    for valor, acao in getattr(area, "acoes_de_espacamento", {}).items():
        acao.setChecked(abs(valor - altura) < 0.01)
    area.acoes["desfazer"].setEnabled(area.pode_desfazer)
    area.acoes["refazer"].setEnabled(area.historico.tem_refazer)
    area.acoes["objeto"].setEnabled(area.objetos.do_cursor() is not None)
    na_tabela = cursor.currentTable() is not None
    for nome in ACOES_DE_TABELA:
        area.acoes[nome].setEnabled(na_tabela)
    area.acoes["cabecalho_da_tabela"].setChecked(area.tabelas.com_cabecalho())
