import pytest
pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication
from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def test_workspace_mostra_editor_e_referencia(qtbot):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "Texto"}))
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    assert widget.editor.toPlainText() == "Texto"
    widget.ir_para_pagina(2)
    assert "Página 3" in widget.visor.text()
