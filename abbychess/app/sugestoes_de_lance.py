"""As opções para o lance que não se joga, abaixo do campo da fila Lances (plano dos lances,
etapa 3). A opção escolhida, com o mouse ou com a tecla, entra **no campo**: quem grava é o Enter."""

from __future__ import annotations

from typing import Callable, List, Optional, Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QGridLayout, QLabel, QPushButton, QWidget

from abbychess.app import teclado
from abbychess.app.painel_treino import FONTE_DE_SIMBOLOS
from abbychess.fila_de_lances import SugestaoNaLinha
from abbychess.sugestao_de_lances import OPCOES, Opcao

CORPO = 11


class OpcoesDoLance(QWidget):
    #: (a sugestão, o texto que está no campo, o que entra no lugar)
    escolhida = Signal(object, str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._fonte: Optional[Callable[[], Sequence[SugestaoNaLinha]]] = None
        self._sugestoes: List[SugestaoNaLinha] = []
        #: O texto de cada sugestão que está no campo: o lido, ou a opção escolhida.
        self._no_campo: List[str] = []
        self._grade = QGridLayout(self)
        self._grade.setContentsMargins(0, 0, 0, 0)
        self._grade.setSpacing(4)
        self.botoes: List[QPushButton] = []
        self.hide()

    def acompanhar(self, fonte: Callable[[], Sequence[SugestaoNaLinha]]) -> None:
        """As sugestões da linha aberta: as de agora e, a cada `refazer`, as que chegarem."""
        self._fonte = fonte
        self._mostrar(fonte())

    def refazer(self) -> None:
        """As sugestões mudaram: aparecem sem mexer no que já se digitou no campo."""
        if self._fonte is not None and self.parentWidget().isVisible():
            self._mostrar(self._fonte())

    def limpar(self) -> None:
        self._fonte = None
        self._mostrar(())

    def _mostrar(self, sugestoes: Sequence[SugestaoNaLinha]) -> None:
        while self._grade.count():
            widget = self._grade.takeAt(0).widget()
            widget.setParent(None)
            widget.deleteLater()
        self._sugestoes, self.botoes = list(sugestoes), []
        self._no_campo = [s.lido for s in sugestoes]
        for n, s in enumerate(sugestoes):
            tecla = "" if n else f" ({teclado.com_teclas('{sugestao_do_lance}')} põe no campo)"
            rotulo = QLabel(s.explicacao + tecla)
            rotulo.setWordWrap(True)
            self._grade.addWidget(rotulo, 2 * n, 0, 1, OPCOES)
            for k, opcao in enumerate(s.opcoes):
                botao = self._botao(s, opcao)
                botao.clicked.connect(lambda _=False, n=n, t=opcao.texto: self._por(n, t))
                self._grade.addWidget(botao, 2 * n + 1, k)
                self.botoes.append(botao)
        self.setVisible(bool(sugestoes))

    @staticmethod
    def _botao(sugestao: SugestaoNaLinha, opcao: Opcao) -> QPushButton:
        botao = QPushButton(opcao.texto)
        botao.setFont(QFont(FONTE_DE_SIMBOLOS, CORPO))
        botao.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        teclado.texto_vivo(botao, "setToolTip", f"Põe {opcao.texto} no campo "
                           f"({{sugestao_do_lance}}); {sugestao.continuacao(opcao)}{sugestao.do_motor(opcao)}")
        return botao

    def _por(self, n: int, texto: str) -> None:
        antes, self._no_campo[n] = self._no_campo[n], texto
        if antes != texto:
            self.escolhida.emit(self._sugestoes[n], antes, texto)

    def proxima(self) -> None:
        """A tecla: a primeira opção do primeiro lance ainda como lido; com todos trocados, a opção
        seguinte do último, e no fim dela o lido de volta."""
        if not self._sugestoes:
            return
        n = next((k for k, s in enumerate(self._sugestoes) if self._no_campo[k] == s.lido),
                 len(self._sugestoes) - 1)
        s = self._sugestoes[n]
        ciclo = [s.lido] + [o.texto for o in s.opcoes]
        self._por(n, ciclo[(ciclo.index(self._no_campo[n]) + 1) % len(ciclo)])
