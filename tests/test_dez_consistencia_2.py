import pytest
from abbychess.exportador_editorial import exportar_html, gravar_html, validar_exportacao
from abbychess.modelo_editorial import ElementoEditorial, novo_documento
from abbychess.relatorio_editorial import analisar

def test_pid_negativo_e_selecionar_inexistente(qtbot):
    with pytest.raises(ValueError):
        novo_documento("p", {-1: "x"})
    from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
    widget = WorkspaceEdicaoTexto(novo_documento("p")); qtbot.addWidget(widget)
    assert not widget.selecionar_elemento("ausente") and "não encontrado" in widget.estado.text()

def test_paginas_e_relatorio_preservam_quebras():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("page_break"))
    assert doc.paginas == 2 and analisar(doc).paginas_geradas == 2

def test_html_carrega_estilo_e_validacao(tmp_path):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", estilo="Nota", propriedades={"text": "x"}))
    caminho = tmp_path / "x.html"
    gravar_html(doc, caminho, titulo="T")
    assert "estilo-Nota" in exportar_html(doc, titulo="T")
    assert validar_exportacao(caminho, "html") == []
