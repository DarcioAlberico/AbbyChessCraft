from abbychess.exportador_editorial import exportar_html
from abbychess.modelo_editorial import ElementoEditorial, HistoricoEditorial, novo_documento

def test_transacao_atualiza_modified_at():
    doc = novo_documento("p")
    antes = doc.modified_at
    HistoricoEditorial(doc).executar(lambda d: d.inserir(ElementoEditorial("paragraph")))
    assert doc.modified_at >= antes

def test_html_diagrama_tem_imagem_e_legenda():
    doc = novo_documento("p")
    elemento = ElementoEditorial("diagram", propriedades={"caption": "Posição"})
    doc.inserir(elemento)
    html = exportar_html(doc, titulo="T", recursos={elemento.id: b"png"})
    assert "<figure" in html and "Posição" in html and "data:image/png" in html

def test_workspace_expõe_estado_de_salvamento(qtbot):
    from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
    widget = WorkspaceEdicaoTexto(novo_documento("p"))
    qtbot.addWidget(widget)
    assert widget.estado_de_salvamento == "salvo"
