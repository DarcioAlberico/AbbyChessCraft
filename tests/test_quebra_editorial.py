from abbychess.modelo_editorial import (ElementoEditorial, HistoricoEditorial,
    inserir_quebra_de_pagina, novo_documento)

def test_quebra_de_pagina_e_desfazivel():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "a"}))
    h = HistoricoEditorial(doc)
    h.executar(inserir_quebra_de_pagina, 1)
    assert doc.elements[1].tipo == "page_break"
    assert h.desfazer() and len(doc.elements) == 1
