import pytest
from abbychess.exportador_editorial import exportar_html, exportar_com_relatorio
from abbychess.modelo_editorial import ElementoEditorial, documento_vazio, novo_documento
from abbychess.relatorio_editorial import analisar

def test_documento_vazio_ignora_quebras():
    doc = novo_documento("p")
    assert documento_vazio(doc)

def test_html_incorpora_recurso_de_imagem():
    doc = novo_documento("p")
    e = ElementoEditorial("image", propriedades={"alt": "figura"})
    doc.inserir(e)
    assert "data:image/png;base64" in exportar_html(doc, titulo="T", recursos={e.id: b"png"})

def test_relatorio_conta_elemento_editado():
    doc = novo_documento("p")
    e = ElementoEditorial("paragraph", propriedades={"text": "novo"},
                          metadados={"texto_origem": "velho"})
    doc.inserir(e)
    assert analisar(doc).elementos_editados == 1

def test_exportacao_recusa_documento_vazio(tmp_path):
    with pytest.raises(ValueError, match="vazio"):
        exportar_com_relatorio(novo_documento("p"), tmp_path / "a.docx", formato="docx", titulo="T")
