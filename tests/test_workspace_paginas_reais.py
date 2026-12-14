from PySide6.QtGui import QPixmap

from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import (ElementoEditorial, inserir_quebra_de_pagina,
                                         HistoricoEditorial, novo_documento)


def test_editor_carrega_apenas_a_pagina_atual(qtbot):
    documento = novo_documento("paginas")
    documento.inserir(ElementoEditorial("paragraph", propriedades={"text": "Página um"}))
    HistoricoEditorial(documento).executar(inserir_quebra_de_pagina, 1)
    documento.inserir(ElementoEditorial("paragraph", propriedades={"text": "Página dois"}))
    widget = WorkspaceEdicaoTexto(documento)
    qtbot.addWidget(widget)
    assert widget.editor.toPlainText() == "Página um"
    widget.ir_para_pagina(1)
    assert widget.editor.toPlainText() == "Página dois"


def test_visor_recebe_pixmap_da_pagina_renderizada(qtbot):
    documento = novo_documento("pdf")
    documento.inserir(ElementoEditorial("paragraph", propriedades={"text": "Página"}))
    pixmap = QPixmap(120, 160)
    pixmap.fill()
    widget = WorkspaceEdicaoTexto(documento, renderizar_pagina=lambda _indice: pixmap)
    qtbot.addWidget(widget)
    assert not widget.visor.pixmap().isNull()
