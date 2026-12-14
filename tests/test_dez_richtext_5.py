from abbychess.exportador_editorial import exportar_pdf
from abbychess.modelo_editorial import ElementoEditorial, novo_documento, validar_documento

def test_origem_e_estilo_inexistente_sao_detectaveis():
    doc = novo_documento("p")
    e = ElementoEditorial("paragraph", estilo="NaoExiste", origem={"kind": "ocr"})
    doc.inserir(e)
    assert e.tipo_de_origem == "ocr"
    assert any("estilo inexistente" in aviso for aviso in validar_documento(doc))

def test_pdf_recebe_titulo_e_autor(tmp_path):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "x"}))
    destino = tmp_path / "x.pdf"
    exportar_pdf(doc, destino, titulo="Livro", autor="Autora")
    import fitz
    with fitz.open(destino) as pdf:
        assert pdf.metadata["title"] == "Livro" and pdf.metadata["author"] == "Autora"

def test_workspace_aplica_negrito_e_italico(qtbot):
    from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
    doc = novo_documento("p")
    e = ElementoEditorial("paragraph", propriedades={"text": "x"})
    doc.inserir(e)
    widget = WorkspaceEdicaoTexto(doc); qtbot.addWidget(widget)
    widget._elemento_selecionado = e.id
    widget.negrito_btn.click(); widget.italico_btn.click()
    assert doc.elements[0].propriedades["negrito"]
    assert doc.elements[0].propriedades["italico"]
