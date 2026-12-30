"""O gancho do "f" do livro (`resumo_do_livro.gancho_do_livro`): cada página guarda o dela no
resumo do `livro.json` (`gancho_do_f`), e a página que não o mede, nem no trecho nem na página
inteira, usa a mediana (`Pagina.gancho_do_livro`).

No vol. 7 do Yusupov, 117 de 263 páginas não medem, e "ofpoints", "ofgames" e "ofa" ficavam
colados nelas."""
from __future__ import annotations

import json

import pytest
from core.box_model import BoxEntry
from core.notacao import palavras_da_pagina

from abbychess import layout, sessao
from abbychess import resumo_do_livro as rl
from abbychess.pasta_do_projeto import ARQUIVO_DO_LIVRO
from abbychess.projeto import ProjetoDeLivro

LARGURA, DENTRO, ESPACO = 17, 2, 14


def _linha(*palavras, lacuna_depois_do_f=7):
    """Uma linha de boxes: as letras a `DENTRO`, as palavras a `ESPACO`; depois do "f"
    seguido de letra na mesma palavra, `lacuna_depois_do_f`."""
    boxes, x = [], 10
    for palavra in palavras:
        for k, char in enumerate(palavra):
            boxes.append(BoxEntry(char, x, 100, x + LARGURA, 130, source="net", confidence=0.95))
            seguinte = palavra[k + 1] if k + 1 < len(palavra) else ""
            x += LARGURA + (lacuna_depois_do_f if char == "f" and seguinte.isalpha() else DENTRO)
        x += ESPACO - DENTRO
    return boxes


def _palavras(boxes, gancho_da_pagina):
    linhas = layout.partir_depois_do_f(palavras_da_pagina(boxes), boxes, gancho_da_pagina)
    return [" ".join("".join(boxes[s.indice].char for s in p.simbolos) for p in linha)
            for linha in linhas]


#: Uma página que mede: três "f" dentro de palavra a -4 (a lacuna comum 2, gancho 6/17).
_MEDE = ("after", "offer", "fit", "game")


def test_o_gancho_do_livro_e_a_mediana_das_paginas_que_medem():
    assert rl.gancho_do_livro([0.3, None, 0.2, 0.4, 0.35, 0.25]) == pytest.approx(0.3)
    assert rl.gancho_do_livro([0.3, 0.2, 0.4, 0.35]) == 0.0      # menos de PAGINAS_DO_GANCHO
    assert rl.gancho_do_livro([]) == 0.0


def test_o_gancho_das_palavras_e_o_das_linhas():
    boxes = _linha(*_MEDE, lacuna_depois_do_f=-4)
    palavras = [[boxes[s.indice] for s in p.simbolos]
                for linha in palavras_da_pagina(boxes) for p in linha]
    assert layout.gancho_das_palavras(palavras, boxes) == pytest.approx(6 / LARGURA)
    assert layout.gancho_das_palavras([[b] for b in boxes], boxes) == 0


def test_a_ordem_de_leitura_usa_o_do_livro_onde_a_pagina_nao_mede():
    boxes = _linha("ofthe", "game")
    ordem = layout.OrdemDeLeitura.da_pagina(boxes)

    def texto(gancho):
        return [" ".join("".join(boxes[s.indice].char for s in p.simbolos) for p in linha)
                for _c, trecho in ordem.trechos(boxes)
                for linha in ordem.linhas_do_trecho(trecho, boxes, gancho)]

    assert texto(0.0) == ["ofthe game"]
    assert texto(0.4) == ["of the game"]


def test_com_o_gancho_emprestado_o_f_sozinho_no_comeco_fica():
    """A coluna: "f-pawn" do Aagaard, com o hífen no box do "f"; "of" parte."""
    boxes = _linha("fpawn", "ofthe", lacuna_depois_do_f=LARGURA // 2 - 5)
    assert _palavras(boxes, lambda: 0.4) == ["fpawn of the"]


def _gravar(projeto) -> None:
    for indice in range(rl.PAGINAS_DO_GANCHO):
        projeto.salvar_pagina(indice, _linha(*_MEDE, lacuna_depois_do_f=-4))
    projeto.salvar_pagina(rl.PAGINAS_DO_GANCHO, _linha("ofthe", "game"))
    projeto.paginas_em_memoria.descarregar(30)


def _texto(projeto, indice):
    return sessao.texto_e_unidades(projeto.carregar_modelo(indice))[0]


def test_a_pagina_que_nao_mede_parte_o_of_pelo_gancho_do_livro(projeto):
    _gravar(projeto)
    reaberto = ProjetoDeLivro.abrir(projeto.pasta)
    resumos = reaberto.resumo.do_livro()
    assert resumos[0]["gancho_do_f"] == pytest.approx(6 / LARGURA, abs=1e-4)
    assert "gancho_do_f" not in resumos[rl.PAGINAS_DO_GANCHO]
    pagina = reaberto.carregar_modelo(rl.PAGINAS_DO_GANCHO)
    assert pagina.gancho_do_livro == pytest.approx(6 / LARGURA, abs=1e-4)
    assert pagina.instantaneo().gancho_do_livro == pagina.gancho_do_livro
    assert _texto(reaberto, rl.PAGINAS_DO_GANCHO) == "of the game"


def test_o_livro_json_de_antes_ganha_o_gancho_quando_as_paginas_sao_gravadas(projeto):
    """A chave a mais não muda a versão do `livro.json` (M2), como a forma do l e do 1."""
    _gravar(projeto)
    arquivo = projeto.pasta / ARQUIVO_DO_LIVRO
    livro = json.loads(arquivo.read_text(encoding="utf-8"))
    for resumo in livro["paginas"].values():
        resumo.pop("gancho_do_f", None)
    arquivo.write_text(json.dumps(livro), encoding="utf-8")
    reaberto = ProjetoDeLivro.abrir(projeto.pasta)
    assert _texto(reaberto, rl.PAGINAS_DO_GANCHO) == "ofthe game"
    for indice in range(rl.PAGINAS_DO_GANCHO):
        reaberto.salvar_modelo(reaberto.carregar_modelo(indice))
    assert _texto(reaberto, rl.PAGINAS_DO_GANCHO) == "of the game"


def test_o_livro_json_que_falta_e_refeito_com_o_gancho(projeto):
    _gravar(projeto)
    (projeto.pasta / ARQUIVO_DO_LIVRO).unlink()
    reaberto = ProjetoDeLivro.abrir(projeto.pasta)
    assert _texto(reaberto, rl.PAGINAS_DO_GANCHO) == "of the game"
