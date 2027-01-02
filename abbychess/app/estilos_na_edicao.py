"""A janela "Estilos do livro" do modo editorial: a aparência de cada estilo de parágrafo, e os
estilos que o usuário cria (SPEC-modo-edicao-texto, §9).

Ela trabalha numa cópia dos estilos; o OK os troca no documento, num passo só do desfazer. O que
se muda vale no editor, na impressão e em todos os formatos (``estilos_editoriais``)."""
from __future__ import annotations

from typing import Any, Dict, Iterable, Mapping

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QTextCursor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFontComboBox, QFormLayout, QHBoxLayout, QInputDialog,
                               QLabel, QListWidget, QPushButton, QTextEdit, QVBoxLayout)

from abbychess import estilos_editoriais as es
from abbychess.app import editor_rico as er
from abbychess.app import estilo as tema
from abbychess.modelo_editorial import ESTILOS_INICIAIS, estilos_de_fabrica

ALINHAMENTOS = (("À esquerda", "left"), ("Centralizado", "center"), ("À direita", "right"),
                ("Justificado", "justify"))
#: chave -> (rótulo, mínimo, máximo, passo, casas, unidade)
NUMEROS = {
    "size": ("&Tamanho:", 4, 96, 0.5, 1, " pt"),
    "first_indent": ("&Recuo da primeira linha:", -100, 200, 1, 1, " pt"),
    "spacing": ("Espaço entre as &linhas:", 0.5, 4, 0.05, 2, ""),
    "space_before": ("Espaço an&tes:", 0, 200, 1, 1, " pt"),
    "space_after": ("Espaço &depois:", 0, 200, 1, 1, " pt"),
}
#: O que a célula da tabela não mostra.
SO_DE_PARAGRAFO = ("first_indent", "spacing", "space_before", "space_after")
AMOSTRA = "As brancas ficam melhor: depois de 12.Cf3 o bispo não tem uma boa casa, e a torre chega a e1."


def problema_do_nome(nome: str, existentes: Iterable[str]) -> str:
    """Por que o nome não serve para um estilo novo; vazio, quando serve."""
    if not nome:
        return "O estilo precisa de um nome."
    if nome.casefold() in {n.casefold() for n in existentes}:
        return f"Já existe um estilo chamado “{nome}”."
    if es.TITULO.fullmatch(nome):
        return "Os nomes “Título” com um número são os dos títulos do sumário."
    return ""


class DialogoDeEstilos(QDialog):
    def __init__(self, estilos: Mapping[str, Mapping[str, Any]], linhas: str, em_uso: Iterable[str] = (),
                 atual: str = es.CORPO, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Estilos do livro")
        self.estilos: Dict[str, Dict[str, Any]] = {nome: dict(d) for nome, d in estilos.items()}
        self.linhas, self.em_uso = linhas, frozenset(em_uso)
        self._mostrando = False
        self.lista = QListWidget()
        self.lista.addItems(list(self.estilos))
        self._criar_campos()
        self._montar()
        self.lista.currentTextChanged.connect(self._mostrar)
        self.escolher(atual if atual in self.estilos else es.CORPO)

    # ---------------------------------------------------------------- a janela

    def _criar_campos(self) -> None:
        self.fonte = QFontComboBox()
        self.fonte.currentFontChanged.connect(lambda f: self._mudar("font", f.family()))
        self.marcas = {"bold": QCheckBox("&Negrito"), "italic": QCheckBox("&Itálico")}
        for chave, caixa in self.marcas.items():
            caixa.toggled.connect(lambda ligada, c=chave: self._mudar(c, ligada))
        self.alinhamento = QComboBox()
        for rotulo, valor in ALINHAMENTOS:
            self.alinhamento.addItem(rotulo, valor)
        self.alinhamento.currentIndexChanged.connect(
            lambda _i: self._mudar("align", self.alinhamento.currentData()))
        self.numeros = {chave: self._caixa(chave) for chave in NUMEROS}
        self.cor = QPushButton()
        self.cor.clicked.connect(self._escolher_cor)
        self.cor_normal = QPushButton("Cor do texto")
        self.cor_normal.setToolTip("Voltar à cor normal do texto")
        self.cor_normal.clicked.connect(lambda: self._mudar("color", ""))
        self.amostra = QTextEdit()
        self.amostra.setReadOnly(True)
        self.amostra.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.amostra.setFixedHeight(130)
        self.amostra.setAccessibleName("Amostra do estilo")
        tema.papel_de_papel(self.amostra)

    def _caixa(self, chave: str) -> QDoubleSpinBox:
        _rotulo, minimo, maximo, passo, casas, unidade = NUMEROS[chave]
        caixa = QDoubleSpinBox()
        caixa.setRange(minimo, maximo)
        caixa.setDecimals(casas)
        caixa.setSingleStep(passo)
        caixa.setSuffix(unidade)
        caixa.valueChanged.connect(lambda valor: self._mudar(chave, valor))
        return caixa

    def _montar(self) -> None:
        self.novo = QPushButton("No&vo…")
        self.novo.setToolTip("Criar um estilo com a aparência do escolhido")
        self.novo.clicked.connect(self._perguntar_nome)
        self.apagar = QPushButton("&Apagar")
        self.apagar.clicked.connect(self.apagar_o_escolhido)
        self.restaurar = QPushButton("Restaurar o &original")
        self.restaurar.clicked.connect(self.restaurar_o_escolhido)
        esquerda = QVBoxLayout()
        esquerda.addWidget(self.lista, 1)
        for b in (self.novo, self.apagar, self.restaurar):
            b.setAutoDefault(False)
            esquerda.addWidget(b)
        forma = QFormLayout()
        forma.addRow("&Fonte:", self.fonte)
        forma.addRow(NUMEROS["size"][0], self.numeros["size"])
        forma.addRow("", self._em_linha(*self.marcas.values()))
        forma.addRow("Cor:", self._em_linha(self.cor, self.cor_normal))
        forma.addRow("Alin&hamento:", self.alinhamento)
        for chave in SO_DE_PARAGRAFO:
            forma.addRow(NUMEROS[chave][0], self.numeros[chave])
        onde = QLabel("Muda todos os parágrafos do estilo, no livro inteiro. O que você formatou "
                      "à mão num trecho continua como está.")
        onde.setWordWrap(True)
        tema.papel(onde, "dica")
        direita = QVBoxLayout()
        direita.addLayout(forma)
        direita.addWidget(self.amostra)
        direita.addWidget(onde)
        meio = QHBoxLayout()
        meio.addLayout(esquerda, 1)
        meio.addLayout(direita, 2)
        botoes = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        raiz = QVBoxLayout(self)
        raiz.addLayout(meio, 1)
        raiz.addWidget(botoes)

    @staticmethod
    def _em_linha(*widgets) -> QHBoxLayout:
        linha = QHBoxLayout()
        for w in widgets:
            linha.addWidget(w)
        linha.addStretch(1)
        return linha

    # ---------------------------------------------------------------- o estilo escolhido

    @property
    def nome(self) -> str:
        item = self.lista.currentItem()
        return item.text() if item is not None else es.CORPO

    def escolher(self, nome: str) -> None:
        self.lista.setCurrentRow(list(self.estilos).index(nome))

    def _mostrar(self, nome: str) -> None:
        if nome not in self.estilos:
            return
        d = es.completa(self.estilos[nome])
        self._mostrando = True
        self.fonte.setCurrentFont(QFont(d["font"]))
        for chave, caixa in self.marcas.items():
            caixa.setChecked(d[chave])
        for chave, caixa in self.numeros.items():
            caixa.setValue(d[chave])
            caixa.setEnabled(nome != es.TABELA or chave not in SO_DE_PARAGRAFO)
        self.alinhamento.setCurrentIndex(self.alinhamento.findData(d["align"]))
        self._mostrando = False
        self._atualizar()

    def _mudar(self, chave: str, valor) -> None:
        if not self._mostrando:
            self.estilos[self.nome][chave] = valor
            self._atualizar()

    def _atualizar(self) -> None:
        nome = self.nome
        d = es.completa(self.estilos[nome])
        self.cor.setText(d["color"] or "Normal")
        self.cor_normal.setEnabled(bool(d["color"]))
        inicial = nome in ESTILOS_INICIAIS
        self.apagar.setEnabled(not inicial and nome not in self.em_uso)
        self.apagar.setToolTip("Os estilos do programa não se apagam" if inicial else
                               "Há parágrafos com este estilo" if nome in self.em_uso else "")
        self.restaurar.setEnabled(inicial and bool(es.mudancas(nome, self.estilos[nome], self.linhas)))
        self._desenhar_amostra(nome)

    def _desenhar_amostra(self, nome: str) -> None:
        asp = er.aspecto(self.estilos, nome)
        self.amostra.clear()
        cursor = QTextCursor(self.amostra.document())
        cursor.setBlockFormat(er.formato_do_bloco(asp, {}, 1.0, "", nome))
        cursor.insertText(AMOSTRA, er.formato_base(asp, 1.0))

    def _escolher_cor(self) -> None:
        cor = QColorDialog.getColor(QColor(self.estilos[self.nome].get("color") or er.COR_PADRAO), self,
                                    f"Cor do estilo {self.nome}")
        if cor.isValid():
            self._mudar("color", cor.name())

    # ---------------------------------------------------------------- criar, apagar, restaurar

    def _perguntar_nome(self) -> None:
        aviso, nome = "", ""
        while True:
            nome, ok = QInputDialog.getText(self, "Novo estilo", f"{aviso}Nome do estilo:", text=nome)
            if not ok:
                return
            problema = self.criar(nome)
            if not problema:
                return
            aviso = problema + "\n"

    def criar(self, nome: str) -> str:
        """Cria o estilo com a aparência do escolhido; devolve por que não deu, ou vazio."""
        nome = " ".join(nome.split())
        problema = problema_do_nome(nome, self.estilos)
        if not problema:
            self.estilos[nome] = es.completa(self.estilos[self.nome])
            self.lista.addItem(nome)
            self.escolher(nome)
        return problema

    def apagar_o_escolhido(self) -> None:
        linha = self.lista.currentRow()
        del self.estilos[self.nome]
        self.lista.takeItem(linha)

    def restaurar_o_escolhido(self) -> None:
        self.estilos[self.nome] = estilos_de_fabrica(self.linhas)[self.nome]
        self._mostrar(self.nome)


def perguntar_estilos(area) -> None:
    documento = area.documento
    dialogo = DialogoDeEstilos(documento.styles, documento.linhas, documento.estilos_em_uso,
                               area.estilo.currentText(), area)
    if dialogo.exec() == QDialog.DialogCode.Accepted:
        area.configurar_estilos(dialogo.estilos)
