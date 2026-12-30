"""O gancho do "f" da página no trecho que não o mede (`layout.partir_depois_do_f`).

O parágrafo de pontuação do fim de capítulo do Yusupov é um trecho curto, sem três "f" dentro
de palavra: o gancho dele não sai, e "ofthe" (lacuna 7, limiar do core 8,5) ficava colado. O
gancho da página, em larguras, vale aí. A casa de um lance depois do "f" ("15.♖fb1") não parte.
"""
from __future__ import annotations

import pytest
from core.box_model import BoxEntry
from core.notacao import palavras_da_pagina

from abbychess import layout

LARGURA, DENTRO, ESPACO, LACUNA_DO_OF = 17, 2, 14, 7


def _linha(*palavras, lacuna_depois_do_f=LACUNA_DO_OF):
    """Uma linha de boxes: as letras a `DENTRO`, as palavras a `ESPACO`; depois do "f"
    seguido de letra na mesma palavra, `lacuna_depois_do_f`."""
    boxes, x = [], 10
    for palavra in palavras:
        for k, char in enumerate(palavra):
            boxes.append(BoxEntry(char, x, 100, x + LARGURA, 130, source="net", confidence=0.95))
            seguinte = palavra[k + 1] if k + 1 < len(palavra) else ""
            x += LARGURA + (lacuna_depois_do_f if char == "f" and seguinte.isalpha() else DENTRO)
        x += ESPACO - DENTRO
    return boxes


def _palavras(boxes, gancho_da_pagina):
    linhas = layout.partir_depois_do_f(palavras_da_pagina(boxes), boxes, gancho_da_pagina)
    return [" ".join("".join(boxes[s.indice].char for s in p.simbolos) for p in linha)
            for linha in linhas]


def test_sem_o_gancho_da_pagina_o_of_fica_colado():
    boxes = _linha("ofthe", "game")
    assert _palavras(boxes, lambda: 0.0) == ["ofthe game"]


def test_com_o_gancho_da_pagina_o_of_parte():
    boxes = _linha("ofthe", "game")
    assert _palavras(boxes, lambda: 0.4) == ["of the game"]


def test_a_casa_do_lance_depois_do_f_nao_parte():
    boxes = _linha("15.♖fb1", "game")
    assert _palavras(boxes, lambda: 0.4) == ["15.♖fb1 game"]
    boxes = _linha("fxe5", "game")
    assert _palavras(boxes, lambda: 0.4) == ["fxe5 game"]


def test_o_of_antes_de_uma_casa_parte():
    boxes = _linha("ofh2", "game")
    assert _palavras(boxes, lambda: 0.4) == ["of h2 game"]


def test_sem_lacuna_depois_do_f_o_gancho_da_pagina_nem_e_medido():
    boxes = _linha("after", "game", lacuna_depois_do_f=-4)

    def nao_mede():
        pytest.fail("o gancho da página não devia ser medido")

    assert _palavras(boxes, nao_mede) == ["after game"]


def test_o_gancho_relativo_e_em_larguras():
    """Três "f" dentro de palavra a -4, a lacuna comum 2: gancho 6 px, em larguras 6/17."""
    boxes = _linha("after", "offer", "fit", "game", lacuna_depois_do_f=-4)
    linhas = palavras_da_pagina(boxes)
    assert layout.gancho_relativo(linhas, boxes) == pytest.approx(6 / LARGURA)


def test_a_ordem_de_leitura_mede_o_gancho_na_pagina_inteira(monkeypatch):
    """O trecho sem amostras pede o gancho da página: `gancho_relativo` com todos os boxes."""
    boxes = _linha("ofthe", "game")
    pedidos = []

    def gancho_relativo(linhas, todos):
        pedidos.append(len(todos))
        return 0.4

    monkeypatch.setattr(layout, "gancho_relativo", gancho_relativo)
    ordem = layout.OrdemDeLeitura.da_pagina(boxes)
    linhas = [linha for _c, trecho in ordem.trechos(boxes)
              for linha in ordem.linhas_do_trecho(trecho, boxes)]
    texto = [" ".join("".join(boxes[s.indice].char for s in p.simbolos) for p in linha)
             for linha in linhas]
    assert texto == ["of the game"]
    assert pedidos == [len(boxes)]
