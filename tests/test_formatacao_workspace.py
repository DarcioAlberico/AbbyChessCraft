from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def test_formatacao_direta_e_aplicada_ao_modelo(qtbot):
    doc = novo_documento("p")
    elemento = ElementoEditorial("paragraph", propriedades={"text": "x"})
    doc.inserir(elemento)
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    widget._elemento_selecionado = elemento.id
    widget.alinhamento.setCurrentText("center")
    widget.recuo.setValue(20)
    assert doc.elements[0].propriedades["alinhamento"] == "center"
    assert doc.elements[0].propriedades["recuo"] == 20
