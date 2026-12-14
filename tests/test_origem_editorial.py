from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def test_elemento_com_origem_emite_pagina(qtbot):
    doc = novo_documento("p")
    elemento = ElementoEditorial("paragraph", propriedades={"text": "OCR"}, origem={"pid": 4, "line": 2})
    doc.inserir(elemento)
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    recebido = []
    widget.origem_solicitada.connect(lambda pid, origem: recebido.append((pid, origem)))
    assert widget.selecionar_elemento(elemento.id)
    assert recebido == [(4, {"pid": 4, "line": 2})]

def test_elemento_manual_e_identificado_sem_origem(qtbot):
    doc = novo_documento("p")
    elemento = ElementoEditorial("paragraph", propriedades={"text": "manual"})
    doc.inserir(elemento)
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    assert not widget.selecionar_elemento(elemento.id)
    assert "Sem origem" in widget.estado.text()
