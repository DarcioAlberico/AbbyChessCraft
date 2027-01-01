"""A edição de texto grava pelo mesmo caminho do resto do projeto (SPEC §4.3): projeto aberto
só para leitura não é tocado, o antivírus que segura o arquivo um instante não derruba o
salvar, e uma falha no meio não deixa recurso pela metade."""

from __future__ import annotations

import pytest

from abbychess import gravacao as gv
from abbychess.modelo_editorial import abrir, novo_documento, salvar
from tests.ajudantes import _esperar, _escrever
from tests.fixturas_janela import janela  # noqa: F401


@pytest.fixture
def so_leitura():
    protegidas = []

    def proteger(pasta):
        pasta.mkdir(parents=True, exist_ok=True)
        gv.proteger(pasta)
        protegidas.append(pasta)
    yield proteger
    for pasta in protegidas:
        gv.liberar(pasta)


def _retrato(pasta):
    return {p.relative_to(pasta).as_posix(): p.read_bytes() if p.is_file() else None
            for p in pasta.rglob("*")}


@pytest.mark.parametrize("ja_existe", [False, True])
def test_salvar_nao_toca_no_projeto_so_leitura(tmp_path, so_leitura, ja_existe):
    destino = tmp_path / "edicao" / "documento-editorial.json"
    if ja_existe:
        salvar(novo_documento("a"), destino)
    so_leitura(tmp_path)
    antes = _retrato(tmp_path)
    with pytest.raises(gv.SomenteLeitura):
        salvar(novo_documento("b"), destino)
    assert _retrato(tmp_path) == antes


def test_salvar_tenta_de_novo_quando_o_arquivo_esta_preso(tmp_path, monkeypatch):
    destino = tmp_path / "edicao" / "documento-editorial.json"
    salvar(novo_documento("a"), destino)
    original, falhas = gv._replace, []

    def preso(origem, alvo):
        if len(falhas) < 2:
            falhas.append(alvo)
            raise PermissionError("antivírus")
        original(origem, alvo)

    monkeypatch.setattr(gv, "_replace", preso)
    salvar(novo_documento("b"), destino)
    assert len(falhas) == 2
    assert abrir(destino).project_id == "b"
    assert abrir(destino.with_suffix(".json.bak")).project_id == "a"
    assert not list(destino.parent.glob("*.tmp"))


def test_recurso_que_falha_no_meio_deixa_o_anterior(app, janela, monkeypatch):
    pasta = janela.projeto.pasta / "edicao" / "recursos"
    janela._gravar_recursos({"d.png": b"antigo"})

    def disco_cheio(*_a):
        raise OSError("disco cheio")

    monkeypatch.setattr(gv, "_fsync", disco_cheio)
    with pytest.raises(OSError):
        janela._gravar_recursos({"d.png": b"novo"})
    assert (pasta / "d.png").read_bytes() == b"antigo"
    assert [p.name for p in pasta.iterdir()] == ["d.png"]


def test_o_modo_de_edicao_abre_o_projeto_so_leitura_sem_gravar(app, janela, so_leitura,
                                                               monkeypatch):
    janela.pagina._gravar(_escrever(janela, "Texto da leitura"))
    pasta = janela.projeto.pasta
    assert janela.projeto.paginas_em_memoria.descarregar(30)   # a página gravada antes da trava
    so_leitura(pasta)
    # Como na abertura real só para leitura: a janela também sabe, e não grava a página.
    monkeypatch.setattr(janela.projeto, "somente_leitura", True)
    antes = _retrato(pasta / "edicao") if (pasta / "edicao").exists() else None

    janela.abrir_modo_edicao_texto()
    _esperar(app, janela)
    edicao = janela._janela_edicao_texto
    assert edicao is not None
    assert "Texto da leitura" in edicao.workspace.editor.toPlainText()

    janela._gravar_recursos({"colada.png": b"imagem"})
    assert janela._recurso_editorial("colada.png") == b"imagem"
    assert (_retrato(pasta / "edicao") if (pasta / "edicao").exists() else None) == antes
    edicao.workspace.sujo = False
    edicao.close()
