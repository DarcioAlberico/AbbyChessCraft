from abbychess.modelo_editorial import ESTILOS_INICIAIS, estilos_iniciais, novo_documento

def test_documento_novo_tem_os_estilos_do_spec():
    estilos = estilos_iniciais()
    assert tuple(estilos) == ESTILOS_INICIAIS
    assert all("font" in valor and "size" in valor for valor in estilos.values())
    assert set(novo_documento("p").styles) == set(ESTILOS_INICIAIS)
