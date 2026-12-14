import json
import pytest
from abbychess.modelo_editorial import (ElementoEditorial, DocumentoEditorial, abrir,
    novo_documento, salvar)

def test_documento_editorial_preserva_estrutura_estavel(tmp_path):
    caminho = tmp_path / "edicao" / "documento-editorial.json"
    documento = novo_documento("livro-1", {2: "abc"})
    elemento = ElementoEditorial("paragraph", propriedades={"text": "Olá"}, origem={"pid": 2})
    documento.inserir(elemento)
    salvar(documento, caminho)
    reaberto = abrir(caminho)
    assert reaberto.project_id == "livro-1"
    assert reaberto.source_revision == {2: "abc"}
    assert reaberto.elements[0].id == elemento.id
    assert reaberto.elements[0].propriedades["text"] == "Olá"

def test_salvar_faz_backup_da_versao_anterior(tmp_path):
    caminho = tmp_path / "documento-editorial.json"
    salvar(novo_documento("a"), caminho)
    segundo = novo_documento("b")
    salvar(segundo, caminho)
    assert json.loads(caminho.with_suffix(".json.bak").read_text())["project_id"] == "a"
    assert abrir(caminho).project_id == "b"

@pytest.mark.parametrize("data", [{}, {"schema_version": 1}])
def test_documento_incompleto_falha_sem_sobrescrever(tmp_path, data):
    caminho = tmp_path / "ruim.json"
    caminho.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="incompleto"):
        abrir(caminho)

def test_ids_repetidos_falham():
    a = ElementoEditorial("paragraph", id="x")
    with pytest.raises(ValueError, match="repetidos"):
        DocumentoEditorial("p", elements=[a, ElementoEditorial("note", id="x")])
