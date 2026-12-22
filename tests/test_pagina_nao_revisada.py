from abbychess.edicao_fase_zero import casos_sinteticos
from abbychess.importador_editorial import importar_paginas

def test_importador_marca_elementos_de_pagina_nao_revisada():
    paginas = casos_sinteticos()
    paginas[0].blocos[0].revisao_pendente = True
    doc = importar_paginas("p", paginas)
    primeira = [e for e in doc.elements if e.origem and e.origem.get("pid") == 0]
    assert primeira and all(e.metadados.get("nao_revisada") for e in primeira)
