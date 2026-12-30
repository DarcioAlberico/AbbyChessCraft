"""O espaço perdido entre duas palavras na linha justificada apertada ("rookand"): a marca
automática pela palavra (`letra_pela_palavra.espacos_pela_palavra`, CA-6.15)."""
from __future__ import annotations

from core.box_model import BoxEntry

from abbychess import letra_pela_palavra as lp

#: Lacuna dentro da palavra, entre palavras, e a que o core não vê como espaço (abaixo da
#: metade da largura, 15 px, e acima de 0,4 dela).
DENTRO, ENTRE, APERTADA = 2, 12, 7

_INGLES = ("the rook and the king go together in the game",
           "the strong player won the game again with the bishop")


def _linha(palavras, y: int) -> list:
    """Boxes de uma linha; `palavras`: pares (texto, lacuna antes do glifo marcado por "|")."""
    boxes, x = [], 10
    for k, palavra in enumerate(palavras):
        if k:
            x += ENTRE - DENTRO
        marca = palavra.find("|")
        for j, c in enumerate(palavra.replace("|", "")):
            if j == marca:
                x += APERTADA - DENTRO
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
