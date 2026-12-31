"""A faixa do programa atualizado com a janela aberta (`abbychess.codigo_em_disco`): acima da
página, até o programa ser reaberto, ela pede para salvar e reabrir antes de um comando falhar.

Só a entrada do programa a põe (`vigiar`): a janela dos testes e das medidas não a tem.
"""

from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel

from abbychess import codigo_em_disco
from abbychess.app import estilo

#: De quanto em quanto tempo o código no disco é conferido, em ms (uma volta leva ~60 ms).
INTERVALO_MS = 15000


class FaixaDeAtualizacao(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("O programa foi atualizado")
        self.texto = QLabel(codigo_em_disco.AVISO)
        self.texto.setWordWrap(True)
        estilo.papel(self.texto, "aviso")
        caixa = QHBoxLayout(self)
        caixa.setContentsMargins(6, 2, 6, 2)
        caixa.addWidget(self.texto, 1)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.relogio = QTimer(self)
        self.relogio.setInterval(INTERVALO_MS)
        self.relogio.timeout.connect(self.conferir)
        self.hide()

    def conferir(self) -> None:
        if codigo_em_disco.mudou():
            self.relogio.stop()         # só reabrir resolve: não há mais o que conferir
            self.show()


def vigiar(janela) -> FaixaDeAtualizacao:
    """Põe a faixa no alto do centro da janela e começa a conferir."""
    faixa = FaixaDeAtualizacao()
    janela.centralWidget().layout().insertWidget(0, faixa)
    faixa.relogio.start()
    return faixa
