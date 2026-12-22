from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def test_edicao_do_editor_atualiza_modelo_e_desfaz(qtbot):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "Antes"}))
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    widget.editor.setPlainText("Depois")
    assert doc.elements[0].propriedades["text"] == "Depois"
    widget.desfazer()
    assert doc.elements[0].propriedades["text"] == "Antes"
