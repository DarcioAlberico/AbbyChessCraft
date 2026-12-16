"""A barra que avisa, sobre o editor, que a leitura da página mudou depois da edição, com
"Manter" e "Recriar esta página" (roadmap M6). A regra está em `abbychess.pagina_mudada`."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from abbychess.pagina_mudada import manter_pagina, pagina_mudou


class AvisoDePaginaMudada(QWidget):
    """Mostrada só na página mudada. A revisão da leitura vem de `workspace.ler_revisao(pid)`,
    uma vez por página; `esquecer()` volta a ler (a janela do OCR pode ter mudado a página)."""

    def __init__(self, workspace):
        super().__init__(workspace)
        self.workspace = workspace
        self._lidas: dict = {}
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
        self._lidas.clear()

    def _pid_e_revisao(self):
        ws = self.workspace
        ler = getattr(ws, "ler_revisao", None)
        pid = ws.pid_da_pagina(ws.pagina_atual)
        if ler is None or pid is None:
            return pid, None
        if pid not in self._lidas:
            self._lidas[pid] = ler(pid)
        return pid, self._lidas[pid]

    def conferir(self) -> None:
        pid, revisao = self._pid_e_revisao()
        mudou = pagina_mudou(self.workspace.documento, pid, revisao)
        if mudou:
            self.texto.setText(f"A leitura da página {pid + 1} do livro mudou depois desta "
                               "edição.")
        self.setVisible(mudou)

    def _manter(self) -> None:
        pid, revisao = self._pid_e_revisao()
        if not pagina_mudou(self.workspace.documento, pid, revisao):
            return
        self.workspace.mudar_modelo(
            f"Página {pid + 1}: a edição fica como está",
            lambda: manter_pagina(self.workspace.documento, pid, revisao), recarregar=False)
        self.conferir()
