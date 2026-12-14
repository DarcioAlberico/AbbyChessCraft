from abbychess.modelo_editorial import ElementoEditorial, novo_documento
from abbychess.relatorio_editorial import analisar

def test_ids_sem_origem_e_resumo():
    doc = novo_documento("p")
    e = ElementoEditorial("paragraph")
    doc.inserir(e)
    relatorio = analisar(doc)
    assert doc.ids_sem_origem == (e.id,) and "elemento(s) sem origem" in relatorio.resumo

def test_workspace_expoe_zoom_e_elemento_selecionado(qtbot):
    from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
    doc = novo_documento("p")
    e = ElementoEditorial("paragraph")
    doc.inserir(e)
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    widget.definir_zoom(500)
    assert widget.zoom.value() == 300
    widget.resetar_zoom()
    assert widget.zoom.value() == 100
    widget.selecionar_elemento(e.id)
    assert widget.elemento_selecionado == e.id
