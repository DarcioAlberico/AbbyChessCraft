from abbychess.carga_editorial import carregar_editorial, dividir_em_secoes
from abbychess.modelo_editorial import ElementoEditorial, novo_documento


def _documento(tamanho=7):
    documento = novo_documento("carga")
    for indice in range(tamanho):
        documento.inserir(ElementoEditorial("paragraph",
                           propriedades={"text": str(indice)}, estilo="Corpo"))
    return documento


def test_carga_dentro_da_meta_abre_o_livro_inteiro():
    documento = _documento()
    resultado = carregar_editorial(documento, meta_ms=10000)
    assert not resultado.por_secao and len(resultado.documentos) == 1
    assert resultado.documentos[0].ordem_ids == documento.ordem_ids


def test_carga_acima_da_meta_divide_sem_perder_ids_estilos_ou_ordem():
    documento = _documento(7)
    resultado = carregar_editorial(documento, meta_ms=0, tamanho_secao=3)
    assert resultado.por_secao
    partes = resultado.documentos
    assert [e.id for parte in partes for e in parte.elements] == list(documento.ordem_ids)
    assert all(e.estilo == "Corpo" for parte in partes for e in parte.elements)


def test_divisao_de_documento_vazio_e_tamanho_invalido():
    assert len(dividir_em_secoes(novo_documento("vazio"))) == 1
    try:
        dividir_em_secoes(_documento(), 0)
    except ValueError:
        pass
    else:
        raise AssertionError("tamanho zero deveria falhar")
