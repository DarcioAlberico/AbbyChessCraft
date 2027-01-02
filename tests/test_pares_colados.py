"""O par de letras colado que a rede lê como outra coisa (`letra_pela_palavra`), sem a palavra ter
sido lida em outro lugar: "camot", "rwo", "Toumament" e o "w" partido de "writh", do *Hedgehog*."""
from __future__ import annotations

import pytest
from core.box_model import BoxEntry

from abbychess import letra_pela_palavra as lp

#: A largura de cada leitura; as outras letras medem 20.
LARGURAS = {"m": 32, "r": 14, "w": 30, "i": 9, "l": 9, "t": 11}
_PROSA = ["the move you got is on the next page and more of them will remain for him",
          "from here the winner with the better game must simply wait for a mistake"]


def _linha(glifos, y: int) -> list:
    """Boxes de uma linha: cada glifo é a leitura, ou (leitura, largura); " " é o espaço."""
    boxes, x = [], 10
    for g in glifos:
        c, largura = g if isinstance(g, tuple) else (g, LARGURAS.get(g, 20))
        if c == " ":
            x += 14
            continue
        boxes.append(BoxEntry(c, x, y, x + largura, y + 30, 0.99, "neural"))
        x += largura + 1
    return boxes


def _le(glifos, metades=(), fora=()) -> str:
    """O que fica da palavra; `metades`: o que a rede vê em cada uma das duas partes."""
    boxes = _linha(glifos, 10)
    dela = len(boxes)
    for k, linha in enumerate(_PROSA, start=1):
        boxes += _linha(linha, 10 + 50 * k)
    antes = len(boxes)
    ids = {id(boxes[i]) for i in fora}
    paralela = list(range(antes))

    def ver(partes):
        return [metades[k] for k in range(2)] if len(partes) == 2 and metades else [{}] * len(partes)

    def cortar(e):
        meio = (e.x1 + e.x2) // 2
        return [BoxEntry("", e.x1, e.y1, meio, e.y2), BoxEntry("", meio, e.y1, e.x2, e.y2)]

    lp.completar_os_nao_lidos(boxes, (paralela,), ver, cortar, ids)
    assert len(paralela) == len(boxes)
    return "".join(b.char for b in boxes[:dela + len(boxes) - antes])


NN = ({"n": 0.99}, {"n": 0.99})
RN = ({"r": 0.99}, {"n": 0.99})


@pytest.mark.parametrize("glifos, metades, certa", [
    (["c", "a", ("m", 41), "o", "t"], NN, "cannot"),
    ([("rw", 40), "o"], ({"t": 0.95}, {"w": 0.98}), "two"),
    (["t", ("tr", 35), "e", "e"], ({"h": 0.99}, {"r": 0.99}), "three"),
    (["T", "o", "u", ("m", 34), "a", "m", "e", "n", "t"], RN, "Tournament"),
    (["w", "i", ("m", 41), "i", "n", "g", ".", ")"], NN, "winning.)"),
])
def test_o_par_colado_vale_sem_a_palavra_ter_sido_lida(glifos, metades, certa):
    assert _le(glifos, metades) == certa


def test_a_leitura_fraca_das_metades_ainda_exige_a_palavra_lida():
    assert _le(["c", "a", ("m", 41), "o", "t"], ({"n": 0.8}, {"n": 0.8})) == "camot"


def test_o_m_de_largura_normal_não_é_rn():
    assert _le(["T", "o", "u", "m", "a", "m", "e", "n", "t"], RN) == "Toumament"


def test_a_palavra_conhecida_e_a_mantida_à_mão_ficam():
    assert _le(["h", "o", ("m", 41), "e"], NN) == "home"
    assert _le(["c", "a", ("m", 41), "o", "t"], NN, fora=(2,)) == "camot"


def test_a_palavra_partida_pelo_hífen_fica():
    assert _le(["c", "a", ("m", 41), "o", "t", "-"], NN) == "camot-"


@pytest.mark.parametrize("glifos, certa", [
    ([("w", 23), ("r", 6), "i", "t", "h"], "with"),
    (["p", "a", ("w", 23), ("r", 7), "n", "."], "pawn."),
    (["w", "r", "i", "t", "h"], "writh"),                    # o "r" inteiro não é lasca
    ([("w", 23), ("r", 6), "o", "n", "g"], "wrong"),         # a palavra com o "r" existe
])
def test_o_w_partido_volta_a_ser_um(glifos, certa):
    assert _le(glifos) == certa


def test_o_w_unido_cobre_os_dois_boxes():
    boxes = _linha([("w", 23), ("r", 6), "i", "t", "h"], 10) + _linha(_PROSA[0], 60)
    fim = boxes[1].x2
    assert lp.completar_os_nao_lidos(boxes, (), lambda p: [{}] * len(p), lambda e: [e]) == 1
    assert (boxes[0].char, boxes[0].x2, boxes[1].char) == ("w", fim, "i")


def test_o_w_partido_mantido_à_mão_fica():
    assert _le([("w", 23), ("r", 6), "i", "t", "h"], fora=(1,)) == "writh"


def test_varias_lascas_com_a_lista_fora_da_ordem_de_leitura():
    """Os boxes nem sempre estão na ordem de leitura: aqui o "w" da primeira palavra é o último."""
    boxes = (_linha([("w", 23), ("r", 6), "i", "t", "h"], 10)
             + _linha(_PROSA[0], 60) + _linha(_PROSA[1], 110)
             + _linha(["p", "a", ("w", 23), ("r", 7), "n"], 160))
    boxes.append(boxes.pop(0))                               # r i t h ... p a w r n w
    paralela = [b.char for b in boxes]
    assert lp.completar_os_nao_lidos(boxes, (paralela,), lambda p: [{}] * len(p),
                                     lambda e: [e]) == 2
    assert paralela == [b.char for b in boxes]
    assert "".join(b.char for b in boxes[:3]) == "ith"
    assert "".join(b.char for b in boxes[-5:]) == "pawnw"
    assert all(b.x2 - b.x1 > 23 for b in (boxes[-1], boxes[-3]))


def test_a_letra_so_exige_a_palavra_lida_mesmo_com_certeza():
    """O corte em dois é a prova; uma letra só, mesmo a 0,95, pode dar outra palavra."""
    boxes = _linha(["w", "r", ("", 20), "n", "g"], 10)
    for k, linha in enumerate(_PROSA, start=1):
        boxes += _linha(linha, 10 + 50 * k)
    assert lp.completar_os_nao_lidos(boxes, (), lambda p: [{"o": 0.95}] * len(p),
                                     lambda e: [e]) == 0


def test_a_lasca_so_sai_se_a_palavra_existe_sem_ela():
    assert _le([("w", 23), ("r", 6), "q", "x", "h"]) == "wrqxh"


def test_o_r_quase_inteiro_nao_e_lasca():
    assert _le([("w", 23), ("r", 11), "i", "t", "h"]) == "writh"


def test_o_m_girado_ou_negativo_nao_e_cortado():
    larguras = {"m": 32, "r": 14}
    box = BoxEntry("m", 0, 0, 36, 30, 1.0, "neural")
    assert len(lp._no_r(box, larguras)[0]) == 2
    box.angulo = 90
    assert lp._no_r(box, larguras) == ()
    box.angulo, box.negativo = 0, True
    assert lp._no_r(box, larguras) == ()
    assert lp._no_r(BoxEntry("m", 0, 0, 36, 30, 1.0, "neural"), {"m": 32}) == ()
