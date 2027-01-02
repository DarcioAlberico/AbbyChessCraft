"""A letra que só a palavra decide, já na leitura (`letra_pela_palavra`): `o`/`0`, `l`/`1`/`I` e
a vírgula pelo apóstrofo. Só as trocas seguras; o que o usuário confirmou não muda."""

from __future__ import annotations

from dataclasses import replace

import pytest
from core.box_model import BoxEntry

from abbychess import arrumacao
from abbychess import letra_pela_palavra as lp
from abbychess.leitor import FONTE_LIVRO, FONTE_MANUAL, FONTE_NATIVA
from abbychess.modelo import Pagina
from abbychess.servidor_de_leitura import PaginaLida

#: O bastante para a página dizer que é em inglês, e em espanhol.
INGLES = "the move of the black and white is that with this for the move which was by the"
ESPANHOL = "el rey y los del las con es una lo su pero negras blancas el los del las"
BAIXAS = set("aemnrucosvwxz")


def _linha(texto: str, y: int = 100, fonte: str = FONTE_LIVRO) -> list:
    saida = []
    for k, c in enumerate(texto):
        if c == " ":
            continue
        topo = y + 11 if c in BAIXAS else y
        baixo = y + 31
        if c == ",":                      # a vírgula no alto é o apóstrofo lido errado
            baixo = y + 10
        elif c in "'.":                   # e o apóstrofo na base, a vírgula
            topo, baixo = y + 26, y + 36
        saida.append(BoxEntry("" if c == "□" else c, 300 + 24 * k, topo, 322 + 24 * k, baixo,
                              0.99, fonte))
    return saida


def _corrigida(texto: str, prosa: str = INGLES, fonte: str = FONTE_LIVRO) -> str:
    boxes = _linha(texto, fonte=fonte)
    lp.corrigir_na_leitura(boxes + _linha(prosa, y=200))
    letras = iter(b.char or "□" for b in boxes)
    return "".join(" " if c == " " else next(letras) for c in texto)


@pytest.mark.parametrize("lida, certa", [
    ("p0siti0n", "position"), ("wou1d", "would"), ("natura11y", "naturally"),
    ("0f", "of"), ("t0", "to"), ("tw0", "two"),
    ("lt was", "It was"), ("ln the", "In the"), ("lnternet", "Internet"),
    ("lllustrative", "Illustrative"), ("l think", "I think"),
    ("the Black,s", "the Black's"), ("the men don,t", "the men don't"),
    ("the king'", "the king,"), ("the men shou1dn,t", "the men shouldn't"), ("l5.♘f3", "15.♘f3"), ("7o.♔d6", "70.♔d6"), ("14.♕dl", "14.♕d1"),
])
def test_a_palavra_decide(lida, certa):
    assert _corrigida(lida) == certa


@pytest.mark.parametrize("texto", [
    "40th", "45th", "370", "1st", "lst", "ltd", "0-0", "0-0-0", "e4", "♖e1",
    "llegar", "lhe", "lance", "zugzwang", "As",
    "l point", "another l pOint", "l move", "♖f l and",             # é o número
    "whe11", "paw11s", "lnais",                          # when, pawns, mais: o 11 e o ln são n e m
    "l0", "1o",                                          # 10 ou lo: a revisão decide
    "□ltan", "p0s□tion",
])
def test_o_que_ja_esta_certo_ou_nao_se_sabe_fica(texto):
    assert _corrigida(texto) == texto


@pytest.mark.parametrize("lida, certa", [
    ("fina11y; and", "finally; and"), ("accurate1y.", "accurately."),
    ("f6r the", "for the"), ("bef6re", "before"),
])
def test_o_dicionario_responde_com_a_pontuacao_em_volta(lida, certa):
    """No Yusupov: "diagonal," não está no dicionário, "diagonal" está."""
    boxes = _linha(lida.replace("f6", "f"))
    if "f6" in lida:
        next(b for b in boxes if b.char == "f").char = "f6"
    lp.corrigir_na_leitura(boxes + _linha(INGLES, y=200))
    assert "".join(b.char for b in boxes) == certa.replace(" ", "")


@pytest.mark.parametrize("texto", ["on f", "on f."])
def test_a_casa_f6_fica(texto):
    """"fo" está no dicionário: a casa sozinha, com ou sem ponto, continua casa."""
    boxes = _linha(texto)
    casa = next(b for b in boxes if b.char == "f")
    casa.char = "f6"
    lp.corrigir_na_leitura(boxes + _linha(INGLES, y=200))
    assert casa.char == "f6"


@pytest.mark.parametrize("lida, certa", [
    ("in 'sights, and", "in 'sights' and"), ("the 'long word, here", "the 'long word' here"),
    ("the sights, and", "the sights, and"),
])
def test_a_virgula_no_alto_fecha_a_aspa_aberta(lida, certa):
    boxes = _linha(lida)
    for b in boxes:
        if b.char == "'":                                     # a de abrir, no alto
            b.y1, b.y2 = 100, 110
    lp.corrigir_na_leitura(boxes + _linha(INGLES, y=200))
    assert "".join(b.char for b in boxes) == certa.replace(" ", "")


@pytest.mark.parametrize("lida, certa", [
    ("king.s own", "king's own"), ("the men don.t", "the men don't"),
    ("King.The pawn", "King.The pawn"),                       # só o fim de palavra inglês
])
def test_o_ponto_no_alto_e_o_apostrofo(lida, certa):
    boxes = _linha(lida)
    for b in boxes:
        if b.char == ".":
            b.y1, b.y2 = 100, 109
    lp.corrigir_na_leitura(boxes + _linha(INGLES, y=200))
    assert "".join(b.char for b in boxes) == certa.replace(" ", "")


@pytest.mark.parametrize("lida, certa", [
    ("it foIlows:", "it follows:"), ("exceIIent", "excellent"), ("BIack's", "Black's"),
    ("possibIe", "possible"), ("DoImatov,", "Dolmatov,"),
    ("SaIkov", "Salkov"),             # o nome que o dicionário não tem
    ("GhrbI", "Ghrbl"), ("fataI", "fatal"), ("TaI", "Tal"), ("IndefinabIe", "Indefinable"),
    ("Iimited", "limited"), ("(Iost)", "(lost)"),
])
def test_o_I_da_palavra_em_minusculas_e_l(lida, certa):
    assert _corrigida(lida) == certa


@pytest.mark.parametrize("texto", [
    "inItaly", "ifIt",                    # o espaço perdido: outra palavra começa no I
    "thatI", "whenI,", "asI", "(soI", "handI", "butI'd", "hadI'd", "AndI'll", "PartI",      # e o pronome e o romano colados
    "McIntyre", "McIlvanney", "MacInroy",
    "It", "Illustrative", "Ivanov", "Iimitod", "BIanco",                # no começo, só o dicionário
    "ENDINGS", "WIN", "VII",
    "po□sibIe",
])
def test_o_I_de_verdade_fica(texto):
    assert _corrigida(texto) == texto


def test_a_palavra_recebe_o_apostrofo_e_o_l():
    """"BIack.s" (Panchenko, p. 86): o ponto no alto e o `I` na mesma palavra."""
    boxes = _linha("BIack.s")
    boxes[5].y1, boxes[5].y2 = 100, 109
    lp.corrigir_na_leitura(boxes + _linha(INGLES, y=200))
    assert "".join(b.char for b in boxes) == "Black's"


def test_o_I_no_meio_sem_dicionario_fica():
    assert _corrigida("alfiI", prosa=ESPANHOL) == "alfiI"


def test_o_I_da_pagina_sem_idioma_fica():
    assert _corrigida("foIlows", prosa="♘f3 ♘f6") == "foIlows"


def test_o_l_sozinho_so_e_i_em_ingles():
    assert _corrigida("l rey", prosa=ESPANHOL) == "l rey"


def test_sem_dicionario_vale_o_contexto():
    """O espanhol não tem lista: "el" pelo artigo, e as palavras de letras."""
    assert _corrigida("e1 alfi1 b1anc0", prosa=ESPANHOL) == "el alfil blanco"


@pytest.mark.parametrize("fonte", [FONTE_MANUAL, FONTE_NATIVA])
def test_o_confirmado_e_o_nativo_ficam(fonte):
    assert _corrigida("p0siti0n", fonte=fonte) == "p0siti0n"


def test_o_glifo_de_fora_fica():
    boxes = _linha("p0siti0n")
    lp.corrigir_na_leitura(boxes, fora={id(boxes[1])})
    assert "".join(b.char for b in boxes) == "p0sition"


def _lida(boxes) -> PaginaLida:
    return PaginaLida(boxes, [None] * len(boxes), [], 20.0)


def test_a_leitura_aplica_e_a_releitura_respeita_o_revisado():
    pagina = Pagina(pid=0, indice=0)
    arrumacao.aplicar_lida(pagina, _lida(_linha("p0siti0n")), "en")
    assert "".join(b.entry.char for b in pagina.boxes) == "position"
    pagina.boxes[1].entry.char = "0"
    pagina.boxes[1] = replace(pagina.boxes[1], revisado=True)
    arrumacao.aplicar_lida(pagina, _lida(_linha("p0siti0n")), "en")
    assert "".join(b.entry.char for b in pagina.boxes) == "p0sition"
