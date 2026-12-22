from abbychess.edicao_fase_zero import casos_sinteticos
from abbychess.importador_editorial import criar_edicao
from abbychess.modelo_editorial import abrir

def test_primeira_criacao_preserva_revisoes_e_elementos(tmp_path):
    caminho = tmp_path / "edicao" / "documento-editorial.json"
    criado = criar_edicao("livro", casos_sinteticos(), caminho)
    aberto = abrir(caminho)
    assert aberto.source_revision == criado.source_revision
    assert any(elemento.origem for elemento in aberto.elements if elemento.tipo != "page_break")
