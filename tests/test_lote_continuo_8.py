from abbychess.edicao_fase_zero import casos_sinteticos
from abbychess.exportador_editorial import exportar_html, exportar_pdf
from abbychess.importador_editorial import importar_paginas
from abbychess.modelo_editorial import ElementoEditorial, novo_documento
from abbychess.relatorio_editorial import analisar

def test_ancora_secao_html_e_nao_revisados():
    paginas = casos_sinteticos(); paginas[0].blocos[0].revisao_pendente = True
    doc = importar_paginas("p", paginas)
    secao = doc.secoes()[0]
    assert secao.ancora == secao.id and "editorial-section" in exportar_html(doc, titulo="T")
    assert analisar(doc).elementos_nao_revisados > 0

def test_pdf_margem_e_workspace_salvar_como(tmp_path, qtbot):
    from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
    doc = novo_documento("p"); doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "x"}))
    exportar_pdf(doc, tmp_path / "x.pdf", margem=72)
    widget = WorkspaceEdicaoTexto(doc); qtbot.addWidget(widget)
    widget.salvar_como()
