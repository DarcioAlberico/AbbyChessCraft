import pytest
from abbychess.modelo_editorial import (ElementoEditorial, adicionar_estilo, aplicar_estilo,
    mover, novo_documento, remover_estilo)

def test_estilo_personalizado_pode_ser_criado_e_removido():
    doc = novo_documento("p")
    adicionar_estilo(doc, "Ênfase", {"bold": True})
    remover_estilo(doc, "Ênfase")
    assert "Ênfase" not in doc.styles

def test_estilo_em_uso_nao_pode_ser_removido():
    doc = novo_documento("p")
    e = ElementoEditorial("paragraph")
    doc.inserir(e)
    aplicar_estilo(doc, e.id, "Nota")
    with pytest.raises(ValueError):
        remover_estilo(doc, "Nota")

def test_mover_com_indice_invalido_nao_remove_elemento():
    doc = novo_documento("p")
    e = ElementoEditorial("paragraph")
    doc.inserir(e)
    with pytest.raises(IndexError):
        mover(doc, e.id, 4)
    assert doc.elements == [e]
