"""A régua dos lances: a volta às variantes, o PGN como gabarito e a conta (etapa 1 do plano)."""

from __future__ import annotations

import io
import sys
from collections import Counter
from pathlib import Path

import chess
import chess.pgn

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ferramentas"))
import folha_de_lances as fl  # noqa: E402
import lances_com_volta as lv  # noqa: E402
import medir_lances as ml  # noqa: E402
import verdade_do_pgn as vp  # noqa: E402

from abbychess import busca_de_lances as lb  # noqa: E402
from abbychess import decodificador_de_lances as dl  # noqa: E402
from abbychess import tokens as tk  # noqa: E402

PGN = "1. e4 e5 2. Nf3 (2. Bc4 Nc6 3. Qh5 g6) 2... Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 *"
IMPRESSO = "1.e4 e5 2.Nf3 2.Bc4 Nc6 3.Qh5 g6 2...Nc6 3.Bb5 a6 4.Ba4 Nf6 5.O-O Be7"


def _passos(texto: str, *, fen: str = ""):
    antes = [lv.Passo(lv.DIAGRAMA, 0, fen=fen)] if fen else []
    return antes + [lv.Passo(lv.PALAVRA, 0, tk.classificar_token(t, "en")) for t in texto.split()]


def _estados(texto: str, **k):
    return [e.estado for e in lv.Volta().andar(_passos(texto, **k)).estados]


def _jogo(pgn: str = PGN):
    return vp.na_ordem_impressa(chess.pgn.read_game(io.StringIO(pgn)))


def _medir(texto: str):
    return _medidas(texto)["ajuste"]["volta"]


def _medidas(texto: str):
    passos = _passos(texto)
    return ml.medir(passos, Counter(), [_jogo()], "en", lb.Busca().por_passo(passos))


def test_o_numero_que_volta_acha_a_posicao_da_variante():
    assert _estados("1.e4 e5 2.Nf3 Nc6 2.Bc4 Nc6 3.Qh5") == [dl.LEGAL] * 7


def test_o_parentese_devolve_a_posicao():
    assert _estados("1.e4 e5 (1...c5 2.Nf3) 2.Nf3 Nc6") == [dl.LEGAL] * 6


def test_o_diagrama_da_a_posicao_e_o_lado():
    assert _estados("40...Kd7 41.Kd4", fen="3k4/8/8/8/8/3K4/8/8") == [dl.LEGAL] * 2


def test_o_ilegal_ganha_a_sugestao_e_solta_a_posicao():
    volta = lv.Volta().andar(_passos("1.e4 e5 2.Nf6 Nc6 "))
    assert [e.estado for e in volta.estados] == [dl.LEGAL, dl.LEGAL, dl.ILEGAL, dl.SEM_POSICAO]
    assert volta.estados[2].sugestao == "Nf3"


def test_sem_numero_nem_diagrama_nada_e_marcado():
    assert _estados("depois Nf3 e 14.Rd8 vence") == [dl.SEM_POSICAO] * 2


def test_o_titulo_esquece_a_partida():
    passos = _passos("1.e4 e5") + [lv.Passo(lv.TITULO, 0)] + _passos("2.Nf3")
    assert lv.Volta().andar(passos).estados[-1].estado == dl.SEM_POSICAO


def test_o_pgn_sai_na_ordem_impressa():
    lances = _jogo()
    assert [x.san for x in lances] == "e4 e5 Nf3 Bc4 Nc6 Qh5 g6 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7".split()
    assert lances[3].posicao == lances[2].posicao


def test_a_variante_dentro_da_variante_fica_depois_do_lance_dela():
    lances = _jogo("1. e4 (1. d4 d5 (1... Nf6 2. c4) 2. Nf3) 1... e5 *")
    assert [x.san for x in lances] == "e4 d4 d5 Nf6 c4 Nf3 e5".split()


def test_o_livro_igual_ao_pgn_nao_tem_erro():
    c = _medir("1.e4 e5 2.Nf3 (2.Bc4 Nc6 3.Qh5 g6) 2...Nc6 3.Bb5 a6 4.Ba4 Nf6 5.O-O Be7")
    assert (c["certos"], c["errados"], c["certos_na_posicao"]) == (14, 0, 14)
    assert c["alarme"] == 0 and c["cobertura"] == 1


def test_a_variante_sem_parentese_engana_a_volta_em_silencio():
    """O defeito da linha de base, que a etapa 2 tem de consertar: o `2...Nc6` da linha é legal
    também na posição da variante, a mais recente, e a linha segue de lá até o
    roque, que nela não se joga."""
    c = _medir(IMPRESSO)
    assert (c["certos_na_posicao"], c["certos_na_posicao_errada"], c["certos_marcados"]) == (7, 5, 1)


def test_o_lance_lido_errado_e_visto_e_a_sugestao_confere():
    c = _medir(IMPRESSO.replace("3.Qh5", "3.Qh6"))
    assert (c["certos"], c["errados"], c["errados_marcados"]) == (13, 1, 1)
    assert c["sugestoes_certas"] == 1


def test_o_erro_que_segue_legal_conta_como_silencioso():
    c = _medir(IMPRESSO.replace("a6", "b6"))
    assert (c["errados"], c["errados_legais"], c["erros_vistos"]) == (1, 1, 0)


def test_a_palavra_sem_forma_de_lance_e_erro_visto():
    c = _medir(IMPRESSO.replace("3.Qh5", "3.Qh□"))
    assert (c["errados"], c["errados_sem_forma"], c["erros_vistos"]) == (1, 1, 1)


def test_o_lance_quebrado_em_duas_palavras_e_erro():
    c = _medir(IMPRESSO.replace("3.Qh5", "3.♕ 5"))
    assert (c["errados"], c["errados_sem_forma"]) == (1, 1)


def test_o_lance_nulo_do_pgn_nao_conta():
    assert [x.san for x in _jogo("1. e4 (1. -- e5) 1... c5 *")] == ["e4", "e5", "c5"]


def test_a_casa_de_origem_a_mais_nao_e_erro():
    assert _medir(IMPRESSO.replace("3.Bb5", "3.Bfb5"))["errados"] == 0


def test_a_partida_fora_do_livro_fica_ausente():
    livro = vp.LivroIndexado(_passos("uma prosa sem lance"), "en")
    assert vp.alinhar_o_jogo(livro, _jogo(), 0) == ([], 14)


def test_a_posicao_errada_e_contada():
    lance = vp.LanceDoPgn("Nf3", chess.STARTING_FEN)
    v = vp.Verdadeiro(0, lance, True, 0)
    c = ml.contar([v], {0: lv.Estado(dl.LEGAL, "8/8/8/8/8/8/8/8 w")})
    assert c["certos_na_posicao_errada"] == 1 and c["posicao_errada"] == 1


def test_distancia():
    assert [vp.distancia(*p) for p in (("Nf3", "Nf3"), ("Nf3", "Nh3"), ("xf6", "gxf6"))] == [0, 1, 1]


def test_o_sorteio_da_folha_foge_das_paginas_do_pgn_e_leva_os_desmentidos():
    passos = [lv.Passo(lv.PALAVRA, pagina, tk.classificar_token(t, "en"), (n,))
              for n, (pagina, t) in enumerate([(0, "1.e4"), (0, "e5"), (1, "Nf3"), (1, "Nc6")])]
    desmentido = vp.Verdadeiro(1, vp.LanceDoPgn("e6", chess.STARTING_FEN), False, 0)
    itens = fl.sortear(passos, ml.estados_por_passo(passos), [desmentido])
    assert sorted((i["pagina"], i["lido"], i["estrato"]) for i in itens) == [
        (0, "e5", fl.DESMENTIDO), (1, "Nc6", dl.LEGAL), (1, "Nf3", dl.LEGAL)]


def test_a_folha_nao_mostra_o_estrato():
    item = {"id": 0, "pagina": 3, "gids": [1], "lido": "</script>", "estrato": dl.ILEGAL}
    pagina = fl.pagina_html([item], {0: "QUJD"}, "x")
    assert dl.ILEGAL not in pagina and "QUJD" in pagina and pagina.count("</script>") == 1


def test_o_resumo_das_respostas_por_estrato():
    itens = [{"id": 0, "estrato": dl.ILEGAL}, {"id": 1, "estrato": dl.ILEGAL}]
    assert fl.resumir(itens, {"0": {"v": "igual", "texto": ""}}) == {
        dl.ILEGAL: {"na_folha": 2, "conferidos": 1, "igual": 1, "outro": 0, "nao": 0}}
