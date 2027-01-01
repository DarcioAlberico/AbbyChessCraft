"""O painel da estrutura do modo de edição: a árvore é a do sumário exportado, e o menu muda o
nível dos títulos escolhidos, ou os tira, num passo só do desfazer."""
import pytest
from PySide6.QtCore import Qt

from abbychess import sumario_editorial as se
from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

LIVRO = (("Um", 1), ("ISBN 978", 2), None, ("Livro", 2), ("Seção", 2), ("Detalhe", 3), None,
         ("LIVRO", 2), ("Dois", 1))


@pytest.fixture
def ws(qtbot):
    doc = novo_documento("p")
    for titulo in LIVRO:
        doc.inserir(ElementoEditorial("page_break") if titulo is None else ElementoEditorial(
            "heading", propriedades={"text": titulo[0], "nivel": titulo[1]}))
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "prosa"}))
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    widget.resize(1400, 800)
    widget.show()
    return widget


def _escolher(ws, *textos):
    ws.estrutura.clearSelection()
    for item in ws.estrutura.itens():
        item.setSelected(item.text(0) in textos)


def _escolhidos(ws):
    return [i.text(0) for i in ws.estrutura.itens() if i.isSelected()]


def _acionar(ws, comeco):
    menu = ws.estrutura.menu()
    acao, = [a for a in menu.actions() if a.text().startswith(comeco)]
    acao.trigger()


def _titulos(ws):
    return [(t.texto, t.nivel) for t in se.titulos(ws.documento)]


def test_a_arvore_e_a_do_sumario(ws):
    def pais(item):
        return pais(item.parent()) + 1 if item.parent() else 1
    itens = ws.estrutura.itens()
    assert [i.text(0) for i in itens] == [t[0] for t in LIVRO if t]
    assert [pais(i) for i in itens] == se.profundidades(t[1] for t in LIVRO if t)
    assert [i.text(1) for i in itens] == ["1", "1", "2", "2", "2", "3", "3"]


def test_tirar_varios_titulos_e_um_passo_do_desfazer(ws):
    antes = _titulos(ws)
    _escolher(ws, "ISBN 978", "Livro", "LIVRO")
    _acionar(ws, "Não são títulos (3)")
    assert _titulos(ws) == [("Um", 1), ("Seção", 2), ("Detalhe", 3), ("Dois", 1)]
    assert [i.text(0) for i in ws.estrutura.itens()] == ["Um", "Seção", "Detalhe", "Dois"]
    tirados = [e for e in ws.documento.elements if e.texto in ("ISBN 978", "Livro", "LIVRO")]
    assert [(e.tipo, e.estilo) for e in tirados] == [("paragraph", "Corpo")] * 3
    assert ws.sujo
    ws.desfazer()
    assert _titulos(ws) == antes


def test_mudar_o_nivel_noutra_pagina_nao_tira_o_cursor_do_lugar(ws):
    cursor = ws.editor.textCursor()
    cursor.setPosition(1)
    ws.editor.setTextCursor(cursor)
    _escolher(ws, "Seção", "Dois")
    _acionar(ws, "Título 3")
    assert ("Seção", 3) in _titulos(ws) and ("Dois", 3) in _titulos(ws)
    assert (ws.pagina_atual, ws.editor.textCursor().position()) == (0, 1)
    assert _escolhidos(ws) == ["Seção", "Dois"]


def test_o_titulo_da_pagina_aberta_muda_no_editor(ws):
    _escolher(ws, "ISBN 978")
    _acionar(ws, "Não é título")
    ws.sincronizar_pagina()                     # o editor lido de volta não o desfaz
    assert "ISBN 978" not in dict(_titulos(ws))


def test_escolher_os_de_mesmo_texto(ws):
    _escolher(ws, "Livro")
    _acionar(ws, "Escolher os 2")
    assert _escolhidos(ws) == ["Livro", "LIVRO"]
    assert not any(a.text().startswith("Escolher") for a in ws.estrutura.menu().actions())


def test_o_mesmo_nivel_nao_suja_o_documento(ws):
    _escolher(ws, "Um")
    marcada, = [a.text() for a in ws.estrutura.menu().actions() if a.isChecked()]
    assert marcada == "Título 1 (capítulo)"
    _acionar(ws, "Título 1")
    assert not ws.sujo and not ws.pode_desfazer


def test_os_escolhidos_continuam_quando_o_painel_se_refaz(ws):
    _escolher(ws, "Seção", "Dois")
    ws.estrutura.atualizar(ws.documento, 0)
    assert _escolhidos(ws) == ["Seção", "Dois"]
    _escolher(ws, "Dois")                       # um só, de outra página: vale a página atual
    ws.estrutura.atualizar(ws.documento, 1)
    assert _escolhidos(ws) == ["Livro"]


def test_o_clique_leva_ao_titulo_e_com_ctrl_so_escolhe(ws, qtbot):
    def clicar(texto, tecla=Qt.KeyboardModifier.NoModifier):
        item, = [i for i in ws.estrutura.itens() if i.text(0) == texto]
        ws.estrutura.scrollToItem(item)
        qtbot.mouseClick(ws.estrutura.viewport(), Qt.MouseButton.LeftButton, tecla,
                         ws.estrutura.visualItemRect(item).center())
    clicar("Seção")
    assert ws.pagina_atual == 1
    clicar("Dois", Qt.KeyboardModifier.ControlModifier)
    assert ws.pagina_atual == 1 and _escolhidos(ws) == ["Seção", "Dois"]


def test_mudar_os_titulos_com_as_folhas_a_vista_as_refaz(ws):
    ws.acoes["ver_folhas"].trigger()
    _escolher(ws, "ISBN 978")
    _acionar(ws, "Não é título")
    assert "ISBN 978" not in dict(_titulos(ws)) and ws.folhas.ligada
