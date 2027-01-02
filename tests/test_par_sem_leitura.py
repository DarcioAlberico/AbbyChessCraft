"""O par de algarismos ou de casa que a rede não leu ("□."), cortado e lido em duas metades
(`par_sem_leitura`, CA-6.18)."""
from __future__ import annotations

import numpy as np
import pytest
from core.box_model import BoxEntry

from abbychess import par_sem_leitura as ps
from abbychess import procedencia

BLOCO, ALTURA, PONTE = 20, 32, 3


def _par(x: int = 30, blocos: int = 2, altura: int = ALTURA) -> tuple:
    """A página com blocos unidos por uma ponte fina, e a caixa deles."""
    cinza, y, fim = np.full((100, 300), 255, np.uint8), 30, x
    for k in range(blocos):
        if k:
            cinza[y + 10:y + 12, fim:fim + PONTE] = 0
            fim += PONTE
        cinza[y:y + altura, fim:fim + BLOCO] = 0
        fim += BLOCO
    return cinza, (x, y, fim, y + altura)


def _rede(*vistas):
    """Lê as metades só no corte pela ponte."""
    def ver(partes):
        certo = all(abs(p.x2 - p.x1 - BLOCO) <= PONTE for p in partes)
        return list(vistas) if certo else [{"~": 1.0}] * len(partes)
    return ver


def _separado(vistas, *, lido="", fora=False, desenho=None, **campos) -> str:
    cinza, caixa = desenho or _par()
    boxes = [BoxEntry("5", 5, 30, 20, 62, 1.0, "neural"),
             BoxEntry(lido, *caixa, 0.0, "none", **campos),
             BoxEntry(".", 200, 57, 205, 62, 1.0, "neural")]
    n = ps.separar(cinza, boxes, _rede(*vistas), {id(boxes[1])} if fora else ())
    assert len(boxes) == 3 + n
    return "".join(b.char or "□" for b in boxes)


@pytest.mark.parametrize("a, b", [("3", "4"), ("2", "0"), ("e", "5"), ("g", "h")])
def test_o_par_de_notação_é_lido(a, b):
    assert _separado([{a: 0.95}, {b: 0.9}]) == f"5{a}{b}."


def test_as_metades_ficam_lado_a_lado_com_a_confiança_da_rede():
    cinza, caixa = _par()
    boxes = [BoxEntry("", *caixa, 0.0, "none")]
    assert ps.separar(cinza, boxes, _rede({"2": 0.99}, {"9": 0.92})) == 1
    a, b = boxes
    assert (a.x1, b.x2, a.source, a.confidence, b.confidence) == (30, caixa[2], "neural", 0.99, 0.92)
    assert a.x2 <= b.x1
    assert [procedencia.amostra_de(m) for m in (a, b)] == [procedencia.NENHUMA] * 2


@pytest.mark.parametrize("a, b", [
    ({"3": 0.89}, {"4": 1.0}), ({"3": 1.0}, {"4": 0.89}),       # uma metade fraca
    ({"5": 1.0}, {"e": 1.0}), ({"e": 1.0}, {"9": 1.0}),         # não é casa
    ({"W": 1.0}, {"h": 1.0}), ({"n": 1.0}, {"n": 1.0}),         # prosa: quem decide é a palavra
    ({"12": 1.0}, {"3": 1.0}), ({}, {}),
])
def test_o_que_não_é_par_certo_continua_sem_leitura(a, b):
    assert _separado([a, b]) == "5□."


@pytest.mark.parametrize("mudanca", [
    {"lido": "M"}, {"angulo": 90}, {"negativo": True}, {"fora": True},
    {"desenho": _par(blocos=1)}, {"desenho": _par(blocos=3)},
    {"desenho": _par(altura=70)},                               # estreito: um glifo só
])
def test_o_lido_o_girado_o_mantido_e_o_de_outra_largura_ficam(mudanca):
    assert len(_separado([{"3": 1.0}, {"4": 1.0}], **mudanca)) == 3


def test_vale_o_corte_mais_certo():
    """Dois cortes dão par: fica o de maior confiança, e não o primeiro."""
    cinza, caixa = _par()
    vistos = []

    def ver(partes):
        vistos.append(partes)
        certo = abs(partes[0].x2 - partes[0].x1 - BLOCO) <= PONTE
        return [{"3": 0.99}, {"4": 0.99}] if certo else [{"1": 0.91}, {"1": 0.91}]
    boxes = [BoxEntry("", *caixa, 0.0, "none")]
    ps.separar(cinza, boxes, ver)
    assert len(vistos) > 1 and [b.char for b in boxes] == ["3", "4"]


def test_a_leitura_da_página_separa_o_par(tmp_path, monkeypatch):
    from PIL import Image

    from abbychess import servidor_de_leitura as sl
    from abbychess import zonas
    from tests import leitor_falso

    cinza, caixa = _par()
    segmentada = zonas.segmentar(Image.fromarray(cinza), [], None)
    segmentada.boxes, segmentada.tabuleiros = [BoxEntry("", *caixa, 0.0, "none")], []
    monkeypatch.setattr(zonas, "segmentar", lambda *_: segmentada)
    monkeypatch.setattr("abbychess.pagina.ler_boxes", lambda *_, **__: None)
    leitor = leitor_falso.criar(tmp_path, None)
    leitor.alternativas = lambda *_: {"3": 1.0}
    lida = sl.ler_pagina(Image.fromarray(cinza), [], [], leitor)
    assert [b.char for b in lida.boxes] == ["3", "3"]
    assert len(lida.negritos) == 2


def test_a_pagina_e_convertida_uma_vez_para_todos_os_pares(monkeypatch):
    from types import SimpleNamespace

    from PIL import Image

    from abbychess import pagina as pg
    from abbychess import servidor_de_leitura as sl

    convertidas = []
    converter = Image.Image.convert
    monkeypatch.setattr(Image.Image, "convert",
                        lambda self, *a, **k: convertidas.append(1) or converter(self, *a, **k))
    leitor = SimpleNamespace(alternativas=lambda recorte, k: {"e": 0.9})
    ver = sl._ver(Image.new("L", (40, 40), 255), leitor, pg, 1)
    box = BoxEntry("", 5, 5, 15, 20)
    assert [ver([box]) for _ in range(3)] == [[{"e": 0.9}]] * 3
    assert len(convertidas) == 1
