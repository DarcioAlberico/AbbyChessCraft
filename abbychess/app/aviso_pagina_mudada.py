"""A barra que avisa, sobre o editor, que a leitura da página mudou depois da edição, com
"Manter" e "Recriar esta página" (roadmap M6). A regra está em `abbychess.pagina_mudada`."""

from __future__ import annotations

from functools import partial
from typing import Optional

from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from abbychess.pagina_mudada import manter_pagina, pagina_mudou


class AvisoDePaginaMudada(QWidget):
    """Mostrada só na página mudada. A revisão da leitura é pedida a
    `workspace.ler_revisao(pid, gravada, linhas, chegou)`, que responde quando a tem, por
    `chegou(revisao)`: ler a página leva de décimos a segundos, e a tela não espera. Um pedido
    por vez; a página que se virou no meio é pedida na chegada.

    `esquecer()` faz ler de novo (a janela do OCR pode ter mudado a página); até a resposta,
    vale a última. A chave de cada leitura leva a revisão gravada e as linhas da edição, de que
    a conta depende: o desfazer volta à leitura certa."""

    def __init__(self, workspace):
        super().__init__(workspace)
        self.workspace = workspace
        self._lidas: dict = {}                  # (pid, gravada, linhas) -> a revisão de agora
        self._em_dia: set = set()               # as chaves lidas desde o último `esquecer()`
        self._pedindo = False
        self._vez = 0
        self.texto = QLabel()
        self.texto.setWordWrap(True)
        self.manter = QPushButton("Manter")
        self.manter.setToolTip("A edição desta página fica como está.")
        self.recriar = QPushButton("Recriar esta página")
        self.recriar.setToolTip("Troca a edição desta página pela leitura de agora.")
        linha = QHBoxLayout(self)
        linha.setContentsMargins(10, 4, 10, 4)
        linha.addWidget(self.texto, 1)
        linha.addWidget(self.manter)
        linha.addWidget(self.recriar)
        self.manter.clicked.connect(self._manter)
        self.recriar.clicked.connect(
            lambda: workspace.reimportar_solicitado.emit(workspace.pagina_atual))
        self.hide()

    def esquecer(self) -> None:
        self._vez += 1
        self._em_dia.clear()

    def ja_lida(self, pid: int, revisao: str) -> None:
        """A leitura da página é a `revisao`, que vai ser a da edição: não precisa reler."""
        chave = (pid, revisao, self.workspace.documento.linhas)
        self._lidas[chave] = revisao
        self._em_dia.add(chave)

    def _chave(self):
        """A chave da página na tela; None se não há leitura com que a comparar."""
        ws = self.workspace
        pid = ws.pid_da_pagina(ws.pagina_atual)
        if ws.ler_revisao is None or pid not in ws.documento.source_revision:
            return None
        return pid, ws.documento.source_revision[pid], ws.documento.linhas

    def _pedir(self, chave) -> None:
        if self._pedindo:
            return                              # a chegada confere de novo a página da tela
        self._pedindo = True
        self.workspace.ler_revisao(*chave, partial(self._chegou, chave, self._vez))

    def _chegou(self, chave, vez: int, revisao: Optional[str]) -> None:
        self._pedindo = False
        self._lidas[chave] = revisao
        if vez == self._vez:                    # senão, a leitura pode ser a de antes do foco
            self._em_dia.add(chave)
        self.conferir()

    def conferir(self) -> None:
        chave = self._chave()
        if chave is not None and chave not in self._em_dia:
            self._pedir(chave)
        mudou = chave is not None and pagina_mudou(self.workspace.documento, chave[0],
                                                   self._lidas.get(chave))
        if mudou:
            self.texto.setText(f"A leitura da página {chave[0] + 1} do livro mudou depois desta "
                               "edição.")
        self.setVisible(mudou)

    def _manter(self) -> None:
        chave = self._chave()
        revisao = self._lidas.get(chave)
        if chave is None or not pagina_mudou(self.workspace.documento, chave[0], revisao):
            return
        pid = chave[0]
        self.ja_lida(pid, revisao)
        self.workspace.mudar_modelo(
            f"Página {pid + 1}: a edição fica como está",
            lambda: manter_pagina(self.workspace.documento, pid, revisao), recarregar=False)
        self.conferir()
