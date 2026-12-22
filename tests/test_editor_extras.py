"""O editor do modo editorial: imprimir, pincel de formatação, tamanho da fonte, tabelas,
imagem de arquivo e o realce da busca."""
from PySide6.QtGui import QColor, QImage, QTextCursor, QTextFormat

from abbychess.app import extras_editorial as extras
from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import ElementoEditorial, novo_documento


def _area(qtbot, *textos, quebra=False):
    doc = novo_documento("p")
    for n, texto in enumerate(textos):
        if quebra and n:
            doc.inserir(ElementoEditorial("page_break"))
        doc.inserir(ElementoEditorial("paragraph", propriedades={"text": texto}))
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    return widget, doc


def _selecionar(widget, ini, fim):
    cursor = widget.editor.textCursor()
    cursor.setPosition(ini)
    cursor.setPosition(fim, QTextCursor.MoveMode.KeepAnchor)
    widget.editor.setTextCursor(cursor)


def test_impressao_do_livro_comeca_cada_pagina_numa_folha_nova(qtbot, tmp_path):
    widget, doc = _area(qtbot, "primeira", "segunda", "terceira", quebra=True)
    impresso = widget.impressao.documento()
    blocos = [impresso.findBlockByNumber(i) for i in range(impresso.blockCount())]
    assert [b.text() for b in blocos] == ["primeira", "segunda", "terceira"]
    politicas = [b.blockFormat().pageBreakPolicy() == QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore
                 for b in blocos]
    assert politicas == [False, True, True]
    assert widget.impressao.documento(1).toPlainText() == "segunda"
    pdf = tmp_path / "livro.pdf"
    widget.impressao.gravar_pdf(str(pdf))
    assert pdf.read_bytes()[:4] == b"%PDF"
    assert widget.estado_de_salvamento == "salvo"


def test_pincel_leva_negrito_e_alinhamento_e_desfaz_num_passo(qtbot):
    widget, doc = _area(qtbot, "modelo", "alvo aqui")
    _selecionar(widget, 0, 6)
    widget.acoes["negrito"].trigger()
    widget.acoes["alinhar_centro"].trigger()
    widget.editor.setTextCursor(QTextCursor(widget.editor.document().findBlockByNumber(0)))
    cursor = widget.editor.textCursor()
    cursor.setPosition(2)
    widget.editor.setTextCursor(cursor)
    widget.acoes["pincel"].trigger()
    assert widget.acoes["pincel"].isChecked()
    inicio = widget.editor.document().findBlockByNumber(1).position()
    _selecionar(widget, inicio, inicio + 4)
    widget.editor.mouse_solto.emit()
    assert not widget.acoes["pincel"].isChecked()
    alvo = doc.elements[1]
    assert alvo.propriedades["negrito"] == [[0, 4]]
    assert alvo.propriedades["alinhamento"] == "center"
    assert alvo.id == doc.elements[1].id and alvo.texto == "alvo aqui"
    widget.desfazer()
    assert "negrito" not in doc.elements[1].propriedades


def test_aumentar_e_diminuir_fonte_andam_pelos_passos(qtbot):
    widget, doc = _area(qtbot, "abc def")
    assert extras.proximo_corpo(11, 1) == 12 and extras.proximo_corpo(11, -1) == 10.5
    assert extras.proximo_corpo(72, 1) == 72 and extras.proximo_corpo(8, -1) == 8
    _selecionar(widget, 0, 3)
    widget.acoes["fonte_maior"].trigger()
    widget.acoes["fonte_maior"].trigger()
    formatos = doc.elements[0].propriedades["formatos"]
    assert formatos == [[0, 3, {"tamanho": 14}]]
    widget.acoes["fonte_menor"].trigger()
    assert doc.elements[0].propriedades["formatos"] == [[0, 3, {"tamanho": 12}]]


def test_linhas_e_colunas_da_tabela_vao_para_o_modelo(qtbot):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("table", propriedades={"rows": [["a", "b"], ["c", "d"]]}))
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    tabela_id = doc.elements[0].id
    assert not widget.acoes["linha_abaixo"].isEnabled() or widget.tabelas.tabela() is not None
    cursor = widget.editor.textCursor()
    cursor.setPosition(1)                           # dentro da célula "a"
    widget.editor.setTextCursor(cursor)
    assert widget.acoes["linha_abaixo"].isEnabled()
    widget.acoes["linha_abaixo"].trigger()
    widget.acoes["coluna_direita"].trigger()
    assert doc.elements[0].id == tabela_id
    assert doc.elements[0].propriedades["rows"] == [["a", "", "b"], ["", "", ""], ["c", "", "d"]]
    widget.editor.setTextCursor(widget.tabelas.tabela().cellAt(0, 1).firstCursorPosition())
    widget.acoes["apagar_coluna"].trigger()
    assert doc.elements[0].propriedades["rows"] == [["a", "b"], ["", ""], ["c", "d"]]
    widget.desfazer()
    assert doc.elements[0].propriedades["rows"] == [["a", "", "b"], ["", "", ""], ["c", "", "d"]]
    widget.tabelas.apagar()
    assert all(e.tipo != "table" for e in doc.elements)


def test_comandos_de_tabela_fora_da_tabela_avisam(qtbot):
    widget, _doc = _area(qtbot, "texto")
    assert not widget.acoes["apagar_tabela"].isEnabled()
    assert widget.tabelas.linha(True) is False
    assert "tabela" in widget.estado.text()


def test_imagem_de_arquivo_vira_elemento_e_recurso(qtbot, tmp_path):
    widget, doc = _area(qtbot, "antes")
    imagem = QImage(40, 20, QImage.Format.Format_RGB32)
    imagem.fill(QColor(10, 20, 30))
    arquivo = tmp_path / "foto.jpg"
    assert imagem.save(str(arquivo))
    gravados = []
    widget.recurso_criado.connect(lambda nome, dados: gravados.append((nome, dados)))
    eid = extras.inserir_imagem(widget, arquivo)
    elemento = doc.elements[-1]
    assert elemento.id == eid and elemento.tipo == "image"
    assert elemento.propriedades["resource"] == f"{eid}.png"
    assert (elemento.propriedades["largura"], elemento.propriedades["altura"]) == (40, 20)
    assert gravados and gravados[0][0] == f"{eid}.png" and gravados[0][1][:4] == b"\x89PNG"
    assert widget.imagem_do_objeto(elemento).size().width() == 40
    assert extras.inserir_imagem(widget, tmp_path / "nada.png") is None


def test_busca_realca_todas_as_ocorrencias_da_pagina(qtbot):
    widget, _doc = _area(qtbot, "um rei, outro rei e mais um rei")
    widget.mostrar_busca(False)
    assert widget.localizador.localizar("rei")
    assert len(widget.editor.extraSelections()) == 3
    assert widget.busca.resultado.text() == "3 nesta página"
    widget.busca.fechar()
    assert widget.editor.extraSelections() == []
