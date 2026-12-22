"""O editor Área do Inspetor (SPEC §3.1): a função e o número da ordem da área escolhida e, na
legenda e no título do diagrama, o diagrama a que ela pertence. A letra e o botão direito
continuam valendo; aqui se vê o que a área é, se muda a ordem de uma só, sem o Ordenar, que pede
o clique em todas, e se corrige a ligação que a geometria errou."""

from __future__ import annotations

from typing import Optional, Sequence, Tuple

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QFormLayout, QLabel, QSpinBox, QVBoxLayout, QWidget

from abbychess import zonas as zn
from abbychess.app import estilo, teclado

#: As funções do editor, na ordem do menu da área.
FUNCOES = zn.FUNCOES


class EditorDeArea(QWidget):
    #: A função escolhida para a área mostrada.
    funcao_escolhida = Signal(str)
    #: O número novo da área mostrada na ordem de leitura.
    ordem_escolhida = Signal(int)
    #: O diagrama (`dN`) escolhido para a legenda ou o título do diagrama mostrado.
    diagrama_escolhido = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.vazio = QLabel()
        self.vazio.setWordWrap(True)
        estilo.papel(self.vazio, "dica")
        teclado.texto_vivo(self.vazio, "setText",
                           "Clique numa área, no editor de áreas ({modo_areas}).")
        self.campo = QComboBox()
        self.campo.setAccessibleName("Função da área")
        for funcao in FUNCOES:
            self.campo.addItem(zn.NOMES_DAS_FUNCOES[funcao], funcao)
        self.campo.activated.connect(lambda i: self.funcao_escolhida.emit(self.campo.itemData(i)))
        self.ordem = QSpinBox()
        self.ordem.setAccessibleName("Número da área na ordem de leitura")
        self.ordem.setKeyboardTracking(False)   # "12" digitado não passa pelo 1
        self.ordem.valueChanged.connect(self.ordem_escolhida)
        self.diagrama = QComboBox()
        self.diagrama.setAccessibleName("Diagrama a que a legenda pertence")
        self.diagrama.setPlaceholderText("nenhum: escolha um")
        self.diagrama.activated.connect(
            lambda i: self.diagrama_escolhido.emit(self.diagrama.itemData(i)))
        self.formulario = QWidget()
        campos = QFormLayout(self.formulario)
        campos.setContentsMargins(0, 0, 0, 0)
        campos.addRow("Função:", self.campo)
        campos.addRow("Ordem:", self.ordem)
        campos.addRow("Diagrama:", self.diagrama)
        self._campos = campos
        caixa = QVBoxLayout(self)
        caixa.setContentsMargins(4, 4, 4, 4)
        caixa.addWidget(self.vazio)
        caixa.addWidget(self.formulario)
        caixa.addStretch(1)
        caixa.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.mostrar(None, 0, "")

    def mostrar(self, numero: Optional[int], total: int, funcao: str,
                diagrama_id: Optional[str] = None,
                diagramas: Sequence[Tuple[str, str]] = ()) -> None:
        """A área de número `numero` entre `total`; `None`: nenhuma escolhida. `diagramas`
        ((id, nome) dos da página) e `diagrama_id` (o ligado) valem na legenda e no título do
        diagrama: só nelas a linha Diagrama aparece."""
        self._mostrar_o_diagrama(funcao in zn.FUNCOES_DO_DIAGRAMA and numero is not None,
                                 diagrama_id, diagramas)
        vazio = numero is None
        self.vazio.setHidden(not vazio)
        self.formulario.setHidden(vazio)
        if vazio:
            return
        indice = self.campo.findData(funcao)
        self.campo.setCurrentIndex(indice)      # -1, a função fora da lista: nada marcado
        self.ordem.blockSignals(True)
        self.ordem.setRange(1, max(1, total))
        self.ordem.setValue(numero)
        self.ordem.blockSignals(False)

    def _mostrar_o_diagrama(self, ligada: bool, diagrama_id: Optional[str],
                            diagramas: Sequence[Tuple[str, str]]) -> None:
        self._campos.setRowVisible(self.diagrama, ligada and bool(diagramas))
        self.diagrama.clear()
        for id_, nome in diagramas:
            self.diagrama.addItem(nome, id_)
        self.diagrama.setCurrentIndex(self.diagrama.findData(diagrama_id))   # -1: nenhum
