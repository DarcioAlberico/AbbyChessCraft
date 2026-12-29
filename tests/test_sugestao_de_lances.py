"""A sugestão na fila Lances: os lances legais, a dúvida da rede e a continuação da linha (plano dos
lances, etapa 3)."""

from __future__ import annotations

import logging

import chess
import pytest

from abbychess import busca_de_lances as bl
from abbychess import conta_da_pagina as cp
from abbychess import edicao as ed
from abbychess import motor_de_xadrez as mx
from abbychess import passos_de_lances as pl
from abbychess import servidor_de_leitura as sv
from abbychess import sugestao_de_lances as sg
from abbychess import sugestoes_na_pagina as sp
from abbychess.fila_de_lances import trocar_na_linha
from abbychess.leitor import LeitorDoLivro
from abbychess.projeto import ProjetoDeLivro
from tests import leitor_falso, servidor_falso
from tests.ajudantes import _abrir, _escrever, _pagina_sintetica
from tests.motor_falso import MotorFalso


def _passos(texto: str, letras: str = "en"):
    saida = []
    for t in texto.split():
        saida.append(pl.da_palavra(0, t, tuple(range(len(t))), letras, ()))
    return saida


def _caso(texto: str):
    passos = _passos(texto)
    [caso] = sg.casos(passos, bl.Busca().por_passo(passos))
    return caso


# ------------------------------------------------------------ o lance quebrado
@pytest.mark.parametrize("texto, letras", [
    ("12.Exg6", "Exg6"), ("15.0:0", "O-O"), ("♗x5", "Bx5"), ("74.♔4", "K4"), ("0—0d", "O-O-O"),
    ("e4", ""), ("prosa", ""), ("12.prosa", ""), ("de", ""), ("12.", "")])
def test_o_lance_quebrado(texto, letras):
    achado = pl.lance_quebrado(pl.classificar(texto, "en"), "en")
    assert achado == letras or letras == "O-O-O" and achado.startswith("O-O")


def test_o_quebrado_entra_na_linha_e_a_prosa_nao_perde_a_posicao():
    # Só 2.Nf3 e 2.Ne2 deixam jogar 4.Nxd4: a posição sobrevive ao lance estragado.
    passos = _passos("1.e4 e5 2.♘?3 Nc6 3.d4 exd4 4.Nxd4 Nf6")
    estados = bl.Busca().por_passo(passos)
    assert estados[2].estado == pl.QUEBRADO and estados[7].estado == "legal"
    passos = _passos("1.e4 e5 a 2.a1b2c 2.Nf3 Nc6")
    assert [e.estado for e in bl.Busca().por_passo(passos).values()] == ["legal"] * 4


# ------------------------------------------------------------ a ordem das opções
def test_a_continuacao_desempata():
    # Pela letra, fxg6 e hxg6 empatam; o f6 seguinte só se joga depois de hxg6.
    caso = sg.Caso(_passos("1.Exg6")[0], "4k3/8/6p1/5P1P/8/8/8/4K3 w - - 0 1", ("Kf8", "f6"))
    (primeiro, melhor, continuam), (segundo, outro, param) = sg.ordenar(caso)[:2]
    assert (melhor, continuam, outro, param) == ("hxg6", 2, "fxg6", 1) and primeiro < segundo
    caso = _caso("1.e4 e5 2.♘?3 Nc6 3.d4 exd4 4.Nxd4 Nf6")
    assert sg.ordenar(caso)[0][1:] == ("Nf3", len(caso.seguintes))


def test_a_rede_desempata_a_letra():
    board = chess.Board("4k3/8/6p1/5P1P/8/8/8/4K3 w - - 0 1")
    caso = sg.Caso(_passos("1.Exg6")[0], board.fen(), ())
    assert [s for _c, s, _n in sg.ordenar(caso)[:2]] == ["fxg6", "hxg6"]        # empatados
    com = sg.ordenar(caso, [{"E": 0.9, "h": 0.05}, {}, {}, {}])
    assert com[0][1] == "hxg6" and com[0][0] < com[1][0]


def test_o_zero_e_roque_antes_de_ser_peca():
    board = chess.Board("r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/2N2N2/PPPP1PPP/R1BQK2R w KQkq - 6 5")
    caso = sg.Caso(_passos("5.0d")[0], board.fen(), ())
    assert sg.ordenar(caso)[0][1] == "O-O"


@pytest.mark.parametrize("texto", [
    "1.e4 e5 2.Nf3 Nc6 3.h4 g5 4.Exg5",                          # colado ao lance anterior
    "1.e4 e5 2.Nf3 Nc6 3.h4 g5 4.d4 é bom, mas 4.Exg5 ganha"])   # pelo número, depois da prosa
def test_o_quebrado_sem_continuacao_tem_a_posicao_dos_vizinhos(texto):
    caso = _caso(texto)
    assert caso.lido == "Exg5" and [s for _c, s, _n in sg.ordenar(caso)[:2]] == ["Nxg5", "hxg5"]


def test_o_quebrado_que_nada_situa_nao_tem_sugestao():
    for texto in ("1.e4 e5 2.Nf3 Nc6 3.h4 g5 e Exg5", "1.e4 e5 2.Nf3 Nc6 e 9.Exg5"):
        passos = _passos(texto)
        assert sg.casos(passos, bl.Busca().por_passo(passos)) == []


def test_o_numero_sem_ponto_e_lance_e_a_sugestao_poe_o_ponto():
    passos = _passos("1.e4 e5 2♘f3 ♘c6 3.♗b5 a6")
    assert passos[2].e_lance and passos[2].sem_ponto and len(passos[2].gids) == 4
    [caso] = sg.casos(passos, bl.Busca().por_passo(passos))
    assert caso.gids_do_lance == (1, 2, 3)
    sugestao = sg.sugerir(caso, sg.Impressao.dos_passos(passos, "en"))
    assert [o.texto for o in sugestao.opcoes] == ["2.♘f3"]
    for prosa in ("1990s", "2b", "0♗e7", "3rd"):
        assert pl.classificar(prosa, "en").classe == "prosa"


def test_os_lances_seguintes_param_na_outra_linha_e_pulam_o_parentese():
    passos = _passos("1.e4 e5 2.Nf3 (2.f4 exf4) prosa 2...Nc6 3.Bb5 a6 3.Bc4")
    assert sg.seguintes(passos, 0, chess.STARTING_FEN) == ("e5", "Nf3", "Nc6", "Bb5", "a6")


def test_a_opcao_sai_como_o_livro_imprime():
    passos = _passos("1.♘f3 ♘f6 2.g3 g6 3.♗g2 ♗g7 4.0-0")
    impressao = sg.Impressao.dos_passos(passos, "en")
    assert impressao.do_lance("Nxf3") == "♘xf3" and impressao.do_lance("O-O-O") == "0-0-0"
    letras = sg.Impressao.dos_passos(_passos("1.Cf3 Cf6", "pt"), "pt")
    assert letras.do_lance("Nxf3") == "Cxf3"
    board = chess.Board("4k3/8/6p1/7P/8/8/8/4K3 w - - 0 1")
    sugestao = sg.sugerir(sg.Caso(_passos("(12.Exg6!),")[0], board.fen(), ()), impressao)
    assert sugestao.opcoes[0].texto == "(12.hxg6!)," and sugestao.quebrado


def test_sem_lance_parecido_nao_ha_sugestao():
    caso = sg.Caso(_passos("1.Qh8")[0], "4k3/8/8/8/8/8/8/4K3 w - - 0 1", ())
    assert sg.sugerir(caso, sg.Impressao({})) is None


def test_trocar_na_linha():
    assert trocar_na_linha("a Exg6 b Exg6", "Exg6", "hxg6", 3) == "a Exg6 b hxg6"
    assert trocar_na_linha("0 – 0 fim", "0 – 0", "0-0", 0) == "0-0 fim"
    assert trocar_na_linha("já mudou", "Exg6", "hxg6", 0) == "já mudou"


def test_as_alternativas_da_rede_e_a_falta_dela(tmp_path):
    import numpy as np

    class Rede:
        def predict_topk(self, _recorte, k):
            return [("0", 0.6), ("♘", 0.3), ("N", 0.1)][:k]

    leitor = LeitorDoLivro(tmp_path)
    itens = [(np.ones((3, 3)), None), (np.ones((0, 0)), None)]
    assert sv.alternativas_dos_recortes(itens, leitor) == [{}, {}]
    leitor.rede = Rede()
    vistas, vazia = sv.alternativas_dos_recortes(itens, leitor)
    assert sg.em_letras_inglesas(vistas, "en") == {"O": 0.6, "N": pytest.approx(0.4)} and vazia == {}


# ------------------------------------------------------------ a fila na janela
#: A busca só acusa o 2.Nf6 porque a continuação confirma a posição.
LINHA = "1.e4 e5 2.Nf6 Nc6 3.Bb5 a6 4.Ba4 Nf6"


@pytest.fixture
def janela(app, tmp_path):
    projeto = ProjetoDeLivro.criar(tmp_path, "Livro", _pagina_sintetica(tmp_path / "p.png"))
    projeto.dados.letras_das_pecas = "KQRBN"
    j = _abrir(projeto)
    yield j
    j.close()


def _na_fila(app, j, *linhas):
    _escrever(j, *linhas)
    j.fila.ir_aos_lances()
    _esperar(app, j)
    return j.verificacao


def _esperar(app, j):
    from PySide6.QtTest import QTest

    sugestoes = j.fila.lances.sugestoes
    for _ in range(500):
        app.processEvents()
        if not sugestoes.calculando:
            return
        QTest.qWait(10)
    pytest.fail("a sugestão não chegou")


def test_a_opcao_vai_ao_campo_e_so_o_enter_grava(app, janela):
    painel = _na_fila(app, janela, LINHA)
    assert painel.opcoes.isVisible() and painel.opcoes.botoes[0].text() == "2.Nf3"
    antes = "".join(b.entry.char for b in janela.pagina.modelo.boxes)
    painel.opcoes.botoes[0].click()
    assert painel.campo.text() == LINHA.replace("2.Nf6", "2.Nf3")
    assert "".join(b.entry.char for b in janela.pagina.modelo.boxes) == antes
    painel.pedir_corrigir()
    janela.executor.esperar()
    _esperar(app, janela)
    depois = "".join(b.entry.char for b in janela.pagina.modelo.boxes)
    assert depois == LINHA.replace("2.Nf6", "2.Nf3").replace(" ", "")
    janela.acao_desfazer.trigger()
    janela.executor.esperar()
    assert "".join(b.entry.char for b in janela.pagina.modelo.boxes) == antes


def test_a_tecla_roda_as_opcoes_e_volta_ao_lido(app, janela):
    painel = _na_fila(app, janela, LINHA)
    assert painel.opcoes.botoes
    vistos = []
    for _ in range(len(painel.opcoes.botoes) + 1):
        janela.acao_sugestao_do_lance.trigger()
        vistos.append(painel.campo.text().split()[2])
    assert vistos == [b.text() for b in painel.opcoes.botoes] + ["2.Nf6"]


def test_enter_sem_escolher_aceita_como_impresso_e_a_sugestao_sai(app, janela):
    painel = _na_fila(app, janela, LINHA)
    painel.pedir_corrigir()
    janela.executor.esperar()
    janela.fila.lances.sugestoes.agora()
    _esperar(app, janela)
    assert janela.fila.lances.sugestoes.agora() == ()
    assert "Nf6" in "".join(b.entry.char for b in janela.pagina.modelo.boxes)


def test_a_linha_certa_e_a_palavra_nao_tem_opcoes(app, janela):
    painel = _na_fila(app, janela, "1.e4 e5 2.Nf3 Nc6")
    assert not painel.opcoes.isVisible() and not painel.opcoes.botoes
    painel = _na_fila(app, janela, LINHA)
    painel.limpar("nada")
    assert not painel.opcoes.isVisible()


def test_a_linha_so_com_o_lance_estragado_entra_na_fila(app, janela):
    prosa = ["abc abc", "cab bca"]
    _escrever(janela, *prosa, "27.Exg6?", *prosa, "0.65", *prosa, "12prosa", *prosa)
    janela.fila.ir_aos_lances()
    _esperar(app, janela)
    assert [ln.linha.texto for ln in janela.fila.lances.linhas] == ["27.Exg6?"]


def test_o_que_foi_digitado_fica_quando_a_sugestao_chega(app, janela):
    _escrever(janela, LINHA)
    janela.fila.ir_aos_lances()
    janela.verificacao.campo.setText("1.e4 e5 digitando")
    _esperar(app, janela)
    assert janela.verificacao.campo.text() == "1.e4 e5 digitando"
    janela.acao_sugestao_do_lance.trigger()
    assert janela.verificacao.campo.text() == "1.e4 e5 digitando"


@pytest.mark.parametrize("cai", [False, True])
def test_com_o_servidor_a_rede_e_perguntada_la(app, janela, tmp_path, cai):
    _escrever(janela, LINHA)
    servidor = servidor_falso.ServidorFalso(tmp_path / "padroes", janela.projeto.dados.limiares)
    servidor.leitor.rede = leitor_falso.RedeFalsa() if not cai else None
    na_interface = servidor_falso.ligar(janela.pagina, servidor)
    janela.fila.ir_aos_lances()
    servidor_falso.entregar(na_interface, esperar_por=1)         # a conta
    servidor_falso.entregar(na_interface, esperar_por=1)         # a resposta da rede
    assert [p.operacao for p in servidor.pedidos] == ["alternativas_dos_recortes"]
    assert janela.verificacao.opcoes.botoes[0].text() == "2.Nf3"
    servidor.fechar()


@pytest.mark.parametrize("falha", [None, mx.MotorFalhou("caiu"), ValueError("lance ilegal")])
def test_o_motor_desempata_na_fila_e_a_falha_dele_nao_tira_as_opcoes(app, janela, monkeypatch, tmp_path,
                                                                     caplog, falha):
    perguntas = []

    def valor(_motor, _fen, sans):
        perguntas.append(sans)
        if falha is not None:
            raise falha
        return {san: 500 if san == "Nh3" else 0 for san in sans}

    executavel = tmp_path / "motor.exe"
    executavel.write_bytes(b"")
    monkeypatch.setattr(mx, "_escolhido", str(executavel))
    monkeypatch.setattr(mx, "Motor", MotorFalso())
    monkeypatch.setattr(sp, "valor_dos_lances", valor)
    monkeypatch.setattr(sg, "EMPATE", 99.0)             # todas empatam: a ordem é a do motor
    botoes = _na_fila(app, janela, LINHA).opcoes.botoes
    assert perguntas and "Nh3" in perguntas[0]
    assert botoes[0].text() == ("2.Nh3" if falha is None else "2.Nf3")
    assert ("Stockfish prefere" in botoes[0].toolTip()) is (falha is None)
    assert ("sem o desempate" in caplog.text) is (falha is not None)


def test_a_conta_velha_e_descartada_e_refeita(app, janela, monkeypatch):
    _escrever(janela, LINHA)
    janela.fila.ir_aos_lances()
    p = janela.pagina
    antes = p._instantaneo()                    # a página muda com a conta em curso
    ed.revisar(p.modelo, p.gids[:4])
    p._mudou(p.modelo, 0, "x", antes)
    _esperar(app, janela)
    app.processEvents()
    _esperar(app, janela)
    assert [s.lido for s in janela.fila.lances.sugestoes.agora()] == ["2.Nf6"]


@pytest.mark.erro_esperado
def test_a_conta_que_falha_fica_no_log_e_a_fila_segue(app, janela, monkeypatch, caplog):
    def falha(*_a):
        raise RuntimeError("quebrou")

    monkeypatch.setattr(sp, "calcular", falha)
    with caplog.at_level(logging.ERROR):
        painel = _na_fila(app, janela, LINHA)
    assert "quebrou" in caplog.text and painel.campo.text() == LINHA and not painel.opcoes.botoes


def test_as_paginas_vizinhas_dao_a_posicao(monkeypatch):
    do_livro = {0: _passos("1.e4 e5"), 1: _passos("2.Nf6 Nc6"), 2: _passos("3.Bb5 a6 4.Ba4 Nf6")}

    def do_modelo(i, _modelo, _chave, _documento):
        return [pl.Passo(p.tipo, i, p.token, p.gids, quebrado=p.quebrado) for p in do_livro[i]]

    monkeypatch.setattr(cp, "passos_do_modelo", do_modelo)
    projeto = type("P", (), {"ler_sem_migrar": lambda self, i: do_livro.get(i)})()
    _passos_lidos, [caso] = sp.calcular(projeto, 1, do_livro[1], "en")
    assert sg.ordenar(caso)[0][1] == "Nf3" and len(caso.seguintes) == 5
