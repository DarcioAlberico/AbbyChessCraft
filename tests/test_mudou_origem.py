from abbychess.edicao_fase_zero import casos_sinteticos
from abbychess.importador_editorial import importar_paginas
from abbychess.modelo_editorial import mudou_desde_origem

def test_marca_mudanca_editorial_sem_alterar_origem():
    doc = importar_paginas("p", casos_sinteticos())
    elemento = next(e for e in doc.elements if e.tipo == "paragraph")
    assert not mudou_desde_origem(elemento)
    elemento.propriedades["text"] += " editado"
    assert mudou_desde_origem(elemento)
    assert elemento.metadados["texto_origem"] not in elemento.propriedades["text"][-8:]
