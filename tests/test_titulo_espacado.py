"""A linha de título refeita pelo limiar dela (`layout.refazer_os_titulos`).

O "CHAPTER" do Yusupov tem letras de 78 px num trecho de texto de 18: as lacunas do "C" e do
"R" (10 e 11) passavam do limiar do trecho (9) e ele saía "C HAPTE R"."""
from __future__ import annotations

from core.box_model import BoxEntry
from core.notacao import LIMIAR_ESPACO, Palavra, palavras_da_pagina

from abbychess import layout

CORPO, TITULO = 17, 78
#: Uma linha de texto mais larga que o título (senão o "1" vira coluna à parte).
LINHA_DO_CORPO = ["the", "rook", "and", "the", "pawn", "move", "to", "the", "last", "rank"]


def _palavras_em_linha(palavras, y, largura, altura, lacunas, espaco):
    """Boxes de uma linha: as letras com as `lacunas` dadas (uma por par, em ordem, ou a
    primeira para todas), as palavras a `espaco`."""
    boxes, x, k = [], 10, 0
    for palavra in palavras:
        for j, char in enumerate(palavra):
            boxes.append(BoxEntry(char, x, y, x + largura, y + altura, source="net", confidence=0.95))
            if j + 1 < len(palavra):
                x += largura + (lacunas[k] if k < len(lacunas) else lacunas[-1])
                k += 1
        x += largura + espaco
    return boxes


def _pagina():
    """O título "CHAPTER 1" (as lacunas do Yusupov, p. 1749) e três linhas de texto embaixo."""
    titulo = _palavras_em_linha(["CHAPTER", "1"], 100, TITULO, 40, [10, 4, 5, 6, 6, 10], 59)
    corpo = []
    for n in range(3):
        corpo += _palavras_em_linha(LINHA_DO_CORPO, 200 + 40 * n, CORPO, 19, [2], 12)
    return titulo + corpo


def _textos(boxes):
    ordem = layout.OrdemDeLeitura.da_pagina(boxes)
    return [" ".join("".join(boxes[s.indice].char for s in p.simbolos) for p in linha)
            for _c, trecho in ordem.trechos(boxes) for linha in ordem.linhas_do_trecho(trecho, boxes)]


def test_o_titulo_espacado_fica_inteiro():
    textos = _textos(_pagina())
    assert textos[0] == "CHAPTER 1"
    assert textos[1:] == [" ".join(LINHA_DO_CORPO)] * 3


def test_sem_a_regra_o_titulo_saia_partido():
    boxes = _pagina()
    linhas = palavras_da_pagina(boxes)
    primeira = [" ".join("".join(boxes[s.indice].char for s in p.simbolos) for p in linha)
                for linha in linhas][0]
    assert primeira != "CHAPTER 1"


def test_a_linha_de_texto_numa_pagina_de_ciscos_nao_e_titulo():
    """A régua é a minúscula: os pontos da página não a puxam para baixo."""
    corpo = _palavras_em_linha(["Morphy", "was", "the", "best", "player"], 100, 18, 19, [2], 14)
    ciscos = [BoxEntry(".", 10 + 7 * k, 300, 13 + 7 * k, 303, source="net", confidence=0.9)
              for k in range(60)]
    boxes = corpo + ciscos
    assert layout.largura_da_minuscula(boxes) == 18
    assert layout.largura_mediana(boxes) < 18 / layout.LARGURA_DO_TITULO
    assert layout._largura_do_titulo(corpo, layout.largura_da_minuscula(boxes)) == 0
    assert layout._largura_do_titulo(corpo, layout.largura_mediana(boxes)) > 0   # a régua de antes


def test_a_legenda_de_setas_e_estrelas_nao_e_titulo():
    legenda = [BoxEntry(c, 10 + 60 * k, 100, 50 + 60 * k, 140, source="net", confidence=0.9)
               for k, c in enumerate("⮞E2⮜★★")]
    corpo = _palavras_em_linha(["the", "rook", "and", "pawn"], 300, CORPO, 19, [2], 12)
    linhas = palavras_da_pagina(legenda)
    refeitas = layout.refazer_os_titulos(linhas, legenda, legenda + corpo, Palavra, LIMIAR_ESPACO)
    assert refeitas == linhas
