import fitz
from abbychess.exportador_editorial import exportar_pdf, validar_exportacao
from abbychess.modelo_editorial import ElementoEditorial, checksum_documento, novo_documento
from abbychess.relatorio_editorial import analisar

def test_checksum_e_estavel():
    doc = novo_documento("p")
    assert checksum_documento(doc) == checksum_documento(doc)

def test_relatorio_lista_conflito():
    doc = novo_documento("p", {1: "a"})
    assert analisar(doc, revisoes_atuais={1: "b"}).conflitos_origem == [1]

def test_pdf_e_validado_ao_abrir(tmp_path):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "x"}))
    caminho = tmp_path / "x.pdf"
    exportar_pdf(doc, caminho)
    assert validar_exportacao(caminho, "pdf") == []
    with fitz.open(caminho) as arquivo:
        assert arquivo.page_count == 1
