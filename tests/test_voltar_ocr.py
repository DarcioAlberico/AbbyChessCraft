from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import novo_documento

def test_workspace_emite_pagina_atual_ao_voltar_ao_ocr(qtbot):
    widget = WorkspaceEdicaoTexto(novo_documento("p"))
    qtbot.addWidget(widget)
    recebido = []
    widget.voltar_ocr_solicitado.connect(recebido.append)
    widget.ir_para_pagina(5)
    widget._voltar_ocr()
    assert recebido == [5]
