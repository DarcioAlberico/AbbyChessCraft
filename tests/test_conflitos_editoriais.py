from abbychess.migracoes_editoriais import paginas_com_origem_mudada
from abbychess.modelo_editorial import novo_documento

def test_conflito_e_detectado_por_pagina():
    doc = novo_documento("p", {1: "a", 2: "b"})
    assert paginas_com_origem_mudada(doc, {1: "a", 2: "c", 3: "d"}) == [2]
