from abbychess.edicao_fase_zero import (DECISOES_PADRAO, casos_sinteticos,
    revisoes_das_paginas, source_revision, source_revisions, texto_da_pagina)

def test_source_revision_e_por_pagina_e_deterministica():
    assert source_revision("abc") == source_revision("abc")
    assert source_revision("abc") != source_revision("abd")
    assert source_revisions({2: "b", 1: "a"}) == {1: source_revision("a"), 2: source_revision("b")}

def test_casos_sinteticos_cobrem_os_papeis_da_fase_zero():
    paginas = casos_sinteticos()
    assert len(paginas) == 2
    papeis = {getattr(b, "papel", "") for p in paginas for b in p.blocos}
    assert {"nota", "legenda", "cabecalho", "rodape", "corpo"} <= papeis
    assert revisoes_das_paginas(paginas)[0] == source_revision(texto_da_pagina(paginas[0]))

def test_decisoes_padrao_fecham_o_contrato():
    assert DECISOES_PADRAO.documento_por == "livro"
    assert DECISOES_PADRAO.layout_inicial == "fluxo"
    assert DECISOES_PADRAO.caminho_unico_de_texto
    assert DECISOES_PADRAO.motor_pdf == "QTextDocument"
