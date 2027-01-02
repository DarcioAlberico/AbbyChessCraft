"""A base global consultada em lote (R4 do `plans/plano-russo.md`): a mesma leitura da consulta um
por um, com uma varredura só."""

from __future__ import annotations

import numpy as np
import pytest
from core.box_model import BoxEntry
from core.learner import CharacterLearner
from core.services.ocr_service import OCRService
from PIL import Image

from abbychess import base_em_lote as bl
from abbychess import pagina as pg
from abbychess.leitor import LeitorDoLivro

LADO = 20


class _Rede:
    """Só conhece o glifo mais escuro; os outros vão para a base."""

    loaded = True

    def predict(self, recorte):
        return ("i", 0.99) if recorte.mean() < 5 else ("x", 0.1)

    def predict_topk(self, recorte, k):
        return [self.predict(recorte)]


def _glifo(semente: int) -> np.ndarray:
    """Um desenho de 4×4 blocos, diferente em cada semente."""
    blocos = np.random.default_rng(semente).integers(0, 2, (4, 4), np.uint8) * 200 + 20
    return np.kron(blocos, np.ones((LADO // 4, LADO // 4), np.uint8))


@pytest.fixture
def leitor(tmp_path):
    base = CharacterLearner(data_dir=str(tmp_path / "base"))
    for k, char in enumerate("abcdefghkmn"):
        base.learn(_glifo(k), char)
    return LeitorDoLivro(tmp_path / "livro", ocr=OCRService(), rede=_Rede(), base=base)


def _pagina(glifos: list) -> tuple:
    faixa = np.full((LADO + 20, 30 * len(glifos) + 10), 255, np.uint8)
    boxes = []
    for k, glifo in enumerate(glifos):
        faixa[10:10 + LADO, 10 + 30 * k:10 + 30 * k + LADO] = glifo
        boxes.append(BoxEntry("", 10 + 30 * k, 10, 10 + 30 * k + LADO, 10 + LADO, 0.0, ""))
    return Image.fromarray(faixa), boxes


def _lidos(boxes):
    # A cópia exata de uma amostra tem distância zero, e o arredondamento dá até uns 2.
    return [(b.char, b.source, pytest.approx(b.confidence, abs=2e-3)) for b in boxes]


@pytest.mark.parametrize("quantos", [1, 11, bl.GLIFOS_POR_VEZ, 2 * bl.GLIFOS_POR_VEZ + 3])
def test_a_leitura_em_lote_e_a_mesma_da_um_por_um(leitor, monkeypatch, quantos):
    glifos = [_glifo(k % 14) if k % 5 else np.zeros((LADO, LADO), np.uint8)
              for k in range(quantos)]                  # as sementes 11 a 13 a base não tem
    imagem, em_lote = _pagina(glifos)
    _, um_por_um = _pagina(glifos)
    pg.ler_boxes(imagem, em_lote, leitor)
    monkeypatch.setattr(bl, "serve", lambda base: False)
    pg.ler_boxes(imagem, um_por_um, leitor)
    assert _lidos(em_lote) == _lidos(um_por_um)
    if quantos > 11:
        assert {b.source for b in em_lote} >= {"neural", "learner"}


def test_a_base_e_varrida_uma_vez_por_lote(leitor, monkeypatch):
    varreduras, do_lote = [], bl.BaseDoLote
    monkeypatch.setattr(bl, "BaseDoLote", lambda base, recortes: varreduras.append(
        len(recortes)) or do_lote(base, recortes))
    imagem, boxes = _pagina([_glifo(k % 11) for k in range(bl.GLIFOS_POR_VEZ + 3)])
    pg.ler_boxes(imagem, boxes, leitor)
    assert varreduras == [bl.GLIFOS_POR_VEZ, 3]


def test_o_cancelado_deixa_os_adiados_sem_leitura_e_o_progresso_segue(leitor):
    imagem, boxes = _pagina([_glifo(k) for k in range(5)])
    vistos, passos = iter([False, False, True]), []
    pg.ler_boxes(imagem, boxes, leitor, cancelado=lambda: next(vistos))
    assert [b.char for b in boxes] == [""] * 5
    pg.ler_boxes(imagem, boxes, leitor, progresso=lambda n, total: passos.append((n, total)))
    assert passos == [(1, 5), (5, 5)] and all(b.char for b in boxes)


def test_as_distancias_sao_as_do_core(leitor):
    recortes = [_glifo(k) for k in range(4)] + [np.dstack([_glifo(5)] * 3)]
    pronta = bl.BaseDoLote(leitor.base, recortes)
    for recorte in recortes:
        assert np.allclose(pronta._quadrados_ate(recorte), leitor.base._quadrados_ate(recorte),
                           rtol=1e-4, atol=32)
        assert pronta.predict_e_margem(recorte)[0] == leitor.base.predict_e_margem(recorte)[0]


@pytest.mark.parametrize("n", [1, 3, 5, 50])
def test_as_candidatas_sao_as_do_core_com_os_empates(leitor, monkeypatch, n):
    for k in range(40):                             # várias amostras por letra, fora de ordem
        leitor.base.learn(_glifo(100 + k), "kcahfz"[k % 6])
    recorte = _glifo(7)
    pronta = bl.BaseDoLote(leitor.base, [recorte])
    for passo in (1.0, 2e6, 1e12):                  # o último empata todas
        d2 = np.floor(leitor.base._quadrados_ate(recorte) / passo) * passo
        monkeypatch.setattr(leitor.base, "_quadrados_ate", lambda _r, d2=d2: d2)
        monkeypatch.setattr(pronta, "_quadrados_ate", lambda _r, d2=d2: d2)
        assert pronta.candidatas(recorte, n) == leitor.base.candidatas(recorte, n)
        monkeypatch.undo()


def test_o_adiado_nao_passa_de_novo_pela_rede(leitor, monkeypatch):
    vistos, predict = [], leitor.rede.predict
    monkeypatch.setattr(leitor.rede, "predict", lambda r: vistos.append(1) or predict(r))
    imagem, boxes = _pagina([_glifo(k) for k in range(7)])
    pg.ler_boxes(imagem, boxes, leitor)
    assert len(vistos) == 7 and all(b.char for b in boxes)


def test_sem_a_matriz_da_base_a_leitura_e_um_por_um():
    assert bl.primeira_passada(None) is None and bl.primeira_passada(object()) is None
