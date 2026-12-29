"""O texto dentro do painel cinza (`abbychess.trama`): a letra é lida sem os pontos da trama."""

from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

from abbychess import servidor_de_leitura as sl
from abbychess import trama
from abbychess.leitor import Leitura
from core.box_model import BoxEntry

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

    def sugerir(self, *_):
        return None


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


# --- O que ninguém leu -------------------------------------------------------------------


def _linha(*pontos) -> Image.Image:
    """Cinco letras de 20 px de altura, um traço de 14 x 4 depois delas, e os `pontos`."""
    folha = np.full((200, 400), 255, np.uint8)
    for k in range(5):
        folha[100:120, 20 + 20 * k:30 + 20 * k] = 0
    folha[110:114, 125:139] = 0
    for y, x in pontos:
        folha[y:y + 2, x:x + 2] = 0
    return Image.fromarray(folha)


def _caixas(*extras) -> list:
    letras = [BoxEntry("n", 20 + 20 * k, 100, 30 + 20 * k, 120) for k in range(5)]
    return letras + [BoxEntry("", *e) for e in extras]


TRACO, CACO = (125, 110, 139, 114), (300, 50, 304, 54)
RETICULO = [(44 + 4 * i, 294 + 4 * j) for i in range(5) for j in range(5)]


def test_o_respingo_que_ninguem_leu_sai_e_o_sinal_solto_fica():
    boxes = _caixas(CACO)

    assert len(trama.resolver_os_nao_lidos(_linha(*RETICULO), boxes, lambda *_: None)) == 5
    assert len(trama.resolver_os_nao_lidos(_linha((50, 300)), boxes, lambda *_: None)) == 6


def test_o_respingo_marcado_a_mao_fica():
    boxes = _caixas(CACO)

    ficam = trama.resolver_os_nao_lidos(_linha(*RETICULO), boxes, lambda *_: None, boxes[-1:])

    assert len(ficam) == 6


@pytest.mark.parametrize("palpite, esperado", [(("-", 0.7), "-"), (("r", 0.7), ""), (None, "")])
def test_o_traco_curto_so_e_hifen_quando_a_rede_tambem_o_acha(palpite, esperado):
    boxes = trama.resolver_os_nao_lidos(_linha(), _caixas(TRACO), lambda *_: palpite)

    assert boxes[-1].char == esperado


def test_o_que_foi_lido_nao_muda():
    """As reticências de um lance perto do retículo têm a mesma forma do respingo."""
    boxes = _caixas(CACO)
    boxes[-1].char = "."

    assert trama.resolver_os_nao_lidos(_linha(*RETICULO), boxes, lambda *_: None) == boxes


def test_o_traco_curto_que_a_rede_acha_travessao_e_hifen():
    boxes = trama.resolver_os_nao_lidos(_linha(), _caixas(TRACO), lambda *_: ("–", 0.7))

    assert boxes[-1].char == "-"
