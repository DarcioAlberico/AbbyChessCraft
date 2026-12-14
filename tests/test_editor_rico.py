"""O editor rico do modo editorial: formatação, quebras de linha, estilos, desfazer."""
from PySide6.QtGui import QTextCursor, QTextDocument

from abbychess.app import pagina_editorial as pe
from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.importador_editorial import importar_paginas
from abbychess.modelo_editorial import ElementoEditorial, novo_documento
from core.pagina import PaginaExtraida, Paragrafo


def _doc_formatado():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("section", propriedades={"title": "Cap"}))
    doc.inserir(ElementoEditorial("heading", propriedades={"text": "Cap", "nivel": 1}))
    doc.inserir(ElementoEditorial("paragraph", propriedades={
        "text": "Linha um negrito\nlinha dois itálico", "negrito": [[10, 16]],
        "italico": [[28, 35]], "formatos": [[0, 5, {"cor": "#c00000", "tachado": True}]]}))
    doc.inserir(ElementoEditorial("diagram", propriedades={"fen": "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"}))
    doc.inserir(ElementoEditorial("table", propriedades={"rows": [["a", "b"], ["c", "d"]]}))
    doc.inserir(ElementoEditorial("note", estilo="Nota", propriedades={"text": "fim", "alinhamento": "center"}))
    return doc


def test_ida_e_volta_preserva_texto_formatacao_e_objetos(qtbot):
    doc = _doc_formatado()
    antes = [e.to_dict() for e in doc.elements]
    for escala in (1.0, 1.5):
        q = QTextDocument()
        pe.escrever_pagina(q, pe.elementos_da_pagina(doc, 0), doc.styles, escala)
        pe.atualizar_pagina(doc, 0, pe.ler_pagina(q, doc.styles, escala))
        assert [e.to_dict() for e in doc.elements] == antes


def test_quebra_de_linha_impressa_fica_dentro_do_paragrafo(qtbot):
    doc = _doc_formatado()
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    texto = widget.editor.toPlainText()
    assert "Linha um negrito\nlinha dois itálico" in texto
    blocos = [widget.editor.document().findBlockByNumber(i).text() for i in range(widget.editor.document().blockCount())]
    assert "Linha um negrito linha dois itálico" in blocos


def test_negrito_na_selecao_vira_trecho_no_modelo(qtbot):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "abc def ghi"}))
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    cursor = widget.editor.textCursor()
    cursor.setPosition(4)
    cursor.setPosition(7, QTextCursor.MoveMode.KeepAnchor)
    widget.editor.setTextCursor(cursor)
    widget.acoes["negrito"].trigger()
    widget.acoes["sublinhado"].trigger()
    props = doc.elements[0].propriedades
    assert props["negrito"] == [[4, 7]] and props["sublinhado"] == [[4, 7]]
    widget.desfazer()
    assert "sublinhado" not in doc.elements[0].propriedades
    assert doc.elements[0].propriedades["negrito"] == [[4, 7]]
    widget.refazer()
    assert doc.elements[0].propriedades["sublinhado"] == [[4, 7]]


def test_enter_cria_paragrafo_novo_sem_origem(qtbot):
    doc = novo_documento("p")
    original = ElementoEditorial("paragraph", propriedades={"text": "um dois"}, origem={"pid": 2, "line": 0})
    doc.inserir(original)
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    cursor = widget.editor.textCursor()
    cursor.setPosition(3)
    widget.editor.setTextCursor(cursor)
    widget.editor.textCursor().insertBlock()
    assert [e.texto for e in doc.elements] == ["um ", "dois"]
    assert doc.elements[0] is original
    novo = doc.elements[1]
    assert novo.origem is None and novo.metadados["dividido_de"] == original.id
    # O id do bloco novo fica gravado: digitar de novo não cria outro elemento.
    widget.editor.textCursor().insertText("x")
    assert len(doc.elements) == 2 and doc.elements[1].id == novo.id


def test_estilo_titulo_muda_o_tipo_e_desfaz(qtbot):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "Capítulo"}))
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    widget._aplicar_estilo("Título 1")
    assert doc.elements[0].tipo == "heading" and doc.elements[0].propriedades["nivel"] == 1
    widget.desfazer()
    assert doc.elements[0].tipo == "paragraph"


def test_juntar_linhas_tira_quebra_e_hifen(qtbot):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "uma pala-\nvra e\noutra"}))
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    widget.paragrafos.juntar_linhas()
    assert doc.elements[0].texto == "uma palavra e outra"


def test_quebra_de_pagina_parte_a_pagina(qtbot):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "antes depois"}))
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    cursor = widget.editor.textCursor()
    cursor.setPosition(6)
    widget.editor.setTextCursor(cursor)
    widget.insercao.quebra_de_pagina()
    assert doc.paginas == 2 and widget.pagina_atual == 1
    assert widget.editor.toPlainText() == "depois"
    assert [e.tipo for e in doc.elements] == ["paragraph", "page_break", "paragraph"]


def test_substituir_tudo_no_livro_mantem_formatacao(qtbot):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "Rei forte", "negrito": [[0, 3]]}))
    doc.inserir(ElementoEditorial("page_break"))
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "o Rei"}))
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    assert widget.localizador.substituir_tudo("Rei", "Rey", True) == 2
    assert [e.texto for e in doc.elements if e.tipo == "paragraph"] == ["Rey forte", "o Rey"]
    assert doc.elements[0].propriedades["negrito"] == [[0, 3]]
    assert widget.pagina_atual == 0
    widget.desfazer()
    assert [e.texto for e in doc.elements if e.tipo == "paragraph"] == ["Rei forte", "o Rei"]


def test_importador_traz_negrito_italico_e_funcao():
    paragrafo = Paragrafo("Título em negrito\nsegunda linha", negrito=[(0, 6)], italico=[(10, 17)])
    pagina = PaginaExtraida(numero=0, blocos=[paragrafo])
    doc = importar_paginas("p", [pagina])
    elemento = doc.elements[0]
    assert elemento.propriedades["negrito"] == [[0, 6]]
    assert elemento.propriedades["italico"] == [[10, 17]]
    assert "\n" in elemento.texto and elemento.metadados["importador"] >= 2


def test_apresentacao_nao_marca_o_documento_como_alterado(qtbot):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "abc"}))
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    widget.alternar_layout()
    widget.definir_zoom_do_texto(150)
    widget.mostrar_marcas(True)
    widget.resize(900, 700)
    widget.ir_para_pagina(0)
    assert widget.estado_de_salvamento == "salvo" and not widget.historico.tem_desfazer
