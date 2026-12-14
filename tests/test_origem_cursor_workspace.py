from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import ElementoEditorial, novo_documento


def test_cursor_navega_para_origem_e_mostra_linha_e_gids(qtbot):
    documento = novo_documento("origem")
    elemento = ElementoEditorial("paragraph", propriedades={"text": "texto"},
                                 origem={"pid": 3, "line": 8, "gid_inicio": 20, "gid_fim": 24})
    documento.inserir(elemento)
    widget = WorkspaceEdicaoTexto(documento)
    qtbot.addWidget(widget)
    saida = []
    widget.origem_solicitada.connect(lambda pid, origem: saida.append((pid, origem)))
    cursor = widget.editor.textCursor()
    cursor.setPosition(2)
    widget.editor.setTextCursor(cursor)
    assert widget.elemento_selecionado == elemento.id
    assert "Linha 8" in widget.visor.text() and "GIDs 20–24" in widget.visor.text()
    assert saida[-1][0] == 3


def test_clique_no_visor_reposiciona_o_cursor_no_trecho(qtbot):
    documento = novo_documento("origem")
    documento.inserir(ElementoEditorial("paragraph", propriedades={"text": "um"},
                                        origem={"pid": 1, "line": 0, "gid_inicio": 1, "gid_fim": 2}))
    segundo = ElementoEditorial("paragraph", propriedades={"text": "dois"},
                                origem={"pid": 1, "line": 1, "gid_inicio": 10, "gid_fim": 12})
    documento.inserir(segundo)
    widget = WorkspaceEdicaoTexto(documento)
    qtbot.addWidget(widget)
    assert widget.selecionar_origem_do_visor(1, 10)
    assert widget.elemento_selecionado == segundo.id
