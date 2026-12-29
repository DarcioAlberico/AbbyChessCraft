"""O comando que confere com o Stockfish os mates e as avaliações do livro (plano dos lances, etapa 6)."""

from __future__ import annotations

import pytest

from abbychess import avaliacao_impressa as ai
from abbychess import busca_de_lances as bl
from abbychess import diagramas as dg
from abbychess import motor_de_xadrez as mx
from abbychess import passos_de_lances as pl
from abbychess.app import conferencia_na_janela as cn
from abbychess.projeto import ProjetoDeLivro
from tests.ajudantes import _abrir, _escrever, _lido, _pagina_sintetica, esperar
from tests.motor_falso import MotorFalso

CAIXA = (20, 90, 220, 290)
SEM_MATE = "6k1/5ppp/8/8/8/8/5PPP/3r2K1"
COM_MATE = SEM_MATE.replace("r", "R")


# ------------------------------------------------------------ o sinal
@pytest.mark.parametrize("impresso, sinal", [
    ("±", "±"), ("!+–", "+-"), ("—+", "-+"), ("+=", "="), ("=", "="), ("!?⩱", "⩱"), ("+", None),
    ("=∞", None), ("∞", None), ("!", None), ("", None)])
def test_o_sinal_de_avaliacao(impresso, sinal):
    assert ai.sinal_de(impresso) == sinal


@pytest.mark.parametrize("sinal, centesimos, contra", [
    ("±", -150, True), ("±", -149, False), ("±", 900, False), ("+-", 0, False), ("⩱", 150, True),
    ("-+", -900, False), ("∓", 149, False), ("=", 300, True), ("=", -300, True), ("=", 299, False)])
def test_so_o_contrario_claro_contradiz(sinal, centesimos, contra):
    assert ai.contradiz(sinal, mx.Avaliacao(centesimos)) is contra


def test_os_lances_com_sinal_e_a_posicao_depois_deles():
    passos = [pl.da_palavra(p, t, (), "en", ()) for p, t in
              ((0, "1.e4="), (1, "e5"), (1, "2.Nf3±"), (1, "Nc6"), (1, "3.Qh8±"))]
    assert ai.tem_sinal(passos) and not ai.tem_sinal(passos[1:2])
    [avaliado] = ai.da_pagina(1, passos, bl.Busca().por_passo(passos))
    assert (avaliado.passo, avaliado.sinal) == (passos[2], "±")
    assert avaliado.board.fen().startswith("rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b")


# ------------------------------------------------------------ o comando
@pytest.fixture
def janela(app, tmp_path, monkeypatch):
    monkeypatch.delenv(mx.VARIAVEL, raising=False)
    monkeypatch.setattr(mx, "_escolhido", "")
    projeto = ProjetoDeLivro.criar(tmp_path, "Livro", _pagina_sintetica(tmp_path / "p.png"))
    projeto.dados.letras_das_pecas = "KQRBN"
    j = _abrir(projeto)
    yield j
    j.config.remove(cn.CHAVE_DO_MOTOR)
    j.close()


@pytest.fixture
def executavel(tmp_path):
    arquivo = tmp_path / "motor.exe"
    arquivo.write_bytes(b"")
    return str(arquivo)


@pytest.fixture
def motor(janela, executavel, monkeypatch):
    falso = MotorFalso()
    monkeypatch.setattr(mx, "Motor", falso)
    mx.escolher(executavel)
    return falso


def _rodar(app, j, *linhas, diagrama=None):
    pagina = _escrever(j, *linhas)
    if diagrama is not None:
        pagina.tabuleiros, pagina.diagramas = [CAIXA], dg.com_ids([diagrama])
    j.projeto.salvar_modelo(j.pagina.modelo)
    antes = [b.entry for b in j.pagina.modelo.boxes]
    j.acao_conferir_com_motor.trigger()
    assert esperar(lambda: not j.conferencia_com_motor._procurando), "a conferência não terminou"
    app.processEvents()
    assert [b.entry for b in j.pagina.modelo.boxes] == antes            # não troca nada
    lista = j.resultados.resultados
    return [lista.item(k).text() for k in range(lista.count())]


def test_o_sinal_contradito_vai_a_lista_e_leva_ao_lance(app, janela, motor, monkeypatch):
    motor.centesimos, marcadas = -420, []
    monkeypatch.setattr(janela.visor, "marcar_palavra", marcadas.append)
    cabecalho, linha = _rodar(app, janela, "1.e4 e5 2.Nf3± Nc6")
    assert cabecalho.startswith("O Stockfish discorda em 1 lugar(es)")
    assert "p. 1: 2.Nf3±: o Stockfish dá −4,2" in linha and "Confira o sinal" in linha
    lista = janela.resultados.resultados
    lista.itemActivated.emit(lista.item(1))
    app.processEvents()
    do_lance = [b.gid for b in janela.pagina.modelo.boxes][6:12]
    assert marcadas[-1] == janela._caixa_dos_gids(do_lance)


def test_o_mate_que_nao_ha_vai_a_lista(app, janela, motor):
    _, linha = _rodar(app, janela, "blancas mate en 1", diagrama=_lido(SEM_MATE, caixa=CAIXA))
    assert "o livro anuncia mate em 1 das brancas; o Stockfish não acha mate. Confira o diagrama" in linha


@pytest.mark.parametrize("diagrama", [_lido(COM_MATE, caixa=CAIXA),
                                      _lido(SEM_MATE, caixa=CAIXA, conferido=True)])
def test_o_mate_que_ha_e_o_diagrama_conferido_nao_se_listam(app, janela, motor, diagrama):
    _rodar(app, janela, "blancas mate en 1", diagrama=diagrama)
    assert "não desmentiu nenhum" in janela.statusBar().currentMessage()


def test_a_pagina_sem_sinal_nem_mate_nao_chama_o_motor(app, janela, motor):
    _rodar(app, janela, "1.e4 e5 2.Nf3 Nc6")
    assert motor.perguntas == 1                 # só o nome, no começo


@pytest.mark.erro_esperado
def test_o_motor_que_nao_abre_vira_aviso(app, janela, motor, monkeypatch):
    falhas, emitir = [], janela.eventos.emitir
    monkeypatch.setattr(janela.eventos, "emitir", lambda evento, *resto: (
        falhas.append(resto) if evento == "falha" else emitir(evento, *resto)))
    motor.falha = "o motor não abriu"
    _rodar(app, janela, "1.e4 e5 2.Nf3± Nc6")
    assert falhas == [("Conferir com o Stockfish", "o motor não abriu")]


# ------------------------------------------------------------ a escolha do executável
def test_sem_motor_pergunta_por_ele_e_lembra(app, janela, executavel, monkeypatch):
    respostas = ["", executavel]
    monkeypatch.setattr(cn, "procurar_o_motor", lambda *_: respostas.pop(0))
    falso = MotorFalso()
    monkeypatch.setattr(mx, "Motor", falso)
    _rodar(app, janela, "1.e4 e5")
    assert falso.perguntas == 0 and mx.caminho() == ""                  # desistiu
    _rodar(app, janela, "1.e4 e5")
    assert falso.perguntas == 1 and cn.motor_escolhido(janela.config) == executavel
    _rodar(app, janela, "1.e4 e5")                                      # não pergunta de novo
    assert falso.perguntas == 2


def test_as_opcoes_trocam_e_desligam_o_motor(app, janela, executavel, monkeypatch):
    from abbychess.app import opcoes

    monkeypatch.setattr(opcoes, "procurar_o_motor", lambda *_: executavel)
    visto = []

    def aceitar(dialogo):
        visto.append(dialogo.campo_motor.text())
        if visto[0] == visto[-1] and len(visto) == 1:
            [acao] = dialogo.campo_motor.actions()
            acao.trigger()
        else:
            dialogo.campo_motor.clear()
        return dialogo.DialogCode.Accepted

    monkeypatch.setattr(opcoes.DialogoDeOpcoes, "exec", aceitar)
    janela.opcoes()
    assert mx.caminho() == executavel
    janela.opcoes()
    assert visto == ["", executavel] and mx.caminho() == ""
