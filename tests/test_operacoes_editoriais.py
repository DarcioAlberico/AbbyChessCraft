import pytest
from abbychess.modelo_editorial import (ElementoEditorial, HistoricoEditorial, aplicar_estilo,
    dividir_paragrafo, juntar_blocos, novo_documento)

def test_dividir_juntar_e_aplicar_estilo_sao_transacionais():
    doc = novo_documento("p")
    bloco = ElementoEditorial("paragraph", propriedades={"text": "um dois"})
    doc.inserir(bloco)
    h = HistoricoEditorial(doc)
    h.executar(aplicar_estilo, bloco.id, "Corpo")
    h.executar(dividir_paragrafo, bloco.id, 2)
    segundo = doc.elements[1].id
    assert [e.propriedades["text"] for e in doc.elements] == ["um", " dois"]
    h.executar(juntar_blocos, bloco.id, segundo, "")
    assert doc.elements[0].propriedades["text"] == "um dois"
    assert doc.elements[0].estilo == "Corpo"
    assert h.desfazer() and len(doc.elements) == 2

def test_divisao_invalida_falha():
    doc = novo_documento("p")
    bloco = ElementoEditorial("paragraph", propriedades={"text": "abc"})
    doc.inserir(bloco)
    with pytest.raises(ValueError):
        dividir_paragrafo(doc, bloco.id, 0)
