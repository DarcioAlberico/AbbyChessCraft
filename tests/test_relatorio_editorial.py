from abbychess.modelo_editorial import ElementoEditorial, novo_documento
from abbychess.relatorio_editorial import analisar

def test_relatorio_lista_origem_recursos_paginas_e_objetos(tmp_path):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "manual"}))
    doc.inserir(ElementoEditorial("image", propriedades={"resource": "x.png"}))
    doc.inserir(ElementoEditorial("table", propriedades={"rows": [["x"]]}))
    relatorio = analisar(doc, tmp_path)
    assert len(relatorio.elementos_sem_origem) == 3
    assert relatorio.recursos_ausentes == ["recurso ausente: x.png"]
    assert (relatorio.paginas_geradas, relatorio.imagens, relatorio.tabelas) == (1, 1, 1)
    assert "recurso(s) ausente(s)" in relatorio.linhas()[2]
