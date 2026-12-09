"""A forma do l e do 1 do livro (`resumo_do_livro.forma_do_livro`): os rótulos do contexto de cada
página (`resumo_do_livro.amostras_da_forma`) vão ao resumo do `livro.json`, e a página aberta pelo
projeto traz a forma do livro, que o juízo usa onde ela não mede sozinha."""

from __future__ import annotations

import json

from abbychess import contexto
from abbychess.pasta_do_projeto import ARQUIVO_DO_LIVRO
from abbychess.projeto import ProjetoDeLivro
from tests.test_contexto import _FORMA_DO_GRAU, _REFERENCIAS, _linha_de_formas

#: Uma página que não mede: o "1a" com a forma do l, sem três 1 de referência.
_SEM_REFERENCIAS = "las negras y ¹a casa"


def _gravar_as_duas(projeto) -> None:
    projeto.salvar_pagina(0, _linha_de_formas(f"{_REFERENCIAS} y 15. del"))
    projeto.salvar_pagina(1, _linha_de_formas(_SEM_REFERENCIAS))
    projeto.paginas_em_memoria.descarregar(30)


def test_a_pagina_aberta_traz_a_forma_do_livro(projeto):
    _gravar_as_duas(projeto)
    reaberto = ProjetoDeLivro.abrir(projeto.pasta)
    assert reaberto.resumo.do_livro()[0]["forma_do_l_e_1"] == {"l": {"29x7": 5},
                                                              "1": {"28x9": 4}}
    pagina = reaberto.carregar_modelo(1)
    assert pagina.forma_do_livro == _FORMA_DO_GRAU
    assert pagina.instantaneo().forma_do_livro == _FORMA_DO_GRAU
    assert sorted(contexto.sugestoes(pagina).values()) == ["l"]


def test_o_livro_json_antigo_e_refeito_com_a_forma(projeto):
    """O `livro.json` de antes (versão 4) não tem as amostras: é refeito das páginas."""
    _gravar_as_duas(projeto)
    arquivo = projeto.pasta / ARQUIVO_DO_LIVRO
    livro = json.loads(arquivo.read_text(encoding="utf-8"))
    livro["versao"] = 4
    for resumo in livro["paginas"].values():
        resumo.pop("forma_do_l_e_1", None)
    arquivo.write_text(json.dumps(livro), encoding="utf-8")
    reaberto = ProjetoDeLivro.abrir(projeto.pasta)
    assert reaberto.carregar_modelo(1).forma_do_livro == _FORMA_DO_GRAU
