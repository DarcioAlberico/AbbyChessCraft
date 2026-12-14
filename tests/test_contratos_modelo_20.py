import pytest
from abbychess.modelo_editorial import ElementoEditorial, HistoricoEditorial, novo_documento

def test_elemento_expoe_texto_e_ordem_de_ids():
    doc = novo_documento("p")
    e = ElementoEditorial("paragraph", propriedades={"text": "a"})
    doc.inserir(e)
    assert e.texto == "a" and doc.ordem_ids == (e.id,)
    e.definir_texto("b")
    assert e.texto == "b"

def test_insercao_com_indice_invalido_nao_muda_modelo():
    doc = novo_documento("p")
    with pytest.raises(IndexError):
        doc.inserir(ElementoEditorial("paragraph"), 2)
    assert not doc.elements

def test_historico_expoe_capacidades():
    h = HistoricoEditorial(novo_documento("p"))
    assert not h.tem_desfazer and not h.tem_refazer
