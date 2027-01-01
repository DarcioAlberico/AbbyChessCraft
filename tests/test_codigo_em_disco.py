"""O programa atualizado com a janela aberta (31/12): o F5 mostrava o rastro de um ImportError
("cannot import name 'FONTE_LINHA'"); agora o erro pede para salvar e reabrir, e uma faixa
avisa antes."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from abbychess import codigo_em_disco as cd  # noqa: E402
from abbychess import servidor_de_leitura as sl  # noqa: E402
from abbychess.app import faixa_de_atualizacao as fa  # noqa: E402
from abbychess.app.trabalho import Executor  # noqa: E402

from tests.ajudantes import esperar  # noqa: E402
from tests.fixturas_espaco import janela  # noqa: E402,F401,F811

DO_SERVIDOR = ("cannot import name 'FONTE_LINHA' from 'abbychess.leitor'\n\n"
               "Traceback (most recent call last):\n  File \"x.py\", line 1, in ler_pagina\n"
               "ImportError: cannot import name 'FONTE_LINHA' from 'abbychess.leitor'\n")


@pytest.fixture
def codigo(tmp_path):
    """Uma pasta de código guardada como a que o programa está rodando."""
    (tmp_path / "sub").mkdir()
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "sub" / "b.py").write_text("y = 1\n", encoding="utf-8")
    cd.guardar([tmp_path])
    yield tmp_path
    cd.esquecer()


def _trocar(codigo):
    (codigo / "sub" / "b.py").write_text("y = 1\nz = 2\n", encoding="utf-8")


def test_so_o_codigo_trocado_criado_ou_apagado_conta(codigo):
    assert not cd.mudou()
    (codigo / "notas.md").write_text("nada", encoding="utf-8")
    assert not cd.mudou()
    _trocar(codigo)
    assert cd.mudou()
    cd.guardar([codigo])
    assert not cd.mudou()
    (codigo / "c.py").write_text("", encoding="utf-8")
    assert cd.mudou()
    cd.guardar([codigo])
    (codigo / "a.py").unlink()
    assert cd.mudou()


def test_sem_guardar_a_mensagem_fica_como_era():
    cd.esquecer()
    assert not cd.mudou()
    assert cd.explicar(DO_SERVIDOR) == DO_SERVIDOR


def test_as_pastas_sao_a_do_programa_e_a_do_core():
    import core

    pastas = [p.resolve() for p in cd.pastas_do_codigo()]
    assert cd.Path(cd.__file__).resolve().parent in pastas
    assert cd.Path(core.__file__).resolve().parent in pastas


def test_o_erro_da_mistura_vira_o_aviso_e_os_outros_ficam(codigo):
    assert cd.explicar(DO_SERVIDOR) == DO_SERVIDOR          # nada mudou: o erro é de verdade
    _trocar(codigo)
    assert cd.explicar(DO_SERVIDOR) == cd.AVISO
    disco = "disco cheio\n\nTraceback (most recent call last):\nOSError: disco cheio\n"
    explicada = cd.explicar(disco)
    assert explicada.startswith("disco cheio") and explicada.endswith(cd.AVISO)


def _falha_do_trabalho():
    def trabalho(_progresso):
        raise sl.ErroDoServidor(DO_SERVIDOR)
    return trabalho, None


def _falha_do_preparar():
    raise ImportError("cannot import name 'x'")


def _falha_do_pronto():
    def pronto(_resultado):
        raise AttributeError("sem o campo novo")
    return (lambda _progresso: None), pronto


@pytest.mark.erro_esperado                 # o executor loga a falha, com o rastro
@pytest.mark.parametrize("preparar", [_falha_do_trabalho, _falha_do_preparar, _falha_do_pronto])
def test_a_tarefa_que_falha_pede_para_reabrir(app, codigo, preparar):
    _trocar(codigo)
    executor, mensagens = Executor(), []
    executor.rodar("Reconhecendo a página", preparar, mensagens.append)
    assert esperar(lambda: bool(mensagens), 5)
    assert mensagens == [cd.AVISO]
    assert executor.esperar()


def test_a_faixa_aparece_quando_o_codigo_muda(app, janela, codigo):  # noqa: F811
    faixa = fa.vigiar(janela)
    assert faixa.relogio.isActive()
    faixa.conferir()
    assert faixa.isHidden()
    _trocar(codigo)
    faixa.conferir()
    assert faixa.isVisible() and "abra de novo" in faixa.texto.text()
    assert not faixa.relogio.isActive()
