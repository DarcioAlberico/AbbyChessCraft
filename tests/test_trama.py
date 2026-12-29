"""O texto dentro do painel cinza (`abbychess.trama`): a letra é lida sem os pontos da trama."""

from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

from abbychess import servidor_de_leitura as sl
from abbychess import trama
from abbychess.leitor import Leitura

#: O painel da página de teste: as linhas e as colunas dele.
PAINEL = np.s_[0:1500, 0:700]
#: As letras (hastes de 8 x 30) dentro do painel e na prosa ao lado, e um pingo de 7 x 7.
LETRAS_DO_PAINEL = [(200, 100 + 40 * k) for k in range(12)]
LETRAS_DA_PROSA = [(100 + 50 * j, 800 + 27 * k) for j in range(25) for k in range(12)]
PINGO, RESPINGO = np.s_[186:193, 100:107], np.s_[900:905, 300:307]


def _pagina(com_trama: bool = True) -> Image.Image:
    folha = np.full((1500, 1200), 255, np.uint8)
    if com_trama:
        for dy in range(2):
            for dx in range(2):
                folha[2 + dy:1498:5, 2 + dx:698:5] = 0         # 42 mil pontos de 2 x 2
        folha[RESPINGO] = 0
    for y, x in LETRAS_DO_PAINEL + LETRAS_DA_PROSA:
        folha[y:y + 30, x:x + 8] = 0
    folha[PINGO] = 0
    return Image.fromarray(folha)


def test_os_pontos_do_painel_saem_e_as_letras_ficam():
    limpa = np.asarray(trama.sem_trama(_pagina()))

    for y, x in LETRAS_DO_PAINEL:
        assert (limpa[y:y + 30, x:x + 8] == 0).all()
        assert (limpa[y:y + 30, x + 14:x + 34] == 255).all(), "sobrou ponto entre as letras"
    assert (limpa[PINGO] == 0).all(), "o pingo junto da letra é texto"


def test_o_respingo_longe_das_letras_sai():
    limpa = np.asarray(trama.sem_trama(_pagina()))

    assert (limpa[600:1490, 10:680] == 255).all()


def test_a_prosa_ao_lado_do_painel_nao_muda():
    pagina = _pagina()

    limpa = np.asarray(trama.sem_trama(pagina))

    assert (limpa[:, 760:] == np.asarray(pagina)[:, 760:]).all()


def test_a_pagina_sem_painel_e_a_mesma_imagem():
    pagina = _pagina(com_trama=False)

    assert trama.sem_trama(pagina) is pagina


def test_o_modo_da_imagem_fica():
    assert trama.sem_trama(_pagina().convert("RGB")).mode == "RGB"


class _LeitorQueGuarda:
    """Guarda os recortes que a leitura pediu."""

    limiares = arbitro = None

    def __init__(self):
        self.recortes = []

    def ler(self, recorte, **_):
        self.recortes.append(np.array(recorte))
        return Leitura("x", "neural", 0.9)


@pytest.fixture
def leitor(monkeypatch):
    from abbychess import efeitos, pagina

    monkeypatch.setattr(pagina, "resumir", lambda *_: None)
    monkeypatch.setattr(efeitos, "reler_pelo_efeito", lambda *_: None)
    return _LeitorQueGuarda()


def test_a_leitura_da_pagina_recorta_da_limpa_e_o_diagrama_da_original(leitor, monkeypatch):
    from abbychess import diagramas
    from abbychess import pagina as pg

    vistas, lidas = [], []
    ler = pg.ler_boxes
    monkeypatch.setattr(pg, "ler_boxes", lambda im, *a, **k: lidas.append(im) or ler(im, *a, **k))
    monkeypatch.setattr(diagramas, "ler_diagramas", lambda im, *_, **__: vistas.append(im) or [])
    pagina = _pagina()

    lida = sl.ler_pagina(pagina, [], [], leitor)

    no_painel = [b for b in lida.boxes if b.x2 < 700]
    assert len(no_painel) <= len(LETRAS_DO_PAINEL) + 1, "a trama virou box"
    assert len(no_painel) >= len(LETRAS_DO_PAINEL)
    assert vistas == [pagina]
    assert (np.asarray(lidas[0]) == np.asarray(trama.sem_trama(pagina))).all()


def test_a_releitura_do_glifo_recorta_da_limpa(leitor):
    from core.box_model import BoxEntry

    y, x = LETRAS_DO_PAINEL[3]
    sl.reler_boxes(_pagina(), [BoxEntry("", x - 4, y, x + 20, y + 30)], leitor, so_pendentes=False)

    (recorte,) = leitor.recortes
    assert (recorte[:, 14:] == 255).all()
