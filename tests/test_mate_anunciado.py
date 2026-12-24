"""O "mate em N" do livro contra a posição lida (plano dos lances, etapa 6)."""

from __future__ import annotations

import pytest

from abbychess import diagrama_pelos_lances as dp
from abbychess import diagramas as dg
from abbychess import mate_anunciado as ma
from abbychess import motor_de_xadrez as mx
from abbychess import servidor_de_leitura as sv
from abbychess import texto as tx
from abbychess.projeto import ProjetoDeLivro
from tests.ajudantes import _abrir, _escrever, _lido, _pagina_sintetica, esperar
from tests.motor_falso import MotorFalso

#: Td8 mate; e a mesma com a torre branca de d1 lida preta.
CERTA = "6k1/5ppp/8/8/8/8/5PPP/3R2K1"
ERRADA = CERTA.replace("3R2K1", "3r2K1")
D1 = 59
EM_DOIS = "1r4k1/5ppp/8/8/8/8/3R1PPP/3R2K1"
BRANCAS_EM_1 = dp.Anuncio(1, "w")


def _vista(fen: str, **outras):
    vista = [{c: 0.99} for c in dp.em_casas(fen)]
    for casa, peca in outras.items():
        vista["abcdefgh".index(casa[0]) + 8 * (8 - int(casa[1]))][peca] = 0.01
    return vista


# ------------------------------------------------------------ a frase
@pytest.mark.parametrize("texto, dito", [
    ("White mates: mate in 3", (3, "w")), ("Mate in two.", (2, "")), ("Las negras dan mate en 5", (5, "b")),
    ("Las b1ancas dan mate en tresjugadas", (3, "w")), ("mate en dosjugadas", (2, "")),
    ("As pretas dão mate em dois lances", (2, "b")), ("Weiß: Matt in 4", (4, "w")),
    ("Les blancs font mat en trois coups", (3, "w")), ("mate en l jugada", (1, "")),
    ("White to play, Black is mated: mate in 2", (2, "")),
    ("threatening mate in two", None), ("con amenaza de mate en 2", None),
    ("after 23.Qh7 it is mate in 3", None), ("believing 135...♖f1! would lead to mate in two", None),
    ("el b1anc0 da mate en 2", (2, "w")), ("it is mate in one or two moves", None),
    ("mate in the end", None), ("checkmate", None), ("", None)])
def test_ler_a_frase(texto, dito):
    assert ma.ler_a_frase(texto) == dito


# ------------------------------------------------------------ o juízo
def test_o_mate_achado_nao_confirma_as_casas_mas_diz_quem_joga():
    juizo = ma.julgar(dp.Juizo(), CERTA, BRANCAS_EM_1, MotorFalso())
    assert (juizo.acha, juizo.lado, juizo.confirmado, juizo.trocas) == (1, "w", False, ())
    assert not ma.desmentido(juizo)
    oferta = dp.oferta(juizo, CERTA, CERTA, "w", "assumido")
    assert (oferta.confirma, oferta.rotulo, oferta.lado) == (False, "Jogam as brancas", "w")
    assert "O Stockfish acha aqui o mate em 1 das brancas" in oferta.texto
    assert dp.oferta(juizo, CERTA, CERTA, "w", "usuario").rotulo == ""


def test_a_peca_que_a_rede_tambem_via_devolve_o_mate():
    juizo = ma.julgar(dp.Juizo(), ERRADA, BRANCAS_EM_1, MotorFalso(), _vista(ERRADA, d1="R"))
    assert juizo.trocas == (dp.Troca(D1, "r", "R"),) and juizo.de == dp.MATE and ma.desmentido(juizo)
    oferta = dp.oferta(juizo, ERRADA, ERRADA, "w", "assumido")
    assert oferta.rotulo == "Pôr ♖ em d1" and oferta.texto.startswith("O mate anunciado pede outra peça")
    aceita = dp.oferta(juizo, ERRADA, CERTA, "w", "usuario")
    assert "acha aqui o mate em 1" in aceita.texto and not aceita.confirma


def test_sem_peca_que_sirva_e_so_um_aviso():
    for vista in ((), _vista(ERRADA, h7="P")):
        juizo = ma.julgar(dp.Juizo(), ERRADA, BRANCAS_EM_1, MotorFalso(), vista)
        oferta = dp.oferta(juizo, ERRADA, ERRADA, "w", "assumido")
        assert not juizo.trocas and oferta.aviso and not oferta.rotulo
        assert "o livro também pode errar" in oferta.texto


def test_a_troca_de_duas_casas_nao_se_propoe():
    # O peão de d4 não existe, e a torre é branca: só com as duas trocas há mate.
    duas = ERRADA.replace("8/8/8/8", "8/8/3p4/8")
    juizo = ma.julgar(dp.Juizo(), duas, BRANCAS_EM_1, MotorFalso(), _vista(duas, d1="R", d4=dp.VAZIA))
    assert not juizo.trocas and ma.desmentido(juizo)


def test_o_numero_diferente_tambem_desmente():
    juizo = ma.julgar(dp.Juizo(), EM_DOIS, BRANCAS_EM_1, MotorFalso())
    assert juizo.acha == 2 and ma.desmentido(juizo)
    assert "(acha em 2)" in dp.oferta(juizo, EM_DOIS, EM_DOIS, "w", "assumido").texto


def test_sem_o_lado_na_frase_vale_o_mate_de_qualquer_um():
    virado = "3r2k1/5ppp/8/8/8/8/5PPP/6K1"          # o mate é das pretas
    juizo = ma.julgar(dp.Juizo(), virado, dp.Anuncio(1, ""), MotorFalso())
    assert juizo.acha == 1 and juizo.lado is None
    assert dp.oferta(juizo, virado, virado, "w", "assumido").rotulo == ""


def test_o_que_os_lances_disseram_fica():
    motor = MotorFalso()
    for dito in (dp.Juizo(confirmado="depois de Nf3"), dp.Juizo(trocas=(dp.Troca(0, "r", "R"),), de=dp.ANTES)):
        assert ma.julgar(dito, ERRADA, BRANCAS_EM_1, motor) is dito
    assert motor.perguntas == 0


# ------------------------------------------------------------ na página
CAIXA = (20, 90, 220, 290)


@pytest.fixture
def janela(app, tmp_path, monkeypatch):
    monkeypatch.delenv(mx.VARIAVEL, raising=False)
    monkeypatch.setattr(sv, "alternativas_das_casas",
                        lambda _imagem, caixas: [_vista(ERRADA, d1="R") for _ in caixas])
    projeto = ProjetoDeLivro.criar(tmp_path, "Livro", _pagina_sintetica(tmp_path / "p.png"))
    projeto.dados.letras_das_pecas = "KQRBN"
    j = _abrir(projeto)
    yield j
    j.close()


@pytest.fixture
def motor(janela, tmp_path, monkeypatch):
    """O motor escolhido, com o falso no lugar dele."""
    executavel, falso = tmp_path / "motor.exe", MotorFalso()
    executavel.write_bytes(b"")
    monkeypatch.setattr(mx, "_escolhido", str(executavel))
    monkeypatch.setattr(mx, "Motor", falso)
    return falso


def _conferir(app, j, diagrama, texto):
    pagina = _escrever(j, texto)
    pagina.tabuleiros, pagina.diagramas = [CAIXA], dg.com_ids([diagrama])
    j.pagina.ir_para(0)
    j.conferencia.conferir(0)
    _esperar(app, j)
    return j.editor_diagrama


def _esperar(app, j):
    assert esperar(lambda: not j.conferencia.juizos.calculando), "o juízo não chegou"
    app.processEvents()


def test_a_frase_e_do_diagrama_da_coluna_dela(janela):
    pagina = _escrever(janela, "dan mate en 1", "", "", "", "", "mate en dos")
    ao_lado = (700, 90, 900, 290)
    pagina.tabuleiros, pagina.diagramas = [CAIXA, ao_lado], dg.com_ids(
        [_lido(CERTA, caixa=CAIXA), _lido(CERTA, caixa=ao_lado)])
    achados = ma.da_pagina(pagina, tx.montar(pagina))
    assert list(achados) == [CAIXA] and achados[CAIXA].lances == 2      # a de baixo está mais perto
    pagina.diagramas = []
    assert ma.da_pagina(pagina, tx.montar(pagina)) == {}


def test_a_peca_do_mate_entra_no_editor_por_conferir(app, janela, motor):
    editor = _conferir(app, janela, _lido(ERRADA, caixa=CAIXA), "blancas mate en 1")
    quadro = editor.pelos_lances
    assert quadro.isVisible() and quadro.botao.text() == "Pôr ♖ em d1"
    quadro.botao.click()
    assert editor.tabuleiro().fen().split()[0] == CERTA
    assert janela.pagina.diagramas[0].fen.split()[0] == ERRADA          # só o conferido grava
    assert quadro.botao.text() == "Jogam as brancas"
    # Achar o mate não responde pela orientação, como os lances fazem.
    assert "Orientação não confirmada" in editor.avisos.text()


def test_sem_motor_nada_se_diz_e_o_motor_escolhido_refaz_a_conta(app, janela, monkeypatch, tmp_path):
    editor = _conferir(app, janela, _lido(ERRADA, caixa=CAIXA), "blancas mate en 1")
    assert editor.pelos_lances.isHidden()
    executavel = tmp_path / "motor.exe"
    executavel.write_bytes(b"")
    monkeypatch.setattr(mx, "Motor", MotorFalso())
    monkeypatch.setattr(mx, "_escolhido", str(executavel))
    janela.conferencia.juizos.agora()
    _esperar(app, janela)
    assert editor.pelos_lances.botao.text() == "Pôr ♖ em d1"


def test_o_motor_que_falha_nao_leva_o_juizo_dos_lances(app, janela, motor, caplog):
    motor.falha = "caiu"
    editor = _conferir(app, janela, _lido(ERRADA, caixa=CAIXA), "blancas mate en 1")
    assert editor.pelos_lances.isHidden() and "sem o mate anunciado da página 1: caiu" in caplog.text


def test_o_conferido_nao_se_julga(app, janela, motor):
    _conferir(app, janela, _lido(ERRADA, caixa=CAIXA, conferido=True), "blancas mate en 1")
    assert motor.perguntas == 0
