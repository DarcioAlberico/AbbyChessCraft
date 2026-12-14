import pytest
from abbychess.exportador_editorial import exportar_html, exportar_pdf
from abbychess.edicao_fase_zero import casos_sinteticos
from abbychess.importador_editorial import pagina_revisada, importar_paginas
from abbychess.modelo_editorial import ElementoEditorial, novo_documento, source_revision_da_pagina
from abbychess.relatorio_editorial import analisar

def test_secoes_nao_revisado_e_revision():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("section"))
    doc.inserir(ElementoEditorial("paragraph", metadados={"nao_revisada": True}))
    assert len(doc.secoes()) == 1 and doc.elements[1].nao_revisado
    assert len(source_revision_da_pagina("x")) == 64

def test_exportadores_recusam_vazio():
    doc = novo_documento("p")
    with pytest.raises(ValueError):
        exportar_html(doc, titulo="T")
    with pytest.raises(ValueError):
        exportar_pdf(doc, "vazio.pdf")

def test_relatorio_e_status_workspace(qtbot):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph"))
    assert analisar(doc).elementos_sem_origem_count == 1
    from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
    widget = WorkspaceEdicaoTexto(doc); qtbot.addWidget(widget)
    assert widget.texto_status == "Pronto para salvar"

def test_pagina_revisada_e_importacao():
    paginas = casos_sinteticos()
    assert pagina_revisada(paginas[0])
    paginas[0].blocos[0].revisao_pendente = True
    assert not pagina_revisada(paginas[0])
    assert importar_paginas("p", paginas).source_revision
