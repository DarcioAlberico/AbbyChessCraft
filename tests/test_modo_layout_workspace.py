from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import novo_documento

def test_workspace_alterna_fluxo_e_pagina_sem_mudar_arvore(qtbot):
    doc = novo_documento("p")
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    antes = list(doc.elements)
    widget.modo_layout.setCurrentText("pagina")
    assert widget.layout_editorial.modo == "pagina"
    assert list(doc.elements) == antes
