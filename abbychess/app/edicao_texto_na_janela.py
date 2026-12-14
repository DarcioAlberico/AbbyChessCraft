"""Integração fina do workspace editorial com a janela principal."""
from __future__ import annotations
from pathlib import Path
from PySide6.QtWidgets import QMessageBox
from abbychess.modelo_editorial import abrir, novo_documento, salvar
from abbychess.importador_editorial import importar_paginas
from abbychess import exportar
from abbychess.app.workspace_edicao_texto import JanelaEdicaoTexto

class EdicaoTextoNaJanela:
    def abrir_modo_edicao_texto(self):
        if getattr(self, "_janela_edicao_texto", None) is not None:
            self._janela_edicao_texto.raise_()
            self._janela_edicao_texto.activateWindow()
            return
        projeto = self.projeto
        pasta = getattr(projeto, "pasta", None)
        if pasta is None:
            project_id, caminho = "sem-projeto", None
        else:
            pasta = Path(pasta)
            project_id, caminho = pasta.name, pasta / "edicao" / "documento-editorial.json"
        try:
            if caminho and caminho.is_file():
                documento = abrir(caminho)
            elif projeto is not None:
                paginas = exportar.paginas_do_projeto(projeto, self.fonte)
                documento = importar_paginas(project_id, paginas)
                salvar(documento, caminho, backup=False)
            else:
                documento = novo_documento(project_id)
        except ValueError as erro:
            QMessageBox.warning(self, "Edição de Texto", str(erro))
            return
        janela = JanelaEdicaoTexto(documento, self)
        janela.destroyed.connect(lambda: setattr(self, "_janela_edicao_texto", None))
        self._janela_edicao_texto = janela
        janela.workspace.origem_solicitada.connect(self._ir_para_origem_editorial)
        janela.workspace.corrigir_na_origem_solicitada.connect(self._corrigir_na_origem_editorial)
        janela.workspace.voltar_ocr_solicitado.connect(self._voltar_ao_ocr)
        janela.workspace.salvar_solicitado.connect(self.salvar_modo_edicao_texto)
        janela.show()

    def _ir_para_origem_editorial(self, pid, _origem):
        if getattr(self, "pagina", None) is not None and self.pagina.ir_para(pid):
            self.statusBar().showMessage(f"Origem editorial: página {pid + 1}", 5000)

    def _corrigir_na_origem_editorial(self, pid, _origem):
        self._ir_para_origem_editorial(pid, _origem)
        self.statusBar().showMessage("Corrija o texto no modo OCR; a edição editorial não altera a origem.", 7000)

    def salvar_modo_edicao_texto(self):
        janela = getattr(self, "_janela_edicao_texto", None)
        projeto = self.projeto
        if janela is None or getattr(projeto, "pasta", None) is None:
            return
        salvar(janela.workspace.documento, Path(projeto.pasta) / "edicao" / "documento-editorial.json")

    def _voltar_ao_ocr(self, indice):
        if getattr(self, "pagina", None) is not None:
            self.pagina.ir_para(indice)
        janela = getattr(self, "_janela_edicao_texto", None)
        if janela is not None:
            janela.close()
