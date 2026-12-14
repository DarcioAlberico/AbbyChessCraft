import pytest
from abbychess.exportador_editorial import exportar_pdf, exportar_html
from abbychess.migracoes_editoriais import migrar_arquivo
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def test_nao_revisados_e_secao_com_titulo():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("section", propriedades={"title": "Capítulo"}))
    doc.inserir(ElementoEditorial("paragraph", metadados={"nao_revisada": True}))
    assert len(doc.elementos_nao_revisados()) == 1
    assert "data-title='Capítulo'" in exportar_html(doc, titulo="T")

def test_pdf_recusa_margem_invalida(tmp_path):
    doc = novo_documento("p"); doc.inserir(ElementoEditorial("paragraph"))
    with pytest.raises(ValueError):
        exportar_pdf(doc, tmp_path / "x.pdf", margem=400)

def test_migracao_nao_aceita_mesmo_arquivo(tmp_path):
    caminho = tmp_path / "x.json"; caminho.write_text('{"schema_version": 1}', encoding="utf-8")
    with pytest.raises(ValueError):
        migrar_arquivo(caminho, caminho)
