"""As opções do livro: os limiares da leitura e da revisão, como ele escreve as peças, o
idioma da prosa (o dicionário da verificação de texto) e se a grafia é de antes do Acordo
de 1990 (o pedido do Gemma).

Ficam no `projeto.json` do livro, e não no aplicativo: um livro bem impresso
aguenta uma revisão mais frouxa, uma fotocópia gasta pede outra.
"""

from __future__ import annotations

from dataclasses import fields

from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QLineEdit, QStyle,
                               QLabel)

from abbychess.app.conferencia_na_janela import procurar_o_motor
from abbychess.idioma import IDIOMAS
from abbychess.projeto import Limiares

#: O rótulo e a dica de cada limiar, na ordem do diálogo.
ROTULOS = {
    "revisao": ("Revisar abaixo de", "Confiança abaixo da qual o box vai para a fila."),
    "livro": ("Padrão do livro aceito acima de", "Mais baixo aceita padrões mais distantes. "
              "A trava de altura continua valendo."),
    "rede": ("Rede global aceita acima de", "O NEURAL_THRESHOLD do PyBoxEditor."),
    "base": ("Base global aceita acima de", "O LEARNER_THRESHOLD_NEURAL do PyBoxEditor."),
    "conflito": ("Avisar conflito a menos de", "Ao ensinar, o Inspetor avisa quando o glifo "
                 "está mais perto que isto (a distância do k-NN / 2000) de amostras de outro "
                 "caractere."),
}


CHAVE_DO_REGISTRO = "registro_de_eventos"
#: Como o livro escreve as peças nos lances (§6.4): o valor e o rótulo.
NOTACOES = (("livro", "Como o livro (figurinas se ele tem)"), ("figurinas", "Figurinas (♘f3)"),
            ("letras", "Letras (Cf3)"))


def registro_ligado(config) -> bool:
    """O registro do tempo por página (PPL): ligado por padrão, só instantes e tipos."""
    return str(config.value(CHAVE_DO_REGISTRO, "sim")) != "nao"


class DialogoDeOpcoes(QDialog):
    def __init__(self, limiares: Limiares, parent=None, notacao: str = "livro",
                 idioma: str = "pt", letras: str = "", registro: bool = True,
                 ortografia_antiga: bool = False, gemma_depois_do_lote: bool = False,
                 motor: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Opções do livro")
        formulario = QFormLayout(self)
        formulario.addRow(QLabel("Limiares deste livro. Valem na hora, sem reconhecer de novo."))
        self.campos = {}
        for nome, (rotulo, dica) in ROTULOS.items():
            campo = QDoubleSpinBox()
            campo.setRange(0.0, 1.0)
            campo.setSingleStep(0.05)
            campo.setDecimals(2)
            campo.setValue(getattr(limiares, nome))
            campo.setToolTip(dica)
            formulario.addRow(rotulo, campo)
            self.campos[nome] = campo
        self.campo_notacao = QComboBox()
        for valor, rotulo in NOTACOES:
            self.campo_notacao.addItem(rotulo, valor)
        self.campo_notacao.setCurrentIndex(max(0, self.campo_notacao.findData(notacao)))
        self.campo_notacao.setToolTip("No modo figurinas, a letra da peça digitada num lance vira "
                                      "figurina ao confirmar a palavra no Documento.")
        formulario.addRow("Peças nos lances", self.campo_notacao)
        self.campo_letras = QLineEdit(letras)
        self.campo_letras.setMaxLength(5)
        self.campo_letras.setPlaceholderText("as do idioma")
        self.campo_letras.setToolTip("As 5 letras das peças, na ordem rei, dama, torre, bispo, "
                                     "cavalo: KQRBN num livro em português com notação inglesa.")
        formulario.addRow("Letras das peças", self.campo_letras)
        self.campo_idioma = QComboBox()
        for rotulo, codigo in IDIOMAS:
            self.campo_idioma.addItem(rotulo, codigo)
        self.campo_idioma.setCurrentIndex(max(0, self.campo_idioma.findData(idioma)))
        self.campo_idioma.setToolTip("O idioma da prosa: o dicionário da verificação de texto "
                                     "(F7) e as letras das peças nos lances.")
        formulario.addRow("Idioma do livro", self.campo_idioma)
        self.campo_ortografia = QCheckBox("Grafia de antes do Acordo de 1990 (idéia, tranqüilo)")
        self.campo_ortografia.setChecked(ortografia_antiga)
        self.campo_ortografia.setToolTip("O Gemma é avisado para não modernizar a grafia nem "
                                         "tirar acento ou trema. Mudar isto faz o Gemma ler as "
                                         "páginas de novo quando você perguntar.")
        formulario.addRow(self.campo_ortografia)
        self.campo_gemma = QCheckBox("O Gemma lê as páginas depois do lote")
        self.campo_gemma.setChecked(gemma_depois_do_lote)
        self.campo_gemma.setToolTip("Com o lote parado, o Gemma lê as páginas lidas que ainda "
                                    "não têm a opinião dele, uma por vez (cerca de 1 min por "
                                    "página). Um F5 ou um lote o pausam; o ✕ da barra o para.")
        formulario.addRow(self.campo_gemma)
        self.campo_registro = QCheckBox("Registrar o tempo por página")
        self.campo_registro.setChecked(registro)
        self.campo_registro.setToolTip("Só instantes e tipos de gesto, sem texto de livro, em "
                                       "%LOCALAPPDATA%\\AbbyChessCraft. Vale ao abrir o programa.")
        formulario.addRow(self.campo_registro)
        self.campo_motor = QLineEdit(motor)
        self.campo_motor.setPlaceholderText("nenhum")
        self.campo_motor.setToolTip("O programa do Stockfish neste computador, para todos os livros. Ele "
                                    "confere mates e avaliações, e desempata sugestões de lance. Vazio, "
                                    "desliga.")
        self.campo_motor.addAction(self._acao_do_motor(), QLineEdit.ActionPosition.TrailingPosition)
        formulario.addRow("Stockfish", self.campo_motor)
        botoes = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                  | QDialogButtonBox.StandardButton.Cancel)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        formulario.addRow(botoes)

    def _acao_do_motor(self) -> QAction:
        """O "…" no fim do campo, que abre a escolha do arquivo."""
        acao = QAction(self.style().standardIcon(QStyle.StandardPixmap.SP_DirOpenIcon),
                       "Escolher o Stockfish…", self)
        acao.triggered.connect(self._procurar_o_motor)
        return acao

    def _procurar_o_motor(self) -> None:
        caminho = procurar_o_motor(self, self.campo_motor.text())
        if caminho:
            self.campo_motor.setText(caminho)

    def notacao(self) -> str:
        return self.campo_notacao.currentData()

    def idioma(self) -> str:
        return self.campo_idioma.currentData()

    def ortografia_antiga(self) -> bool:
        return self.campo_ortografia.isChecked()

    def gemma_depois_do_lote(self) -> bool:
        return self.campo_gemma.isChecked()

    def letras(self) -> str:
        """As 5 letras em maiúsculas; o resto vale vazio (as do idioma)."""
        texto = self.campo_letras.text().strip().upper()
        return texto if len(texto) == 5 and len(set(texto)) == 5 and texto.isalpha() else ""

    def limiares(self) -> Limiares:
        return Limiares(**{c.name: round(self.campos[c.name].value(), 2)
                           for c in fields(Limiares)})
