"""Reabrir o programa volta à página em que o usuário parou (CA-3.1, a página do espaço).

O `janela.json` já guardava a página e o pid dela, mas a abertura de verdade
(`abrir_caminho`, como pela linha de comando e pelo "reabrir o último") carrega os modelos
depois de montar o espaço: quando eles ficavam prontos, `ControladorDoLivro.usar` abria a
última página lida por cima da página restaurada. Os testes de `test_espaco.py` abrem pelo
`JanelaPrincipal.usar`, com o leitor já pronto, e não passavam por essa ordem.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from abbychess.app import espaco
from abbychess.app.janela import JanelaPrincipal
from abbychess.projeto import ProjetoDeLivro
from abbychess.resumo_do_livro import ResumoDoLivro

from tests.ajudantes import _esperar  # noqa: F401,F811

#: A última página lida que o resumo finge ter: é para onde a abertura ia sem o espaço.
ULTIMA_LIDA = 30


@pytest.fixture
def lida_a_30(monkeypatch):
    """O livro com a página 31 como a última lida (sem rodar a leitura de 60 páginas)."""
    monkeypatch.setattr(ResumoDoLivro, "paginas_lidas", lambda self: [3, ULTIMA_LIDA])


@pytest.fixture
def projeto(tmp_path, pdf_de_60_paginas):
    return ProjetoDeLivro.criar(tmp_path / "livros", "Volta", pdf_de_60_paginas)


def _abrir(app, pasta) -> JanelaPrincipal:
    """Abre como o programa abre: o espaço primeiro, os modelos depois, numa tarefa."""
    janela = JanelaPrincipal()
    janela.resize(1366, 768)
    janela.abrir_caminho(str(pasta))
    _esperar(app, janela)
    assert janela.pagina.pronto, "os modelos não ficaram prontos"
    return janela


def _fechar_na(app, pasta, indice: int) -> int:
    """Abre o projeto, vai à página `indice` e fecha (o que grava o `janela.json`); o pid dela."""
    janela = _abrir(app, pasta)
    try:
        janela.ir_para_pagina(indice)
        assert janela.pagina.indice == indice
        return janela.projeto.ordem.pid_em(indice)
    finally:
        janela.close()


def _espaco_gravado(pasta) -> dict:
    return json.loads((Path(pasta) / espaco.ARQUIVO_DO_ESPACO).read_text(encoding="utf-8"))


def test_fechar_grava_a_pagina_e_o_pid_no_espaco(app, projeto, sim):
    pid = _fechar_na(app, projeto.pasta, 12)
    gravado = _espaco_gravado(projeto.pasta)
    assert gravado["pagina"] == 12 and gravado["pid"] == pid


def test_reabrir_volta_a_pagina_em_que_parou_e_nao_a_ultima_lida(app, projeto, sim, lida_a_30):
    _fechar_na(app, projeto.pasta, 12)
    janela = _abrir(app, projeto.pasta)
    try:
        assert janela.pagina.indice == 12
        assert janela.pagina.imagem is not None and janela.pagina.leitor is not None
    finally:
        janela.close()


def test_reabrir_na_primeira_pagina_volta_a_ela(app, projeto, sim, lida_a_30):
    """A janela nova já tem o índice 0: a página 0 gravada tem de abrir mesmo assim, e não
    ficar para a última lida."""
    _fechar_na(app, projeto.pasta, 5)           # o espaço existe; agora a 0 é a gravada
    _fechar_na(app, projeto.pasta, 0)
    janela = _abrir(app, projeto.pasta)
    try:
        assert janela.pagina.indice == 0
    finally:
        janela.close()


@pytest.mark.parametrize("pagina, pid", [(999, None), (999, 99999), (-1, None)])
def test_a_pagina_gravada_que_nao_existe_mais_abre_a_ultima_lida(app, projeto, sim, lida_a_30,
                                                                pagina, pid):
    """A página do espaço fora do livro (apagada, ou de um livro que encolheu) e um pid que a
    sequência não tem mais: abre a última lida, sem aviso de espaço ilegível."""
    _fechar_na(app, projeto.pasta, 12)
    caminho = Path(projeto.pasta) / espaco.ARQUIVO_DO_ESPACO
    gravado = _espaco_gravado(projeto.pasta)
    gravado.update(pagina=pagina, pid=pid)
    caminho.write_text(json.dumps(gravado), encoding="utf-8")
    janela = _abrir(app, projeto.pasta)
    try:
        assert janela.pagina.indice == ULTIMA_LIDA
        assert not any("não pôde ser lido" in a.texto for a in janela.avisos.itens)
    finally:
        janela.close()


def test_projeto_novo_abre_a_primeira_e_grava_a_pagina_ao_fechar(app, projeto, sim):
    assert not (Path(projeto.pasta) / espaco.ARQUIVO_DO_ESPACO).exists()
    janela = _abrir(app, projeto.pasta)
    try:
        assert janela.pagina.indice == 0 and janela.pagina.imagem is not None
        janela.ir_para_pagina(7)
    finally:
        janela.close()
    assert _espaco_gravado(projeto.pasta)["pagina"] == 7
    janela = _abrir(app, projeto.pasta)
    try:
        assert janela.pagina.indice == 7
    finally:
        janela.close()


def test_projeto_novo_com_paginas_lidas_abre_a_ultima_lida(app, projeto, sim, lida_a_30):
    """Sem `janela.json` (o projeto que vem de outra versão, digamos), vale o de antes: a
    última página lida."""
    janela = _abrir(app, projeto.pasta)
    try:
        assert janela.pagina.indice == ULTIMA_LIDA
    finally:
        janela.close()


def test_a_pagina_gravada_abre_depois_do_painel_de_paginas(app, projeto, sim, lida_a_30):
    """CA-8.3: abrir a página gravada (o texto, o leiaute, a fila) dentro do `abrir` punha
    ~250 ms antes do painel de Páginas. Quando o `abrir` volta, o painel já tem o livro todo
    e nenhuma página abriu; ela abre na próxima volta do laço, antes dos modelos."""
    janela = JanelaPrincipal()
    janela.resize(1366, 768)
    janela.show()                               # a gaveta aberta fica gravada no espaço
    try:
        janela.abrir_caminho(str(projeto.pasta))
        _esperar(app, janela)
        janela.abrir_gaveta()
        janela.ir_para_pagina(12)
    finally:
        janela.close()
    janela = JanelaPrincipal()
    janela.resize(1366, 768)
    janela.show()
    try:
        janela.abrir_caminho(str(projeto.pasta))
        assert janela.doca_paginas.isVisible()
        assert janela.paginas.lista.topLevelItemCount() == janela.pagina.fonte.total
        assert janela.pagina.imagem is None
        _esperar(app, janela)
        assert janela.pagina.indice == 12 and janela.pagina.imagem is not None
    finally:
        janela.close()
