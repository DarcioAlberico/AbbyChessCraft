import fitz
from abbychess.exportador_editorial import exportar_pdf, paginas_do_documento
from abbychess.layout_editorial import LayoutEditorial
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def test_pdf_consumo_layout_paisagem_e_cabecalho(tmp_path):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "x"}))
    antes = doc.ordem_ids
    caminho = tmp_path / "paisagem.pdf"
    exportar_pdf(doc, caminho, layout=LayoutEditorial("pagina", orientacao="paisagem",
                                                       cabecalho="Livro", rodape="Fim"))
    with fitz.open(caminho) as pdf:
        assert pdf[0].rect.width > pdf[0].rect.height
    assert doc.ordem_ids == antes

def test_fluxo_e_pagina_materializam_a_mesma_arvore():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "x"}))
    assert [p.blocos[0].texto for p in paginas_do_documento(doc)] == ["x"]
