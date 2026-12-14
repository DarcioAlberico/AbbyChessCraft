from abbychess.edicao_fase_zero import casos_sinteticos
from abbychess.importador_editorial import importar_paginas

def test_importador_preserva_faixa_de_glifos_disponivel():
    doc = importar_paginas("p", casos_sinteticos())
    paragrafo = next(e for e in doc.elements if e.tipo == "paragraph")
    assert paragrafo.origem["gid_inicio"] == 101
    assert paragrafo.origem["gid_fim"] == 101
