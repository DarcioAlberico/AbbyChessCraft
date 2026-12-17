"""KD-5 (SPEC-ocr-comite): as receitas de entrada dos votantes, sem torch.

CA-KD5.2, a parte que não depende do empacotamento: a `r32e` dá os mesmos bytes que o core
(`cv2.resize` do recorte cinza) e a `r32b` é a `r32e` binarizada, sempre igual.
"""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from abbychess.comite import entrada


def _recorte(altura=41, largura=27, semente=0):
    gerador = np.random.default_rng(semente)
    imagem = np.full((altura, largura), 235, dtype=np.uint8)
    imagem[8:altura - 8, largura // 2 - 3:largura // 2 + 3] = 20
    ruido = gerador.integers(0, 25, imagem.shape).astype(np.uint8)
    return cv2.subtract(imagem, ruido)


def test_r32e_e_o_resize_do_core():
    recorte = _recorte()
    assert np.array_equal(entrada.r32e(recorte), cv2.resize(recorte, (32, 32)))


def test_r32e_do_recorte_ja_esticado_passa_como_esta():
    recorte = _recorte(32, 32)
    saida = entrada.r32e(recorte)
    assert np.array_equal(saida, recorte) and saida is not recorte


def test_r32e_da_imagem_colorida_usa_o_cinza_do_core():
    colorida = np.dstack([_recorte(), _recorte(semente=1), _recorte(semente=2)])
    cinza = cv2.cvtColor(colorida, cv2.COLOR_RGB2GRAY)
    assert np.array_equal(entrada.r32e(colorida), cv2.resize(cinza, (32, 32)))


def test_o_png_e_lido_como_o_core_le_a_base():
    recorte = _recorte()
    ok, png = cv2.imencode(".png", recorte)
    assert ok and np.array_equal(entrada.cinza_do_png(png.tobytes()), recorte)
    with pytest.raises(ValueError):
        entrada.cinza_do_png(b"nao e png")


def test_r32b_e_binaria_e_separa_a_tinta_do_fundo():
    saida = entrada.r32b(_recorte())
    assert saida.shape == (32, 32) and saida.dtype == np.uint8
    assert set(np.unique(saida)) <= {0, 255}
    assert saida[16, 16] == 0 and saida[1, 1] == 255


def test_as_receitas_repetem_os_bytes():
    recorte = _recorte(semente=5)
    for nome in entrada.RECEITAS:
        assert entrada.aplicar(nome, recorte).tobytes() == entrada.aplicar(nome, recorte.copy()).tobytes()


def test_receita_desconhecida_recusa():
    with pytest.raises(ValueError, match="r40p"):
        entrada.aplicar("r40p", _recorte())


def test_o_lote_e_o_tensor_do_onnx():
    tensor = entrada.lote("r32e", [_recorte(), _recorte(semente=3)])
    assert tensor.shape == (2, 1, 32, 32) and tensor.dtype == np.float32
    assert 0.0 <= tensor.min() and tensor.max() <= 1.0
    assert entrada.lote("r32b", []).shape == (0, 1, 32, 32)
