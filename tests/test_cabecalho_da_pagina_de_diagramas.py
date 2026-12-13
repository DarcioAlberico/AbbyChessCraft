"""O cabeçalho corrido da página de exercícios (o Aagaard, A Matter of Endgame Technique, p. 17):
"16" na esquerda e "Jacob Aagaard — A Matter of Endgame Technique" centrado, por cima de três
colunas de diagramas com as estrelas em cima e a solução embaixo.

A regra das margens o deixava no texto, e o Snip em volta dele herdava "título":

- o vão até a linha de baixo era medido contra o passo mediano das linhas, e entre as estrelas
  e a solução de um diagrama o passo é de ~650 px: o vão do cabeçalho (163 px) parecia pequeno;
- a linha de cima se partia pelas colunas: o "16" sozinho, e o título colado a uma linha que ia
  até o pé da página.
"""

from __future__ import annotations

from core.box_model import BoxEntry

from abbychess import margens as mg
from abbychess import snip
from abbychess import texto as tx
from abbychess import zonas as zn

LARGURA, ALTURA = 2100, 2700
COLUNAS = (200, 850, 1500)


def _linha(texto: str, x: int, y: int, largura: int = 26, altura: int = 46) -> list:
    return [BoxEntry(c, x + (largura + 4) * k, y, x + largura + (largura + 4) * k, y + altura,
                     1.0, "net")
            for k, c in enumerate(texto) if c != " "]


def _pagina(numero: str, titulo: str, numero_a_esquerda: bool = True) -> list:
    x_numero = 220 if numero_a_esquerda else 1820
    cabecalho = _linha(numero, x_numero, 143) + _linha(titulo, 580, 143)
    corpo = []
    for topo in (300, 1000, 1700):                        # as três fileiras de diagramas
        for x in COLUNAS:
            corpo += _linha("*****", x, topo, 55, 56)
            corpo += _linha("Solution on page 43", x, topo + 620)
    return cabecalho + corpo


TITULO = "Jacob Aagaard - A Matter of Endgame Technique"


def _do_cabecalho(boxes, funcoes) -> str:
    return "".join(boxes[k].char for k in sorted(funcoes, key=lambda k: boxes[k].x1))


def test_o_cabecalho_inteiro_da_pagina_de_diagramas_e_cabecalho():
    paginas = {16: (_pagina("16", TITULO), ALTURA), 18: (_pagina("18", TITULO), ALTURA)}
    funcoes = mg.funcoes_das_margens(paginas)
    for i in (16, 18):
        boxes = paginas[i][0]
        assert _do_cabecalho(boxes, funcoes[i]) == (str(i) + TITULO).replace(" ", "")
        assert set(funcoes[i].values()) == {"cabecalho"}


def test_o_cabecalho_com_o_numero_sozinho_numa_pagina_so():
    """Sem outra página que o repita, o número da página basta (a regra de sempre)."""
    boxes = _pagina("16", TITULO)
    funcoes = mg.funcoes_das_margens({16: (boxes, ALTURA)})[16]
    assert _do_cabecalho(boxes, funcoes) == ("16" + TITULO).replace(" ", "")


def test_a_primeira_fileira_colada_no_cabecalho_nao_e_margem():
    """O vão pela altura da linha não tira a linha que está a um passo do texto."""
    boxes = _linha("16", 220, 143) + _linha(TITULO, 580, 143)
    boxes += [b for k in range(8) for b in _linha("as brancas jogam e ganham", 200, 205 + 60 * k)]
    assert mg.funcoes_das_margens({16: (boxes, ALTURA)})[16] == {}


def test_o_snip_em_volta_do_cabecalho_herda_cabecalho():
    """O Snip dá a função da área automática que ele cobre; com as margens aprendidas pelo
    livro, a área do cabeçalho é de cabeçalho, não de título."""
    boxes = _pagina("16", TITULO)
    automaticas = zn.com_ids(zn.automaticas(boxes, [], LARGURA, ALTURA))
    funcoes = mg.funcoes_das_margens({16: (boxes, ALTURA)})[16]
    automaticas = zn.aplicar_funcoes_de_margem(automaticas, boxes, funcoes)
    pagina = tx.pagina_avulsa(boxes, [], automaticas)
    novas = snip.aplicar(automaticas, [(180, 100, 2000, 220), (100, 260, 2095, 2600)], boxes,
                         LARGURA, ALTURA, tx.numeros_das_areas(pagina))
    assert [z.funcao for z in novas if z.tipo == zn.TEXTO] == ["cabecalho", "texto"]
