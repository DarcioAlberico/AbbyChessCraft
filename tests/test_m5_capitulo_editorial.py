from abbychess.modelo_editorial import (
    ElementoEditorial,
    HistoricoEditorial,
    formatar,
    inserir_quebra_de_pagina,
    mudou_desde_origem,
    novo_documento,
)


def test_capitulo_editorial_tem_formatacao_reversivel_e_marca_de_alteracao():
    documento = novo_documento("capitulo")
    titulo = ElementoEditorial("heading", propriedades={"text": "Capítulo", "nivel": 1},
                               origem={"pid": 0, "line": 0},
                               metadados={"texto_origem": "Capítulo"})
    paragrafo = ElementoEditorial("paragraph", propriedades={"text": "Texto do capítulo"},
                                  origem={"pid": 0, "line": 1},
                                  metadados={"texto_origem": "Texto do capítulo"})
    documento.inserir(titulo)
    documento.inserir(paragrafo)
    historico = HistoricoEditorial(documento)

    historico.executar(formatar, paragrafo.id, alinhamento="justify", recuo=18,
                       espacamento=1.5)
    historico.executar(inserir_quebra_de_pagina, 2)
    paragrafo.definir_texto("Texto revisado do capítulo")

    assert paragrafo.propriedades["alinhamento"] == "justify"
    assert paragrafo.propriedades["recuo"] == 18
    assert paragrafo.propriedades["espacamento"] == 1.5
    assert mudou_desde_origem(paragrafo)
    assert documento.paginas == 2
    assert historico.desfazer()
    assert documento.paginas == 1
