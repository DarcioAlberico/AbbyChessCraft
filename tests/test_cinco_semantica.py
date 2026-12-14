from abbychess.exportador_editorial import exportar_html
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def test_documento_pode_ser_clonado_sem_compartilhar_elementos():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "a"}))
    clone = doc.clonar()
    clone.elements[0].propriedades["text"] = "b"
    assert doc.elements[0].propriedades["text"] == "a"

def test_html_usa_elementos_semanticos_para_nota_e_legenda():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("note", propriedades={"text": "Nota"}))
    doc.inserir(ElementoEditorial("caption", propriedades={"text": "Legenda"}))
    html = exportar_html(doc, titulo="T")
    assert "<aside" in html and "<figcaption" in html

def test_workspace_marca_estado_sujo_apos_edicao(qtbot):
    from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "a"}))
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    widget.editor.setPlainText("b")
    assert widget.sujo
