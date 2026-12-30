"""Os diagramas alterados e não conferidos, em `<projeto>/tabuleiros-em-edicao.json` (D-2).

De tempos em tempos, e ao fechar o projeto, vai ao arquivo o que o editor Diagrama tem por
conferir; ao abrir, volta a ele. Sem alteração por conferir não há arquivo."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from PySide6.QtCore import QObject, QTimer

from abbychess import avisos as av
from abbychess import gravacao as gv

ARQUIVO = "tabuleiros-em-edicao.json"
VERSAO = 1
INTERVALO_MS = 10_000
log = logging.getLogger(__name__)


class TabuleirosEmDisco(QObject):
    def __init__(self, janela):
        super().__init__(janela)
        self._janela = janela
        self._editor = janela.editor_diagrama
        self._projeto = None
        self._no_disco: dict = {}
        self.relogio = QTimer(self, interval=INTERVALO_MS)
        self.relogio.timeout.connect(self.gravar)

    def abrir(self, projeto) -> None:
        """O que a sessão anterior deixou volta ao editor, e um aviso diz em que páginas."""
        if projeto is self._projeto:
            return
        self._projeto = projeto
        self._no_disco = {}
        dados = _ler(self._caminho())
        if dados:
            try:
                self._editor.retomar(dados)
            except (KeyError, TypeError, ValueError, AttributeError) as erro:
                log.warning("os tabuleiros em edição não voltaram: %s", erro)
            self._no_disco = self._editor.por_conferir()
            self._avisar()
        self.relogio.start()

    def _caminho(self) -> Path:
        return Path(self._projeto.pasta) / ARQUIVO

    def _avisar(self) -> None:
        pids = {t["pid"] for t in self._no_disco.get("tabuleiros", ())}
        if not pids:
            return
        paginas = ", ".join(str(i + 1) for i, pid in enumerate(self._projeto.sequencia.pids)
                            if pid in pids)
        self._janela.registrar_aviso(
            av.AVISO, "Diagramas", f"{len(self._no_disco['tabuleiros'])} diagrama(s) com casas "
            f"alteradas esperam a conferência desde a última sessão. Página(s): {paginas}. As "
            "alterações voltam ao abrir o diagrama.")

    def gravar(self) -> bool:
        """Leva ao disco o que mudou. Falso, se o que está no editor não está lá."""
        if self._projeto is None:
            return not self._editor.alterados()
        agora = self._editor.por_conferir()
        if agora == self._no_disco:
            return True
        caminho = self._caminho()
        if gv.protegida(caminho):
            return not self._editor.alterados()
        try:
            if agora:
                gv.gravar_json(caminho, {"versao": VERSAO, **agora})
            else:
                gv.apagar(caminho)
        except OSError as erro:                 # o próximo intervalo tenta de novo
            log.warning("os tabuleiros em edição não foram gravados: %s", erro)
            return False
        self._no_disco = agora
        return True

    def fechar(self) -> None:
        """O projeto fecha: a última gravação, e o editor larga o que era dele."""
        self.gravar()
        self.relogio.stop()
        self._projeto = None
        self._no_disco = {}
        self._editor.esquecer()


def _ler(caminho: Path) -> dict:
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as erro:
        log.warning("%s não abriu: %s", caminho.name, erro)
        return {}
    if not isinstance(dados, dict) or dados.get("versao") != VERSAO:
        log.warning("%s é de outra versão do programa", caminho.name)
        return {}
    return dados
