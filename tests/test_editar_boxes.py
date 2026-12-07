"""Dividir, juntar e ajustar boxes, como no treino de padrões do FineReader.

A página sintética é a de `test_treino_por_livro`: "abc abc abc" e "cab bca".
Juntar o "a" e o "b" do começo dá o box colado que a segmentação às vezes
entrega, como o "rp" da p. 27 do Darcy Lima; dividi-lo tem de devolver os dois.
"""

from __future__ import annotations

import pytest

from abbychess import pagina as pg
from abbychess import editar_boxes as eb
from abbychess import edicao as ed
from abbychess.leitor import FONTE_LIVRO, FONTE_MANUAL, LeitorDoLivro
from abbychess.projeto import ProjetoDeLivro
from abbychess.modelo import Box, Pagina

from tests.ajudantes import _pagina_sintetica  # noqa: E402,F401,F811


@pytest.fixture
def projeto(tmp_path):
    fonte = _pagina_sintetica(tmp_path / "pagina.png")
    return ProjetoDeLivro.criar(tmp_path / "livros", "Colados", fonte)


@pytest.fixture
def leitor(projeto):
    return LeitorDoLivro(projeto.pasta_de_padroes, limiares=projeto.dados.limiares)


@pytest.fixture
def imagem(projeto):
    return pg.FonteDePaginas(projeto.fonte).pagina(0)


def _caixa(b):
    return b.x1, b.y1, b.x2, b.y2


def _colar_ab(imagem, leitor):
    """Os boxes da página com o primeiro "a" e "b" num box só, e os dois originais."""
    boxes = pg.segmentar(imagem)
    a, b = boxes[0], boxes[1]
    eb.juntar(imagem, boxes, 0, 1, leitor)
    return boxes, a, b


def test_juntar_cobre_os_dois_e_tira_o_segundo(imagem, leitor):
    boxes = pg.segmentar(imagem)
    total, a, b, c = len(boxes), boxes[0], boxes[1], boxes[2]

    novo = eb.juntar(imagem, boxes, 1, 0, leitor)  # a ordem dos índices não importa

    assert novo == 0 and len(boxes) == total - 1
    assert _caixa(boxes[0]) == (a.x1, min(a.y1, b.y1), b.x2, max(a.y2, b.y2))
    assert boxes[1] is c
    assert boxes[0].source != FONTE_MANUAL  # relido, não herda a decisão antiga


def test_dividir_na_coluna_devolve_os_dois_glifos_aparados(imagem, leitor):
    boxes, a, b = _colar_ab(imagem, leitor)
    total = len(boxes)

    novos = eb.dividir(imagem, boxes, 0, leitor, x=(a.x2 + b.x1) // 2)

    assert novos == [0, 1] and len(boxes) == total + 1
    # Aparadas à tinta: o "a" volta à altura do x, sem a haste do "b".
    assert _caixa(boxes[0]) == _caixa(a)
    assert _caixa(boxes[1]) == _caixa(b)


def test_dividir_sem_coluna_corta_no_vao_da_tinta(imagem, leitor):
    boxes, a, b = _colar_ab(imagem, leitor)
    eb.dividir(imagem, boxes, 0, leitor)
    assert _caixa(boxes[0]) == _caixa(a)
    assert _caixa(boxes[1]) == _caixa(b)


def test_divisao_do_documento_usa_os_vaos_e_grava_letras_manuais(imagem, leitor):
    boxes, a, b = _colar_ab(imagem, leitor)
    pagina = Pagina(1, 0, [Box((1 << 20) + i, entry) for i, entry in enumerate(boxes)],
                    proximo_n=len(boxes))
    gid = pagina.boxes[0].gid
    dif = ed.dividir_em(pagina, imagem, gid, "ab", leitor)
    assert [box.entry.char for box in dif.novos] == ["a", "b"]
    assert [_caixa(box.entry) for box in dif.novos] == [_caixa(a), _caixa(b)]


def test_dividir_fora_do_box_ou_no_branco_e_recusado(imagem, leitor):
    boxes, a, b = _colar_ab(imagem, leitor)
    antes = list(boxes)
    with pytest.raises(ValueError, match="fora do box"):
        eb.dividir(imagem, boxes, 0, leitor, x=b.x2 + 5)
    assert boxes == antes

    # O "c" com folga em branco à direita, até o meio do espaço: o corte na folga
    # deixa um lado vazio.
    eb.ajustar(imagem, boxes, 1, leitor, direita=12)
    antes = list(boxes)
    with pytest.raises(ValueError, match="sem tinta"):
        eb.dividir(imagem, boxes, 1, leitor, x=boxes[1].x2 - 4)
    assert boxes == antes


def _par_com_pingo(pingo_largo: bool = False):
    """Um "vi" colado num box só: o "v" e a haste do "i" ligados por uma ponte fina, e o
    pingo (ou, com `pingo_largo`, uma barra da largura do par) acima, com branco entre."""
    from PIL import Image, ImageDraw

    from core.box_model import BoxEntry

    imagem = Image.new("L", (60, 60), 255)
    d = ImageDraw.Draw(imagem)
    d.rectangle((10, 22, 27, 49), fill=0)            # o "v"
    d.rectangle((28, 47, 31, 48), fill=0)            # a ponte que os colou
    d.rectangle((32, 22, 36, 49), fill=0)            # a haste do "i"
    d.rectangle((10, 10, 36, 14) if pingo_largo else (32, 10, 36, 14), fill=0)
    return imagem, [BoxEntry("", 10, 10, 37, 50)]


def test_dividir_nao_separa_o_pingo_do_i():
    """O pingo sozinho partia a linha: o corte vai para a coluna, e o pingo fica com a
    haste. Desde o core 97e3d98 é o próprio core que corta lado a lado."""
    imagem, boxes = _par_com_pingo()
    eb.dividir(imagem, boxes, 0)
    # A ponte fica com o "i": o vale é a ponte inteira, e o empate vai ao mais central.
    assert [_caixa(b) for b in boxes] == [(10, 22, 28, 50), (28, 10, 37, 50)]


def test_dividir_com_a_barra_larga_em_cima_tambem_corta_lado_a_lado():
    """O Ctrl+D parte o box sempre lado a lado, ao longo da leitura, no vão entre as letras
    (core 97e3d98, a pedido do usuário: "a divisão horizontal não faz sentido no nosso
    programa"). Nem a barra da largura do par em cima, que deixava o vão horizontal mais
    fundo, faz o corte sair em y: ela fica partida entre as duas letras."""
    imagem, boxes = _par_com_pingo(pingo_largo=True)
    eb.dividir(imagem, boxes, 0)
    assert [_caixa(b) for b in boxes] == [(10, 10, 28, 50), (28, 10, 37, 50)]


def test_dividir_um_box_girado_continua_no_eixo_do_core():
    """No rótulo girado as letras se empilham em y: o corte horizontal é o certo."""
    from dataclasses import replace

    imagem, boxes = _par_com_pingo()
    boxes[0] = replace(boxes[0], angulo=90)
    eb.dividir(imagem, boxes, 0)
    assert [_caixa(b) for b in boxes] == [(32, 10, 37, 15), (10, 22, 37, 50)]


def test_cada_parte_dividida_ensina_a_sua_letra(projeto, imagem, leitor):
    """O caso do "rp": dividido, cada letra vira um padrão, e não o par."""
    boxes, a, b = _colar_ab(imagem, leitor)
    pg.ler_boxes(imagem, boxes, leitor)
    eb.dividir(imagem, boxes, 0, leitor, x=(a.x2 + b.x1) // 2)

    pg.ensinar(imagem, boxes, 0, "a", leitor, projeto, pagina=0)
    pg.ensinar(imagem, boxes, 1, "b", leitor, projeto, pagina=0)

    assert set(leitor.padroes_por_caractere()) == {"a", "b"}
    # Os outros quatro "a" e quatro "b" da página saem dos padrões das partes.
    assert sum(x.char == "a" and x.source == FONTE_LIVRO for x in boxes) == 4
    assert sum(x.char == "b" and x.source == FONTE_LIVRO for x in boxes) == 4


def test_vizinho_so_na_mesma_linha(imagem):
    boxes = pg.segmentar(imagem)
    fim_da_linha = max(i for i, b in enumerate(boxes) if b.y1 < boxes[0].y2)
    assert eb.vizinho(boxes, 0, +1) == 1
    assert eb.vizinho(boxes, 0, -1) is None
    assert eb.vizinho(boxes, fim_da_linha, +1) is None  # o próximo é da linha de baixo
    assert eb.vizinho(boxes, len(boxes) - 1, +1) is None


def test_ajustar_move_as_bordas_dentro_da_pagina(imagem, leitor):
    boxes = pg.segmentar(imagem)
    pg.confirmar(boxes, 0, "a")
    x1, y1, x2, y2 = _caixa(boxes[0])

    eb.ajustar(imagem, boxes, 0, leitor, esquerda=-2, cima=1, direita=3, baixo=-1)
    assert _caixa(boxes[0]) == (x1 - 2, y1 + 1, x2 + 3, y2 - 1)
    assert boxes[0].source != FONTE_MANUAL  # a leitura era do desenho antigo

    eb.ajustar(imagem, boxes, 0, leitor, esquerda=-10_000, cima=-10_000)
    assert (boxes[0].x1, boxes[0].y1) == (0, 0)  # BoxService.clamp_box


def test_ajustar_nao_deixa_o_box_vazio(imagem, leitor):
    boxes = pg.segmentar(imagem)
    antes = _caixa(boxes[0])
    with pytest.raises(ValueError, match="vazio"):
        eb.ajustar(imagem, boxes, 0, leitor, direita=-(boxes[0].x2 - boxes[0].x1))
    assert _caixa(boxes[0]) == antes


def test_quadro_desenhado_vira_box_aparado_e_tira_os_de_dentro(imagem, leitor):
    boxes = pg.segmentar(imagem)
    total, a, b, c = len(boxes), boxes[0], boxes[1], boxes[2]

    # Folga em volta do "a" e do "b": o quadro sai aparado à tinta dos dois.
    indice = eb.criar_box(imagem, boxes, (b.x2 + 3, a.y2 + 9, a.x1 - 6, b.y1 - 4), leitor)

    assert indice == 0 and len(boxes) == total - 1
    assert _caixa(boxes[0]) == (a.x1, b.y1, b.x2, a.y2)
    assert boxes[1] is c  # a ordem de leitura continua


def test_quadro_sem_tinta_e_recusado(imagem, leitor):
    boxes = pg.segmentar(imagem)
    antes = list(boxes)
    with pytest.raises(ValueError, match="tinta"):
        eb.criar_box(imagem, boxes, (800, 5, 880, 30), leitor)
    with pytest.raises(ValueError, match="fora"):
        eb.criar_box(imagem, boxes, (5000, 5000, 5100, 5100), leitor)
    assert boxes == antes


def test_quadro_numa_pagina_sem_reconhecer(projeto, imagem, leitor):
    """Dá para treinar antes do F5: marcar o glifo, ensinar, e a leitura já o usa."""
    a = pg.segmentar(imagem)[0]
    boxes = []
    indice = eb.criar_box(imagem, boxes, (a.x1 - 3, a.y1 - 3, a.x2 + 3, a.y2 + 3), leitor)
    pg.ensinar(imagem, boxes, indice, "a", leitor, projeto, pagina=0)

    lidos = pg.segmentar(imagem)
    pg.ler_boxes(imagem, lidos, leitor)
    assert sum(x.char == "a" and x.source == FONTE_LIVRO for x in lidos) == 5


def test_ensinar_varios_grava_uma_amostra_por_box(projeto, imagem, leitor):
    boxes = pg.segmentar(imagem)
    pg.ler_boxes(imagem, boxes, leitor)
    resolvidos = pg.ensinar_varios(imagem, boxes, [0, 3], "a", leitor, projeto, pagina=0)
    assert len(leitor.padroes_por_caractere()["a"]) == 2
    assert boxes[0].source == boxes[3].source == FONTE_MANUAL
    assert resolvidos == 3  # os outros três "a"


def _haste_e_pingo(pingo=(12, 12, 19, 20)):
    """A binária de um "i" em negrito como o da p. 15 do Aagaard (escala 19): a haste de
    11×25 com o box dela, e o pingo (x1, y1, x2, y2) sem box, a 2 px acima."""
    import numpy as np

    from core.box_model import BoxEntry

    binaria = np.zeros((60, 40), dtype=np.uint8)
    binaria[22:47, 10:21] = 255                       # a haste
    if pingo:
        x1, y1, x2, y2 = pingo
        binaria[y1:y2, x1:x2] = 255
    return binaria, [BoxEntry("", 10, 22, 21, 47)]


def test_o_pingo_sem_box_volta_para_a_haste():
    """O `dividir_linhas_coladas` do core toma o "i" em negrito por duas linhas e joga o
    pingo fora; sem ele a rede lê a haste como "1" ("exerc1se")."""
    binaria, boxes = _haste_e_pingo()
    assert [_caixa(b) for b in pg.devolver_pingos(boxes, binaria, 19)] == [(10, 12, 21, 47)]


def test_o_pingo_que_tem_box_fica_como_esta():
    from core.box_model import BoxEntry

    binaria, boxes = _haste_e_pingo()
    boxes.append(BoxEntry("", 12, 12, 19, 20))
    assert pg.devolver_pingos(boxes, binaria, 19) == boxes


@pytest.mark.parametrize("pingo", [
    (8, 12, 23, 20),          # largo demais para pingo (15 px numa escala de 19)
    (12, 2, 19, 10),          # longe demais: 12 px acima, a folga é 0,40 da haste (10 px)
    (25, 12, 32, 20),         # ao lado, não em cima
    (14, 19, 16, 20),         # poeira: 2 px
])
def test_o_que_nao_e_pingo_nao_cola(pingo):
    binaria, boxes = _haste_e_pingo(pingo)
    assert pg.devolver_pingos(boxes, binaria, 19) == boxes


def test_a_cauda_cortada_de_outro_glifo_nao_cola():
    """A cauda de um "p" da linha de cima que o mesmo corte deixou sem box é parte de um
    componente que tem box: não é pingo."""
    from core.box_model import BoxEntry

    binaria, boxes = _haste_e_pingo()
    binaria[0:20, 14:18] = 255                        # a perna do "p", do box dele à haste
    boxes.append(BoxEntry("", 14, 0, 18, 9))          # o "p", sem a cauda
    assert pg.devolver_pingos(boxes, binaria, 19) == boxes
