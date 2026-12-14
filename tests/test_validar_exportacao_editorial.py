from abbychess.exportador_editorial import exportar_com_relatorio
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def test_exportar_com_relatorio_valida_docx(tmp_path):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "texto"}))
    destino, avisos, problemas = exportar_com_relatorio(doc, tmp_path / "a.docx", formato="docx", titulo="T")
    assert destino.is_file() and not problemas and avisos
