"""O `!` e a vírgula lidos como haste depois do lance (`sinal_do_lance`, CA-6.19)."""
from __future__ import annotations

import pytest
from core.box_model import BoxEntry

from abbychess import letra_pela_palavra as lp
from abbychess import sinal_do_lance as sl


def _glifos(texto: str, baixos=(), curtos=()) -> list:
    """Uma palavra com os glifos na altura da maiúscula (32 px); os de `baixos` são vírgulas, e
    os de `curtos` têm meia altura, no alto."""
    return [BoxEntry(c, 30 + 22 * k, 126 if k in baixos else 100, 48 + 22 * k,
                     116 if k in curtos else 138 if k in baixos else 132, 0.99, "neural")
            for k, c in enumerate(texto)]


def _corrigida(texto: str, **forma) -> str:
    boxes = _glifos(texto, **forma)
    gids = list(range(len(boxes)))
    trocas = sl.trocas(gids, {g: b.char for g, b in enumerate(boxes)}, dict(enumerate(boxes)))
    return "".join(trocas.get(g, boxes[g].char) for g in gids)


@pytest.mark.parametrize("lida, certa", [
    ("♗c8l", "♗c8!"), ("♗d2I", "♗d2!"), ("20.f4l", "20.f4!"), ("6.♗e5|", "6.♗e5!"),
    ("♘bd2l", "♘bd2!"), ("♖1xa3l", "♖1xa3!"), ("3.exd5l", "3.exd5!"), ("[2.♘f2lI", "[2.♘f2!!"),
    ("♗c8l+", "♗c8!+"), ("1...♕f4l]", "1...♕f4!]"),
])
def test_a_haste_da_altura_do_algarismo_e_a_exclamacao(lida, certa):
    assert _corrigida(lida) == certa


@pytest.mark.parametrize("lida", ["♖f7I", "♖f7!", "♖f7l"])
def test_a_haste_no_pe_da_linha_e_a_virgula(lida):
    assert _corrigida(lida, baixos=(3,)) == "♖f7,"


def test_a_exclamacao_seguida_da_virgula():
    assert _corrigida("♔f3l!", baixos=(4,)) == "♔f3!,"


@pytest.mark.parametrize("texto", [
    "a1l", "e1l", "f4l",                  # sem figurina nem número, pode ser palavra
    "♘f31", "♗c8", "♗c8!",
    "♔f3If", "♔f3l2",                     # o espaço perdido antes de outra palavra
    "♗cl", "♔l", "Il", "20.l",            # não chegou à casa
    "x♗c8l",
])
def test_o_resto_fica(texto):
    assert _corrigida(texto) == texto


@pytest.mark.parametrize("y1, y2, certa", [
    (104, 131, "♗c8!"),                   # 0,84 do algarismo ainda é o sinal
    (112, 138, "♗c8!"),                   # começa acima do meio dele: não é a vírgula
])
def test_a_altura_e_o_meio_do_algarismo_decidem(y1, y2, certa):
    boxes = _glifos("♗c8l")
    boxes[3].y1, boxes[3].y2 = y1, y2
    char = {g: b.char for g, b in enumerate(boxes)}
    assert {**char, **sl.trocas(range(4), char, dict(enumerate(boxes)))}[3] == certa[3]


def test_a_haste_curta_no_alto_fica():
    assert _corrigida("♗c8l", curtos=(3,)) == "♗c8l"


def test_o_glifo_virtual_nao_tem_caixa_e_fica():
    char = dict(enumerate("♗c8l"))
    boxes = dict(enumerate(_glifos("♗c8l")))
    for sem in (2, 3):
        assert sl.trocas(range(4), char, {g: b for g, b in boxes.items() if g != sem}) == {}


def test_a_leitura_troca_e_respeita_o_confirmado():
    boxes, fixo = _glifos("♗c8l"), _glifos("♗c8l")
    lp.corrigir_na_leitura(boxes)
    lp.corrigir_na_leitura(fixo, fora={id(fixo[3])})
    assert [b[3].char for b in (boxes, fixo)] == ["!", "l"]
