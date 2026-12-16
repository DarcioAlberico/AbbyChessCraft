"""A primeira abertura do modo de edição importa o livro fora da tela (roadmap M4, a medida
de carga): no projeto do Aagaard, com 62 páginas lidas, ela parava a janela por 30,8 s."""

from __future__ import annotations

from tests.ajudantes import _esperar, _escrever
from tests.fixturas_janela import janela  # noqa: F401


def _ler(janela, texto):
    janela.pagina._gravar(_escrever(janela, texto))


def _fechar(janela):
    edicao = janela._janela_edicao_texto
    edicao.workspace.sujo = False
    edicao.close()


def test_a_primeira_abertura_importa_fora_da_tela(app, janela):
    _ler(janela, "Texto da leitura")
    janela.abrir_modo_edicao_texto()
    assert getattr(janela, "_janela_edicao_texto", None) is None, \
        "a importação do livro rodou na tela"
    _esperar(app, janela)
    edicao = janela._janela_edicao_texto
    assert "Texto da leitura" in edicao.workspace.editor.toPlainText()
    assert (janela.projeto.pasta / "edicao" / "documento-editorial.json").is_file()
    _fechar(janela)


def test_pedir_de_novo_durante_a_importacao_nao_importa_duas_vezes(app, janela, monkeypatch):
    from abbychess import exportar

    _ler(janela, "Texto da leitura")
    chamadas = []
    original = exportar.paginas_do_projeto
    # Conta só a leitura do livro inteiro: a revisão de uma página (o aviso de página
    # mudada) pede `indices=[pid]`.
    def contando(*a, **k):
        if "indices" not in k:
            chamadas.append(1)
        return original(*a, **k)

    monkeypatch.setattr(exportar, "paginas_do_projeto", contando)
    janela.abrir_modo_edicao_texto()
    janela.abrir_modo_edicao_texto()
    _esperar(app, janela)
    assert len(chamadas) == 1
    assert janela._janela_edicao_texto is not None
    _fechar(janela)


def test_a_edicao_gravada_abre_na_hora(app, janela):
    _ler(janela, "Texto da leitura")
    janela.abrir_modo_edicao_texto()
    _esperar(app, janela)
    _fechar(janela)
    janela.abrir_modo_edicao_texto()
    assert janela._janela_edicao_texto is not None
    _fechar(janela)
