from abbychess.exportador_editorial import gravar_html
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def test_gravar_html_e_atomico(tmp_path):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "HTML"}))
    caminho = tmp_path / "livro.html"
    assert gravar_html(doc, caminho, titulo="Livro") == caminho
    assert "HTML" in caminho.read_text(encoding="utf-8")
