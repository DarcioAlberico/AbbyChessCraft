from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def test_formatacao_direta_e_aplicada_ao_modelo(qtbot):
    doc = novo_documento("p")
    elemento = ElementoEditorial("paragraph", propriedades={"text": "x"})
    doc.inserir(elemento)
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    widget.paragrafos.alinhar("centro")
    widget.paragrafos.recuo(1)
    assert doc.elements[0].propriedades["alinhamento"] == "center"
    assert doc.elements[0].propriedades["recuo"] == 18
    widget.desfazer()
    assert "recuo" not in doc.elements[0].propriedades
    assert doc.elements[0].propriedades["alinhamento"] == "center"
