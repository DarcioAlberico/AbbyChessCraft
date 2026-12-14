import fitz
from abbychess.exportador_editorial import exportar_html, exportar_pdf
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def test_pdf_e_html_editorial_usam_a_mesma_ordem(tmp_path):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("heading", propriedades={"text": "Título", "nivel": 1}))
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "Corpo"}))
    pdf = tmp_path / "a.pdf"
    exportar_pdf(doc, pdf)
    html = exportar_html(doc, titulo="Livro")
    assert "Título" in html and html.index("Título") < html.index("Corpo")
    with fitz.open(pdf) as arquivo:
        assert len(arquivo) == 1 and "Título" in "".join(p.get_text() for p in arquivo)
