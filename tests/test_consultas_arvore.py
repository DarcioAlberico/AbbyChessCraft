import pytest
from abbychess.exportador_editorial import exportar_html
from abbychess.modelo_editorial import ElementoEditorial, novo_documento, tem_origem

def test_consultas_de_tipo_e_recursos():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("image", propriedades={"resource": "a.png"}))
    doc.inserir(ElementoEditorial("paragraph"))
    assert len(doc.elementos_do_tipo("image")) == 1
    assert doc.recursos_referenciados() == ("a.png",)
    with pytest.raises(ValueError):
        doc.elementos_do_tipo("invalido")

def test_tem_origem_e_quebra_html_semantica():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("page_break"))
    e = ElementoEditorial("paragraph", origem={"pid": 1})
    doc.inserir(e)
    assert tem_origem(e) and "data-page-break='true'" in exportar_html(doc, titulo="T")
