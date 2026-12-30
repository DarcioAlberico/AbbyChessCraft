"""O par colado lido como uma letra só ("Diagam", o "gr" num box de 36 px lido "g"), partido
pela palavra (`letra_pela_palavra.completar_os_nao_lidos`, CA-6.14)."""
from __future__ import annotations

from core.box_model import BoxEntry

from abbychess import letra_pela_palavra as lp

ALTURA = 20
#: As larguras das letras: o "g" comum tem 20 px; o "g" colado ao "r", 36.
LARGURAS = {"g": 20, "m": 30, "w": 28}


def _linha(texto: str, y: int, largos=()) -> list:
    """Boxes de uma linha; os índices em `largos` (na linha) têm 36 px."""
    boxes, x = [], 10
    for k, c in enumerate(texto):
        if c == " ":
            x += 12
            continue
        largura = 36 if k in largos else LARGURAS.get(c, 15)
        boxes.append(BoxEntry(c, x, y, x + largura, y + ALTURA, 0.97, "neural"))
        x += largura + 1
    return boxes


_INGLES = ("the diagram and the game go together in the gallery",
           "the strong player won the game again with the bishop")


def _pagina(alvo: str, largos=(), contexto=_INGLES) -> list:
    boxes = _linha(alvo, 10, largos)
    for k, linha in enumerate(contexto, start=1):
        boxes += _linha(linha, 10 + 40 * k)
    return boxes


def _cortar(entry):
    meio = (entry.x1 + entry.x2) // 2
    return [BoxEntry("", entry.x1, entry.y1, meio, entry.y2),
            BoxEntry("", meio + 1, entry.y1, entry.x2, entry.y2)]


def _ver(palpites):
    def ver(partes):
        return palpites[: len(partes)] if len(partes) > 1 else [{"q": 0.9}]
    return ver


def test_o_gr_colado_de_diagam_vira_diagram():
    boxes = _pagina("Diagam", largos=(3,), contexto=_INGLES + ("Diagram 2 shows it",))
    ver = _ver([{"g": 0.95, "q": 0.03}, {"r": 0.97}])
    assert lp.completar_os_nao_lidos(boxes, (), ver, _cortar) == 1
    assert "".join(b.char for b in boxes[:7]) == "Diagram"
    assert boxes[3].x2 < boxes[4].x1


def test_a_palavra_conhecida_não_se_parte():
    """"gallery" com um "g" largo é palavra do dicionário: fica."""
    boxes = _pagina("gallery", largos=(0,))
    assert lp.completar_os_nao_lidos(boxes, (), _ver([{"g": 0.9}, {"a": 0.9}]), _cortar) == 0


def test_o_glifo_de_largura_comum_não_se_parte():
    boxes = _pagina("Diagam", contexto=_INGLES + ("Diagram 2 shows it",))
    ver = _ver([{"g": 0.95}, {"r": 0.97}])
    assert lp.completar_os_nao_lidos(boxes, (), ver, _cortar) == 0


def test_o_glifo_decidido_à_mão_não_se_parte():
    boxes = _pagina("Diagam", largos=(3,), contexto=_INGLES + ("Diagram 2 shows it",))
    boxes[3].source = "manual"
    ver = _ver([{"g": 0.95}, {"r": 0.97}])
    assert lp.completar_os_nao_lidos(boxes, (), ver, _cortar) == 0
