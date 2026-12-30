"""O caractere em revisão sai numa fonte que separa o I do l e o 0 do O, no campo e na leitura."""

from __future__ import annotations

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core.box_model import BoxEntry  # noqa: E402

from abbychess.app.painel_treino import FONTES_DO_CARACTERE, PainelDeTreino  # noqa: E402


@pytest.fixture
def painel(app):
    painel = PainelDeTreino()
    yield painel
    painel.deleteLater()


def _mostrar(painel, char):
    painel.mostrar(np.full((60, 60), 255, np.uint8), BoxEntry(char, 10, 10, 20, 40, 0.5, "livro"),
                   "", tomar_o_foco=False)


def test_o_campo_a_leitura_e_a_sugestao_usam_a_fonte_do_caractere(painel):
    assert painel.campo.font().families() == list(FONTES_DO_CARACTERE)
    _mostrar(painel, "I")
    assert painel.leitura.text().count(FONTES_DO_CARACTERE[0]) == 1
    painel.sugerir_pelo_contexto("l", mesmo_desenho=True)
    assert painel.leitura.text().count(FONTES_DO_CARACTERE[0]) == 2


def test_o_palpite_da_rede_usa_a_fonte_do_caractere(painel):
    _mostrar(painel, "")
    painel.sugerir("0", 0.3)
    assert painel.leitura.text().count(FONTES_DO_CARACTERE[0]) == 2


def test_o_sinal_de_menor_lido_aparece_na_leitura(painel):
    _mostrar(painel, "<")
    assert "&lt;</b>" in painel.leitura.text()
