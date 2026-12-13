"""A precisão das áreas automáticas que o Snip herda, medida nas páginas do Aagaard (*A Matter
of Endgame Technique*, 15 páginas, `docs` do projeto em F:): o bloco que atravessava a calha da
página de duas colunas, o título de seção que parecia lance, as estrelas da dificuldade que
viravam título, o cabeçalho da partida encostado no diagrama, e o snip que herdava a função da
maior área mesmo com menos da metade dos glifos."""

from __future__ import annotations

from core.box_model import BoxEntry

from abbychess import snip
from abbychess import zonas as zn

LARGURA, ALTURA = 2000, 2800


def _linha(texto, x, y, altura=20, passo=12):
    return [BoxEntry(c, x + i * passo, y, x + i * passo + 10, y + altura)
            for i, c in enumerate(texto) if c != " "]


#: Linhas de prosa com os espaços em lugares diferentes (os vãos alinhados de linhas iguais
#: parecem calhas à `OrdemDeLeitura`), todas com 64 caracteres.
PROSA = ("the endgame is characterised by a few commonly agreed factors and",
         "in this way chess mimics life where there are transition stages a",
         "there are many themes in the endgame which are hardly ever seen b",
         "although all successful endgame play ends with checkmate the arts",
         "obviously later in our career we are simply hoping the weakness c",
         "on the other end of the high level spectrum there is the scenario")
LARGURA_DA_COLUNA = 12 * 64


def _coluna(x, y, linhas=10):
    return [b for k in range(linhas) for b in _linha(PROSA[k % len(PROSA)], x, y + 30 * k)]


def _funcao_da_linha(zonas, y):
    [zona] = [z for z in zonas if z.y1 <= y + 10 <= z.y2 and z.tipo == zn.TEXTO]
    return zona.funcao


# ----------------------------------------------------------------------
# Colunas
# ----------------------------------------------------------------------

def test_o_bloco_automatico_nao_atravessa_a_calha():
    """As linhas das duas colunas na mesma altura, com a calha (~100 px, 5 alturas de letra)
    menor que o vão que parte uma linha: eram um bloco só, com as duas colunas dentro."""
    boxes = _coluna(100, 300) + _coluna(1050, 300)
    zonas = zn.automaticas(boxes, [], LARGURA, ALTURA, escala=20)
    texto = [z for z in zonas if z.tipo == zn.TEXTO]
    assert len(texto) == 2
    assert all(z.x2 < 1000 or z.x1 > 1000 for z in texto)


def test_a_faixa_que_atravessa_a_calha_fica_inteira():
    """O cabeçalho corrido sobre as duas colunas é uma faixa da `OrdemDeLeitura`: uma área só."""
    cabecalho = _linha("Chapter One Endgame Elements of the whole page here", 300, 100)
    boxes = cabecalho + _coluna(100, 300) + _coluna(1050, 300)
    zonas = zn.automaticas(boxes, [], LARGURA, ALTURA, escala=20)
    [topo] = [z for z in zonas if z.y1 < 150]
    assert topo.x1 < 310 and topo.x2 > 900


def test_sem_colunas_a_pagina_tem_os_blocos_de_antes():
    boxes = _coluna(100, 300, linhas=4) + _coluna(100, 600, linhas=4)
    zonas = zn.automaticas(boxes, [], LARGURA, ALTURA, escala=20)
    assert len([z for z in zonas if z.tipo == zn.TEXTO]) == 2


# ----------------------------------------------------------------------
# Títulos
# ----------------------------------------------------------------------

def _pagina_com(linha, x=None, colunas=False):
    """Uma linha curta (em y 640) entre parágrafos, centrada na página (ou na coluna da
    esquerda, com `colunas`)."""
    largura = 12 * len(linha)
    if colunas:
        corpo = _coluna(100, 300) + _coluna(1050, 300) + _coluna(100, 720) + _coluna(1050, 720)
        x = 100 + (LARGURA_DA_COLUNA - largura) // 2 if x is None else x
    else:
        corpo = _coluna(600, 300) + _coluna(600, 720)
        x = 600 + (LARGURA_DA_COLUNA - largura) // 2 if x is None else x
    return zn.automaticas(corpo + _linha(linha, x, 640), [], LARGURA, ALTURA, escala=20)


def test_o_numero_da_secao_nao_faz_o_titulo_parecer_lance():
    """"1. Promotion and underpromotion" (Aagaard p. 27): o "1.P" casava o lance numerado."""
    assert _funcao_da_linha(_pagina_com("1. Promotion and underpromotion"), 640) == "titulo"
    assert _funcao_da_linha(_pagina_com("12.Nf3 Nc6 13.Bb5"), 640) == "texto"


def test_o_titulo_centrado_na_coluna_e_titulo():
    """"72. Deep resources" (p. 299) no meio da coluna da esquerda, longe do meio da página,
    com a prosa da coluna da direita na mesma altura."""
    zonas = _pagina_com("72. Deep resources", colunas=True)
    assert _funcao_da_linha(zonas, 640) == "titulo"


def test_a_linha_recuada_quase_da_largura_da_coluna_nao_e_titulo():
    zonas = _pagina_com("This looks rather dangerous for White now and later", x=150,
                        colunas=True)
    assert _funcao_da_linha(zonas, 640) == "texto"


def test_as_estrelas_da_dificuldade_nao_sao_titulo():
    """"★★★☆☆ ★★★☆☆ ★★★★★" (p. 15): os sinais são maiores que as letras."""
    estrelas = [BoxEntry(c, 700 + 40 * i, 640, 734 + 40 * i, 674) for i, c in enumerate("★★★☆☆")]
    corpo = _coluna(100, 300, linhas=4) + _coluna(100, 800, linhas=4)
    zonas = zn.automaticas(corpo + estrelas, [], LARGURA, ALTURA, escala=20)
    assert _funcao_da_linha(zonas, 645) == "texto"


def test_o_cabecalho_da_partida_encostado_no_diagrama_nao_e_titulo():
    """"Nikita Afanasiev–Denis Khismatullin / Moscow 2019" (p. 448), centrados sobre o
    diagrama: são da partida dele, não títulos; "Vladislav Tarasiuk" (p. 299) fica mais longe
    do tabuleiro que a distância da legenda, e a linha de baixo, não."""
    corpo = _coluna(600, 300, linhas=4)
    tabuleiro = (700, 900, 1300, 1500)
    autor = _linha("Vladislav Tarasiuk", 892, 720)
    lugar = _linha("UAPA Internet 2015", 892, 760)
    zonas = zn.automaticas(corpo + autor + lugar, [tabuleiro], LARGURA, ALTURA, escala=20)
    assert _funcao_da_linha(zonas, 720) == "texto"
    assert _funcao_da_linha(zonas, 760) == "texto"


def test_o_cabecalho_corrido_ao_lado_do_numero_continua_fora_do_titulo():
    """Na margem de cima contam todas as áreas: o número da página ao lado do cabeçalho corrido
    o tira do título (a margem aprendida pelo livro o faz cabeçalho)."""
    cabecalho = _linha("Chapter 1 Endgame Elements", 850, 100)
    numero = _linha("128", 200, 100)
    corpo = _coluna(600, 300)
    zonas = zn.automaticas(cabecalho + numero + corpo, [], LARGURA, ALTURA, escala=20)
    [corrido] = [z for z in zonas if z.x1 > 800 and z.y1 < 150]
    assert corrido.funcao == "texto"


# ----------------------------------------------------------------------
# A função que o snip herda
# ----------------------------------------------------------------------

def test_o_snip_so_herda_a_funcao_de_mais_da_metade_dos_glifos():
    """A legenda é a maior área sob o snip, mas tem menos da metade dos glifos: o snip em volta
    dela e das duas linhas de lances fica texto, não legenda com os lances dentro."""
    legenda = _linha("Jogam as brancas", 100, 100)
    lances = _linha("1.e4 e5 2.Cf3", 100, 200) + _linha("3.Bb5 a6 4.Ba4", 100, 300)
    zonas = [zn.Zona(zn.TEXTO, 90, 90, 600, 130, id="z0", funcao="legenda", automatica=True),
             zn.Zona(zn.TEXTO, 90, 190, 600, 230, id="z1", automatica=True),
             zn.Zona(zn.TEXTO, 90, 290, 600, 330, id="z2", automatica=True)]
    [s] = [z for z in snip.aplicar(zonas, [(80, 80, 620, 340)], legenda + lances, LARGURA,
                                   ALTURA, {"z0": 0, "z1": 1, "z2": 2}) if not z.automatica]
    assert s.funcao == "texto"
    [so_a_legenda] = [z for z in snip.aplicar(zonas, [(80, 80, 620, 140)], legenda + lances,
                                              LARGURA, ALTURA, {"z0": 0, "z1": 1, "z2": 2})
                      if not z.automatica]
    assert so_a_legenda.funcao == "legenda"


# ----------------------------------------------------------------------
# O cabeçalho da partida é a legenda do diagrama (SPEC §4.2)
# ----------------------------------------------------------------------

TABULEIRO = (700, 900, 1300, 1500)


def _com_cabecalho(*linhas):
    """As `linhas` ((texto, y), centradas sobre o tabuleiro) e um parágrafo longe dele."""
    boxes = _coluna(600, 300, linhas=4)
    for texto, y in linhas:
        boxes += _linha(texto, 1000 - 6 * len(texto), y)
    return zn.automaticas(boxes, [TABULEIRO], LARGURA, ALTURA, escala=20)


def test_os_jogadores_e_o_lugar_e_o_ano_sobre_o_diagrama_sao_legenda():
    """"Michael Concio Jr – Tin Jingyao / Internet 2021" (Aagaard p. 28): o lugar e o ano
    colados ao tabuleiro, os jogadores logo acima deles, a mais que a distância da legenda."""
    zonas = _com_cabecalho(("Michael Concio Jr – Tin Jingyao", 770), ("Internet 2021", 815))
    assert _funcao_da_linha(zonas, 770) == "legenda"
    assert _funcao_da_linha(zonas, 815) == "legenda"


def test_o_ano_colado_a_palavra_pelo_ocr_ainda_e_ano():
    zonas = _com_cabecalho(("Moscow2019", 840))
    assert _funcao_da_linha(zonas, 840) == "legenda"


def test_o_autor_do_estudo_sobre_o_lugar_e_o_ano_e_legenda():
    zonas = _com_cabecalho(("Vladislav Tarasiuk", 770), ("UAPA Internet 2015", 808))
    assert _funcao_da_linha(zonas, 770) == "legenda"


def test_a_frase_que_apresenta_a_partida_fica_no_texto():
    """"For example, this one:" (p. 448) logo acima dos jogadores: frase, não nome."""
    zonas = _com_cabecalho(("For example, this one:", 718),
                           ("Nikita Afanasiev – Denis Khismatullin", 770),
                           ("Moscow 2019", 815))
    assert _funcao_da_linha(zonas, 770) == "legenda"
    assert _funcao_da_linha(zonas, 718) == "texto"


def test_o_resultado_e_os_lances_sobre_o_diagrama_nao_sao_legenda():
    zonas = _com_cabecalho(("½–½", 770), ("36.Re1 Kf8", 840))
    assert _funcao_da_linha(zonas, 770) == "texto"
    assert _funcao_da_linha(zonas, 840) == "texto"


def test_o_cabecalho_corrido_com_travessao_fora_do_tabuleiro_nao_e_legenda():
    """"Chapter Six – Illustrative Games" no meio da página, a 50 px do diagrama da coluna
    (p. 806): vizinho, mas não centrado sobre ele."""
    boxes = _linha("Chapter Six – Illustrative Games", 820, 820) + _coluna(100, 300, linhas=4)
    zonas = zn.automaticas(boxes, [(100, 900, 700, 1500)], LARGURA, ALTURA, escala=20)
    assert _funcao_da_linha(zonas, 820) != "legenda"


# ----------------------------------------------------------------------
# A linha sobre os tabuleiros lado a lado
# ----------------------------------------------------------------------

LADO_A_LADO = [(100, 900, 600, 1400), (750, 900, 1250, 1400), (1400, 900, 1900, 1400)]


def test_as_estrelas_sobre_os_tabuleiros_lado_a_lado_sao_uma_area_por_exercicio():
    """Aagaard p. 15: só duas fileiras de exercícios, sem colunas para a `OrdemDeLeitura`; as
    estrelas, de glifos altos, não tinham o vão que parte a linha."""
    estrelas = [BoxEntry(c, x + 70 * i, 830, x + 70 * i + 60, 890)
                for x in (150, 800, 1450) for i, c in enumerate("★★★☆☆")]
    zonas = zn.automaticas(estrelas, LADO_A_LADO, LARGURA, ALTURA, escala=20)
    texto = sorted((z for z in zonas if z.tipo == zn.TEXTO), key=lambda z: z.x1)
    assert len(texto) == 3
    assert all(t[0] - 10 <= z.x1 and z.x2 <= t[2] + 10 for z, t in zip(texto, LADO_A_LADO))


def test_a_frase_que_atravessa_os_tabuleiros_nao_parte():
    frase = _linha("a frase que atravessa os dois tabuleiros de cima a baixo " * 2, 100, 850)
    zonas = zn.automaticas(frase, LADO_A_LADO[:2], LARGURA, ALTURA, escala=20)
    assert len([z for z in zonas if z.tipo == zn.TEXTO]) == 1


# ----------------------------------------------------------------------
# O número de página de dois algarismos no cabeçalho corrido
# ----------------------------------------------------------------------

def test_o_numero_de_dois_algarismos_longe_do_cabecalho_e_numero_de_pagina():
    """"1. Promotion and underpromotion      29" (Aagaard p. 29): o "29", com dois glifos só,
    ficava dentro da área do cabeçalho; o "300", de três, já saía."""
    boxes = (_linha("Promotion and underpromotion", 700, 140) + _linha("29", 1800, 140)
             + _coluna(200, 300, linhas=8))
    zonas = zn.automaticas(boxes, [], LARGURA, ALTURA, escala=20)
    [numero] = [z for z in zonas if z.funcao == "numero_de_pagina"]
    assert numero.x1 >= 1790
    assert any(z.x2 < 1500 and z.y1 < 200 for z in zonas if z.funcao != "numero_de_pagina")


def test_o_lance_no_comeco_da_linha_nao_sai_como_numero():
    boxes = _linha("30.Kh4! and the king goes", 200, 300) + _coluna(200, 400, linhas=8)
    zonas = zn.automaticas(boxes, [], LARGURA, ALTURA, escala=20)
    assert not any(z.funcao == "numero_de_pagina" for z in zonas)


# ----------------------------------------------------------------------
# A primeira palavra que caberia na linha de cima: começo de parágrafo
# ----------------------------------------------------------------------

def _zona_da_linha(zonas, y):
    [zona] = [z for z in zonas if z.y1 <= y + 10 <= z.y2 and z.tipo == zn.TEXTO]
    return zona


def test_o_lance_depois_do_comentario_sem_recuo_e_outra_area():
    """"…prepare for it (40.Kf6?). / 40...c4" (Aagaard p. 29): o comentário é recuado, a linha
    principal não, e ela entrava na área dele."""
    boxes = (_linha(PROSA[0], 140, 300) + _linha(PROSA[1], 100, 330)
             + _linha("prepare for it now.", 100, 360) + _linha("40...c4", 100, 390)
             + _coluna(100, 600, linhas=4))
    zonas = zn.automaticas(boxes, [], LARGURA, ALTURA, escala=20)
    assert _zona_da_linha(zonas, 390) != _zona_da_linha(zonas, 360)
    assert _zona_da_linha(zonas, 360) == _zona_da_linha(zonas, 300)


def test_a_palavra_que_nao_caberia_continua_o_paragrafo():
    """A linha de cima um pouco mais curta (texto sem justificação), e a palavra de baixo
    longa demais para o resto dela: o mesmo parágrafo."""
    boxes = (_linha(PROSA[0], 100, 300)
             + _linha("in this way chess mimics life where there are transitio", 100, 330)
             + _linha("understanding of the stages and that is what matters now", 100, 360))
    zonas = zn.automaticas(boxes, [], LARGURA, ALTURA, escala=20)
    assert _zona_da_linha(zonas, 330) == _zona_da_linha(zonas, 360)


def test_a_linha_curta_ao_lado_do_tabuleiro_nao_acaba_o_paragrafo():
    """O texto que contorna o diagrama acaba antes dele, não por fim de parágrafo: a borda da
    linha é o tabuleiro, não a da linha comprida embaixo dele."""
    from abbychess import blocos_de_texto as bt
    boxes = (_linha("the pawn goes to the rank a", 100, 300)
             + _linha("seventh rank and the king a", 100, 330)
             + _linha(PROSA[0], 100, 360))
    linhas = sorted(bt._linhas(boxes), key=lambda c: c[1])
    assert bt._comecos_de_paragrafo(linhas, boxes, [(450, 280, 900, 350)]) == [False] * 3
    assert bt._comecos_de_paragrafo(linhas, boxes, []) == [False, True, True]
