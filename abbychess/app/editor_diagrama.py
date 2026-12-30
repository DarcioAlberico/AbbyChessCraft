"""O editor Diagrama do Inspetor (SPEC §10): a conferência de um diagrama, sem janela própria.

Era um diálogo modal com o recorte e a leitura lado a lado (o `ui/dialogo_diagrama.py` do
PyBoxEditor refeito em PySide6). Agora o recorte é a própria **Imagem**, que dá zoom no
diagrama (`VisorDePagina.enquadrar`) e continua navegável (CA-10.2): o zoom, a rolagem e o
resto da janela valem enquanto se confere. O estado da edição (casas, desfazer, lado, roque,
legalidade) é o `core.tabuleiro_edicao.TabuleiroEdicao`, e o desenho da posição é o
`core.render_diagrama.desenhar`; aqui só se desenha por cima e se despacham cliques e teclas.

- **Clicar seleciona; quem escreve é a tecla ou a paleta.** A letra da peça (maiúscula
  branca, minúscula preta) põe a peça na casa selecionada; Delete, Backspace ou espaço a
  esvaziam; as setas andam pelas casas. Com uma peça escolhida na paleta, o clique pinta; o
  botão direito esvazia.
- **O lado a jogar começa sem escolha** quando a página não diz. O FEN mostra `w`, porque o
  formato exige, e o aviso diz que é suposição até alguém escolher.
- **A validação pelos lances** (`abbychess.lances`) é refeita a cada casa corrigida: o
  editor diz se os lances do texto passam nesta posição.
- **Conferido** (Ctrl+Enter) grava este diagrama e passa ao próximo por conferir (o F8);
  PgUp e PgDn vão ao diagrama anterior ou seguinte **do livro**. Sair sem conferir não leva
  edição nenhuma.
"""

from __future__ import annotations

import logging
from dataclasses import replace
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QFont, QPainter, QPen, QPixmap, QPolygon
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QRadioButton,
                               QSizePolicy, QSpinBox, QToolButton, QVBoxLayout, QWidget)

from core.tabuleiro_edicao import AVISO_CONVENCAO, SIMBOLOS, TabuleiroEdicao

from abbychess import lances, tabuleiros_em_edicao
from abbychess.diagrama_pelos_lances import VAZIA
from abbychess.diagramas import LADO_DA_LEGENDA, DiagramaLido, afirmar_lado
from abbychess.app import estilo, teclado
from abbychess.app.juizo_dos_lances import JuizoDosLances

log = logging.getLogger(__name__)

#: O lado de uma casa no Inspetor (o tabuleiro cabe nos 296 px de 1366, §3.1).
LADO_CASA = 32                  # §3.2: a casa do tabuleiro do Inspetor, ≥ 32 px

#: Abaixo disto a peça lida é pintada de laranja (o `CONFIANCA_BAIXA` do PyBoxEditor).
CONFIANCA_BAIXA = 0.55

GLIFOS = {"K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘", "P": "♙",
          "k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞", "p": "♟"}
NOMES = {"K": "rei", "Q": "dama", "R": "torre", "B": "bispo", "N": "cavalo", "P": "peão"}

CASA_CLARA, CASA_ESCURA = estilo.CASA_CLARA, estilo.CASA_ESCURA
COR_CORRIGIDA = estilo.CASA_CORRIGIDA      # verde: corrigida por você
COR_ARBITRADA = estilo.CASA_ARBITRADA      # vermelho: trocada pela legalidade
COR_DUVIDA = estilo.CASA_DUVIDOSA          # laranja: leitura duvidosa
#: O canto de cada estado da casa (CA-U7): a corrigida e a duvidosa têm a mesma luminância, e
#: só a cor não as separa para quem não distingue verde de laranja.
CANTO_DO_ESTADO = {"corrigida": "topo_esquerdo", "arbitrada": "topo_direito",
                   "duvida": "baixo_esquerdo"}
#: A cor do triângulo do canto: escura, contra a casa clara e a escura.
CONTORNO_DO_CANTO = estilo.TINTA


COR_DO_ESTADO = {"corrigida": COR_CORRIGIDA, "arbitrada": COR_ARBITRADA, "duvida": COR_DUVIDA}


def _estado_da_casa(casa) -> Optional[str]:
    """O estado marcado da casa ("corrigida", "arbitrada", "duvida"), ou None."""
    if casa.corrigida:
        return "corrigida"
    if casa.arbitrada:
        return "arbitrada"
    if casa.simbolo and casa.confianca < CONFIANCA_BAIXA:
        return "duvida"
    return None


def _pintar_o_canto(pintor: QPainter, retangulo, canto: str) -> None:
    """O triângulo escuro no `canto` da casa, de um terço do lado: o estado sem depender da cor."""
    lado = max(6, retangulo.width() // 3)
    x = retangulo.left() if canto.endswith("esquerdo") else retangulo.right() + 1
    y = retangulo.top() if canto.startswith("topo") else retangulo.bottom() + 1
    dx = lado if canto.endswith("esquerdo") else -lado
    dy = lado if canto.startswith("topo") else -lado
    pintor.save()
    pintor.setPen(Qt.PenStyle.NoPen)
    pintor.setBrush(CONTORNO_DO_CANTO)
    pintor.drawPolygon(QPolygon([QPoint(x, y), QPoint(x + dx, y), QPoint(x, y + dy)]))
    pintor.restore()


class TabuleiroConferivel(QWidget):
    """A posição lida, desenhada pela fonte de diagrama do PyBoxEditor e editável."""

    mudou = Signal()

    def __init__(self, tabuleiro: TabuleiroEdicao, orientacao: str = "branca", parent=None,
                 lado_casa: int = LADO_CASA):
        super().__init__(parent)
        self.tabuleiro = tabuleiro
        self.orientacao = orientacao
        self.lado = lado_casa
        self.selecionada: Optional[Tuple[int, int]] = None
        #: A peça escolhida na paleta: clique pinta com ela; "" pinta vazio.
        self.pincel: Optional[str] = None
        self._desenho: Optional[QPixmap] = None
        self._desenho_de: str = ""
        self.setFixedSize(8 * lado_casa, 8 * lado_casa)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Tabuleiro em conferência (letra da peça, Delete esvazia)")

    def trocar(self, tabuleiro: TabuleiroEdicao, orientacao: str) -> None:
        self.tabuleiro, self.orientacao, self.selecionada = tabuleiro, orientacao, None
        self._desenho_de = ""
        self.update()

    # -- geometria ---------------------------------------------------------
    def casa_em(self, x: float, y: float) -> Optional[Tuple[int, int]]:
        """A casa (linha 0 = 8ª fila, coluna 0 = a) sob o ponto do widget."""
        coluna, linha = int(x // self.lado), int(y // self.lado)
        if not (0 <= linha < 8 and 0 <= coluna < 8):
            return None
        return (7 - linha, 7 - coluna) if self.orientacao == "preta" else (linha, coluna)

    def retangulo(self, linha: int, coluna: int) -> QRect:
        if self.orientacao == "preta":
            linha, coluna = 7 - linha, 7 - coluna
        return QRect(coluna * self.lado, linha * self.lado, self.lado, self.lado)

    # -- desenho -----------------------------------------------------------
    def _posicao(self) -> Optional[QPixmap]:
        """O tabuleiro pela `render_diagrama.desenhar`, refeito só quando as peças mudam."""
        fen = self.tabuleiro.tabuleiro().board_fen()
        chave = f"{fen} {self.orientacao}"
        if self._desenho is None or self._desenho_de != chave:
            self._desenho = _desenhar_posicao(fen, self.orientacao, 8 * self.lado)
            self._desenho_de = chave
        return self._desenho

    def paintEvent(self, _evento):
        pintor = QPainter(self)
        desenho = self._posicao()
        if desenho is not None:
            pintor.drawPixmap(self.rect(), desenho)
        else:
            self._pintar_com_glifos(pintor)
        for casa in self.tabuleiro.casas:
            estado = _estado_da_casa(casa)
            if estado is not None:
                retangulo = self.retangulo(casa.linha, casa.coluna)
                pintor.fillRect(retangulo, COR_DO_ESTADO[estado])
                _pintar_o_canto(pintor, retangulo, CANTO_DO_ESTADO[estado])
        if self.selecionada is not None:
            for caneta in estilo.canetas_da_selecao(2):     # o contorno duplo (CA-U7)
                pintor.setPen(caneta)
                pintor.drawRect(self.retangulo(*self.selecionada).adjusted(2, 2, -3, -3))
        pintor.end()

    def _pintar_com_glifos(self, pintor: QPainter) -> None:
        """Sem a fonte de diagrama, casas lisas e as figurinas Unicode."""
        fonte = QFont()
        fonte.setPixelSize(int(self.lado * 0.8))
        pintor.setFont(fonte)
        for casa in self.tabuleiro.casas:
            retangulo = self.retangulo(casa.linha, casa.coluna)
            pintor.fillRect(retangulo, CASA_CLARA if (casa.linha + casa.coluna) % 2 == 0
                            else CASA_ESCURA)
            if casa.simbolo:
                pintor.setPen(estilo.TINTA)
                pintor.drawText(QRectF(retangulo), Qt.AlignmentFlag.AlignCenter,
                                GLIFOS[casa.simbolo])

    # -- edição ------------------------------------------------------------
    def mousePressEvent(self, evento):
        casa = self.casa_em(evento.position().x(), evento.position().y())
        if casa is None:
            return
        self.setFocus()
        self.selecionada = casa
        if evento.button() == Qt.MouseButton.RightButton:
            self.tabuleiro.limpar(*casa)
            self.mudou.emit()
        elif self.pincel is not None:
            atual = self.tabuleiro.casa(*casa).simbolo
            # Clicar de novo com a mesma peça alterna entre ela e a casa vazia.
            self.tabuleiro.colocar(*casa, None if atual == self.pincel or not self.pincel
                                   else self.pincel)
            self.mudou.emit()
        self.update()

    def keyPressEvent(self, evento):
        if evento.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            super().keyPressEvent(evento)
            return
        tecla, texto = evento.key(), evento.text()
        setas = {Qt.Key.Key_Left: (0, -1), Qt.Key.Key_Right: (0, 1),
                 Qt.Key.Key_Up: (-1, 0), Qt.Key.Key_Down: (1, 0)}
        if tecla in setas:
            linha, coluna = self.selecionada or (0, 0)
            dl, dc = setas[tecla]
            if self.orientacao == "preta":
                dl, dc = -dl, -dc
            self.selecionada = (min(7, max(0, linha + dl)), min(7, max(0, coluna + dc)))
            self.update()
            return
        if self.selecionada is None:
            super().keyPressEvent(evento)
            return
        if texto and texto in SIMBOLOS:
            self.tabuleiro.colocar(*self.selecionada, texto)
        elif tecla in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace, Qt.Key.Key_Space):
            self.tabuleiro.limpar(*self.selecionada)
        else:
            super().keyPressEvent(evento)
            return
        self.mudou.emit()
        self.update()


def _desenhar_posicao(fen_das_pecas: str, orientacao: str, lado_px: int) -> Optional[QPixmap]:
    try:
        from core import render_diagrama

        png, _largura, _altura = render_diagrama.desenhar(
            fen_das_pecas, lado_px=lado_px, moldura="sem", orientacao=orientacao, tons=0)
    except Exception:  # fonte de diagrama ausente ou ilegível: o widget cai nos glifos
        log.warning("o diagrama não foi desenhado; o editor mostra os glifos", exc_info=True)
        return None
    pixmap = QPixmap()
    return pixmap if pixmap.loadFromData(png, "PNG") else None


class EditorDeDiagrama(QWidget):
    """Confere os diagramas da página, um por vez, no Inspetor."""

    #: A caixa do diagrama, o tabuleiro conferido e se as 64 casas viram amostra; emitido
    #: depois de `aplicar` gravar.
    conferido = Signal(object, object, bool)
    #: A conferência terminou nesta página: o próximo por conferir é do livro (o F8).
    terminou = Signal()
    #: O diagrama mostrado: a caixa dele, para a Imagem enquadrar.
    diagrama_mostrado = Signal(object)
    #: PgUp (−1) ou PgDn (+1) na ponta da página: o diagrama vizinho é de outra página.
    fora_da_pagina = Signal(int)
    #: A leitura do diagrama mudou enquanto a edição dele estava guardada (D-2).
    edicao_descartada = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.diagramas: List[DiagramaLido] = []
        #: A página dos diagramas abertos, e os tabuleiros alterados das páginas de que se saiu:
        #: (pid, caixa) -> (o FEN da leitura ao sair, o tabuleiro, ou o registro que veio do
        #: disco e vira tabuleiro quando o diagrama for aberto).
        self.pid: Optional[int] = None
        self._guardados: Dict[tuple, tuple] = {}
        #: A primeira linha de lances do texto depois de cada diagrama (§10).
        self.linhas: List[List[lances.Lance]] = []
        self.atual = 0
        #: Um tabuleiro por diagrama, criado na primeira visita: ir e voltar não perde edição.
        self.tabuleiros: Dict[int, TabuleiroEdicao] = {}
        #: O número do lance que você informou, por (pid, caixa); sem ele, o do texto.
        self._numeros: Dict[tuple, int] = {}
        #: Quem grava: `(caixa, tabuleiro, tudo) -> bool` (`ControladorDeDiagramas.aplicar`).
        #: Falso, e o editor não marca nada como conferido.
        self.aplicar = None
        #: Quem vira na página o diagrama lido do lado errado: `(caixa) -> bool`.
        self.girar = None
        self._montar()
        self._mostrar()

    # ------------------------------------------------------------------
    @property
    def aberto(self) -> bool:
        """Há diagramas em conferência."""
        return bool(self.diagramas)

    def abrir(self, diagramas: List[DiagramaLido], indice: int = 0,
              linhas: Optional[List[List[lances.Lance]]] = None, pid: Optional[int] = None) -> None:
        """Os diagramas da página `pid`, no `indice`. Os mesmos diagramas de antes (outro clique
        na mesma página, o F8, a aba) mantêm o que estava em edição; outros o guardam, e o
        tabuleiro alterado volta ao voltar à página (D-2), se o diagrama não mudou."""
        mesmos = self.aberto and pid == self.pid and _chaves(diagramas) == _chaves(self.diagramas)
        if not mesmos:
            self._guardar_os_alterados()
            self.tabuleiros = {}
        self.pid = pid
        self.diagramas = list(diagramas)
        self.linhas = list(linhas or [])
        self.atual = max(0, min(indice, len(self.diagramas) - 1))
        self.check_inteiro.setChecked(False)
        if self.diagramas:
            self.posicao.trocar(self.tabuleiro(), self.diagrama.orientacao)
        self._mostrar()
        if self.diagramas:
            self.diagrama_mostrado.emit(self.diagrama.caixa)

    def sincronizar(self, diagramas: List[DiagramaLido],
                    linhas: Optional[List[List[lances.Lance]]] = None) -> bool:
        """A página mudou por baixo (um desfazer, o lado pela legenda, a releitura, o texto
        corrigido). Com os mesmos diagramas no mesmo lugar, o editor passa a mostrar os de agora
        (o tabuleiro sem edição é refeito, e a validação usa `linhas`, se vierem); com outros,
        fecha. Devolve se continuou aberto."""
        if not self.aberto:
            return False
        if _chaves(diagramas) != _chaves(self.diagramas):
            self.fechar()
            return False
        for i, d in enumerate(diagramas):
            if d != self.diagramas[i] and not (i in self.tabuleiros
                                               and self.tabuleiros[i].pode_desfazer):
                self.tabuleiros.pop(i, None)
        self.diagramas = list(diagramas)
        if linhas is not None:
            self.linhas = list(linhas)
        self.posicao.trocar(self.tabuleiro(), self.diagrama.orientacao)
        self._mostrar()
        return True

    def fechar(self) -> None:
        """Sem diagramas (a página trocou): o que estava alterado fica guardado (D-2)."""
        self._guardar_os_alterados()
        self.diagramas, self.linhas, self.tabuleiros, self.atual = [], [], {}, 0
        self._mostrar()

    def _guardar_os_alterados(self) -> None:
        self._guardados.update(self._abertos_alterados())

    def _abertos_alterados(self) -> Dict[tuple, tuple]:
        return {(self.pid, tuple(self.diagramas[i].caixa)): (self.diagramas[i].fen, t)
                for i, t in self.tabuleiros.items()
                if t.pode_desfazer and i < len(self.diagramas)}

    def alterados(self) -> int:
        """Quantos diagramas têm casas alteradas e ainda não conferidas, guardados ou abertos."""
        abertos = sum(t.pode_desfazer for t in self.tabuleiros.values())
        return len(self._guardados) + abertos

    def por_conferir(self) -> dict:
        """O que está alterado e não conferido, e os números informados, como vai ao disco.
        Vazio, se não há nada."""
        todos = {**self._guardados, **self._abertos_alterados()}
        tabuleiros = [{"pid": pid, "caixa": [int(v) for v in caixa], "fen": fen,
                       **(t if isinstance(t, dict) else tabuleiros_em_edicao.registro(t))}
                      for (pid, caixa), (fen, t) in todos.items()]
        numeros = [{"pid": pid, "caixa": [int(v) for v in caixa], "numero": n}
                   for (pid, caixa), n in self._numeros.items()]
        return {"tabuleiros": tabuleiros, "numeros": numeros} if tabuleiros or numeros else {}

    def retomar(self, dados: dict) -> None:
        """O `por_conferir` de outra sessão: cada tabuleiro volta ao abrir o diagrama dele."""
        for t in dados["tabuleiros"]:
            campos = {"casas": dict(t["casas"]), **{k: t[k] for k in ("lado", "roque") if k in t}}
            self._guardados[(t["pid"], tuple(t["caixa"]))] = (t["fen"], campos)
        for n in dados["numeros"]:
            self._numeros[(n["pid"], tuple(n["caixa"]))] = n["numero"]

    def esquecer(self) -> None:
        """O projeto fechou: as edições guardadas eram dele."""
        self._guardados.clear()
        self._numeros.clear()
        self.tabuleiros = {}

    def tabuleiro(self, indice: Optional[int] = None) -> TabuleiroEdicao:
        indice = self.atual if indice is None else indice
        if indice not in self.tabuleiros:
            self.tabuleiros[indice] = (self._guardado(self.diagramas[indice])
                                       or self.diagramas[indice].edicao())
        return self.tabuleiros[indice]

    def _guardado(self, diagrama: DiagramaLido) -> Optional[TabuleiroEdicao]:
        """O tabuleiro guardado deste diagrama, se a leitura dele não mudou desde então; se
        mudou, a edição é descartada, e o editor avisa."""
        fen_base, tabuleiro = self._guardados.pop((self.pid, tuple(diagrama.caixa)), (None, None))
        if tabuleiro is None:
            return None
        # O número do lance não conta: ele muda com o texto, e a posição continua a mesma.
        if fen_base.rsplit(" ", 1)[0] != diagrama.fen.rsplit(" ", 1)[0]:
            self.edicao_descartada.emit()
            return None
        if isinstance(tabuleiro, dict):
            return tabuleiros_em_edicao.refazer(diagrama.edicao(), tabuleiro)
        return tabuleiro

    @property
    def diagrama(self) -> DiagramaLido:
        return self.diagramas[self.atual]

    def _montar(self) -> None:
        self.cabecalho = QLabel()
        self.cabecalho.setWordWrap(True)
        fonte = self.cabecalho.font()
        fonte.setBold(True)
        self.cabecalho.setFont(fonte)

        self.posicao = TabuleiroConferivel(TabuleiroEdicao.de_fen("8/8/8/8/8/8/8/8"))
        self.posicao.setToolTip("A posição lida; o impresso está na Imagem. Clique numa casa "
                                "e digite a peça.")
        self.posicao.mudou.connect(self._mostrar)

        self.fen = QLineEdit()
        self.fen.setReadOnly(True)
        self.fen.setFont(QFont("Consolas", 9))
        self.fen.setAccessibleName("FEN do diagrama")
        self.fen.setMinimumWidth(80)
        copiar = QToolButton()
        copiar.setText("FEN")
        copiar.setToolTip("Copiar o FEN")
        copiar.clicked.connect(lambda: QApplication.clipboard().setText(self.fen.text()))
        copiar_pgn = QToolButton()
        copiar_pgn.setText("PGN")
        copiar_pgn.setToolTip("Copiar o PGN: a posição e os lances do texto que passaram na "
                              "validação")
        copiar_pgn.clicked.connect(lambda: QApplication.clipboard().setText(self.pgn()))
        linha_fen = QHBoxLayout()
        linha_fen.addWidget(self.fen, 1)
        linha_fen.addWidget(copiar)
        linha_fen.addWidget(copiar_pgn)

        self.avisos = QLabel()
        self.avisos.setWordWrap(True)
        self.avisos.setTextFormat(Qt.TextFormat.PlainText)
        self.avisos.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)

        self.pelos_lances = JuizoDosLances()
        self.pelos_lances.aceita.connect(self._aceitar_dos_lances)

        self.btn_anterior = QToolButton()
        self.btn_anterior.setText("◀")
        teclado.texto_vivo(self.btn_anterior, "setToolTip",
                           "O diagrama anterior do livro ({diagrama_anterior})")
        self.btn_anterior.setAccessibleName("Diagrama anterior")
        self.btn_anterior.clicked.connect(lambda: self.ir(-1))
        self.btn_seguinte = QToolButton()
        self.btn_seguinte.setText("▶")
        teclado.texto_vivo(self.btn_seguinte, "setToolTip",
                           "O diagrama seguinte do livro ({diagrama_seguinte})")
        self.btn_seguinte.setAccessibleName("Diagrama seguinte")
        self.btn_seguinte.clicked.connect(lambda: self.ir(+1))
        self.btn_desfazer = QToolButton()
        self.btn_desfazer.setText("↶")              # curtos: o Inspetor de 1366 tem 296 px
        self.btn_desfazer.setFont(QFont("Segoe UI Symbol", 13))   # legíveis (eram ~6 px)
        self.btn_desfazer.setToolTip("Desfazer a última casa (Ctrl+Z com o foco no editor)")
        self.btn_desfazer.setAccessibleName("Desfazer")
        self.btn_desfazer.clicked.connect(self.desfazer)
        self.btn_refazer = QToolButton()
        self.btn_refazer.setText("↷")
        self.btn_refazer.setFont(QFont("Segoe UI Symbol", 13))
        self.btn_refazer.setToolTip("Refazer a casa desfeita")
        self.btn_refazer.setAccessibleName("Refazer")
        self.btn_refazer.clicked.connect(self.refazer)
        self.btn_conferido = QPushButton("Conferido")
        teclado.texto_vivo(self.btn_conferido, "setToolTip",
                           "Grava o diagrama e vai ao próximo por conferir ({conferir_diagrama})")
        self.btn_conferido.clicked.connect(self.confirmar)
        teclado.quando_mudar(self._mostrar)     # o cabeçalho vazio cita o F8 do perfil
        navegar = QHBoxLayout()
        for botao in (self.btn_anterior, self.btn_seguinte, self.btn_desfazer, self.btn_refazer):
            navegar.addWidget(botao)
        navegar.addWidget(self.btn_conferido, 1)

        corpo = QVBoxLayout(self)
        corpo.setContentsMargins(0, 0, 0, 0)
        corpo.addWidget(self.cabecalho)
        corpo.addWidget(self.posicao, 0, Qt.AlignmentFlag.AlignHCenter)
        corpo.addLayout(navegar)
        controles = self._montar_controles()
        # O lado logo depois de conferir: em 1366 ele ficava abaixo da dobra, e quem conferia
        # depressa gravava "assumido" sem vê-lo.
        corpo.addWidget(self.pelos_lances)
        corpo.addWidget(self.grupo_do_lado)
        corpo.addLayout(linha_fen)
        corpo.addWidget(self.avisos)
        corpo.addWidget(controles)
        corpo.addStretch(1)

    def _montar_controles(self) -> QWidget:
        painel = QWidget()
        caixa = QVBoxLayout(painel)
        caixa.setContentsMargins(0, 0, 0, 0)

        paleta = QGroupBox("Pintar com")
        grade = QGridLayout(paleta)
        grade.setSpacing(2)
        self.botoes_paleta: Dict[str, QToolButton] = {}
        for coluna, simbolo in enumerate("KQRBNP"):
            for linha, s in enumerate((simbolo, simbolo.lower())):
                botao = QToolButton()
                botao.setText(GLIFOS[s])
                botao.setFont(QFont("Segoe UI Symbol", 13))
                botao.setCheckable(True)
                cor = "branco" if s.isupper() else "preto"
                botao.setToolTip(f"{NOMES[simbolo].capitalize()} {cor} (tecla {s})")
                botao.setAccessibleName(f"{NOMES[simbolo]} {cor}")
                botao.clicked.connect(lambda _=False, s=s: self._escolher(s))
                grade.addWidget(botao, linha, coluna)
                self.botoes_paleta[s] = botao
        self.btn_vazia = QToolButton()
        self.btn_vazia.setText("vazia")
        self.btn_vazia.setCheckable(True)
        self.btn_vazia.setToolTip("Clique esvazia a casa (Delete faz o mesmo)")
        self.btn_vazia.clicked.connect(lambda: self._escolher(""))
        grade.addWidget(self.btn_vazia, 2, 0, 1, 6)
        caixa.addWidget(paleta)

        lado = QGroupBox("Lado a jogar")
        coluna_lado = QVBoxLayout(lado)
        linha_lado = QHBoxLayout()
        self.grupo_lado = QButtonGroup(self)
        self.radio_brancas = QRadioButton("Brancas")
        self.radio_pretas = QRadioButton("Pretas")
        for valor, radio in (("w", self.radio_brancas), ("b", self.radio_pretas)):
            self.grupo_lado.addButton(radio)
            radio.setAccessibleName(f"{radio.text()} jogam")
            radio.clicked.connect(lambda _=False, v=valor: self._mudar_lado(v))
            linha_lado.addWidget(radio)
        linha_lado.addStretch(1)
        coluna_lado.addLayout(linha_lado)
        self.origem_do_lado = QLabel()
        self.origem_do_lado.setWordWrap(True)
        coluna_lado.addWidget(self.origem_do_lado)
        # O número do lance vai ao FEN (o último campo) e ao PGN; começa pelo do texto.
        linha_numero = QHBoxLayout()
        self.numero_do_lance = QSpinBox()
        self.numero_do_lance.setRange(1, 999)
        self.numero_do_lance.setAccessibleName("Número do lance no FEN")
        self.numero_do_lance.setToolTip("O número do lance da posição: vai ao FEN e ao PGN. "
                                        "Começa pelo do primeiro lance do texto depois do "
                                        "diagrama; sem ele, 1.")
        self.numero_do_lance.valueChanged.connect(self._mudar_numero)
        rotulo_numero = QLabel("Lance nº")
        rotulo_numero.setBuddy(self.numero_do_lance)
        self.origem_do_numero = QLabel()
        estilo.papel(self.origem_do_numero, "dica")
        linha_numero.addWidget(rotulo_numero)
        linha_numero.addWidget(self.numero_do_lance)
        linha_numero.addWidget(self.origem_do_numero, 1)
        coluna_lado.addLayout(linha_numero)
        self.grupo_do_lado = lado

        roque = QGroupBox("Roque")
        grade_roque = QGridLayout(roque)
        self.checks_roque: Dict[str, QCheckBox] = {}
        for n, (letra, texto) in enumerate((("K", "O-O ♔"), ("Q", "O-O-O ♔"),
                                            ("k", "O-O ♚"), ("q", "O-O-O ♚"))):
            check = QCheckBox(texto)
            check.clicked.connect(lambda _=False, letra=letra: self._mudar_roque(letra))
            grade_roque.addWidget(check, n // 2, n % 2)
            self.checks_roque[letra] = check
        self.roque_inferido = QLabel()
        self.roque_inferido.setWordWrap(True)
        self.btn_roque_inferido = QPushButton("Usar o inferido")
        self.btn_roque_inferido.setToolTip("Marca o roque que rei e torre nas casas iniciais "
                                           "sugerem. Sem isto, o FEN sai sem roque.")
        self.btn_roque_inferido.clicked.connect(self._usar_roque_inferido)
        grade_roque.addWidget(self.roque_inferido, 2, 0, 1, 2)
        grade_roque.addWidget(self.btn_roque_inferido, 3, 0, 1, 2)
        caixa.addWidget(roque)

        # Curto: no Inspetor de 1366 (296 px) o texto longo de antes cortava o editor.
        self.check_inteiro = QCheckBox("Conferi as 64: todas viram amostra")
        self.check_inteiro.setToolTip(
            "Sem isto, só as casas corrigidas viram amostra. As amostras ficam na pasta "
            "do projeto (diagramas/), nunca na base global do PyBoxEditor.")
        caixa.addWidget(self.check_inteiro)
        return painel

    # ------------------------------------------------------------------
    def _escolher(self, simbolo: str) -> None:
        self.posicao.pincel = None if self.posicao.pincel == simbolo else simbolo
        self._mostrar()
        self.posicao.setFocus()

    def _mudar_lado(self, lado: str) -> None:
        if self.aberto:
            afirmar_lado(self.tabuleiro(), lado)
        self._mostrar()

    def definir_lado(self, lado: str) -> None:
        """Ctrl+W e Ctrl+B: o lado a jogar, sem passar pelos rádios (X-3)."""
        self._mudar_lado(lado)

    def juizos_mudaram(self) -> None:
        """Chegou o que os lances dizem dos diagramas da página (`juizos_mudaram`)."""
        if self.aberto:
            self._mostrar()

    def _aceitar_dos_lances(self, oferta) -> None:
        """As peças ou o lado que os lances dizem entram no tabuleiro, por conferir; o tabuleiro
        virado gira na página."""
        if oferta.girar:
            self.tabuleiros.pop(self.atual, None)
            self.girar(self.diagrama.caixa)
            return
        for troca in oferta.trocas:
            self.tabuleiro().colocar(troca.casa // 8, troca.casa % 8, None if troca.dita == VAZIA else troca.dita)
        if oferta.lado:
            afirmar_lado(self.tabuleiro(), oferta.lado)
        self._mostrar()

    def _mudar_numero(self, numero: int) -> None:
        """O número do lance escolhido no campo; o igual ao do texto volta a segui-lo."""
        if not self.aberto or self.numero_do_lance.signalsBlocked():
            return
        # None: seguir o texto, mesmo que o diagrama tenha um número gravado.
        self._numeros[self._chave()] = None if numero == (self.numero_do_texto() or 1) else numero
        self._mostrar()

    def _chave(self) -> tuple:
        return (self.pid, tuple(self.diagrama.caixa))

    def numero_do_texto(self) -> Optional[int]:
        """O número do primeiro lance do texto depois do diagrama, se ele tem número."""
        linha = self.linhas[self.atual] if self.atual < len(self.linhas) else []
        return linha[0].numero if linha else None

    def numero_informado(self) -> Optional[int]:
        """O número do lance que você informou: o do campo ainda sem gravar, ou o gravado no
        diagrama; `None` segue o do texto."""
        if not self.aberto:
            return None
        chave = self._chave()
        return self._numeros[chave] if chave in self._numeros else self.diagrama.numero

    def numero(self) -> int:
        """O número do lance que vai ao FEN: o que você informou, ou o do texto, ou 1."""
        if not self.aberto:
            return 1
        return self.numero_informado() or self.numero_do_texto() or 1

    def fen_da_posicao(self) -> str:
        """O FEN do editor com o número do lance no último campo."""
        return com_numero(self.tabuleiro().fen(), self.numero())

    def _mudar_roque(self, letra: str) -> None:
        if self.aberto:
            self.tabuleiro().alternar_roque(letra)
        self._mostrar()

    def _usar_roque_inferido(self) -> None:
        if self.aberto:
            tabuleiro = self.tabuleiro()
            tabuleiro.definir_roque(lances.roque_inferido(tabuleiro.fen()))
        self._mostrar()

    @property
    def pode_desfazer(self) -> bool:
        return self.aberto and self.tabuleiro().pode_desfazer

    @property
    def pode_refazer(self) -> bool:
        return self.aberto and self.tabuleiro().pode_refazer

    def desfazer(self) -> None:
        if self.pode_desfazer and self.tabuleiro().desfazer():
            self._mostrar()

    def refazer(self) -> None:
        if self.pode_refazer and self.tabuleiro().refazer():
            self._mostrar()

    def ir(self, passo: int) -> None:
        """PgUp (−1) e PgDn (+1): o diagrama vizinho; na ponta da página, o do livro."""
        if not self.aberto:
            return
        alvo = self.atual + passo
        while 0 <= alvo < len(self.diagramas) and not self.diagramas[alvo].lido:
            alvo += passo                       # o não lido não tem posição a conferir
        if not 0 <= alvo < len(self.diagramas):
            self.fora_da_pagina.emit(passo)
            return
        self._ir_para(alvo)

    def _ir_para(self, indice: int) -> None:
        self.atual = indice
        self.posicao.trocar(self.tabuleiro(), self.diagrama.orientacao)
        self.check_inteiro.setChecked(False)
        self._mostrar()
        self.diagrama_mostrado.emit(self.diagrama.caixa)

    def confirmar(self) -> None:
        """Grava este diagrama como conferido e vai ao próximo por conferir."""
        if not self.aberto:
            return
        tabuleiro, tudo = self.tabuleiro(), self.check_inteiro.isChecked()
        numero = self.numero_informado()
        if self.aplicar is not None and not self.aplicar(self.diagrama.caixa, tabuleiro, tudo,
                                                         numero):
            return                              # não gravou: o aviso já foi
        self.conferido.emit(self.diagrama.caixa, tabuleiro, tudo)
        self._numeros.pop(self._chave(), None)      # gravado: agora vem do diagrama
        self.diagramas[self.atual] = self.diagrama.conferir(tabuleiro, numero=numero)
        self.tabuleiros[self.atual] = self.diagramas[self.atual].edicao()
        proximo = _proximo_por_conferir(self.diagramas, self.atual)
        if proximo is None:
            self._mostrar()
            self.terminou.emit()
            return
        self._ir_para(proximo)

    # ------------------------------------------------------------------
    def validacao(self) -> Optional[lances.Validacao]:
        """A validação pelos lances da posição como está agora no editor (§10)."""
        if not self.aberto:
            return None
        linha = self.linhas[self.atual] if self.atual < len(self.linhas) else []
        tabuleiro = self.tabuleiro()
        lado = tabuleiro.lado if tabuleiro.lado_origem != "convencao" else None
        return lances.validar(tabuleiro.fen(), linha, lado=lado, roque=tabuleiro.roque,
                              roque_informado=tabuleiro.roque_informado)

    def pgn(self) -> str:
        """O PGN da posição do editor e dos lances validados (`lances.pgn_do_diagrama`)."""
        if not self.aberto:
            return ""
        d = self.diagrama.conferir(self.tabuleiro(), conferido=self.diagrama.conferido,
                                   numero=self.numero_informado())
        return lances.pgn_do_diagrama(replace(d, validacao=self.validacao()))

    def _mostrar(self) -> None:
        aberto = self.aberto
        for w in (self.posicao, self.btn_conferido, self.btn_anterior, self.btn_seguinte,
                  self.check_inteiro, self.radio_brancas, self.radio_pretas,
                  self.numero_do_lance, self.btn_vazia, *self.botoes_paleta.values()):
            w.setEnabled(aberto)
        if not aberto:
            self._mostrar_sem_diagrama()
            return
        d, tabuleiro = self.diagrama, self.tabuleiro()
        partes = [f"Diagrama {self.atual + 1} de {len(self.diagramas)}", tabuleiro.resumo()]
        if d.conferido:
            partes.append("conferido")
        if tabuleiro.pode_desfazer:
            partes.append("alterado, sem gravar")
        if tabuleiro.lado_origem == "convencao" or not tabuleiro.lado_origem:
            partes.append("lado não dito")
        self.cabecalho.setText("  —  ".join(partes))
        self.fen.setText(self.fen_da_posicao())
        confirmado = self.pelos_lances.mostrar(d, tabuleiro)
        self.avisos.setText("\n".join(self.avisos_do_diagrama(confirmado)))
        self._mostrar_o_lado(d, tabuleiro)
        self._mostrar_o_numero()
        self._mostrar_o_roque(tabuleiro)
        for simbolo, botao in self.botoes_paleta.items():
            botao.setChecked(self.posicao.pincel == simbolo)
        self.btn_vazia.setChecked(self.posicao.pincel == "")
        self.btn_desfazer.setEnabled(tabuleiro.pode_desfazer)
        self.btn_refazer.setEnabled(tabuleiro.pode_refazer)
        self.posicao.update()

    def _mostrar_sem_diagrama(self) -> None:
        self.cabecalho.setText(teclado.com_teclas(
            "Nenhum diagrama em conferência. Clique num diagrama da Imagem ou use "
            "{proximo_diagrama}."))
        self.fen.clear()
        self.avisos.clear()
        self.pelos_lances.limpar()
        self.origem_do_lado.clear()
        self.origem_do_numero.clear()
        self.numero_do_lance.blockSignals(True)
        self.numero_do_lance.setValue(1)
        self.numero_do_lance.blockSignals(False)
        self.roque_inferido.clear()
        self.btn_roque_inferido.setEnabled(False)
        self.btn_desfazer.setEnabled(False)
        self.btn_refazer.setEnabled(False)
        for check in self.checks_roque.values():
            check.setChecked(False)
            check.setEnabled(False)

    def _mostrar_o_lado(self, d: DiagramaLido, tabuleiro: TabuleiroEdicao) -> None:
        """O grupo do lado a jogar e de onde ele veio, com o papel do aviso."""
        self.grupo_lado.setExclusive(False)
        self.radio_brancas.setChecked(tabuleiro.lado_origem != "convencao" and tabuleiro.lado == "w")
        self.radio_pretas.setChecked(tabuleiro.lado_origem != "convencao" and tabuleiro.lado == "b")
        self.grupo_lado.setExclusive(True)
        texto, papel = self._origem_do_lado(d, tabuleiro)
        self.origem_do_lado.setText(texto)
        estilo.papel(self.origem_do_lado, papel)

    def _origem_do_lado(self, d: DiagramaLido, tabuleiro: TabuleiroEdicao) -> Tuple[str, str]:
        """(o texto, o papel do estilo) da origem do lado a jogar."""
        if tabuleiro.lado_origem == "convencao":
            return ("A página não diz. Escolha: até lá o FEN sai com "
                    f"'w' marcado como assumido.{self._dica_da_vez()}", "erro")
        if tabuleiro.lado_origem == LADO_DA_LEGENDA:
            trecho = f": “{d.lado_trecho}”" if d.lado_trecho else ""
            return f"Da legenda da página{trecho}. Confira.", "aviso"
        if tabuleiro.lado_origem == lances.LADO_DOS_LANCES:
            trecho = f" ({d.lado_trecho})" if d.lado_trecho else ""
            return f"Pelo número do lance do texto{trecho}. Confira.", "aviso"
        return "Informado por você.", ""

    def _mostrar_o_numero(self) -> None:
        """O campo do número do lance e de onde ele veio."""
        self.numero_do_lance.blockSignals(True)
        self.numero_do_lance.setValue(self.numero())
        self.numero_do_lance.blockSignals(False)
        if self.numero_informado():
            self.origem_do_numero.setText("informado por você")
        elif self.numero_do_texto():
            self.origem_do_numero.setText("do texto")
        else:
            self.origem_do_numero.setText("o texto não diz")

    def _dica_da_vez(self) -> str:
        """Com quem os lances do texto começam, quando a página não diz o lado."""
        vez = (self.validacao().vez if self.validacao() is not None else "")
        return (f" O texto começa com {'as pretas' if vez == 'b' else 'as brancas'}."
                if vez else "")

    def _mostrar_o_roque(self, tabuleiro: TabuleiroEdicao) -> None:
        possiveis = tabuleiro.roques_possiveis()
        for letra, check in self.checks_roque.items():
            check.setChecked(letra in tabuleiro.roque)
            check.setEnabled(letra in possiveis)
        inferido = lances.roque_inferido(tabuleiro.fen())
        self.roque_inferido.setText(f"Inferido: {inferido} (rei e torre nas casas iniciais; "
                                    "não vai ao FEN sem você marcar)" if inferido
                                    else "Nenhum roque inferido.")
        self.btn_roque_inferido.setEnabled(bool(inferido) and inferido != tabuleiro.roque)

    def avisos_do_diagrama(self, confirmado: bool = False) -> List[str]:
        """O que a página deixou em aberto, o que o leitor desconfia, o que os lances do
        texto dizem e o que o FEN supõe. `confirmado`: a posição já é a dos lances de antes."""
        if not self.aberto:
            return []
        d, tabuleiro = self.diagrama, self.tabuleiro()
        # As 64 casas dos lances respondem pela orientação e pela dúvida da leitura.
        avisos = ([] if confirmado else _avisos_da_leitura(d)) + _avisos_dos_lances(self.validacao(), confirmado)
        avisos.extend(_avisos_do_core(tabuleiro))
        legenda = [texto for texto, da_cor in LEGENDA if any(da_cor(c) for c in tabuleiro.casas)]
        if legenda:
            avisos.append("   ".join(legenda))
        return avisos


#: A legenda das cores do tabuleiro, cada uma com as casas que a mostram.
LEGENDA = (("verde: corrigida por você", lambda c: c.corrigida),
           ("vermelho: trocada pela legalidade", lambda c: c.arbitrada and not c.corrigida),
           ("laranja: leitura duvidosa",
            lambda c: c.simbolo and not c.corrigida and c.confianca < CONFIANCA_BAIXA))


def _avisos_da_leitura(d: DiagramaLido) -> List[str]:
    """A orientação suposta e a desconfiança do leitor."""
    avisos = []
    if not d.orientacao_confirmada:
        avisos.append("Orientação não confirmada: não há coordenadas legíveis em volta do "
                      "tabuleiro, e a leitura supõe as brancas embaixo. Se o diagrama estiver "
                      "do lado das pretas, a posição sai girada 180°.")
    if d.motivo and not d.conferido:
        avisos.append(f"O leitor não confia nesta leitura: {d.motivo}. Confira casa a casa.")
    return avisos


def _avisos_dos_lances(validacao: Optional[lances.Validacao], confirmado: bool) -> List[str]:
    """O que os lances do texto dizem da posição."""
    if validacao is None:
        return []
    if validacao.confiavel:
        return [f"Confiável pelos lances: os {validacao.total} lance(s) do texto "
                "depois do diagrama são legais nesta posição."]
    return [f"{validacao.aviso[:1].upper()}{validacao.aviso[1:]} "
            f"({validacao.legais} de {validacao.total} lances passaram)."
            + (" A posição está certa: o lance é de outra linha, ou foi mal lido."
               if confirmado else "")]


def _avisos_do_core(tabuleiro: TabuleiroEdicao) -> List[str]:
    """Os avisos do TabuleiroEdicao (o que o FEN supõe)."""
    do_core = tabuleiro.avisos()
    if tabuleiro.lado_origem == lances.LADO_DOS_LANCES:
        # O core não conhece o lado dos lances e diz que o FEN "assume brancas": o FEN
        # está com o lado do número do lance, que o grupo do lado já mostra.
        do_core = [a for a in do_core if a != AVISO_CONVENCAO]
    return do_core


def com_numero(fen: str, numero: int) -> str:
    """O FEN com `numero` no campo do número do lance (o sexto); o FEN curto ganha os que
    faltam."""
    campos = fen.split()
    campos += ["w", "-", "-", "0", "1"][len(campos) - 1:]
    campos[5] = str(max(1, numero))
    return " ".join(campos)


def _proximo_por_conferir(diagramas: List[DiagramaLido], atual: int) -> Optional[int]:
    """O primeiro por conferir depois do atual, ou o primeiro de todos; None sem nenhum."""
    # Os por conferir que foram lidos: o não lido não tem posição a conferir.
    faltam = [i for i in range(len(diagramas)) if diagramas[i].lido and not diagramas[i].conferido]
    if not faltam:
        return None
    return next((i for i in faltam if i > atual), faltam[0])


def _chaves(diagramas) -> List[tuple]:
    """O lugar de cada diagrama: a mesma lista de caixas é a mesma página em edição."""
    return [tuple(d.caixa) for d in diagramas]
