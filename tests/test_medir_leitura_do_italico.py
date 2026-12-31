"""A régua do itálico com a leitura de verdade (`ferramentas/medir_leitura_do_italico.py`)."""

from __future__ import annotations

import sys
from pathlib import Path

import fitz
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ferramentas"))

import medir_leitura_do_italico as regua  # noqa: E402

from core.box_model import BoxEntry  # noqa: E402

RETA = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])


def _camada(*linhas):
    doc = fitz.open()
    pagina = doc.new_page(width=400, height=200)
    for x, y, texto, fonte in linhas:
        pagina.insert_text((x, y), texto, fontname=fonte, fontsize=12)
    return regua.palavras_da_camada(pagina)


def test_as_palavras_da_camada_com_o_italico_e_a_prosa():
    palavras = _camada((20, 40, "the level, Nf6 -", "tiro"), (20, 80, "\"quoted\" word", "tiit"))
    vistas = [(p["texto"], p["italico"], p["prosa"]) for p in palavras]
    assert vistas == [("the", False, True), ("level", False, True), ("Nf6", False, False),
                      ("-", False, False), ("quoted", True, True), ("word", True, True)]


def test_a_distancia_e_as_formas_iguais():
    assert regua.distancia("level", "level") == 0
    assert regua.distancia("level", "/ee/") == 3
    assert regua.distancia("", "ab") == 2
    assert regua.normal("ﬁnal’s") == "final's"


def test_a_palavra_junta_os_boxes_de_dentro_dela_e_conta_a_marca():
    palavra = {"texto": "to", "caixa": (10, 0, 30, 20), "italico": True, "prosa": True}
    dados = {"livro": "x", "conjunto": "ajuste", "perfil": "escaneado", "ensinado": False,
             "pagina": 0, "inversa": RETA, "escala": 2.0, "palavras": [palavra],
             "boxes": [BoxEntry("", 42, 4, 56, 30), BoxEntry("t", 22, 4, 38, 30),
                       BoxEntry("x", 80, 4, 96, 30)]}
    (medida,) = regua.palavras_medidas(dados, [True, True, None])
    assert medida["lido"] == "t□" and medida["marcada"]
    (medida,) = regua.palavras_medidas(dados, [None, True, True])
    assert not medida["marcada"]                     # metade não basta
    contas = regua.resumo([medida])
    assert contas["italico"]["cer"] == 0.5 and contas["italico"]["ate_2_letras"] == [0, 1]
    assert "redondo" not in contas and contas["falsos_fora_da_prosa"] == [0, 0]


def test_as_paginas_medidas_sao_as_mesmas_com_e_sem_ensinar():
    doc = fitz.open()
    for i in range(30):
        pagina = doc.new_page(width=600, height=400)
        for k in range(10):
            pagina.insert_text((20, 30 + 20 * k), "one two three four five six seven eight nine",
                               fontname="tiit" if k < i % 4 else "tiro", fontsize=11)
    sem, nenhuma = regua.escolher_paginas(doc, 2, 3, 0)
    com, ensinadas = regua.escolher_paginas(doc, 2, 3, 2)
    assert sem == com and len(sem) == 5 and nenhuma == []
    assert len(ensinadas) == 2 and not set(ensinadas) & set(com)
