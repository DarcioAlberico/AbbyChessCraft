from abbychess.migracoes_editoriais import resolver_conflito
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

def test_manter_atualiza_revision_sem_apagar_edicao():
    doc = novo_documento("p", {2: "velha"})
    doc.inserir(ElementoEditorial("paragraph", origem={"pid": 2}, propriedades={"text": "editado"}))
    assert resolver_conflito(doc, 2, "manter", "nova") == 0
    assert doc.source_revision[2] == "nova" and len(doc.elements) == 1

def test_recriar_remove_apenas_elementos_da_pagina():
    doc = novo_documento("p", {1: "a", 2: "b"})
    doc.inserir(ElementoEditorial("paragraph", origem={"pid": 1}, propriedades={"text": "a"}))
    doc.inserir(ElementoEditorial("paragraph", origem={"pid": 2}, propriedades={"text": "b"}))
    assert resolver_conflito(doc, 1, "recriar", "nova") == 1
    assert len(doc.elements) == 1 and 1 not in doc.source_revision
