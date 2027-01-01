"""Localizar e substituir no livro todo (modo de edição): as células das tabelas entram, e a
página só é aberta se o editor for mesmo achar o texto nela."""
from copy import deepcopy

import pytest
from PySide6.QtGui import QTextCursor, QTextDocument

from abbychess.app.comandos_editorial import _procurado, _regra_do_editor
from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

F = QTextDocument.FindFlag


def _ws(qtbot, *paginas):
    """Uma página por item: o texto de um parágrafo, ou as linhas de uma tabela."""
    doc = novo_documento("p")
    for n, conteudo in enumerate(paginas):
        if n:
            doc.inserir(ElementoEditorial("page_break"))
        tabela = isinstance(conteudo, list)
        doc.inserir(ElementoEditorial("table" if tabela else "paragraph", propriedades=(
            {"rows": conteudo, "celulas": {"1,1": {"negrito": [[0, 5]]}}} if tabela else {"text": conteudo})))
    widget = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(widget)
    return widget


TABELA = [["peça", "valor"], ["peão", "Torre ganha"]]


def test_localizar_vai_a_tabela_de_outra_pagina(qtbot):
    ws = _ws(qtbot, "prosa", "mais prosa", TABELA)
    assert ws.localizador.localizar("torre")
    assert ws.pagina_atual == 2 and ws.editor.textCursor().selectedText() == "Torre"
    assert ws.busca.resultado.text() == "Na página 3: 1 nesta página"


def test_substituir_no_livro_troca_na_tabela_e_mantem_o_negrito(qtbot):
    ws = _ws(qtbot, "A torre sobe.", TABELA)
    antes = deepcopy(ws.documento.to_dict()["elements"])
    assert ws.localizador.substituir_tudo("torre", "dama", True) == 2
    tabela = ws.documento.elements[2].propriedades
    assert tabela["rows"] == [["peça", "valor"], ["peão", "dama ganha"]]
    assert tabela["celulas"] == {"1,1": {"negrito": [[0, 4]]}}
    assert ws.pagina_atual == 0
    ws.desfazer()
    assert ws.documento.to_dict()["elements"] == antes


@pytest.mark.parametrize("para_frente, pagina", [(True, 2), (False, 3)])
def test_a_palavra_inteira_passa_pela_pagina_que_so_tem_parte(qtbot, para_frente, pagina):
    ws = _ws(qtbot, "nada", "duas torres", "uma torre", [["a torre", "x"], ["y", "zzzzz"]], "torreão")
    ws.busca.palavra.setChecked(True)
    assert ws.localizador.localizar("torre", para_frente)
    assert ws.pagina_atual == pagina


def test_o_que_nao_existe_nao_muda_de_pagina(qtbot):
    ws = _ws(qtbot, "nada", "duas torres")
    ws.busca.palavra.setChecked(True)
    assert not ws.localizador.localizar("torre")
    assert ws.pagina_atual == 0 and ws.busca.resultado.text() == "Não encontrado"


@pytest.mark.parametrize("procurado", ["a torre", "a\xa0torre"])
def test_o_espaco_que_nao_quebra_e_achado_e_trocado(qtbot, procurado):
    ws = _ws(qtbot, "Vê a\xa0torre e a torre.")
    assert ws.localizador.localizar(procurado)
    assert ws.localizador.substituir(procurado, "a dama")
    assert ws.documento.elements[0].texto == "Vê a dama e a torre."
    assert ws.localizador.substituir_tudo(procurado, "a dama") == 1


TEXTOS = ("torre", "Torre!", "torres", "torre_1", "torre1", "a torre.", "a\xa0torre", "TORRE", "1.e4 (torre)",
          "♖torre", "atorre", "é torre é", "1.e4+", "a b")


@pytest.mark.parametrize("flags", [F(0), F.FindWholeWords, F.FindCaseSensitively,
                                   F.FindWholeWords | F.FindCaseSensitively])
@pytest.mark.parametrize("procurado", ["torre", "Torre", "a torre", "a\xa0torre", "1.e4", "1.e4+", "♖", "é"])
def test_a_regra_e_a_do_editor(qtbot, procurado, flags):
    for texto in TEXTOS:
        doc = QTextDocument()
        doc.setPlainText(texto)
        acha = not doc.find(_procurado(procurado), QTextCursor(doc), flags).isNull()
        assert (_regra_do_editor(procurado, flags).search(texto) is not None) == acha, (texto, procurado)


def test_as_palavras_da_tabela_sao_contadas(qtbot):
    ws = _ws(qtbot, TABELA, "uma prosa")
    assert ws.rotulo_palavras.text().startswith("Palavras: 5 na página · 7 no livro")
