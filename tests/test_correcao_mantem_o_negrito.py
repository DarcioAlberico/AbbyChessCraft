"""Corrigir um caractere em negrito não perde o negrito: no Documento, na exportação e no Modo
de Edição de Texto."""

from __future__ import annotations

from dataclasses import replace

import pytest
from core.box_model import BoxEntry
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest

from abbychess import edicao as ed
from abbychess import montagem as mt
from abbychess import texto as tx
from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo import Box, Estilo
from abbychess.modelo_editorial import ElementoEditorial, novo_documento
from tests.ajudantes import _editar, _escrever, _pagina  # noqa: F401
from tests.fixturas import _janela_do_modulo, j  # noqa: F401

NEGRITO, NORMAL = Estilo(negrito=True), Estilo(negrito=False)


def _com_negrito(pagina, inicio: int, fim: int):
    pagina.boxes = [replace(b, estilo=NEGRITO if inicio <= i < fim else NORMAL)
                    for i, b in enumerate(pagina.boxes)]
    return pagina


def _na_vista(pagina) -> str:
    """O texto do Documento com o negrito em maiúsculas."""
    doc = tx.montar(pagina)

    def letra(g):
        estilo = doc.estilos.get(g)
        return doc.chars[g].upper() if estilo is not None and estilo.negrito else doc.chars[g]
    return "\n".join(" ".join("".join(map(letra, p.gids)) for p in ln.palavras)
                     for b in doc.blocos for ln in b.linhas)


def _na_exportacao(pagina) -> str:
    """O mesmo, da página como ela sai na exportação."""
    lidos, estrutura = mt.Estrutura.da_pagina(pagina)
    saida = []
    for linha in mt._linhas(lidos, None, estrutura):
        letras = list(linha.texto)
        for a, b in linha.negrito:
            letras[a:b] = linha.texto[a:b].upper()
        saida.append("".join(letras))
    return "\n".join(saida)


@pytest.mark.parametrize(("texto", "negrito", "de", "para", "esperado"), [
    ("a casa b", (1, 5), "casa", "cosa", "a COSA b"),       # trocar
    ("a csa b", (1, 4), "csa", "casa", "a CASA b"),         # a letra que faltou no meio
    ("a asa b", (1, 4), "asa", "casa", "a CASA b"),         # no começo
    ("a cas b", (1, 4), "cas", "casa", "a CASA b"),         # no fim
    ("a rnar b", (1, 5), "rnar", "mar", "a MAR b"),         # juntar
    ("a mar b", (1, 4), "mar", "rnar", "a RNAR b"),         # dividir
    ("1.f3 b", (2, 4), "1.f3", "1.gf3", "1.GF3 b"),         # o ponto não é do lance
    ("a csa b", (0, 0), "csa", "casa", "a casa b"),         # sem negrito, sem negrito
    ("a casa b", (1, 5), "casa", "casa long", "a CASA long b"),
    ("a casa b", (0, 6), "casa", "casa long", "A CASA LONG B"),
])
def test_a_correcao_no_documento_mantem_o_negrito(texto, negrito, de, para, esperado):
    p = _com_negrito(_pagina(texto), *negrito)
    _editar(p, de, para)
    assert _na_vista(p) == esperado
    assert _na_exportacao(p) == esperado


def _estilo_do_so(boxes):
    [novo] = boxes
    return novo.estilo


def test_dividir_juntar_e_marcar_levam_o_estilo(monkeypatch):
    p = _com_negrito(_pagina("casa"), 0, 4)
    a, b = p.boxes[0].gid, p.boxes[1].gid

    def juntar(_imagem, entries, i, k, _leitor=None):
        entries[i] = BoxEntry("m", entries[i].x1, entries[i].y1, entries[k].x2, entries[k].y2)
        del entries[k]
    monkeypatch.setattr(ed.eb, "juntar", juntar)
    novo = ed.juntar(p, None, a, b).novos[0]
    assert novo.estilo.negrito

    def dividir(_imagem, entries, i, _leitor=None, x=None):
        e = entries[i]
        entries[i:i + 1] = [BoxEntry("r", e.x1, e.y1, e.x1 + 9, e.y2),
                            BoxEntry("n", e.x1 + 10, e.y1, e.x2, e.y2)]
    monkeypatch.setattr(ed.eb, "dividir", dividir)
    assert all(x.estilo.negrito for x in ed.dividir(p, None, novo.gid).novos)


def _marcar(p, monkeypatch, entry, de_dentro=()):
    def criar(_imagem, entries, _area, _leitor=None):
        entries[:] = [e for i, e in enumerate(entries) if i not in de_dentro] + [entry]
        return len(entries) - 1
    monkeypatch.setattr(ed.eb, "criar_box", criar)
    return _estilo_do_so(ed.marcar(p, None, None).novos)


def test_o_glifo_marcado_tem_o_estilo_do_que_substitui_ou_do_vizinho(monkeypatch):
    p = _com_negrito(_pagina("casa b"), 0, 4)
    assert _marcar(p, monkeypatch, BoxEntry("c", 20, 20, 38, 50), {0}).negrito
    p = _com_negrito(_pagina("casa b"), 0, 4)
    assert _marcar(p, monkeypatch, BoxEntry("s", 108, 20, 120, 50)).negrito     # colado no "a"
    assert _marcar(p, monkeypatch, BoxEntry("s", 500, 20, 518, 50)) == Estilo()  # longe
    assert _marcar(p, monkeypatch, BoxEntry("s", 20, 300, 38, 330)) == Estilo()  # outra linha


def test_o_estilo_comum_respeita_o_que_o_usuario_decidiu():
    def box(estilo):
        return Box(1, BoxEntry("a", 0, 0, 5, 5), estilo=estilo)
    decidido = Estilo(negrito=False, decidido=1)
    assert ed._estilo_comum([box(NEGRITO), box(NEGRITO), box(decidido)]) == decidido
    assert ed._estilo_comum([box(NEGRITO), box(Estilo())]) == NEGRITO
    assert ed._estilo_comum([box(Estilo()), box(Estilo())]) == Estilo()


# ---------------------------------------------------------------- digitando

def _cursor(editor, posicao: int, ate=None):
    cursor = editor.textCursor()
    cursor.setPosition(posicao)
    if ate is not None:
        cursor.setPosition(ate, QTextCursor.MoveMode.KeepAnchor)
    editor.setTextCursor(cursor)


@pytest.mark.parametrize(("onde", "tecla"), [
    ((4, None), Qt.Key.Key_Backspace), ((3, None), Qt.Key.Key_Delete),
    ((3, 4), Qt.Key.Key_Delete), ((3, 4), Qt.Key.Key_Backspace), ((3, 4), None)])
def test_na_edicao_de_texto_a_letra_trocada_mantem_a_formatacao(qtbot, onde, tecla):
    """A primeira letra do trecho: o Qt dava à nova o formato da de antes."""
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={
        "text": "ab cde fg", "negrito": [[3, 6]], "italico": [[3, 6]]}))
    area = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(area)
    _cursor(area.editor, *onde)
    if tecla is not None:
        QTest.keyClick(area.editor, tecla)
    QTest.keyClicks(area.editor, "xy")
    area.sincronizar_pagina()
    props = doc.elements[0].propriedades
    assert props["text"] == "ab xyde fg"
    assert props["negrito"] == [[3, 7]] and props["italico"] == [[3, 7]]


def test_apagar_uma_letra_normal_ao_lado_do_negrito_nao_o_espalha(qtbot):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={
        "text": "abcd", "negrito": [[0, 2]]}))
    area = WorkspaceEdicaoTexto(doc)
    qtbot.addWidget(area)
    _cursor(area.editor, 3)
    QTest.keyClick(area.editor, Qt.Key.Key_Backspace)
    QTest.keyClicks(area.editor, "x")
    area.sincronizar_pagina()
    assert doc.elements[0].propriedades["negrito"] == [[0, 2]]


def test_no_documento_a_letra_trocada_aparece_em_negrito_antes_e_depois_do_enter(j):  # noqa: F811
    pagina = _com_negrito(_escrever(j, "ab cde fg"), 2, 5)
    j.pintar_texto()

    def negrito(posicao):
        cursor = QTextCursor(j.texto.document())
        cursor.setPosition(posicao + 1)
        return cursor.charFormat().fontWeight() >= 600
    assert negrito(3)
    _cursor(j.texto, 4)
    QTest.keyClick(j.texto, Qt.Key.Key_Backspace)
    QTest.keyClicks(j.texto, "x")
    assert negrito(3) and j.texto.tem_sessao
    QTest.keyClick(j.texto, Qt.Key.Key_Return)
    assert j.texto.toPlainText() == "ab xde fg" and pagina.boxes[2].estilo.negrito
    assert [negrito(k) for k in (0, 3, 4, 5, 7)] == [False, True, True, True, False]
