from abbychess.exportador_editorial import exportar_html
from abbychess.layout_editorial import LayoutEditorial
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def test_layout_serializa_e_reabre():
    layout = LayoutEditorial("pagina", margem_esquerda=3, cabecalho="Livro")
    assert LayoutEditorial.from_dict(layout.to_dict()) == layout

def test_html_respeita_idioma():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "x"}))
    assert "lang='en'" in exportar_html(doc, titulo="Book", idioma="en")

def test_estilo_marca_workspace_sujo(qtbot):
    from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
    doc = novo_documento("p")
    elemento = ElementoEditorial("paragraph", propriedades={"text": "x"})
    doc.inserir(elemento)
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    widget._elemento_selecionado = elemento.id
    widget._aplicar_estilo("Nota")
    assert widget.sujo

def test_formatacao_direta_marca_workspace_sujo(qtbot):
    from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
    doc = novo_documento("p")
    elemento = ElementoEditorial("paragraph", propriedades={"text": "x"})
    doc.inserir(elemento)
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    widget._elemento_selecionado = elemento.id
    widget._mudar_recuo(10)
    assert widget.sujo
