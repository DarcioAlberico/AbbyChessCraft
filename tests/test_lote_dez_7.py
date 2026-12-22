from abbychess.edicao_fase_zero import casos_sinteticos
from abbychess.importador_editorial import importar_paginas
from abbychess.modelo_editorial import ElementoEditorial, novo_documento
from abbychess.relatorio_editorial import analisar

def test_importacao_cria_secao_e_titulos():
    doc = importar_paginas("p", casos_sinteticos())
    assert doc.secoes() and doc.titulos()

def test_elemento_expoe_papel():
    assert ElementoEditorial("paragraph", propriedades={"papel": "nota"}).papel == "nota"

def test_workspace_alterna_layout(qtbot):
    from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
    widget = WorkspaceEdicaoTexto(novo_documento("p")); qtbot.addWidget(widget)
    widget.alternar_layout()
    assert widget.layout_editorial.modo == "pagina"

def test_relatorio_conta_secoes():
    doc = novo_documento("p"); doc.inserir(ElementoEditorial("section"))
    assert analisar(doc).secoes_geradas == 1
