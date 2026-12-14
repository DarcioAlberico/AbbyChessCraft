from abbychess.modelo_editorial import ElementoEditorial, novo_documento, salvar, validar_documento

def test_salvar_cria_pasta_de_recursos(tmp_path):
    salvar(novo_documento("p"), tmp_path / "edicao" / "documento-editorial.json")
    assert (tmp_path / "edicao" / "recursos").is_dir()

def test_validacao_recusa_recurso_absoluto_e_binario():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("image", propriedades={"resource": "/tmp/x", "data": b"x"}))
    problemas = validar_documento(doc)
    assert any("não relativo" in p for p in problemas)
    assert any("binário" in p for p in problemas)
