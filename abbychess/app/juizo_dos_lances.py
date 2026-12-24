"""O que os lances do texto dizem do diagrama, no editor Diagrama (plano dos lances, etapa 4): a
confirmação, ou o conserto com um botão. O botão mexe só no tabuleiro do editor: quem grava é o
Conferido."""

from __future__ import annotations

from typing import Callable, Dict, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from abbychess import diagrama_pelos_lances as dp
from abbychess.app import estilo, teclado
from abbychess.app.painel_treino import FONTE_DE_SIMBOLOS

CORPO = 11


class JuizoDosLances(QWidget):
    #: A `diagrama_pelos_lances.Oferta` aceita.
    aceita = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        #: Os juízos da página aberta, pela caixa do diagrama (`JuizosNaPagina.agora`).
        self.fonte: Callable[[], Dict[tuple, dp.Juizo]] = dict
        self.oferta: Optional[dp.Oferta] = None
        self.rotulo = QLabel()
        self.rotulo.setWordWrap(True)
        self.rotulo.setTextFormat(Qt.TextFormat.PlainText)
        self.botao = QPushButton()
        self.botao.setFont(QFont(FONTE_DE_SIMBOLOS, CORPO))
        teclado.texto_vivo(self.botao, "setToolTip", "Muda o tabuleiro do editor, sem gravar: "
                           "quem grava é o Conferido ({aceitar_dos_lances})")
        self.botao.setAccessibleName("Aceitar o que os lances dizem")
        self.botao.clicked.connect(self.aceitar)
        corpo = QVBoxLayout(self)
        corpo.setContentsMargins(0, 0, 0, 0)
        corpo.addWidget(self.rotulo)
        corpo.addWidget(self.botao)
        self.hide()

    def mostrar(self, diagrama, tabuleiro) -> bool:
        """A oferta do diagrama como está no editor. Devolve se os lances confirmam a posição."""
        juizo = self.fonte().get(tuple(diagrama.caixa))
        self.oferta = None if juizo is None else dp.oferta(
            juizo, diagrama.fen, tabuleiro.fen(), tabuleiro.lado, tabuleiro.lado_origem)
        self.setVisible(self.oferta is not None)
        if self.oferta is None:
            return False
        self.rotulo.setText(self.oferta.texto)
        estilo.papel(self.rotulo, "aviso" if self.oferta.rotulo or self.oferta.aviso else "")
        self.botao.setText(self.oferta.rotulo)
        self.botao.setAccessibleName(self.oferta.rotulo or "Aceitar o que os lances dizem")
        self.botao.setVisible(bool(self.oferta.rotulo))
        return self.oferta.confirma

    def limpar(self) -> None:
        self.oferta = None
        self.hide()

    def aceitar(self) -> None:
        if self.oferta is not None and self.oferta.rotulo:
            self.aceita.emit(self.oferta)
