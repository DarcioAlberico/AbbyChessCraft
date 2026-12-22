from abbychess.layout_editorial import LayoutEditorial, renderizar_fluxo, renderizar_pagina
from abbychess.modelo_editorial import ElementoEditorial, inserir_quebra_de_pagina, novo_documento

def test_fluxo_e_pagina_usam_mesmos_ids_e_estilos():
    doc = novo_documento("p")
    titulo = ElementoEditorial("heading", estilo="Título 1", propriedades={"text": "Capítulo"})
    corpo = ElementoEditorial("paragraph", estilo="Corpo", propriedades={"text": "Texto"})
    doc.inserir(titulo); doc.inserir(corpo); inserir_quebra_de_pagina(doc)
    antes = [e.to_dict() for e in doc.elements]
    fluxo = renderizar_fluxo(doc)
    pagina = renderizar_pagina(doc, LayoutEditorial("pagina", cabecalho="Livro", rodape="Fim"))
    assert [x["id"] for x in fluxo] == [x["id"] for x in pagina]
    assert [x["estilo"] for x in fluxo] == [x["estilo"] for x in pagina]
    assert pagina[0]["pagina"] == 0 and pagina[1]["pagina"] == 0
    assert [e.to_dict() for e in doc.elements] == antes

def test_pagina_respeita_quebra_e_cabecalho_rodape():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "a"}))
    inserir_quebra_de_pagina(doc)
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "b"}))
    resultado = renderizar_pagina(doc, LayoutEditorial("pagina", cabecalho="H", rodape="R"))
    assert resultado[0]["pagina"] == 0 and resultado[1]["pagina"] == 1
    assert resultado[1]["cabecalho"] == "H" and resultado[1]["rodape"] == "R"
