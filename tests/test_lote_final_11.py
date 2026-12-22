from abbychess.exportador_editorial import exportar_html
from abbychess.layout_editorial import LayoutEditorial
from abbychess.modelo_editorial import ElementoEditorial, novo_documento
from abbychess.relatorio_editorial import analisar

def test_consultas_modelo_layout_e_relatorio():
    doc = novo_documento("p")
    e = ElementoEditorial("image", estilo="Nota", propriedades={"resource": "x.png"})
    doc.inserir(e)
    assert e.tem_recurso and doc.elementos_com_estilo("Nota") == (e,)
    assert LayoutEditorial("pagina", margem_esquerda=3).margens[0] == 3
    assert analisar(doc).recursos_count == 0

def test_html_tem_autor_e_workspace_expoe_zoom(qtbot):
    from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
    doc = novo_documento("p"); doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "x"}))
    assert "meta name='author'" in exportar_html(doc, titulo="T", autor="A")
    widget = WorkspaceEdicaoTexto(doc); qtbot.addWidget(widget)
    widget.definir_zoom(175)
    assert widget.zoom_percentual == 175
