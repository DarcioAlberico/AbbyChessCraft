from docx import Document
from abbychess.exportador_editorial import exportar_docx, exportar_epub, exportar_html
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def _doc():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("heading", propriedades={"text": "Capítulo", "nivel": 1}))
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "Texto editorial."}))
    return doc

def test_documento_editorial_exporta_docx_epub_e_html(tmp_path):
    docx = tmp_path / "livro.docx"
    epub = tmp_path / "livro.epub"
    exportar_docx(_doc(), docx, titulo="Livro")
    exportar_epub(_doc(), epub, titulo="Livro")
    html = exportar_html(_doc(), titulo="Livro")
    assert Document(str(docx)).paragraphs[0].text == "Capítulo"
    assert epub.stat().st_size > 0
    assert "Texto editorial." in html and "Capítulo" in html
