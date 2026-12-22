from abbychess.edicao_fase_zero import casos_sinteticos
from abbychess.importador_editorial import criar_edicao
from abbychess.modelo_editorial import abrir

def test_criar_edicao_importa_e_grava(tmp_path):
    caminho = tmp_path / "edicao" / "documento-editorial.json"
    documento = criar_edicao("p", casos_sinteticos(), caminho)
    reaberto = abrir(caminho)
    assert reaberto.project_id == "p"
    assert len(reaberto.elements) == len(documento.elements)
    assert reaberto.source_revision
