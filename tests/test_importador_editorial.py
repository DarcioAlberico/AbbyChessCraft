from abbychess.edicao_fase_zero import casos_sinteticos
from abbychess.importador_editorial import importar_paginas

def test_importacao_e_deterministica_e_preserva_funcoes():
    paginas = casos_sinteticos()
    a = importar_paginas("p", paginas)
    b = importar_paginas("p", paginas)
    assert [x.to_dict() for x in a.elements] == [x.to_dict() for x in b.elements]
    assert {x.tipo for x in a.elements} >= {"heading", "paragraph", "note", "caption", "diagram", "table", "page_break"}
    assert all(x.origem is not None for x in a.elements if x.tipo != "page_break")

def test_importacao_nao_muda_as_paginas_de_entrada():
    paginas = casos_sinteticos()
    antes = [([getattr(b, "texto", None) for b in p.blocos], p.numero) for p in paginas]
    importar_paginas("p", paginas)
    depois = [([getattr(b, "texto", None) for b in p.blocos], p.numero) for p in paginas]
    assert depois == antes
