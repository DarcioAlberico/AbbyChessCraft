from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def test_corrigir_na_origem_emite_comando(qtbot):
    doc = novo_documento("p")
    e = ElementoEditorial("paragraph", origem={"pid": 7}, propriedades={"text": "x"})
    doc.inserir(e)
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    saida = []
    widget.corrigir_na_origem_solicitada.connect(lambda pid, origem: saida.append((pid, origem)))
    assert widget.corrigir_na_origem(e.id)
    assert saida == [(7, {"pid": 7})]
