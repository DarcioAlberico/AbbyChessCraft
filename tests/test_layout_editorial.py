import pytest
from abbychess.layout_editorial import LayoutEditorial, elementos_para_layout
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def test_fluxo_e_pagina_consumem_a_mesma_arvore():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "x"}))
    assert elementos_para_layout(doc, LayoutEditorial("fluxo")) == elementos_para_layout(doc, LayoutEditorial("pagina"))

def test_layout_rejeita_margem_invalida():
    with pytest.raises(ValueError):
        LayoutEditorial("pagina", margem_esquerda=-1)
