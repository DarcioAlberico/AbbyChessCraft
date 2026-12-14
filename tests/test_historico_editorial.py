from abbychess.modelo_editorial import (ElementoEditorial, HistoricoEditorial,
    formatar, mover, novo_documento)

def test_comandos_editoriais_sao_reversiveis_e_preservam_id():
    doc = novo_documento("p")
    a = ElementoEditorial("paragraph", propriedades={"text": "a"})
    b = ElementoEditorial("paragraph", propriedades={"text": "b"})
    doc.inserir(a); doc.inserir(b)
    h = HistoricoEditorial(doc)
    h.executar(formatar, a.id, text="editado")
    h.executar(mover, a.id, 1)
    assert [e.id for e in doc.elements] == [b.id, a.id]
    assert h.desfazer() and [e.id for e in doc.elements] == [a.id, b.id]
    assert h.desfazer() and doc.elements[0].propriedades["text"] == "a"
    assert h.refazer() and doc.elements[0].propriedades["text"] == "editado"
    assert h.refazer() and [e.id for e in doc.elements] == [b.id, a.id]

def test_operacao_nova_limpa_refazer():
    doc = novo_documento("p")
    h = HistoricoEditorial(doc)
    h.executar(lambda d, e: d.inserir(e), ElementoEditorial("note"))
    assert h.desfazer() and not doc.elements
    h.executar(lambda d, e: d.inserir(e), ElementoEditorial("caption"))
    assert not h.refazer()
