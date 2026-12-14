import pytest
from abbychess.exportador_editorial import exportar_html, exportar_pdf
from abbychess.migracoes_editoriais import copiar_recurso
from abbychess.modelo_editorial import DocumentoEditorial, ElementoEditorial, novo_documento
from abbychess.relatorio_editorial import analisar

def test_revision_invalida_e_schema_negativo_falham():
    with pytest.raises(ValueError):
        novo_documento("")
    with pytest.raises(ValueError):
        DocumentoEditorial("p", schema_version=-1)

def test_html_tem_descricao_e_pdf_tem_titulo(tmp_path):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "x"}))
    assert "name='description'" in exportar_html(doc, titulo="Livro")
    caminho = tmp_path / "a.pdf"
    exportar_pdf(doc, caminho)
    import fitz
    with fitz.open(caminho) as pdf:
        assert pdf.metadata["title"] == "Documento editorial"

def test_relatorio_conta_manuais():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph"))
    assert analisar(doc).elementos_manuais == 1

def test_recurso_com_nome_vazio_falha(tmp_path):
    origem = tmp_path / "x"
    origem.write_bytes(b"x")
    with pytest.raises(ValueError):
        copiar_recurso(origem, tmp_path / "r", nome="")
