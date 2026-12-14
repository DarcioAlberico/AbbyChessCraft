from abbychess.exportador_editorial import exportar_todos
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def test_m9_exporta_quatro_formatos_e_valida(tmp_path):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("heading", propriedades={"text": "Capítulo", "nivel": 1}))
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "Texto"}))
    resultado = exportar_todos(doc, tmp_path, titulo="Livro", autor="Autora")
    assert set(resultado["caminhos"]) == {"docx", "epub", "html", "pdf"}
    assert all(not problemas for problemas in resultado["problemas"].values())
    assert all(caminho.is_file() for caminho in resultado["caminhos"].values())
