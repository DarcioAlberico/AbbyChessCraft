import pytest
from abbychess.exportador_editorial import exportar_html, exportar_pdf, validar_exportacao
from abbychess.modelo_editorial import ElementoEditorial, novo_documento
from abbychess.relatorio_editorial import analisar

def test_ids_tipo_recursos_unicos_e_relatorio_manual():
    doc = novo_documento("p")
    e = ElementoEditorial("paragraph", origem={"pid": 1})
    doc.inserir(e); doc.inserir(ElementoEditorial("image", propriedades={"resource": "a.png"}))
    doc.inserir(ElementoEditorial("image", propriedades={"resource": "a.png"}))
    assert doc.ids_da_pagina(1) == (e.id,)
    assert doc.elementos_com_origem("paragraph") == (e,)
    assert doc.recursos_referenciados() == ("a.png",)
    assert analisar(doc).elementos_manuais == 2

def test_html_sem_imagem_e_pdf_validado(tmp_path):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "x"}))
    assert "aria-label" not in exportar_html(doc, titulo="T")
    caminho = tmp_path / "x.pdf"; exportar_pdf(doc, caminho)
    assert validar_exportacao(caminho, "pdf") == []

def test_workspace_seleciona_por_indice(qtbot):
    from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
    doc = novo_documento("p"); doc.inserir(ElementoEditorial("paragraph"))
    widget = WorkspaceEdicaoTexto(doc); qtbot.addWidget(widget)
    assert widget.selecionar_indice(0) is False and not widget.selecionar_indice(4)
