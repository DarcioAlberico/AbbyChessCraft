"""O apoio dos testes da forma do l e do 1 (`tests/test_contexto.py` e
`tests/test_forma_do_livro.py`): a linha de boxes com o l e o 1 do Grau, *Rudimentos*."""

from __future__ import annotations

from core.box_model import BoxEntry

#: No texto dos testes, o 1 desenhado como l e o l desenhado como 1.
_UM_COMO_L, _L_COMO_UM = "¹", "ł"


def _linha_de_formas(texto: str, forma_do_l=(29, 7), forma_do_um=(28, 9)):
    """Uma linha com o l e o 1 do Grau (Rudimentos): o l de 29×7 px, o 1 de 28×9; as outras
    letras de 20×10. `_UM_COMO_L` e `_L_COMO_UM` marcam o glifo lido com a forma do outro."""
    formas = {"l": forma_do_l, _L_COMO_UM: forma_do_um, "1": forma_do_um, _UM_COMO_L: forma_do_l}
    lidos = {_UM_COMO_L: "1", _L_COMO_UM: "l"}
    boxes, x = [], 40
    for c in texto:
        if c == " ":
            x += 12
            continue
        altura, largura = formas.get(c, (20, 10))
        base = 98 if c == "'" else 120                  # o apóstrofo no alto, e não vírgula
        altura = 8 if c == "'" else altura
        boxes.append(BoxEntry(lidos.get(c, c), x, base - altura, x + largura, base, 0.99,
                              "neural"))
        x += largura + 1
    return boxes


#: As referências da página: o l das palavras e o 1 dos números.
_REFERENCIAS = "las blancas llegan 1. y 10. y 12."

#: A forma do livro dos testes: a dos boxes de `_linha_de_formas` (o l e o 1 do Grau).
_FORMA_DO_GRAU = ((29, 7), (28, 9))
