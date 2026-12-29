"""O painel da verificação de texto: a palavra desconhecida, o recorte dela e o que fazer.

É a verificação do FineReader com o léxico do core, que sinaliza e nunca
corrige (ver `abbychess.verificacao`):

- **Enter** grava o texto do campo nos glifos da palavra, uma letra por glifo;
  só os que mudaram viram manuais. **Ctrl+Enter** faz o mesmo e ainda ensina
  cada glifo mudado como padrão deste livro.
- **Alt+↓** pula a palavra; **Alt+↑** volta (a fila no modo "palavras desconhecidas", F7).
- **Ctrl+Shift+I** ignora a palavra em toda a página nesta sessão.
- **Ctrl+Shift+D** põe a palavra no dicionário do livro (`lexico.txt`).
- O clique num glifo do recorte o abre no painel de treino, para dividir,
  juntar ou ajustar quando a palavra tem glifos de mais ou de menos.

Os atalhos são ações da janela (`app/teclado.py`); o painel oferece os comandos (`pedir_*`).
"""

from __future__ import annotations

from typing import List, Optional, Sequence

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QPainter, QPen
from PySide6.QtWidgets import (QGridLayout, QLabel, QLineEdit, QPushButton, QSizePolicy,
                               QVBoxLayout, QWidget)

from core.box_model import BoxEntry

from abbychess import verificacao as vf
from abbychess.app import teclado, vazios
from abbychess.app.imagens import pixmap_de_cinza
from abbychess.app.painel_treino import FONTE_DE_SIMBOLOS
from abbychess.app.sugestoes_de_lance import OpcoesDoLance
from abbychess.app import estilo
from abbychess.fila_de_lances import SugestaoNaLinha, trocar_na_linha

#: Altura do recorte da palavra no painel, em pixels de tela.
ALTURA_DO_RECORTE = 110
#: O corpo do campo: a palavra, e a linha da fila Lances, que é mais longa.
CORPO_DA_PALAVRA, CORPO_DA_LINHA = 18, 11


class _Campo(QLineEdit):
    """A palavra. Enter corrige e Ctrl+Enter corrige e ensina: as ações da janela ligadas em
    `teclas`, que o campo dispara (o Enter seria dele)."""

    def __init__(self):
        super().__init__()
        self.teclas = teclado.AcoesDaTecla()

    def event(self, evento):
        if self.teclas.sobrepor(evento):
            return True
        return super().event(evento)

    def keyPressEvent(self, evento):
        if self.teclas.disparar(evento):
            return
        super().keyPressEvent(evento)


class _Recorte(QLabel):
    """O recorte ampliado da palavra; o clique diz em que glifo caiu."""

    clicado = Signal(float, float)

    def mousePressEvent(self, evento):
        pixmap = self.pixmap()
        if (evento.button() == Qt.MouseButton.LeftButton and pixmap is not None
                and not pixmap.isNull()):
            esquerda = (self.width() - pixmap.width()) / 2
            topo = (self.height() - pixmap.height()) / 2
            self.clicado.emit(evento.position().x() - esquerda, evento.position().y() - topo)
        super().mousePressEvent(evento)


class PainelDeVerificacao(QWidget):
    corrigir = Signal(str)
    ensinar = Signal(str)
    pular = Signal()
    anterior = Signal()
    ignorar_todas = Signal()
    adicionar = Signal()
    #: Pedir a segunda opinião do Gemma para a página (`gemma.py`).
    perguntar_ao_gemma = Signal()
    #: O índice do box (na página) do glifo clicado no recorte.
    glifo_escolhido = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._glifos: List[tuple] = []  # (índice do box, x1, x2) no recorte ampliado
        self._ativo = False

        self.posicao = QLabel("")
        self.posicao.setWordWrap(True)
        self.recorte = _Recorte()
        self.recorte.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.recorte.setMinimumSize(1, ALTURA_DO_RECORTE + 20)   # o pixmap não alarga o painel
        self.recorte.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.recorte.setStyleSheet(f"background: {estilo.PAPEL.name()}; "    # papel
                                   f"border: 1px solid {estilo.BORDA_DO_PAPEL.name()};")
        self.recorte.setToolTip("Clique num glifo para abri-lo no Glifo.")
        self.recorte.clicado.connect(self._clicar)

        self.lido = QLabel("")
        self.lido.setFont(QFont(FONTE_DE_SIMBOLOS, 16))
        self.campo = _Campo()
        self.campo.setFont(QFont(FONTE_DE_SIMBOLOS, CORPO_DA_PALAVRA))

        #: O que cabe no lugar do lance que não se joga (a fila Lances).
        self.opcoes = OpcoesDoLance()
        self.opcoes.escolhida.connect(self._por_a_opcao)

        # Em grade de duas colunas, com o rótulo curto e a tecla na dica: cabe no Inspetor de
        # 296 px (§3.1). Os botões não pegam o foco pelo Tab: o teclado é o do campo.
        self.botao_corrigir = self._botao("Corrigir",
                                          "Grava o texto nos glifos ({corrigir_palavra})",
                                          self.pedir_corrigir)
        self.botao_ensinar = self._botao("Corrigir e ensinar",
                                         "Grava e ensina os glifos mudados "
                                         "({corrigir_e_ensinar_palavra})", self.pedir_ensinar)
        self.botao_anterior = self._botao("◀ Anterior", "A palavra anterior ({anterior_da_fila})",
                                          self.anterior.emit)
        self.botao_pular = self._botao("Pular ▶", "A próxima palavra, sem mudar esta "
                                       "({proximo_da_fila})", self.pular.emit)
        self.botao_todas = self._botao("Ignorar a palavra",
                                       "Ignora a palavra em toda a página, nesta sessão "
                                       "({ignorar_palavra})", self.ignorar_todas.emit)
        self.botao_adicionar = self._botao("Ao dicionário",
                                           "Põe a palavra no dicionário do livro, lexico.txt "
                                           "({adicionar_ao_lexico})", self.adicionar.emit)
        grade = QGridLayout()
        grade.setSpacing(4)
        for n, botao in enumerate((self.botao_corrigir, self.botao_ensinar, self.botao_anterior,
                                   self.botao_pular, self.botao_todas, self.botao_adicionar)):
            grade.addWidget(botao, n // 2, n % 2)
        # Fora do `habilitar`: vale também na página sem nenhuma palavra marcada, onde o
        # Gemma pode achar a palavra certa no lugar errado ("am" por "and").
        self.botao_gemma = self._botao("Perguntar ao Gemma",
                                       "O Gemma 4 relê a prosa da página e marca onde discorda; "
                                       "não troca nada. Roda no Ollama, na CPU: leva minutos",
                                       self.perguntar_ao_gemma.emit)
        grade.addWidget(self.botao_gemma, 3, 0, 1, 2)

        dica = QLabel("O léxico só aponta: nada é trocado sem você. Notação (Bxf6, exd5) "
                      "nunca aparece aqui. Um espaço separa a palavra em duas; com letras de "
                      "mais ou de menos, clique no glifo e divida ou junte no Glifo.")
        dica.setWordWrap(True)
        estilo.papel(dica, "dica")

        caixa = QVBoxLayout(self)
        caixa.setContentsMargins(4, 4, 4, 4)
        caixa.addWidget(self.posicao)
        caixa.addWidget(self.recorte)
        caixa.addWidget(self.lido)
        caixa.addWidget(self.campo)
        caixa.addWidget(self.opcoes)
        caixa.addLayout(grade)
        caixa.addWidget(dica)
        caixa.addStretch(1)

        self.limpar(vazios.escolha_a_fila_de_palavras())

    @staticmethod
    def _botao(texto: str, dica: str, funcao) -> QPushButton:
        """`dica` cita teclas por `{id}`: segue o perfil e as trocas (`teclado.texto_vivo`)."""
        botao = QPushButton(texto)
        teclado.texto_vivo(botao, "setToolTip", dica)
        botao.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        botao.clicked.connect(funcao)
        return botao

    def pedir_ignorar_todas(self) -> None:
        if self._ativo:
            self.ignorar_todas.emit()

    def pedir_adicionar(self) -> None:
        if self._ativo:
            self.adicionar.emit()

    # ------------------------------------------------------------------
    def mostrar(self, pagina: np.ndarray, boxes: Sequence[BoxEntry], palavra: vf.Desconhecida,
                posicao: int, total: int) -> None:
        """Mostra a palavra com os glifos contornados e põe o texto lido no campo."""
        self._ativo = True
        self.opcoes.limpar()
        de_lance = palavra.motivo == "lance"
        self.posicao.setText(f"{'Linha' if de_lance else 'Palavra'} {posicao + 1} de {total} — "
                             f"{palavra.explicacao}")
        recorte, (ox, oy) = vf.recorte_da_palavra(pagina, boxes, palavra.indices)
        pixmap = pixmap_de_cinza(recorte)
        fator = ALTURA_DO_RECORTE / max(pixmap.height(), 1)
        largura_util = max(self.recorte.width() - 10, 120)
        if pixmap.width() * fator > largura_util:
            fator = largura_util / max(pixmap.width(), 1)
        pixmap = pixmap.scaled(max(1, int(pixmap.width() * fator)),
                               max(1, int(pixmap.height() * fator)),
                               Qt.AspectRatioMode.IgnoreAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
        pintor = QPainter(pixmap)
        self._glifos = []
        for i in palavra.indices:
            b = boxes[i]
            cor = estilo.VERMELHAO if not b.char else estilo.PALAVRA
            caneta = QPen(cor)
            caneta.setWidthF(1.5)
            pintor.setPen(caneta)
            x1, x2 = (b.x1 - ox) * fator, (b.x2 - ox) * fator
            pintor.drawRect(int(x1), int((b.y1 - oy) * fator), int(x2 - x1),
                            int((b.y2 - b.y1) * fator))
            self._glifos.append((i, x1, x2))
        pintor.end()
        self.recorte.setPixmap(pixmap)
        self.campo.setText(self._lido_e_texto(boxes, palavra))
        self._selecionar_o_campo(de_lance)
        self.habilitar(True)
        self.botao_todas.setEnabled(not de_lance)
        self.botao_adicionar.setEnabled(not de_lance)
        self.campo.setFocus()

    def _selecionar_o_campo(self, de_lance: bool) -> None:
        """A palavra entra selecionada; a linha de lances não: uma tecla sem querer apagaria a
        linha inteira. Ela começa do começo, em letra menor, para caber mais no Inspetor."""
        self.campo.setFont(QFont(FONTE_DE_SIMBOLOS, CORPO_DA_LINHA if de_lance else CORPO_DA_PALAVRA))
        if de_lance:
            self.campo.deselect()
            self.campo.setCursorPosition(0)
        else:
            self.campo.selectAll()

    def _lido_e_texto(self, boxes, palavra: vf.Desconhecida) -> str:
        """O rótulo dos glifos, e o texto do campo."""
        if palavra.motivo == "lance":           # a fila Lances: o texto da linha, com os espaços
            self.lido.setText(palavra.aviso)
            return palavra.sugestao
        lidos = " ".join(boxes[i].char or "□" for i in palavra.indices)
        if palavra.sugestao:
            # A leitura da camada de texto do PDF ou do Gemma (`camada.opinioes`): o espaço
            # dela parte a palavra, como o digitado.
            quem = vf.QUEM_SUGERE.get(palavra.quem_sugere, "a camada do PDF")
            self.lido.setText(f"Glifos: {lidos}   ·   {quem} lê: {palavra.sugestao}")
            return palavra.sugestao
        self.lido.setText(f"Glifos: {lidos}")
        # O glifo sem leitura não ganha letra inventada: falta digitá-la.
        return "".join(boxes[i].char for i in palavra.indices)

    def _por_a_opcao(self, sugestao: SugestaoNaLinha, antes: str, depois: str) -> None:
        """A opção entra no campo, no lugar do lance; nada é gravado até o Enter."""
        self.campo.setText(trocar_na_linha(self.campo.text(), antes, depois, sugestao.palavra))
        self.campo.setFocus()

    def limpar(self, mensagem: str) -> None:
        self._ativo = False
        self.opcoes.limpar()
        self._glifos = []
        self.posicao.setText(mensagem)
        self.recorte.clear()
        self.lido.setText("")
        self.campo.clear()
        self.habilitar(False)

    def habilitar(self, sim: bool) -> None:
        sim = sim and self._ativo
        for w in (self.campo, self.botao_corrigir, self.botao_ensinar, self.botao_anterior,
                  self.botao_pular, self.botao_todas, self.botao_adicionar):
            w.setEnabled(sim)

    # ------------------------------------------------------------------
    def glifo_em(self, x: float) -> Optional[int]:
        """O box do glifo na coluna `x` do recorte ampliado, ou o mais perto."""
        if not self._glifos:
            return None
        return min(self._glifos, key=lambda g: 0 if g[1] <= x <= g[2]
                   else min(abs(x - g[1]), abs(x - g[2])))[0]

    def _clicar(self, x: float, _y: float) -> None:
        indice = self.glifo_em(x)
        if indice is not None:
            self.glifo_escolhido.emit(indice)

    def _texto(self) -> Optional[str]:
        texto = self.campo.text().strip()
        return texto if self._ativo and texto else None

    def pedir_corrigir(self) -> None:
        texto = self._texto()
        if texto:
            self.corrigir.emit(texto)

    def pedir_ensinar(self) -> None:
        texto = self._texto()
        if texto:
            self.ensinar.emit(texto)
