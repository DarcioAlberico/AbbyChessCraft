"""Recriar o livro e exportar a edição rodam no executor: a tela não para, e o que se digita
enquanto isso não se perde."""

from __future__ import annotations

import threading
import zipfile

import pytest
from PySide6.QtWidgets import QFileDialog, QMessageBox

from abbychess import exportador_editorial as ee
from abbychess import exportar
from abbychess.app import edicao_texto_na_janela
from abbychess.app import tarefas_da_edicao as te
from abbychess.app.edicao_texto_na_janela import CHAVE_DAS_LINHAS
from abbychess.app.rascunho_da_edicao import caminho_antes_de_recriar
from abbychess.modelo_editorial import abrir
from tests.ajudantes import _escrever, _esperar
from tests.fixturas_janela import janela  # noqa: F401


@pytest.fixture
def edicao(app, janela):  # noqa: F811
    janela.pagina._gravar(_escrever(janela, "Texto da leitura"))
    janela.abrir_modo_edicao_texto()
    _esperar(app, janela)
    aberta = janela._janela_edicao_texto
    yield aberta
    janela.config.remove(CHAVE_DAS_LINHAS)      # a escolha lembrada é das outras janelas também
    _fechar(janela)


def _fechar(principal):
    aberta = getattr(principal, "_janela_edicao_texto", None)
    if aberta is not None:
        aberta.workspace.sujo = False
        aberta.close()


def _texto(edicao):
    return edicao.workspace.editor.toPlainText()


def _copia(principal):
    destino = principal.projeto.pasta / "edicao" / "documento-editorial.json"
    return " ".join(e.propriedades.get("text", "")
                    for e in abrir(caminho_antes_de_recriar(destino)).elements)


def _escolher(monkeypatch, destino):
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a: (str(destino), ""))


def _anotar_a_thread(monkeypatch, alvo, nome):
    """A função roda como antes e deixa anotado em que thread rodou."""
    original, threads = getattr(alvo, nome), []

    def anotada(*a, **k):
        if "indices" not in k:                  # a revisão de uma página é outra leitura
            threads.append(threading.current_thread())
        return original(*a, **k)
    monkeypatch.setattr(alvo, nome, anotada)
    return threads


def test_recriar_o_livro_le_fora_da_tela(app, janela, edicao, monkeypatch):  # noqa: F811
    edicao.workspace.editor.insertPlainText("DIGITADO ")
    threads = _anotar_a_thread(monkeypatch, exportar, "paginas_do_projeto")
    janela._reimportar_editorial("impressas")
    _esperar(app, janela)
    assert threads and threads[0] is not threading.main_thread()
    assert "Texto da leitura" in _texto(edicao) and "DIGITADO" not in _texto(edicao)
    assert edicao.workspace.documento.linhas == "impressas"
    assert "DIGITADO" in _copia(janela)


def test_o_que_se_digita_durante_a_leitura_vai_para_a_copia(app, janela, edicao):  # noqa: F811
    janela._reimportar_editorial("impressas")
    assert "Recriando" in edicao.workspace.estado.text()
    edicao.workspace.editor.insertPlainText("NO MEIO ")
    _esperar(app, janela)
    assert "NO MEIO" not in _texto(edicao)
    assert "NO MEIO" in _copia(janela)


def test_se_a_copia_da_chegada_falha_nao_recria(app, janela, edicao, monkeypatch):  # noqa: F811
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: avisos.append(a[2]))
    janela._reimportar_editorial("impressas")
    edicao.workspace.editor.insertPlainText("NO MEIO ")

    def disco_cheio(*_a, **_k):
        raise OSError("disco cheio")
    with monkeypatch.context() as m:            # só a cópia falha: o projeto ainda grava ao fechar
        m.setattr(edicao_texto_na_janela, "salvar", disco_cheio)
        _esperar(app, janela)
    assert avisos and "NO MEIO" in _texto(edicao)


def test_recriar_duas_vezes_le_uma(app, janela, edicao, monkeypatch):  # noqa: F811
    threads = _anotar_a_thread(monkeypatch, exportar, "paginas_do_projeto")
    janela._reimportar_editorial("impressas")
    janela._reimportar_editorial("impressas")
    _esperar(app, janela)
    assert len(threads) == 1
    janela._reimportar_editorial("impressas")       # acabou: dá para pedir de novo
    _esperar(app, janela)
    assert len(threads) == 2


@pytest.mark.erro_esperado
def test_recriar_que_falha_avisa_e_deixa_a_edicao(app, janela, edicao, monkeypatch):  # noqa: F811
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: avisos.append(a[2]))
    edicao.workspace.editor.insertPlainText("DIGITADO ")

    def quebrada(*_a, **_k):
        raise ValueError("a página 3 não abriu")
    with monkeypatch.context() as m:
        m.setattr(exportar, "paginas_do_projeto", quebrada)
        janela._reimportar_editorial("impressas")
        _esperar(app, janela)
    assert "a página 3 não abriu" in avisos[0]
    assert "DIGITADO" in _texto(edicao) and not edicao.recriando


def test_fechar_a_edicao_durante_a_leitura_nao_a_reabre(app, janela, edicao):  # noqa: F811
    janela._reimportar_editorial("impressas")
    _fechar(janela)
    _esperar(app, janela)
    assert getattr(janela, "_janela_edicao_texto", None) is not edicao


@pytest.mark.parametrize("formato", ["docx", "epub", "html"])
def test_exportar_sai_fora_da_tela(app, janela, edicao, tmp_path, monkeypatch, formato):  # noqa: F811
    destino = tmp_path / f"saida.{formato}"
    _escolher(monkeypatch, destino)
    threads = []
    original = te._EXPORTADORES[formato]
    monkeypatch.setitem(te._EXPORTADORES, formato, lambda *a, **k: (
        threads.append(threading.current_thread()), original(*a, **k)))
    edicao.workspace.editor.insertPlainText("ANTES ")
    janela._exportar_editorial(formato)
    edicao.workspace.editor.insertPlainText("DEPOIS ")
    _esperar(app, janela)
    assert threads[0] is not threading.main_thread()
    assert ee.validar_exportacao(destino, formato) == []
    texto = _texto_do_arquivo(destino, formato)
    assert "ANTES" in texto and "DEPOIS" not in texto
    assert "DEPOIS" in _texto(edicao)
    assert "Exportado" in edicao.workspace.estado.text()


def _texto_do_arquivo(caminho, formato):
    if formato == "html":
        return caminho.read_text(encoding="utf-8")
    with zipfile.ZipFile(caminho) as z:
        return "".join(z.read(n).decode("utf-8") for n in z.namelist()
                       if n.endswith(("xml", "html")))


@pytest.mark.erro_esperado
def test_exportar_que_falha_avisa(app, janela, edicao, tmp_path, monkeypatch):  # noqa: F811
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: avisos.append(a[2]))
    _escolher(monkeypatch, tmp_path / "saida.docx")

    def quebrado(*_a, **_k):
        raise OSError("sem espaço")
    monkeypatch.setitem(te._EXPORTADORES, "docx", quebrado)
    janela._exportar_editorial("docx")
    _esperar(app, janela)
    assert "sem espaço" in avisos[0]
    assert "Não foi exportado" in edicao.workspace.estado.text()


def test_fechar_a_edicao_durante_a_exportacao_termina_o_arquivo(
        app, janela, edicao, tmp_path, monkeypatch):  # noqa: F811
    destino = tmp_path / "saida.docx"
    _escolher(monkeypatch, destino)
    janela._exportar_editorial("docx")
    _fechar(janela)
    _esperar(app, janela)
    assert ee.validar_exportacao(destino, "docx") == []
