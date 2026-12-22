from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.exportador_editorial import exportar_pdf
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def test_origem_por_linha_e_glyph_e_clique_do_visor(qtbot):
    doc = novo_documento("p")
    e = ElementoEditorial("paragraph", origem={"pid": 2, "line": 4, "gid_inicio": 10, "gid_fim": 12})
    doc.inserir(e)
    assert doc.elemento_por_origem(2, 11) is e
    widget = WorkspaceEdicaoTexto(doc); qtbot.addWidget(widget)
    assert widget.selecionar_origem_do_visor(2, 11)

def test_pdf_recebe_cabecalho_rodape(tmp_path):
    doc = novo_documento("p"); doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "x"}))
    exportar_pdf(doc, tmp_path / "x.pdf", cabecalho="Livro", rodape="Fim")
