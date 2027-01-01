"""A rede lê um glifo por vez, com uma thread do torch (SPEC §11), no servidor de leitura e no
`ocr` da linha de comando. Sem o torch de verdade: só se confere o que se pede a ele."""

from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from abbychess import servidor_de_leitura as sl


@pytest.fixture
def pedidas(monkeypatch):
    pedidas: list = []
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(set_num_threads=pedidas.append))
    return pedidas


def test_o_servidor_le_com_uma_thread(pedidas, monkeypatch):
    import psutil

    monkeypatch.setattr(psutil.Process, "nice", lambda self, valor=None: None)
    sl._baixar_a_prioridade()
    assert pedidas == [1]


def test_o_ocr_da_linha_de_comando_le_com_uma_thread(pedidas, monkeypatch):
    from abbychess.operacoes import ocr_worker

    leitor = SimpleNamespace(rede=object(), base=None, total_de_padroes=0)
    monkeypatch.setattr(ocr_worker, "LeitorDoLivro",
                        SimpleNamespace(com_modelos_globais=lambda *a, **k: leitor))
    projeto = SimpleNamespace(pasta_de_padroes=None, dados=SimpleNamespace(limiares=None))
    assert ocr_worker._leitor(projeto) == (leitor, 0)
    assert pedidas == [1]


def test_sem_o_torch_carregado_nada_e_importado(monkeypatch):
    monkeypatch.delitem(sys.modules, "torch", raising=False)
    sl.uma_thread_na_rede()
    assert "torch" not in sys.modules
