import pytest
from abbychess.layout_editorial import LayoutEditorial
from abbychess.modelo_editorial import ElementoEditorial, novo_documento
from abbychess.relatorio_editorial import analisar

def test_estilos_em_uso_e_orientacao():
    doc = novo_documento("p")
    e = ElementoEditorial("paragraph", estilo="Nota")
    doc.inserir(e)
    assert e.tem_estilo and doc.estilos_em_uso == ("Nota",)
    assert LayoutEditorial("pagina", orientacao="paisagem").to_dict()["orientacao"] == "paisagem"
    assert analisar(doc).estilos_count == 1

def test_orientacao_invalida_falha():
    with pytest.raises(ValueError):
        LayoutEditorial(orientacao="diagonal")

def test_workspace_define_orientacao(qtbot):
    from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
    widget = WorkspaceEdicaoTexto(novo_documento("p")); qtbot.addWidget(widget)
    widget.definir_orientacao("paisagem")
    assert widget.layout_editorial.orientacao == "paisagem"
