from abbychess.modelo_editorial import ElementoEditorial, novo_documento
from abbychess.relatorio_editorial import analisar

def test_workspace_navega_sem_pagina_negativa(qtbot):
    from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
    widget = WorkspaceEdicaoTexto(novo_documento("p"))
    qtbot.addWidget(widget)
    widget.ir_para_pagina(3)
    widget.voltar_pagina(); widget.voltar_pagina(); widget.avancar_pagina()
    assert widget.pagina_atual == 2

def test_relatorio_indica_alertas():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph"))
    assert analisar(doc).tem_alertas
