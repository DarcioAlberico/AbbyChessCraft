"""A área de imagem no Documento (§6.1): um bloco `figura` no lugar dela entre as linhas, e a
vista mostra o recorte da página ali, atômico como o diagrama."""

from __future__ import annotations

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core.box_model import BoxEntry  # noqa: E402
from PySide6.QtCore import QUrl  # noqa: E402
from PySide6.QtGui import QTextDocument  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from abbychess import texto as tx  # noqa: E402
from abbychess import zonas as zn  # noqa: E402
from abbychess.app.documento import VistaDoDocumento  # noqa: E402
from abbychess.app.imagens import LADO_DA_FIGURA  # noqa: E402

OBJETO = "￼"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _palavra(texto: str, x: int, y: int) -> list:
    return [BoxEntry(c, x + 22 * k, y, x + 22 * k + 20, y + 30, 0.9, "net")
            for k, c in enumerate(texto)]


def _pagina_com_figura():
    """Uma linha em cima, a área de imagem no meio, uma linha embaixo."""
    entries = _palavra("acima", 10, 10) + _palavra("abaixo", 10, 500)
    zonas = [zn.Zona(zn.TEXTO, 0, 0, 1000, 60, id="z0"),
             zn.Zona(zn.IMAGEM, 100, 100, 700, 400, id="z1"),
             zn.Zona(zn.TEXTO, 0, 480, 1000, 560, id="z2")]
    return tx.pagina_avulsa(entries, zonas=zonas)


def test_a_area_de_imagem_entra_como_figura_entre_as_linhas():
    doc = tx.montar(_pagina_com_figura())
    assert [(b.funcao, b.zona_id) for b in doc.blocos] == [
        ("texto", "z0"), (tx.FIGURA, "z1"), ("texto", "z2")]
    figura = doc.blocos[1]
    assert figura.linhas == () and figura.caixa == (100, 100, 700, 400)
    assert tx.texto(doc) == "acima\nabaixo"            # o texto não tem a figura


def test_a_area_de_imagem_tem_numero_na_ordem_de_leitura():
    assert tx.numeros_das_areas(_pagina_com_figura()) == {"z0": 1, "z1": 2, "z2": 3}


def test_a_pagina_so_de_imagem_tem_a_figura():
    pagina = tx.pagina_avulsa([], zonas=[zn.Zona(zn.IMAGEM, 0, 0, 800, 1200, id="z0")])
    assert [b.funcao for b in tx.montar(pagina).blocos] == [tx.FIGURA]


def test_a_vista_mostra_o_recorte_da_area_reduzido(app):
    matriz = np.full((600, 1000), 255, dtype=np.uint8)
    matriz[100:400, 100:700] = 0
    v = VistaDoDocumento()
    v.resize(500, 300)
    v.montar(tx.montar(_pagina_com_figura(), com_os_nao_lidos=True), matriz=matriz)
    assert v.toPlainText() == f"acima\n{OBJETO}\nabaixo"
    imagem = v.document().resource(QTextDocument.ResourceType.ImageResource, QUrl("figura:z1"))
    assert (imagem.width(), imagem.height()) == (LADO_DA_FIGURA, LADO_DA_FIGURA // 2)
    assert imagem.pixelColor(10, 10).lightness() == 0     # o recorte, não um quadro vazio
    assert v.gid_na_posicao(len("acima\n")) is None       # a figura não tem glifo


def test_sem_a_pagina_a_figura_e_um_quadro_vazio(app):
    v = VistaDoDocumento()
    v.montar(tx.montar(_pagina_com_figura(), com_os_nao_lidos=True))
    imagem = v.document().resource(QTextDocument.ResourceType.ImageResource, QUrl("figura:z1"))
    assert not imagem.isNull()
