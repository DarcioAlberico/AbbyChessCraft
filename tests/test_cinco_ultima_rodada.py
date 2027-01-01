from abbychess.exportador_editorial import exportar_html
from abbychess.modelo_editorial import ElementoEditorial, HistoricoEditorial, novo_documento

def test_documento_busca_elemento_por_id():
    doc = novo_documento("p")
    elemento = ElementoEditorial("paragraph")
    doc.inserir(elemento)
    assert doc.elemento(elemento.id) is elemento

def test_historico_pode_ser_limpado():
    doc = novo_documento("p")
    historico = HistoricoEditorial(doc)
    historico.executar(lambda d: d.inserir(ElementoEditorial("paragraph")))
    historico.limpar()
    assert not historico.desfazer()

def test_html_preserva_classe_de_estilo():
    doc = novo_documento("p")
    elemento = ElementoEditorial("paragraph", estilo="Nota", propriedades={"text": "x"})
    doc.inserir(elemento)
    assert "class='editorial-style estilo-Nota'" in exportar_html(doc, titulo="T")
    assert "data-style='Nota'" in exportar_html(doc, titulo="T")

def test_workspace_pode_limpar_historico(qtbot):
    from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
    widget = WorkspaceEdicaoTexto(novo_documento("p"))
    qtbot.addWidget(widget)
    widget.limpar_historico()
    assert "Histórico limpo" in widget.estado.text()
