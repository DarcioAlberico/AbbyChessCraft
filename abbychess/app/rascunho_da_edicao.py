"""O que ainda não foi salvo na edição de texto, contra a queda do programa ou do PC.

De tempos em tempos vai a `documento-editorial.rascunho.json`, ao lado do documento, que só o
usuário salva: assim "Descartar" continua valendo. O rascunho some ao salvar e ao fechar a
janela; o que sobra é de uma sessão que não terminou, e a abertura seguinte o oferece de volta.
Antes de recriar a partir do OCR, o documento da tela vai a outra cópia, que o salvar seguinte
não sobrescreve.

O rascunho é escrito fora da tela: num livro de 900 páginas, montar o arquivo leva 2 s, e a
janela parava esse tempo a cada intervalo, no meio da digitação."""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QMessageBox

from abbychess import gravacao as gv
from abbychess.modelo_editorial import DocumentoEditorial, abrir, texto_a_gravar

INTERVALO_MS = 30_000
log = logging.getLogger(__name__)


def caminho_do_rascunho(edicao: Path) -> Path:
    return edicao.with_name(f"{edicao.stem}.rascunho.json")


def caminho_antes_de_recriar(edicao: Path) -> Path:
    return edicao.with_name(f"{edicao.stem}.antes-de-recriar.json")


class Rascunho(QObject):
    """O rascunho de uma janela de edição; morre com ela."""

    def __init__(self, janela, edicao: Path):
        super().__init__(janela)
        self._workspace = janela.workspace
        self.caminho = caminho_do_rascunho(edicao)
        self._pendente = False
        #: A escrita em andamento (ou a última), e a trava entre pôr o arquivo e apagá-lo.
        self.escrita: Optional[threading.Thread] = None
        self._trava = threading.Lock()
        self._vez = 0
        self._workspace.documento_mudou.connect(self._mudou)
        janela.fechada.connect(self.apagar)
        self.relogio = QTimer(self, interval=INTERVALO_MS)
        self.relogio.timeout.connect(self.gravar)
        self.relogio.start()

    def _mudou(self) -> None:
        self._pendente = True

    def gravar(self) -> None:
        """Grava se há alteração nova por salvar, o documento como está agora. Uma falha fica
        no log e se tenta de novo: o aviso na tela, a cada intervalo, atrapalharia quem digita."""
        if not (self._pendente and self._workspace.sujo) or gv.protegida(self.caminho):
            return
        if self.escrita is not None and self.escrita.is_alive():
            return                                  # continua pendente: fica para o intervalo seguinte
        self._pendente = False
        dados = self._workspace.historico.dados()
        self.escrita = threading.Thread(target=self._escrever, args=(dados, self._vez),
                                        name="rascunho-da-edicao")
        self.escrita.start()

    def _escrever(self, dados: dict, vez: int) -> None:
        try:
            texto = texto_a_gravar(DocumentoEditorial.from_dict(dados))
            with self._trava:
                if vez == self._vez:                # senão, salvou ou fechou: não há o que guardar
                    gv.gravar_texto(self.caminho, texto)
        except (OSError, ValueError) as erro:
            log.warning("o rascunho da edição não foi gravado: %s", erro)
            self._pendente = True

    def apagar(self) -> None:
        with self._trava:
            self._vez += 1
            self._pendente = False
            _apagar(self.caminho)


def _apagar(caminho: Path) -> None:
    if gv.protegida(caminho):
        return
    try:
        gv.apagar(caminho)
    except OSError as erro:
        log.warning("o rascunho da edição não foi apagado: %s", erro)


def recuperar(pai, edicao: Path) -> Optional[DocumentoEditorial]:
    """O rascunho que uma sessão deixou, se o usuário o quer de volta; recusado, ele some."""
    caminho = caminho_do_rascunho(edicao)
    if gv.protegida(caminho) or not caminho.is_file():
        return None
    try:
        documento = abrir(caminho)
    except (OSError, ValueError) as erro:
        log.warning("o rascunho da edição não abriu: %s", erro)
        return None
    botoes = QMessageBox.StandardButton
    resposta = QMessageBox.question(
        pai, "Edição de Texto",
        "A sessão anterior terminou com alterações não salvas nesta edição. Recuperá-las?\n\n"
        "Responder Não as apaga.", botoes.Yes | botoes.No, botoes.Yes)
    if resposta == botoes.Yes:
        return documento
    _apagar(caminho)
    return None
