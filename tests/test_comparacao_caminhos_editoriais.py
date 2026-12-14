from pathlib import Path

from core.pagina import PaginaExtraida, Paragrafo
from abbychess.edicao_fase_zero import casos_sinteticos
from abbychess.importador_editorial import importar_paginas
from abbychess.modelo_editorial import salvar
from abbychess.validacao_editorial import comparar_caminhos_editoriais, comparar_paginas_editoriais


class ProjetoFalso:
    pasta = Path("C:/livro")


def test_comparacao_de_paginas_detecta_texto_diferente():
    a = [PaginaExtraida(numero=0, blocos=[Paragrafo("um")])]
    b = [PaginaExtraida(numero=0, blocos=[Paragrafo("dois")])]
    resultado = comparar_paginas_editoriais(a, b)
    assert not resultado["igual"]


def test_dois_caminhos_de_exportacao_sao_iguais(tmp_path, monkeypatch):
    paginas = casos_sinteticos()
    documento = importar_paginas("livro", paginas)
    caminho = tmp_path / "documento-editorial.json"
    salvar(documento, caminho, backup=False)
    monkeypatch.setattr("abbychess.exportar.paginas_do_projeto",
                        lambda _projeto, _fonte: paginas)
    resultado = comparar_caminhos_editoriais(ProjetoFalso(), None, caminho)
    assert resultado["igual"]
