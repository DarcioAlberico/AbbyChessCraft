"""O lance que se joga e que o Stockfish estranha: a regra, a fila Lances e o comando (plano dos lances,
etapa 7)."""

from __future__ import annotations

import os
from functools import partial
from pathlib import Path

import chess
import pytest

from abbychess import busca_de_lances as bl
from abbychess import edicao as ed
from abbychess import lances_suspeitos as ls
from abbychess import motor_de_xadrez as mx
from abbychess import passos_de_lances as pl
from abbychess import servidor_de_leitura as sl
from abbychess import sugestao_de_lances as sg
from abbychess.projeto import ProjetoDeLivro
from tests.ajudantes import _abrir, _escrever, _pagina_sintetica, esperar
from tests.motor_falso import MotorFalso

#: O livro tem 2.Nf3, e a leitura trouxe 2.Nh3, que também se joga.
LINHA = "1.e4 e5 2.Nh3 Nc6 3.Bb5 a6"
#: O que a rede vê em qualquer letra: o lido, e a dúvida entre h e f.
COM_DUVIDA = {"N": 0.5, "3": 0.5, "h": 0.9, "f": 0.01}


def _depois(*sans: str) -> str:
    board = chess.Board()
    for san in sans:
        board.push_san(san)
    return board.board_fen()


#: Visto das brancas: 2.Nh3 perde, a resposta devolve, e 2.Nf3 é o melhor dos vizinhos.
VALORES = {_depois("e4", "e5", "Nh3"): -400, _depois("e4", "e5", "Nf3"): 50}


def _candidatos(texto: str, pagina: int = 0):
    passos = [pl.da_palavra(0, t, tuple(range(100 * n, 100 * n + len(t))), "en", ())
              for n, t in enumerate(texto.split())]
    return ls.candidatos(pagina, passos, bl.Busca().por_passo(passos))


def _do_nh3(texto: str = LINHA):
    return next((c for c in _candidatos(texto) if c.san == "Nh3"), None)


def _valor(valores=VALORES):
    return lambda board, _nos: valores.get(board.board_fen(), 0)


# ------------------------------------------------------------ quem se pergunta
def test_o_candidato_traz_os_vizinhos_a_uma_letra_que_continuam_a_linha():
    candidato = _do_nh3()
    assert candidato.vizinhos == ("Na3", "Nc3", "Nf3")          # Ne2 difere em duas
    assert candidato.caso.seguintes == ("Nc6", "Bb5", "a6")
    assert _do_nh3("1.e4 e5 2.Nh3 Nc6 3.Nf4 a6") is None        # só do h3 se vai a f4


@pytest.mark.parametrize("texto", ["1.e4 e5 2.Nh3? Nc6 3.Bb5 a6", "1.e4 e5 2.Nh3", "1.e4 e5 2.Ngh3 Nc6 3.Bb5"])
def test_o_criticado_o_sem_resposta_e_o_escrito_de_outro_jeito_ficam_de_fora(texto):
    assert _do_nh3(texto) is None


def test_so_os_lances_da_pagina():
    assert _candidatos(LINHA) and not _candidatos(LINHA, pagina=1)


# ------------------------------------------------------------ o que o motor diz
def test_o_que_perde_sem_castigo_e_suspeito_e_o_melhor_vizinho_vem_antes():
    assert ls.melhores(_do_nh3(), _valor()) == ("Nf3", "Na3", "Nc3")


@pytest.mark.parametrize("mudancas", [
    {("e4", "e5", "Nh3"): -149},                                # perde pouco
    {("e4", "e5", "Nh3", "Nc6"): -400},                         # a resposta aproveita
    {("e4", "e5", "Nf3"): -400, ("e4", "e5", "Na3"): -400, ("e4", "e5", "Nc3"): -400}])
def test_falta_uma_das_provas_e_nao_ha_suspeito(mudancas):
    valores = {**VALORES, **{_depois(*sans): v for sans, v in mudancas.items()}}
    assert ls.melhores(_do_nh3(), _valor(valores)) == ()


def test_as_pretas_perdem_quando_o_valor_sobe():
    texto = "1.e4 Nh6 2.d4 e6"
    [candidato] = [c for c in _candidatos(texto) if c.san == "Nh6"]
    assert ls.melhores(candidato, _valor({_depois("e4", "Nh6"): 400}))
    assert not ls.melhores(candidato, _valor({_depois("e4", "Nh6"): -400}))


def test_a_triagem_barata_poupa_o_olhar_caro():
    vistos = []

    def valor(_board, nos):
        vistos.append(nos)
        return 0

    ls.melhores(_do_nh3(), valor)
    assert set(vistos) == {ls.NOS_DA_TRIAGEM}


def test_o_avaliador_lembra_e_nao_pergunta_do_fim_da_partida():
    falso, avaliador = MotorFalso(5000), ls.Avaliador()
    assert [avaliador.valor(falso, chess.Board(), 1) for _ in range(2)] == [ls.TETO] * 2
    assert falso.perguntas == 1
    mate = chess.Board("R5k1/5ppp/8/8/8/8/8/6K1 b - - 0 1")
    afogado = chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
    assert [avaliador.valor(falso, b, 1) for b in (mate, afogado)] == [ls.TETO, 0]
    assert falso.perguntas == 1


# ------------------------------------------------------------ o que a imagem diz
def _sugestao():
    [sugestao] = ls.sugestoes([_do_nh3()], sg.Impressao({}), _valor())
    return sugestao


def test_so_fica_a_opcao_cuja_letra_a_rede_admite():
    letras = [{"N": 1.0}, {"h": 0.99, "f": 2e-4}, {"3": 1.0}]
    [achada] = ls.com_a_imagem([_sugestao()], lambda _s: letras)
    assert (achada.lido, [o.texto for o in achada.opcoes], achada.suspeito) == ("2.Nh3", ["2.Nf3"], True)


@pytest.mark.parametrize("letras", [[{"N": 1.0}, {"h": 1.0}, {"3": 1.0}], [{}, {}, {}], []])
def test_a_rede_que_tem_certeza_ou_nao_responde_tira_o_suspeito(letras):
    assert ls.com_a_imagem([_sugestao()], lambda _s: letras) == []


# ------------------------------------------------------------ na janela
class _MotorDosValores(MotorFalso):
    def avaliar(self, board, _nos=0):
        self._contar()
        return mx.Avaliacao(VALORES.get(board.board_fen(), 0))


@pytest.fixture
def janela(app, tmp_path, monkeypatch):
    monkeypatch.delenv(mx.VARIAVEL, raising=False)
    monkeypatch.setattr(mx, "_escolhido", "")
    monkeypatch.setattr(mx, "Motor", _MotorDosValores())
    monkeypatch.setattr(sl, "alternativas_dos_recortes", lambda recortes, _leitor: [COM_DUVIDA] * len(recortes))
    projeto = ProjetoDeLivro.criar(tmp_path, "Livro", _pagina_sintetica(tmp_path / "p.png"))
    projeto.dados.letras_das_pecas = "KQRBN"
    j = _abrir(projeto)
    executavel = tmp_path / "motor.exe"
    executavel.write_bytes(b"")
    mx.escolher(str(executavel))
    yield j
    j.close()


def _na_fila(app, j):
    _escrever(j, LINHA)
    j.fila.ir_aos_lances()
    return _esperar(app, j)


def _esperar(app, j):
    def pronto():
        app.processEvents()
        return not j.fila.lances.suspeitos.calculando and not j.fila.lances.sugestoes.calculando

    assert esperar(pronto), "os suspeitos não chegaram"
    app.processEvents()
    return j.verificacao


def test_a_fila_oferece_o_lance_e_so_o_enter_grava(app, janela):
    painel = _na_fila(app, janela)
    [botao] = painel.opcoes.botoes
    assert botao.text() == "2.Nf3" and "não perde o que o lido perde" in botao.toolTip()
    [sugestao] = janela.fila.lances.sugestoes_da_linha(janela.fila.lances.atual())
    assert "2.Nh3 se joga, mas perde muito" in sugestao.explicacao
    antes = "".join(b.entry.char for b in janela.pagina.modelo.boxes)
    janela.acao_sugestao_do_lance.trigger()
    assert painel.campo.text() == LINHA.replace("Nh3", "Nf3")
    assert "".join(b.entry.char for b in janela.pagina.modelo.boxes) == antes


def test_sem_o_motor_nada_se_procura(app, janela):
    mx.escolher("")
    assert not _na_fila(app, janela).opcoes.botoes


def _procurar(app, j):
    j.projeto.salvar_modelo(j.pagina.modelo)
    j.acao_lances_suspeitos.trigger()
    assert esperar(lambda: not j.conferencia_com_motor._procurando), "a procura não terminou"
    app.processEvents()
    lista = j.resultados.resultados
    return [lista.item(k).text() for k in range(lista.count())]


def test_o_comando_lista_os_do_livro_sem_trocar_nada(app, janela):
    _escrever(janela, LINHA)
    antes = [b.entry for b in janela.pagina.modelo.boxes]
    cabecalho, linha = _procurar(app, janela)
    assert "1 lugar(es)" in cabecalho and "p. 1: 2.Nh3 perde muito" in linha and linha.endswith("2.Nf3")
    assert [b.entry for b in janela.pagina.modelo.boxes] == antes


def test_o_conferido_nao_se_lista(app, janela):
    pagina = _escrever(janela, LINHA)
    ed.revisar(pagina, [b.gid for b in pagina.boxes])
    _procurar(app, janela)
    assert "não desmentiu nenhum lance do livro" in janela.statusBar().currentMessage()


@pytest.mark.processo
def test_com_o_stockfish_de_verdade():
    """3...Qa5 lido 3...Qb5: a dama fica de graça, e o 4.d4 do livro não a toma."""
    executavel = os.environ.get(mx.VARIAVEL, "")
    if not Path(executavel).is_file():
        pytest.skip(f"sem o Stockfish em {mx.VARIAVEL}")
    certa = "1.e4 d5 2.exd5 Qxd5 3.Nc3 Qa5 4.d4 Nf6"
    with mx.Motor(executavel) as motor:
        valor = partial(ls.Avaliador().valor, motor)
        assert not any(ls.melhores(c, valor) for c in _candidatos(certa))
        [lido] = [c for c in _candidatos(certa.replace("Qa5", "Qb5")) if c.san == "Qb5"]
        assert "Qa5" in ls.melhores(lido, valor)
