from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import novo_documento

def test_zoom_e_navegacao_sao_estado_do_workspace(qtbot):
    widget = WorkspaceEdicaoTexto(novo_documento("p"))
    qtbot.addWidget(widget)
    valores = []
    widget.zoom_mudou.connect(valores.append)
    widget.zoom.setValue(150)
    widget.ir_para_pagina(3)
    assert valores == [150] and "Página 4" in widget.visor.text()
