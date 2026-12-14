from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def test_espacamento_e_formatacao_direta(qtbot):
    doc = novo_documento("p")
    elemento = ElementoEditorial("paragraph", propriedades={"text": "x"})
    doc.inserir(elemento)
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    widget.paragrafos.espacamento(1.5)
    assert doc.elements[0].propriedades["espacamento"] == 1.5
    # A API de antes, que formata o elemento selecionado inteiro, continua valendo.
    widget._elemento_selecionado = elemento.id
    widget._mudar_espacamento(200)
    assert doc.elements[0].propriedades["espacamento"] == 2.0
