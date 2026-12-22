from abbychess.exportador_editorial import exportar_html
from abbychess.modelo_editorial import ElementoEditorial, novo_documento
from abbychess.relatorio_editorial import analisar

def test_consultas_texto_pagina_manual_e_validacao():
    doc = novo_documento("p")
    e = ElementoEditorial("paragraph", origem={"pid": 2}, propriedades={"text": "x"})
    m = ElementoEditorial("paragraph", propriedades={"text": "manual"})
    doc.inserir(e); doc.inserir(m)
    assert e.tem_texto and doc.elementos_da_pagina(2) == (e,)
    assert doc.elementos_manuais() == (m,) and doc.validar() == []

def test_html_e_relatorio_expoem_paginas():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "x"}))
    relatorio = analisar(doc, revisoes_atuais={1: "a"})
    assert relatorio.paginas_com_conflito == 0
    assert "data-page='0'" in exportar_html(doc, titulo="T")

def test_workspace_tem_metodos_de_salvamento(qtbot):
    from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
    widget = WorkspaceEdicaoTexto(novo_documento("p")); qtbot.addWidget(widget)
    widget.solicitar_salvamento()
    assert widget.estado_de_salvamento == "salvo"
