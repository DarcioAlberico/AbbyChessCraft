"""O `x` da captura é sempre minúsculo: nenhum lance se escreve com `X`.

A leitura já trocava o `X` dos glifos recém-lidos; aqui a troca vale também para o glifo manual
e o nativo, e para a página lida antes da regra, que chega com o `x` ao ser carregada
(`captura.corrigir_a_pagina`). É o "1.♕xh6†! gxh6 ... 2.♖xg7#" do Aagaard."""

from __future__ import annotations

import pytest
from core.box_model import BoxEntry

from abbychess import captura
from abbychess import montagem as mo
from abbychess.leitor import FONTE_LIVRO, FONTE_MANUAL, FONTE_NATIVA
from abbychess.projeto import ProjetoDeLivro

from tests.ajudantes import _pagina_sintetica  # noqa: E402,F401,F811


def _linha(texto: str, y: int = 100, fonte: str = FONTE_LIVRO) -> list:
    return [BoxEntry(c, 300 + 24 * k, y, 322 + 24 * k, y + 31, 0.9, fonte)
            for k, c in enumerate(texto) if c != " "]


def _texto(boxes) -> str:
    return "".join(b.char for b in boxes)


@pytest.mark.parametrize("fonte", [FONTE_LIVRO, FONTE_MANUAL, FONTE_NATIVA])
def test_a_captura_desce_de_qualquer_fonte(fonte):
    boxes = _linha("1.♕Xh6†! gXh6", fonte=fonte)
    assert captura.corrigir_a_pagina(boxes) == 2
    assert _texto(boxes) == "1.♕xh6†!gxh6"


def test_a_leitura_tambem_desce_o_manual():
    boxes = _linha("2.♖Xg7#", fonte=FONTE_MANUAL)
    mo.corrigir_a_caixa_na_leitura(boxes)
    assert _texto(boxes) == "2.♖xg7#"


def test_o_x_que_nao_e_captura_fica():
    boxes = _linha("XVIII Xadrez CXC MAX")
    assert captura.corrigir_a_pagina(boxes) == 0
    assert _texto(boxes) == "XVIIIXadrezCXCMAX"


def test_a_captura_em_duas_linhas_desce_nas_duas():
    boxes = _linha("1.♕Xh6†! gXh6") + _linha("1...♔g8 2.♖Xg7#", y=160)
    assert captura.corrigir_a_pagina(boxes) == 3
    assert _texto(boxes) == "1.♕xh6†!gxh61...♔g82.♖xg7#"


def test_a_pagina_lida_antes_da_regra_chega_com_o_x(tmp_path):
    fonte = _pagina_sintetica(tmp_path / "pagina.png")
    projeto = ProjetoDeLivro.criar(tmp_path / "livros", "Capturas", fonte)
    projeto.salvar_pagina(0, _linha("1.♕Xh6†! gXh6") + _linha("2.♖Xg7#", y=160, fonte=FONTE_MANUAL))
    carregada = ProjetoDeLivro.abrir(projeto.pasta).carregar_modelo(0)
    assert _texto(b.entry for b in carregada.boxes) == "1.♕xh6†!gxh62.♖xg7#"
