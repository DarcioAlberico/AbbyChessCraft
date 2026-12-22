from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def test_barra_de_estilo_aplica_ao_elemento_selecionado(qtbot):
    doc = novo_documento("p")
    elemento = ElementoEditorial("paragraph", propriedades={"text": "x"})
    doc.inserir(elemento)
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    assert not widget.selecionar_elemento(elemento.id)
    widget._aplicar_estilo("Nota")
    assert elemento.estilo == "Nota"
    widget.desfazer()
    assert doc.elements[0].estilo is None
