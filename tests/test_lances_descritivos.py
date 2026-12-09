"""A notação descritiva na linha de lances, na validação, no PGN e no token (PPD, parte 2)."""

from __future__ import annotations

import io
from dataclasses import replace

import chess
import chess.pgn
import pytest

from abbychess import lances as lc
from abbychess import texto as tx
from abbychess import tokens as tk

from tests.ajudantes import _lido  # noqa: E402,F401,F811

INICIAL = chess.STARTING_BOARD_FEN
#: A variante das trocas da Ruy Lopez, como a escreve um livro brasileiro em descritiva.
RUY = "1.P4R P4R 2.C3BR C3BD 3.B5C P3TD 4.BxC PDxB"
RUY_EM_SAN = ("e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "Bxc6", "dxc6")


def test_a_linha_descritiva_valida_o_diagrama():
    v = lc.validar(INICIAL, lc.primeira_linha(RUY, "pt"))
    assert v.confiavel and v.legais == 8
    assert v.lances == RUY_EM_SAN


def test_a_descritiva_espanhola_tem_o_alfil():
    texto = "1.P4R P4R 2.C3AR C3AD 3.A5C P3TD 4.AxC PDxA"
    v = lc.validar(INICIAL, lc.primeira_linha(texto, "es"))
    assert v.confiavel and v.lances == RUY_EM_SAN


def test_cada_idioma_le_a_ordem_dele():
    """O livro em inglês põe a coluna antes da fileira ("P-K4"); os latinos, a fileira antes
    ("P4R"). A ordem do outro não é lance."""
    assert lc.primeira_linha("1.P4K P4K", "en") == []
    assert lc.primeira_linha("1.P-K4 P-K4", "pt") == []


@pytest.mark.parametrize("texto, aviso", [
    ("1.P4R P5R", "1...P5R do texto não é legal aqui"),
    ("1.C3B", "1.C3B do texto é ambíguo aqui"),
    ("1.P4R+", "1.P4R+ do texto não dá xeque aqui"),
])
def test_o_lance_descritivo_que_nao_vale_diz_por_que(texto, aviso):
    v = lc.validar(INICIAL, lc.primeira_linha(texto, "pt"))
    assert v.estado == lc.ILEGAL and v.aviso == aviso


@pytest.mark.parametrize("texto, impresso, marca, juizo", [
    ("1.C6R+!desc.", "C6R+", "+", "!"),                  # o xeque descoberto do livro
    ("1.R3R+desc.", "R3R+", "+", ""),
    ("1.BxPB!", "BxPB", "", "!"),
])
def test_o_xeque_o_juizo_e_o_descoberto(texto, impresso, marca, juizo):
    [lance] = lc.primeira_linha(texto, "pt")
    assert (lance.impresso, lance.marca, lance.juizo) == (impresso, marca, juizo)


def test_o_pgn_da_linha_descritiva_sai_em_algebrico():
    d = _lido(INICIAL)
    d = replace(d, validacao=lc.validar(d.fen, lc.primeira_linha(RUY, "pt")))
    jogo = chess.pgn.read_game(io.StringIO(lc.pgn_do_diagrama(d)))
    assert tuple(n.san() for n in jogo.mainline()) == RUY_EM_SAN


@pytest.mark.parametrize("palavra, nucleo, xeque, sinal, peca", [
    ("BxPB", "BxPB", "", "", "B"),
    ("4.T4B+!", "T4B", "+", "!", "R"),
    ("C6R+!desc.", "C6R", "+", "!desc", "N"),
    ("P4R", "P4R", "", "", ""),
])
def test_a_fila_e_a_medida_veem_o_lance_descritivo(palavra, nucleo, xeque, sinal, peca):
    t = tk.classificar_token(palavra, "pt")
    assert (t.classe, t.nucleo, t.xeque, t.sinal, t.peca) == (tk.LANCE, nucleo, xeque, sinal, peca)


# ----------------------------------------------------------------------
# O lance das pretas com os pontos soltos, e a peça pela casa de onde sai
# ----------------------------------------------------------------------

@pytest.mark.parametrize("texto, rotulos", [
    ("1. . . . D6T+!! 2. RxD C6R+desc. 3. R4T", ["1...D6T+", "2.RxD", "2...C6R+", "3.R4T"]),
    ("Se 1. . . .,T2R; segue", ["1...T2R"]),
    ("1. P8B! . . . Ameaçando mate. 1. . . . TxB 2. R7B", ["1.P8B", "1...TxB", "2.R7B"]),
    ("1. .. . TxB 2. R7B", ["1...TxB", "2.R7B"]),       # o OCR juntou dois pontos
    ("1. P8T(C) R2R 2. C6B", ["1.P8T(C)", "1...R2R", "2.C6B"]),   # o parêntese do lance
    ("1. ... e5 2.Cf3", ["1...e5", "2.Cf3"]),             # o algébrico também
    ("1. … e5 2.Cf3", ["1...e5", "2.Cf3"]),
])
def test_o_numero_com_os_pontos_soltos_e_o_lance_das_pretas(texto, rotulos):
    """Xadrez Básico: as pretas jogam depois de "1. . . .", também para voltar à linha depois de
    um comentário. Sem isso, o lance ia para as brancas e a linha acabava no número seguinte."""
    assert [lance.rotulo() for lance in lc.primeira_linha(texto, "pt")] == rotulos


def test_a_peca_pela_casa_de_onde_sai():
    """Xadrez Básico, p. 251: "T(7C)7TR+!", a torre de 7C."""
    fen = "6nk/1R6/4PpP1/8/8/1p6/r5r1/4KR2"
    v = lc.validar(fen, lc.primeira_linha("1.T1T+ T7T 2. T(7C)7TR+! TxT 3. P7C mate.", "pt"))
    assert v.confiavel and v.lances == ("Rh1+", "Rh2", "Rh7+", "Rxh7", "g7+")


def _documento(diagrama_id: str, texto: str) -> tx.Documento:
    """O diagrama e uma linha de texto depois dele; cada caractere é um gid."""
    chars, palavras, gid = {}, [], 0
    for palavra in texto.split():
        gids = []
        for c in palavra:
            chars[gid] = c
            gids.append(gid)
            gid += 1
        palavras.append(tx.Palavra(tuple(gids)))
    blocos = (tx.Bloco("b0", None, "diagrama", (), diagrama_id),
              tx.Bloco("b1", None, "texto", (tx.Linha(tuple(palavras)),)))
    return tx.Documento(blocos, chars)


def test_os_glifos_do_lance_rejeitado_depois_dos_pontos_soltos():
    """O F-3 acha o lance rejeitado palavra a palavra: os pontos soltos contam lá também."""
    documento = _documento("d", "1. . . . D6T+!! 2. RxD C6R+desc.")
    diagrama = type("D", (), {"id": "d", "validacao": lc.Validacao(lc.ILEGAL, 3, 2, "x")})()
    gids = lc.gids_do_rejeitado(documento, diagrama, "pt")
    assert "".join(documento.chars[g] for g in gids) == "C6R+"


# ----------------------------------------------------------------------
# A descritiva inglesa
# ----------------------------------------------------------------------

#: A mesma variante das trocas, como a escreve um livro americano (o número sem ponto).
FISCHER = "1 P-K4 P-K4 2 N-KB3 N-QB3 3 B-N5 P-QR3 4 BxN QPxB"


@pytest.mark.parametrize("texto", [
    FISCHER,
    "1. P-K4 P-K4 2. Kt-KB3 Kt-QB3 3. B-Kt5 P-QR3 4. BxKt QPxB",
    "1.P-K4 P-K4 2.N-KB3 N-QB3 3.B-N5 P-QR3 4.BxN QPxB",
])
def test_a_linha_na_descritiva_inglesa_valida_o_diagrama(texto):
    v = lc.validar(INICIAL, lc.primeira_linha(texto, "en"))
    assert v.confiavel and v.lances == RUY_EM_SAN


def test_o_pgn_da_descritiva_inglesa_sai_em_algebrico():
    d = _lido(INICIAL)
    d = replace(d, validacao=lc.validar(d.fen, lc.primeira_linha(FISCHER, "en")))
    jogo = chess.pgn.read_game(io.StringIO(lc.pgn_do_diagrama(d)))
    assert tuple(n.san() for n in jogo.mainline()) == RUY_EM_SAN


@pytest.mark.parametrize("texto, rotulos", [
    ("1 P-K4 P-K4 2 N-KB3", ["1.P-K4", "1...P-K4", "2.N-KB3"]),
    ("12 ... N-B3 13 P-Q4", ["12...N-B3", "13.P-Q4"]),
    ("12 . . . N-B3", ["12...N-B3"]),
    ("23 RxPch! K-N1 24 Q-R5 ch K-B1", ["23.RxPch", "23...K-N1", "24.Q-R5", "24...K-B1"]),
    ("with 2 rooks after 1 P-K4", ["1.P-K4"]),           # o número antes de prosa é prosa
    ("10 Castles QR K-N1", ["10.Castles QR", "10...K-N1"]),
    ("10 Castles(Q) K-N1 11 O-O", ["10.Castles(Q)", "10...K-N1", "11.O-O"]),
    ("1 P-R8(Q) K-K2 2 Q-R7", ["1.P-R8(Q)", "1...K-K2", "2.Q-R7"]),   # o parêntese do lance
])
def test_o_numero_sem_ponto_o_xeque_e_o_roque_por_extenso(texto, rotulos):
    assert [lance.rotulo() for lance in lc.primeira_linha(texto, "en")] == rotulos


@pytest.mark.parametrize("texto", [
    "1 P-KB3 P-K4 2 P-KN4 Q-R5 mate", "1 P-KB3 P-K4 2 P-KN4 Q-R5mate",
    "1 P-KB3 P-K4 2 P-KN4 Q-R5ch", "1 P-KB3 P-K4 2 P-KN4 Q-R5 ch",
])
def test_o_mate_do_tolo_por_extenso(texto):
    v = lc.validar(INICIAL, lc.primeira_linha(texto, "en"))
    assert v.confiavel and v.lances == ("f3", "e5", "g4", "Qh4#")


@pytest.mark.parametrize("texto, aviso", [
    ("1 P-K4 P-K4 2 Q-R5ch", "2.Q-R5ch do texto não dá xeque aqui"),
    ("1 P-K4 P-K4 2 Q-R5 ch", "2.Q-R5 do texto não dá xeque aqui"),     # o "ch" solto também
    ("1 P-K4 P-K4 2 Q-R5 mate", "2.Q-R5 do texto não dá mate aqui"),
    ("1 P-K4 P-K5", "1...P-K5 do texto não é legal aqui"),
    ("1 N-B3", "1.N-B3 do texto é ambíguo aqui"),
])
def test_o_lance_ingles_que_nao_vale_diz_por_que(texto, aviso):
    v = lc.validar(INICIAL, lc.primeira_linha(texto, "en"))
    assert v.estado == lc.ILEGAL and v.aviso == aviso


def test_o_roque_por_extenso_vira_o_roque():
    texto = "1 P-K4 P-K4 2 N-KB3 N-QB3 3 B-B4 B-B4 4 Castles"
    v = lc.validar(INICIAL, lc.primeira_linha(texto, "en"))
    assert v.confiavel and v.lances[-1] == "O-O"


@pytest.mark.parametrize("palavra, classe, nucleo, xeque, sinal, peca", [
    ("Q-R5ch!", tk.LANCE, "Q-R5", "ch", "!", "Q"),
    ("Kt-KB3", tk.LANCE, "Kt-KB3", "", "", "N"),
    ("KR-Q1", tk.LANCE, "KR-Q1", "", "", "R"),
    ("QBPxP", tk.LANCE, "QBPxP", "", "", ""),
    ("N-B6dis.ch", tk.LANCE, "N-B6", "dis.ch", "", "N"),
    ("Q-R7mate", tk.LANCE, "Q-R7", "mate", "", "Q"),
    ("Castles", tk.LANCE, "Castles", "", "", ""),
])
def test_o_token_da_descritiva_inglesa(palavra, classe, nucleo, xeque, sinal, peca):
    t = tk.classificar_token(palavra, "en")
    assert (t.classe, t.nucleo, t.xeque, t.sinal, t.peca) == (classe, nucleo, xeque, sinal, peca)


@pytest.mark.parametrize("palavra, letras, classe", [
    ("ch", "en", tk.SINAL), ("mate", "en", tk.SINAL), ("dis.ch", "en", tk.SINAL),
    ("ch", "pt", tk.PROSA), ("P-K4", "pt", tk.PROSA), ("P4R", "en", tk.PROSA),
])
def test_o_xeque_solto_e_sinal_so_em_ingles(palavra, letras, classe):
    assert tk.classificar_token(palavra, letras).classe == classe


def test_os_glifos_do_lance_ingles_rejeitado_depois_do_numero_sem_ponto():
    documento = _documento("d", "1 P-K4 P-K5 2 N-KB3")
    diagrama = type("D", (), {"id": "d", "validacao": lc.Validacao(lc.ILEGAL, 3, 1, "x")})()
    gids = lc.gids_do_rejeitado(documento, diagrama, "en")
    assert "".join(documento.chars[g] for g in gids) == "P-K5"


def test_o_zero_nao_e_numero_de_lance():
    """Grau, *Rudimentos*, p. 180: o "o" do espanhol lido como "0" antes das reticências não
    é o lance 0 das pretas; a linha é a do "1."."""
    texto = "amenazando ...Txe2+ 0 ...Txe2+, especulando. 1.Tf6+ gxf6 2.Af4+"
    assert [lance.rotulo() for lance in lc.primeira_linha(texto, "es")] == [
        "1.Tf6+", "1...gxf6", "2.Af4+"]


def test_o_numero_sem_ponto_nao_leva_o_peao_que_nao_promove():
    """Grau, *Rudimentos*, p. 25: "del 1 al 8", com o "l" lido como "1", seria o lance "1.a1".
    O peão não chega à primeira nem à última fileira sem promover: não é o lance do número."""
    texto = "las líneas se numeran del 1 a1 8. Así: 1.e4 e5"
    assert [lance.rotulo() for lance in lc.primeira_linha(texto, "es")] == ["1.e4", "1...e5"]
    assert [lance.rotulo() for lance in lc.primeira_linha("7 bxa8=D Txa8", "es")] == [
        "7.bxa8=D", "7...Txa8"]


def _rotulos(texto: str, idioma: str):
    return [lance.rotulo() for lance in lc.primeira_linha(texto, idioma)]


def test_o_ponto_e_virgula_entre_os_pares_nao_corta_a_linha():
    """Os livros em descritiva separam as brancas das pretas com a vírgula e um lance do
    seguinte com o ponto e vírgula ("1. P4R, P3R; 2. P4D, P4D;"): a linha segue no número
    esperado. Outro número, a prosa ou a variante depois do ";" acabam a linha, como antes."""
    assert _rotulos("1. P4R, P3R; 2. P4D, P4D; 3. C3AD, A5C;", "es") == [
        "1.P4R", "1...P3R", "2.P4D", "2...P4D", "3.C3AD", "3...A5C"]
    assert _rotulos("13. ..., P3T; 14. A×C, C×A; 15. P×P, P×P", "es") == [
        "13...P3T", "14.A×C", "14...C×A", "15.P×P", "15...P×P"]
    assert _rotulos("19 ..., P-QB4; 20 QR-N1, Q-QB3; 21 Q-Q3!", "en") == [
        "19...P-QB4", "20.QR-N1", "20...Q-QB3", "21.Q-Q3"]
    assert _rotulos("1.e4 e5; 1.d4 d5", "pt") == ["1.e4", "1...e5"]
    assert _rotulos("1.e4 e5; e o resto 2.Cf3", "pt") == ["1.e4", "1...e5"]
    assert _rotulos("1.e4 e5; (2.f4) 2.Cf3", "pt") == ["1.e4", "1...e5"]


def test_o_numero_com_travessao():
    """O Fischer em português imprime o número com travessão ("7 — P4TD", "10 — ... CD3B",
    "1—P4R"): é o número do lance. Antes de prosa, o travessão segue travessão."""
    assert _rotulos("1 — P4R P3R 2 — P4D P4D", "pt") == ["1.P4R", "1...P3R", "2.P4D", "2...P4D"]
    assert _rotulos("1—P4R P3R 2—P4D P4D", "pt") == ["1.P4R", "1...P3R", "2.P4D", "2...P4D"]
    assert _rotulos("10 — ... CD3B 11 — O-O", "pt") == ["10...CD3B", "11.O-O"]
    assert _rotulos("10—...CD3B 11—O-O", "pt") == ["10...CD3B", "11.O-O"]
    assert _rotulos("12 — BxP+!, RxB; 13 — C5C+ etc.", "pt") == ["12.BxP+", "12...RxB", "13.C5C+"]
    assert _rotulos("de 1 — a resposta 2 — P4D", "pt") == ["2.P4D"]


def test_a_inglesa_com_travessao_e_traco_duplo():
    assert _rotulos("1. P--K4 P--K4 2. Kt--KB3 Kt—QB3", "en") == [
        "1.P--K4", "1...P--K4", "2.Kt--KB3", "2...Kt—QB3"]


def test_a_peca_pela_coluna_onde_esta_e_lance():
    assert _rotulos("26. ..., TC×P 27. P4R", "es") == ["26...TC×P", "27.P4R"]


def test_o_en_passant_espanhol_e_o_colado():
    """O "a.p." do espanhol (al paso) e o en passant colado ao lance, com o xeque depois dele
    (Keres, *El arte del análisis*: "fxg3a.p.+")."""
    assert _rotulos("40. ... fxg3a.p.+ 41. hxg3", "es") == ["40...fxg3a.p.+", "41.hxg3"]
    assert _rotulos("40. ... fxg3e.p.+ 41. hxg3", "es") == ["40...fxg3e.p.+", "41.hxg3"]
    assert _rotulos("5. P5R P4AD 6. PxPa.p.+", "es") == ["5.P5R", "5...P4AD", "6.PxPa.p.+"]
    for texto in ("40. ... fxg3a.p.+ 41. hxg3", "40. ... fxg3 a.p.+ 41. hxg3"):
        assert [l.marca for l in lc.primeira_linha(texto, "es")] == ["+", ""]
    assert tk.classificar_token("fxg3a.p.+", "es").xeque == "+"
    assert tk.classificar_token("a.p.+", "es").classe == tk.SINAL


def test_o_en_passant_descritivo_no_primeiro_lance():
    """O diagrama não diz o último lance: o "PxP a.p." que só o en passant explica abre a linha
    com a casa dele, como o "exd6" do algébrico (análise dos 15 livros, PPD "Fora")."""
    fen = "4k3/8/8/3pP3/8/8/8/4K3 w - - 0 1"
    for texto, idioma in (("1. PxP a.p.", "pt"), ("1. P×P a.p.", "es"), ("1. PxP", "pt"),
                          ("1 PxP e.p.", "en"), ("1. PxP a.p. R1B", "pt")):
        v = lc.validar(fen, lc.primeira_linha(texto, idioma), lado="w")
        assert (v.estado, v.lances[:1]) == (lc.CONFIAVEL, ("exd6",)), texto
    # As pretas: o peão branco acabou de andar duas casas.
    fen = "4k3/8/8/8/3Pp3/8/8/4K3 b - - 0 1"
    v = lc.validar(fen, lc.primeira_linha("1. ... PxP a.p.", "pt"), lado="b")
    assert (v.estado, v.lances) == (lc.CONFIAVEL, ("exd3",))


def test_o_pxp_jogavel_sem_en_passant_nao_ganha_a_casa():
    """Com outra captura de peão possível, o "PxP" é ela: a casa do en passant só entra quando
    nada mais explica o lance (o resolvedor acharia dois)."""
    fen = "4k3/8/5p2/3pP3/8/8/8/4K3 w - - 0 1"
    v = lc.validar(fen, lc.primeira_linha("1. PxP", "pt"), lado="w")
    assert (v.estado, v.lances) == (lc.CONFIAVEL, ("exf6",))


def test_as_manobras_e_as_casas_soltas_nao_sao_lances():
    """A manobra ("C(1C)2D-3C", Panov) e a casa solta da prosa ("em 3CD", "hacia 4AD", "en
    2C") não são lances: a linha acaba antes delas (análise dos 15 livros, §4)."""
    assert _rotulos("1. P4R P4R 2. C3BR e depois em 3CD", "pt") == ["1.P4R", "1...P4R", "2.C3BR"]
    assert _rotulos("1. P4R P4R 2. C(1C)2D-3C", "pt") == ["1.P4R", "1...P4R"]
    assert _rotulos("hacia 4AD", "es") == []
    assert _rotulos("1. P4R, P4R; 2. C3AR, C3AD; 3. A5C en 2C", "es") == [
        "1.P4R", "1...P4R", "2.C3AR", "2...C3AD", "3.A5C"]
