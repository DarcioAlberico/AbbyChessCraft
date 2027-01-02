"""O espaço perdido entre duas palavras na linha justificada apertada ("rookand"): a marca
automática pela palavra (`letra_pela_palavra.espacos_pela_palavra`, CA-6.15)."""
from __future__ import annotations

from core.box_model import BoxEntry

from abbychess import letra_pela_palavra as lp

#: Lacuna dentro da palavra, entre palavras, e a que o core não vê como espaço (abaixo da
#: metade da largura, 15 px, e acima de 0,4 dela).
DENTRO, ENTRE, APERTADA = 2, 12, 7
#: A lacuna depois do "f", que o gancho dele encolhe: abaixo de 0,4 larguras (6 px), e acima
#: com o `GANCHO_DO_F` (0,25 larguras, 3,75 px).
DEPOIS_DO_F = 4
LACUNAS = {"|": APERTADA, "^": DEPOIS_DO_F}

_INGLES = ("the rook and the king go together in the game",
           "the strong player won the game again with the bishop")


def _linha(palavras, y: int) -> list:
    """Boxes de uma linha; na palavra, "|" é a lacuna `APERTADA` e "^" a do gancho do "f"."""
    boxes, x = [], 10
    for k, palavra in enumerate(palavras):
        if k:
            x += ENTRE - DENTRO
        for c in palavra:
            if c in LACUNAS:
                x += LACUNAS[c] - DENTRO
                continue
            boxes.append(BoxEntry(c, x, y, x + 15, y + 20, 0.97, "neural"))
            x += 15 + DENTRO
    return boxes


def _pagina(*primeira) -> list:
    boxes = _linha(primeira, 10)
    for k, linha in enumerate(_INGLES, start=1):
        boxes += _linha(linha.split(), 10 + 40 * k)
    return boxes


def _palavra_partida(boxes, espacos) -> list:
    return ["".join(b.char for b in boxes[:i][-4:]) + "|" + boxes[i].char for i in espacos]


def test_rookand_se_parte_em_rook_and():
    boxes = _pagina("the", "rook|and", "the")
    assert _palavra_partida(boxes, lp.espacos_pela_palavra(boxes)) == ["rook|a"]


def test_a_palavra_conhecida_fica():
    """"Blackmore" é do dicionário, com a lacuna larga ou não."""
    boxes = _pagina("the", "black|more", "the")
    assert lp.espacos_pela_palavra(boxes) == []


def test_a_lacuna_comum_não_parte():
    boxes = _pagina("the", "rookand", "the")
    assert lp.espacos_pela_palavra(boxes) == []


def test_as_metades_precisam_ser_conhecidas():
    """"fi|rst" (a ligadura) e "ro|okxyz" não são duas palavras."""
    boxes = _pagina("the", "qzx|vbw", "the")
    assert lp.espacos_pela_palavra(boxes) == []


def test_o_número_não_se_parte():
    boxes = _pagina("the", "1|947", "the")
    assert lp.espacos_pela_palavra(boxes) == []


def test_duas_lacunas_largas_na_mesma_palavra():
    """Na leitura, "which makes use" pode vir como uma palavra só, com dois espaços apertados."""
    boxes = _pagina("the", "which|makes|use", "the")
    assert _palavra_partida(boxes, lp.espacos_pela_palavra(boxes)) == ["hich|m", "akes|u"]


def test_o_gancho_do_f_completa_a_lacuna():
    """Depois do "f" o box passa da tinta, e a lacuna sai menor: "of^the" é "of the"."""
    boxes = _pagina("the", "of^the", "game")
    assert _palavra_partida(boxes, lp.espacos_pela_palavra(boxes)) == ["heof|t"]


def test_a_lacuna_do_gancho_entre_outras_letras_não_parte():
    boxes = _pagina("the", "ro^okand", "game")
    assert lp.espacos_pela_palavra(boxes) == []


def test_a_palavra_de_uma_letra_do_idioma():
    """"of^a" é "of a": o dicionário não traz o "a", o idioma traz."""
    boxes = _pagina("the", "of^a", "game")
    assert _palavra_partida(boxes, lp.espacos_pela_palavra(boxes)) == ["heof|a"]


def test_a_letra_solta_que_não_é_palavra_não_parte():
    boxes = _pagina("the", "of^x", "game")
    assert lp.espacos_pela_palavra(boxes) == []
