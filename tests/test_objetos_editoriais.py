import pytest
from abbychess.modelo_editorial import (HistoricoEditorial, inserir_diagrama, inserir_imagem,
    inserir_tabela, novo_documento)

def test_objetos_sao_atomicos_e_tem_recurso_externo():
    doc = novo_documento("p")
    diagrama = inserir_diagrama(doc, fen="8/8/8/8/8/8/8/8 w - - 0 1", legenda="Posição", indice=0)
    imagem = inserir_imagem(doc, "recorte.png", alt="Recorte", indice=1)
    tabela = inserir_tabela(doc, [["A", "B"]], indice=2)
    assert [e.id for e in doc.elements] == [diagrama, imagem, tabela]
    assert doc.elements[0].propriedades["alt"]
    assert doc.elements[1].propriedades["resource"] == "recorte.png"

def test_tabela_irregular_e_recurso_absoluto_falham(tmp_path):
    doc = novo_documento("p")
    with pytest.raises(ValueError):
        inserir_tabela(doc, [["a"], ["b", "c"]])
    with pytest.raises(ValueError):
        inserir_imagem(doc, str(tmp_path / "x.png"), alt="x")
