"""A edição de texto não perde trabalho: o que está por salvar vai, de tempos em tempos, a um
rascunho ao lado do documento (salvar continua sendo do usuário), que é oferecido de volta se a
sessão não terminou; e antes de recriar a partir do OCR fica uma cópia do que havia."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QMainWindow, QMessageBox

from abbychess import gravacao as gv
from abbychess.app import edicao_texto_na_janela
from abbychess.app.edicao_texto_na_janela import EdicaoTextoNaJanela
from abbychess.app.rascunho_da_edicao import caminho_antes_de_recriar, caminho_do_rascunho
from abbychess.modelo_editorial import ElementoEditorial, abrir, novo_documento, salvar


class _Janela(EdicaoTextoNaJanela, QMainWindow):
    def __init__(self, projeto):
        super().__init__()
        self.projeto, self.pagina, self.fonte = projeto, None, None


@pytest.fixture
def principal(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(edicao_texto_na_janela, "_ler_a_revisao", lambda *_a: None)
    pasta = tmp_path / "Livro"
    destino = pasta / "edicao" / "documento-editorial.json"
    documento = novo_documento("Livro")
    documento.inserir(ElementoEditorial("paragraph", propriedades={"text": "salvo"}))
    salvar(documento, destino)
    janela = _Janela(SimpleNamespace(pasta=pasta))
    qtbot.addWidget(janela)
    janela.destino = destino
    yield janela
    aberta = getattr(janela, "_janela_edicao_texto", None)
    if aberta is not None:
        aberta.workspace.sujo = False
        aberta.close()


def _responder(monkeypatch, resposta):
    perguntas = []
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **_k: perguntas.append(a[2]) or resposta)
    return perguntas


def _abrir(principal):
    principal._abrir_edicao_gravada("Livro", principal.destino)
    return principal._janela_edicao_texto


def _texto(caminho):
    return abrir(caminho).elements[0].texto


def _digitar_e_cair(principal, texto):
    """Digita, deixa o rascunho ser gravado e some sem fechar a janela (a queda)."""
    edicao = _abrir(principal)
    edicao.workspace.editor.insertPlainText(texto)
    edicao.rascunho.gravar()
    edicao.workspace.sujo = False
    edicao.fechada.disconnect()
    edicao.close()
    principal._janela_edicao_texto = None


def test_o_rascunho_nao_salva_o_documento(principal):
    edicao = _abrir(principal)
    edicao.workspace.editor.insertPlainText("NOVO ")
    edicao.rascunho.gravar()
    assert _texto(caminho_do_rascunho(principal.destino)) == "NOVO salvo"
    assert _texto(principal.destino) == "salvo"
    assert edicao.workspace.sujo


def test_sem_alteracao_nao_ha_rascunho(principal):
    edicao = _abrir(principal)
    edicao.rascunho.gravar()
    assert not caminho_do_rascunho(principal.destino).exists()


def test_o_relogio_grava_o_rascunho_sozinho(principal, qtbot):
    edicao = _abrir(principal)
    edicao.rascunho.relogio.setInterval(10)
    edicao.workspace.editor.insertPlainText("NOVO ")
    qtbot.waitUntil(caminho_do_rascunho(principal.destino).exists, timeout=5000)


def test_salvar_apaga_o_rascunho(principal):
    edicao = _abrir(principal)
    edicao.workspace.editor.insertPlainText("NOVO ")
    edicao.rascunho.gravar()
    edicao.workspace.solicitar_salvamento()
    assert not caminho_do_rascunho(principal.destino).exists()


def test_fechar_descartando_apaga_o_rascunho(principal, monkeypatch):
    edicao = _abrir(principal)
    edicao.workspace.editor.insertPlainText("NOVO ")
    edicao.rascunho.gravar()
    _responder(monkeypatch, QMessageBox.StandardButton.Discard)
    assert edicao.close()
    assert not caminho_do_rascunho(principal.destino).exists()


def test_depois_da_queda_o_rascunho_volta_por_salvar(principal, monkeypatch):
    _digitar_e_cair(principal, "NOVO ")
    perguntas = _responder(monkeypatch, QMessageBox.StandardButton.Yes)
    edicao = _abrir(principal)
    assert len(perguntas) == 1
    assert "NOVO salvo" in edicao.workspace.editor.toPlainText()
    assert edicao.workspace.sujo and _texto(principal.destino) == "salvo"


def test_recusar_o_rascunho_o_apaga(principal, monkeypatch):
    _digitar_e_cair(principal, "NOVO ")
    _responder(monkeypatch, QMessageBox.StandardButton.No)
    edicao = _abrir(principal)
    assert "NOVO" not in edicao.workspace.editor.toPlainText()
    assert not caminho_do_rascunho(principal.destino).exists()


def test_projeto_so_leitura_nao_tem_rascunho(principal):
    pasta = principal.projeto.pasta
    gv.proteger(pasta)
    try:
        edicao = _abrir(principal)
        edicao.workspace.editor.insertPlainText("NOVO ")
        edicao.rascunho.gravar()
        assert not caminho_do_rascunho(principal.destino).exists()
    finally:
        gv.liberar(pasta)


def test_recriar_o_livro_guarda_o_que_havia(principal, monkeypatch):
    edicao = _abrir(principal)
    edicao.workspace.editor.insertPlainText("NAO SALVO ")
    monkeypatch.setattr(principal, "_importar_livro", lambda *_a: novo_documento("Livro"),
                        raising=False)
    principal.config = SimpleNamespace(setValue=lambda *_a: None)
    _responder(monkeypatch, QMessageBox.StandardButton.Yes)
    principal._reimportar_editorial("impressas")
    assert _texto(caminho_antes_de_recriar(principal.destino)) == "NAO SALVO salvo"


def test_sem_a_copia_nao_recria(principal, monkeypatch):
    edicao = _abrir(principal)
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: avisos.append(a[2]))
    _responder(monkeypatch, QMessageBox.StandardButton.Yes)

    def disco_cheio(*_a):
        raise OSError("disco cheio")

    monkeypatch.setattr(gv, "_fsync", disco_cheio)
    monkeypatch.setattr(principal, "_importar_livro", lambda *_a: pytest.fail("recriou"),
                        raising=False)
    principal._reimportar_editorial("impressas")
    assert avisos and "salvo" in edicao.workspace.editor.toPlainText()
