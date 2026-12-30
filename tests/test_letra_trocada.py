"""A letra trocada na palavra desconhecida ("Exetcise" → "Exercise"), pela alternativa da rede
(`letra_pela_palavra.completar_os_nao_lidos`, CA-6.14)."""
from __future__ import annotations

from core.box_model import BoxEntry

from abbychess import letra_pela_palavra as lp

_INGLES = ("Exercise and the game go together in the gallery",
           "the strong player won the game again with the bishop")


def _linha(texto: str, y: int) -> list:
    boxes, x = [], 10
    for c in texto:
        if c == " ":
            x += 12
            continue
        boxes.append(BoxEntry(c, x, y, x + 15, y + 20, 0.97 if c != "t" else 0.5, "neural"))
        x += 16
    return boxes


def _pagina(alvo: str) -> list:
    boxes = _linha(alvo, 10)
    for k, linha in enumerate(_INGLES, start=1):
        boxes += _linha(linha, 10 + 40 * k)
    return boxes


def _ver(alternativas):
    """A rede: para o glifo lido `de`, as alternativas dadas; para os outros, só a letra lida."""
    def ver(partes):
        return [alternativas.get(p.char, {p.char: 0.99}) for p in partes]
    return ver


def _cortar(entry):
    return [entry]


def test_exetcise_vira_exercise():
    boxes = _pagina("Exetcise")
    ver = _ver({"t": {"r": 0.79, "t": 0.19}})
    assert lp.completar_os_nao_lidos(boxes, (), ver, _cortar) == 1
    assert "".join(b.char for b in boxes[:8]) == "Exercise"
    assert boxes[3].source == "neural" and abs(boxes[3].confidence - 0.79) < 1e-6


def test_a_alternativa_improvável_não_troca():
    """O "t" que a rede lê com quase certeza fica ("variafions" não vira nada)."""
    boxes = _pagina("Exetcise")
    ver = _ver({"t": {"t": 0.95, "r": 0.04}})
    assert lp.completar_os_nao_lidos(boxes, (), ver, _cortar) == 0
    assert "".join(b.char for b in boxes[:8]) == "Exetcise"


def test_a_palavra_conhecida_não_troca():
    boxes = _pagina("gallery")
    ver = _ver({"g": {"a": 0.9}})
    assert lp.completar_os_nao_lidos(boxes, (), ver, _cortar) == 0


def test_o_glifo_decidido_à_mão_não_troca():
    boxes = _pagina("Exetcise")
    boxes[3].source = "manual"
    ver = _ver({"t": {"r": 0.79, "t": 0.19}})
    assert lp.completar_os_nao_lidos(boxes, (), ver, _cortar) == 0
