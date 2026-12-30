"""D-2, CA-D2: a edição do diagrama sobrevive à troca de página, ao fechar e à queda."""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QMessageBox

from abbychess import pagina as pg
from abbychess.app import tabuleiros_em_disco
from abbychess.app.editor_diagrama import EditorDeDiagrama
from abbychess.app.janela import JanelaPrincipal
from abbychess.app.tabuleiros_em_disco import ARQUIVO
from abbychess.diagramas import afirmar_lado
from abbychess.leitor import LeitorDoLivro
from abbychess.projeto import ProjetoDeLivro
from tests.ajudantes import _lido, _pagina_sintetica


@pytest.fixture
def editor(app):
    e = EditorDeDiagrama()
    yield e
    e.deleteLater()


def _alterar(editor) -> None:
    editor.tabuleiro().colocar(4, 4, "Q")


def _casa(editor) -> str:
    casa = editor.tabuleiro().casa(4, 4)
    return casa.simbolo


def test_ca_d2_sair_e_voltar_mantem_a_casa(editor):
    d = _lido()
    editor.abrir([d], pid=7)
    _alterar(editor)
    assert "alterado" in editor.cabecalho.text() or editor.tabuleiro().pode_desfazer
    editor.fechar()                                       # PgDn: a página trocou
    assert not editor.aberto
    editor.abrir([d], pid=7)                              # voltou
    assert _casa(editor) == "Q" and editor.tabuleiro().pode_desfazer


def test_abrir_outra_pagina_guarda_a_de_antes(editor):
    d = _lido()
    editor.abrir([d], pid=7)
    _alterar(editor)
    editor.abrir([_lido(caixa=(1, 2, 3, 4))], pid=8)
    assert editor.tabuleiro().casa(4, 4).simbolo != "Q"
    editor.abrir([d], pid=7)
    assert _casa(editor) == "Q"


def test_o_mesmo_lugar_em_outra_pagina_nao_herda(editor):
    d = _lido()
    editor.abrir([d], pid=7)
    _alterar(editor)
    editor.fechar()
    editor.abrir([d], pid=8)
    assert editor.tabuleiro().casa(4, 4).simbolo != "Q"


def test_a_leitura_que_mudou_descarta_e_avisa(editor):
    d = _lido()
    editor.abrir([d], pid=7)
    _alterar(editor)
    editor.fechar()
    avisos = []
    editor.edicao_descartada.connect(lambda: avisos.append(1))
    editor.abrir([_lido("8/8/8/8/8/8/8/K6k")], pid=7)
    assert avisos == [1]
    assert not editor.tabuleiro().pode_desfazer


def test_sem_alteracao_nada_fica_guardado(editor):
    editor.abrir([_lido()], pid=7)
    editor.tabuleiro()
    editor.fechar()
    assert editor.alterados() == 0


def test_alterados_conta_os_guardados_e_os_abertos_e_esquecer_os_tira(editor):
    d = _lido()
    editor.abrir([d], pid=7)
    _alterar(editor)
    assert editor.alterados() == 1
    editor.fechar()
    assert editor.alterados() == 1
    editor.esquecer()
    assert editor.alterados() == 0


def test_o_cabecalho_diz_alterado(editor):
    editor.abrir([_lido()], pid=7)
    _alterar(editor)
    editor._mostrar()
    assert "alterado" in editor.cabecalho.text()


@pytest.fixture
def janela(app, tmp_path):
    projeto = ProjetoDeLivro.criar(tmp_path, "Livro", _pagina_sintetica(tmp_path / "p.png"))
    j = JanelaPrincipal()
    j.usar(projeto, pg.FonteDePaginas(projeto.fonte),
           LeitorDoLivro(projeto.pasta_de_padroes, limiares=projeto.dados.limiares))
    yield j
    j.close()


def _nao_pergunte(*_a):
    raise AssertionError("não devia perguntar")


def _abrir_outra_vez(pasta):
    projeto = ProjetoDeLivro.abrir(pasta)
    j = JanelaPrincipal()
    j.usar(projeto, pg.FonteDePaginas(projeto.fonte),
           LeitorDoLivro(projeto.pasta_de_padroes, limiares=projeto.dados.limiares))
    return j


def _arquivo(janela):
    return janela.projeto.pasta / ARQUIVO


def test_fechar_o_projeto_leva_a_alteracao_para_a_proxima_sessao(janela, monkeypatch):
    """Antes, fechar perguntava e as casas alteradas se perdiam."""
    monkeypatch.setattr(QMessageBox, "question", _nao_pergunte)
    pasta, d = janela.projeto.pasta, _lido()
    janela.editor_diagrama.abrir([d], pid=0)
    _alterar(janela.editor_diagrama)
    janela.editor_diagrama.tabuleiro().colocar(0, 0, None)
    afirmar_lado(janela.editor_diagrama.tabuleiro(), "b")
    posicao = janela.editor_diagrama.tabuleiro().fen()
    assert janela.close()
    assert not janela.editor_diagrama.aberto

    outra = _abrir_outra_vez(pasta)
    try:
        assert "1 diagrama(s)" in outra.avisos.itens[-1].texto
        assert outra.editor_diagrama.alterados() == 1
        outra.editor_diagrama.abrir([d], pid=0)
        assert outra.editor_diagrama.tabuleiro().fen() == posicao
        assert outra.editor_diagrama.tabuleiro().lado_origem == "usuario"
        assert "alterado" in outra.editor_diagrama.cabecalho.text()
        assert "Página(s): 1." in outra.avisos.itens[-1].texto
        while outra.editor_diagrama.pode_desfazer:      # o que foi lido continua embaixo
            outra.editor_diagrama.desfazer()
        assert outra.editor_diagrama.tabuleiro().fen() == d.edicao().fen()
    finally:
        assert outra.close()
    assert not (pasta / ARQUIVO).exists()               # nada por conferir: não sobra arquivo


def test_o_intervalo_grava_sem_fechar(janela):
    """A queda do programa não passa pelo fechamento."""
    janela.editor_diagrama.abrir([_lido()], pid=0)
    _alterar(janela.editor_diagrama)
    assert janela.tabuleiros_em_disco.relogio.isActive()
    janela.tabuleiros_em_disco.relogio.timeout.emit()
    assert '"36": "Q"' in _arquivo(janela).read_text(encoding="utf-8")
    antes = _arquivo(janela).stat().st_mtime_ns
    janela.tabuleiros_em_disco.relogio.timeout.emit()   # nada mudou: não grava de novo
    assert _arquivo(janela).stat().st_mtime_ns == antes
    janela.editor_diagrama.desfazer()
    janela.tabuleiros_em_disco.relogio.timeout.emit()
    assert not _arquivo(janela).exists()


def test_o_diagrama_que_ninguem_reabriu_continua_guardado(janela):
    pasta, d = janela.projeto.pasta, _lido()
    janela.editor_diagrama.abrir([d], pid=0)
    _alterar(janela.editor_diagrama)
    assert janela.close()
    assert _abrir_outra_vez(pasta).close()              # abriu e fechou sem ir ao diagrama
    terceira = _abrir_outra_vez(pasta)
    try:
        terceira.editor_diagrama.abrir([d], pid=0)
        assert _casa(terceira.editor_diagrama) == "Q"
        terceira.editor_diagrama.desfazer()
    finally:
        assert terceira.close()


def test_o_numero_informado_tambem_volta(janela):
    pasta, d = janela.projeto.pasta, _lido()
    janela.editor_diagrama.abrir([d], pid=0)
    janela.editor_diagrama.numero_do_lance.setValue(23)
    assert janela.close()
    outra = _abrir_outra_vez(pasta)
    try:
        assert outra.avisos.itens == []                 # só o número: nada a avisar
        outra.editor_diagrama.abrir([d], pid=0)
        assert outra.editor_diagrama.numero() == 23
    finally:
        assert outra.close()


@pytest.mark.parametrize("conteudo", ["{", "[]", '{"versao": 99}', '{"versao": 1}',
                                      '{"versao": 1, "tabuleiros": [{"pid": 0}], "numeros": []}'])
def test_o_arquivo_ilegivel_nao_impede_de_abrir(janela, conteudo):
    pasta = janela.projeto.pasta
    assert janela.close()
    (pasta / ARQUIVO).write_text(conteudo, encoding="utf-8")
    outra = _abrir_outra_vez(pasta)
    assert outra.editor_diagrama.alterados() == 0
    assert outra.close()


def test_se_nao_grava_fechar_pergunta_e_nao_fecha_se_negar(janela, monkeypatch):
    janela.editor_diagrama.abrir([_lido()], pid=0)
    _alterar(janela.editor_diagrama)
    perguntas = []

    def nao(_j, _t, texto, *_a):
        perguntas.append(texto)
        return QMessageBox.StandardButton.No

    def disco_cheio(*_a):
        raise OSError("disco cheio")

    with monkeypatch.context() as m:
        m.setattr(tabuleiros_em_disco.gv, "gravar_json", disco_cheio)
        m.setattr(QMessageBox, "question", nao)
        assert janela._fechar_projeto() is False
        assert "1 diagrama(s)" in perguntas[0]
        assert _casa(janela.editor_diagrama) == "Q"
        m.setattr(QMessageBox, "question", lambda *_a: QMessageBox.StandardButton.Yes)
        assert janela._edicoes_resolvidas() is True
        assert janela.editor_diagrama.alterados() == 1  # só se perde quando o projeto fecha


def test_fechar_sem_alteracao_nao_pergunta(janela, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", _nao_pergunte)
    assert janela._edicoes_resolvidas() is True


def test_a_edicao_de_texto_que_nao_fecha_segura_o_projeto(janela, monkeypatch):
    from abbychess.app import diagramas_na_janela

    with monkeypatch.context() as m:
        m.setattr(diagramas_na_janela, "fechar_a_edicao", lambda _j: False)
        assert janela._fechar_projeto() is False
        assert janela.close() is False
    assert janela._edicoes_resolvidas() is True
