from abbychess.edicao_fase_zero import casos_sinteticos
from abbychess.exportador_editorial import exportar_html
from abbychess.importador_editorial import importar_paginas
from abbychess.modelo_editorial import ElementoEditorial, novo_documento
from abbychess.relatorio_editorial import analisar

def test_contratos_de_elemento_e_documento():
    doc = novo_documento("p")
    e = ElementoEditorial("paragraph", origem={"kind": "ocr"})
    doc.inserir(e)
    assert e.tipo_e_origem == ("paragraph", "ocr") and doc.tem_elementos

def test_importacao_usa_pagina_revisada():
    paginas = casos_sinteticos(); paginas[0].blocos[0].revisao_pendente = True
    doc = importar_paginas("p", paginas)
    assert any(e.nao_revisado for e in doc.elements if e.origem and e.origem.get("pid") == 0)

def test_html_tem_viewport_e_relatorio_secoes():
    doc = novo_documento("p"); doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "x"}))
    assert "viewport" in exportar_html(doc, titulo="T")
    assert "seção" in analisar(doc).resumo

def test_workspace_limpa_selecao(qtbot):
    from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
    doc = novo_documento("p"); doc.inserir(ElementoEditorial("paragraph"))
    widget = WorkspaceEdicaoTexto(doc); qtbot.addWidget(widget)
    widget.selecionar_indice(0); widget.limpar_selecao()
    assert widget.elemento_selecionado is None
