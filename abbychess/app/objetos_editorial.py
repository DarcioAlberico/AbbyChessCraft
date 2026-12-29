"""O diagrama ou a imagem do cursor, no modo editorial: a legenda, o texto alternativo, o
alinhamento e a largura (SPEC-modo-edicao-texto, M7).

O que se escolhe fica nas propriedades do elemento e vale no editor, na impressão e em todos os
formatos (``formatacao_editorial.apresentacao_das_props``)."""
from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QLineEdit)

from abbychess import formatacao_editorial as fe
from abbychess.app import editor_rico as er
from abbychess.modelo_editorial import ElementoEditorial

PT_POR_CM = 72 / 2.54
ALINHAMENTOS = (("Centro", ""), ("Esquerda", "left"), ("Direita", "right"))


class Objetos:
    def __init__(self, area):
        self.area = area

    def do_cursor(self) -> Optional[ElementoEditorial]:
        fmt = self.area.editor.textCursor().block().blockFormat()
        if not fmt.stringProperty(er.PROP_OBJETO):
            return None
        eid = fmt.stringProperty(er.PROP_ID)
        return next((e for e in self.area.documento.elements
                     if e.id == eid and e.tipo in er.TIPOS_OBJETO), None)

    def mudar(self, **props) -> bool:
        """As propriedades do objeto do cursor, num passo do desfazer; a vazia sai."""
        elemento = self.do_cursor()
        if elemento is None:
            self.area.estado.setText("O cursor não está num diagrama nem numa imagem")
            return False

        def aplicar():
            for chave, valor in props.items():
                if valor:
                    elemento.propriedades[chave] = valor
                else:
                    elemento.propriedades.pop(chave, None)
        self.area.mudar_modelo("Diagrama alterado" if elemento.tipo == "diagram" else "Imagem alterada",
                               aplicar)
        return True


class DialogoDoObjeto(QDialog):
    def __init__(self, elemento: ElementoEditorial, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Propriedades do diagrama" if elemento.tipo == "diagram"
                            else "Propriedades da imagem")
        props = elemento.propriedades
        self.legenda = QLineEdit(str(props.get("caption") or ""))
        self.alternativo = QLineEdit(fe.alternativo_das_props(props))
        self.alternativo.setPlaceholderText("Automático")
        self._alt_automatico = fe.alternativo_automatico(props) if elemento.tipo == "diagram" else ""
        self.alinhamento = QComboBox()
        for rotulo, chave in ALINHAMENTOS:
            self.alinhamento.addItem(rotulo, chave)
        self.alinhamento.setCurrentIndex(max(0, self.alinhamento.findData(props.get("alinhamento") or "")))
        self.largura = QDoubleSpinBox()
        self.largura.setRange(0, round(fe.LARGURA_MAXIMA_PT / PT_POR_CM, 1))
        self.largura.setDecimals(1)
        self.largura.setSingleStep(0.5)
        self.largura.setSuffix(" cm")
        self.largura.setSpecialValueText("Automática")
        self._largura_de_antes = fe.apresentacao_das_props(props).get("largura_pt", 0)
        self.largura.setValue(self._largura_de_antes / PT_POR_CM)
        self._cm_de_antes = self.largura.value()
        forma = QFormLayout(self)
        forma.addRow("&Legenda:", self.legenda)
        forma.addRow("&Texto alternativo:", self.alternativo)
        forma.addRow("&Alinhamento:", self.alinhamento)
        forma.addRow("Lar&gura:", self.largura)
        botoes = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        forma.addRow(botoes)
        self.setMinimumWidth(420)

    def valores(self) -> dict:
        cm = self.largura.value()
        largura = self._largura_de_antes if cm == self._cm_de_antes else round(cm * PT_POR_CM, 1)
        alt = self.alternativo.text().strip() or self._alt_automatico
        return {"caption": self.legenda.text().strip(), "alt": alt,
                "alinhamento": self.alinhamento.currentData(), "largura_pt": largura}


def perguntar_objeto(area) -> None:
    elemento = area.objetos.do_cursor()
    if elemento is None:
        return
    dialogo = DialogoDoObjeto(elemento, area)
    if dialogo.exec() == QDialog.DialogCode.Accepted:
        area.objetos.mudar(**dialogo.valores())
