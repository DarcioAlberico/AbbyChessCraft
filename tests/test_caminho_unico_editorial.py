from pathlib import Path
from abbychess.edicao_fase_zero import casos_sinteticos
from abbychess.exportador_editorial import paginas_do_projeto_editorial
from abbychess.modelo_editorial import novo_documento, salvar

class ProjetoFalso:
    pasta = Path("C:/livro")

def test_caminho_salvo_reabre_arvore(tmp_path):
    caminho = tmp_path / "documento-editorial.json"
    doc = novo_documento("livro")
    doc.inserir(__import__("abbychess.modelo_editorial", fromlist=["ElementoEditorial"]).ElementoEditorial(
        "paragraph", propriedades={"text": "editorial"}))
    salvar(doc, caminho)
    paginas = paginas_do_projeto_editorial(ProjetoFalso(), None, caminho=caminho)
    assert paginas[0].blocos[0].texto == "editorial"
