from abbychess.exportador_editorial import paginas_do_documento
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def test_arvore_editorial_vira_intermediario_comum():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("heading", propriedades={"text": "Capítulo", "nivel": 1}))
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "Texto."}))
    doc.inserir(ElementoEditorial("page_break"))
    doc.inserir(ElementoEditorial("table", propriedades={"rows": [["a", "b"]]}))
    paginas = paginas_do_documento(doc)
    assert len(paginas) == 2
    assert paginas[0].blocos[0].titulo and paginas[0].blocos[1].texto == "Texto."
    assert paginas[1].blocos[0].linhas == [["a", "b"]]
