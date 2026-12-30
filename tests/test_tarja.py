"""A tarja preta com o nome dos jogadores (`abbychess.tarja`): o retângulo sem a sombra, a linha
lida inteira e a entrada dela na página. As letras são blocos desenhados aqui, e a rede é um
dicionário pelo tamanho do recorte: o que se testa é a geometria e a busca."""

import numpy as np
import pytest
from PIL import Image

from abbychess import pagina as pg
from abbychess import tarja
from abbychess.leitor import FONTE_LIVRO, FONTE_REDE, Leitura

ALTURA, LARGURA = 42, 760
X, Y = 120, 100                                          # o canto da tarja na página
BASE, TOPO_X, TOPO_ALTA = 36, 16, 3                      # a pauta, em linhas da tarja


def _pagina(sombra="pontos", inclinacao=0, tom=0):
    """Uma página branca com a tarja e a sombra acima dela, 24 px mais curta em cada ponta."""
    pagina = np.full((400, 1000), 255, np.uint8)
    if sombra:
        faixa = pagina[Y - 12:Y + 2, X + 24:X + LARGURA - 24]
        if sombra == "pontos":
            faixa[::2, ::2] = faixa[1::2, 1::2] = 0
        else:
            faixa[:] = {"cinza": 180, "preta": 0}[sombra]
    for x in range(LARGURA):
        desce = round(inclinacao * x / LARGURA)
        pagina[Y + desce:Y + desce + ALTURA, X + x] = tom
    return pagina


def _bloco(pagina, x, y1, y2, largura, claro=255):
    pagina[Y + y1:Y + y2, X + x:X + x + largura] = claro


def _escrever(pagina, claro=255):
    """"T.nn – T.nn", em blocos: a maiúscula larga, o ponto, duas minúsculas e o travessão."""
    for x in (100, 330):
        _bloco(pagina, x, TOPO_ALTA, BASE, 29, claro)    # vazada, como toda letra larga
        _bloco(pagina, x + 9, TOPO_ALTA + 6, BASE - 6, 11, int(pagina[Y + 1, X + 60]))
        _bloco(pagina, x + 32, BASE - 7, BASE, 7, claro)
        _bloco(pagina, x + 44, TOPO_X, BASE, 23, claro)
        _bloco(pagina, x + 71, TOPO_X, BASE, 23, claro)
    _bloco(pagina, 230, 25, 28, 24, claro)
    return pagina


def _rede(recorte, _k=60):
    """A rede de mentira: a forma do recorte diz a letra."""
    altura, largura = recorte.shape
    if altura >= 30:
        return {"T": 0.95} if largura >= 25 else {"l": 0.97}
    return {"n": 0.95} if 18 <= largura <= 28 else {"?": 0.3}


class _Leitor:
    rede = object()
    limiares = None

    def __init__(self, do_livro=None):
        self.do_livro = do_livro

    def alternativas(self, recorte, k):
        return _rede(recorte, k)

    def ler_pelo_livro(self, _recorte, _altura=None):
        return Leitura(self.do_livro or "", FONTE_LIVRO, 0.9)

    def ler(self, *_a, **_k):
        raise AssertionError("a letra da tarja não se lê sozinha")


# ---------------------------------------------------------------- o retângulo

@pytest.mark.parametrize("sombra", [None, "pontos", "cinza", "preta"])
def test_o_retangulo_sai_sem_a_sombra(sombra):
    achadas = tarja.achar(_escrever(_pagina(sombra)))
    assert [t.caixa for t in achadas] == [(X, Y, X + LARGURA, Y + ALTURA)]


def test_a_tarja_torta_tem_o_topo_em_rampa():
    achada, = tarja.achar(_pagina(inclinacao=6))
    assert achada.topo[1] - achada.topo[0] in (5, 6)
    assert achada.altura == pytest.approx(ALTURA, abs=1)


def test_a_tarja_cinza_de_scan_em_tons():
    pagina = _escrever(_pagina("cinza", tom=100), claro=235)
    achada, = tarja.achar(pagina)
    limpa = tarja.positiva(pagina, achada)
    assert limpa.min() == 0 and np.median(limpa) == 255


def test_palavra_grossa_e_bloco_sem_margem_nao_sao_tarja():
    pagina = np.full((400, 1000), 255, np.uint8)
    for x in range(100, 700, 40):                        # letras grossas, com vãos até a borda
        pagina[100:140, x:x + 28] = 0
    assert tarja.achar(pagina) == []
    pagina[:] = 0                                        # a página preta
    assert tarja.achar(pagina) == []


# ---------------------------------------------------------------- a linha

def _ler(pagina, rede=_rede):
    achada, = tarja.achar(pagina)
    return "".join(x.char for x in tarja.ler_positiva(tarja.positiva(pagina, achada), rede))


@pytest.mark.parametrize("sombra", [None, "pontos", "cinza", "preta"])
def test_le_a_linha_com_qualquer_sombra(sombra):
    assert _ler(_escrever(_pagina(sombra))) == "T.nn–T.nn"


def test_o_par_colado_e_cortado():
    pagina = _escrever(_pagina())
    _bloco(pagina, 100 + 67, BASE - 2, BASE, 4)          # um fio na base liga os dois "n"
    assert _ler(pagina) == "T.nn–T.nn"


def test_a_lasca_do_contorno_nao_junta_as_pernas():
    pagina = _escrever(_pagina())
    pagina[Y + ALTURA - 2:Y + ALTURA, X + 60:X + 300] = 255
    pagina[Y:Y + ALTURA, X + LARGURA - 2:X + LARGURA] = 255
    assert _ler(pagina) == "T.nn–T.nn"


def _pauta():
    return tarja.Pauta(BASE, TOPO_X, TOPO_ALTA)


@pytest.mark.parametrize("fim, certa", [(BASE, "i"), (ALTURA, "j")])
def test_o_j_cortado_pela_borda_nao_e_i(fim, certa):
    leituras = tarja._leituras({"i": 0.99}, (0, 5, 10, fim), _pauta(), ALTURA)
    assert leituras[0][0] == certa


@pytest.mark.parametrize("topo, largura, certa", [(TOPO_X, 21, "o"), (TOPO_ALTA, 34, "O")])
def test_a_altura_separa_o_o_do_O(topo, largura, certa):
    leituras = tarja._leituras({"0": 0.6, "o": 0.3}, (0, topo, largura, BASE), _pauta(), ALTURA)
    assert leituras[0][0] == certa


def _letras(texto):
    """As letras de um texto, com um vão de palavra em cada espaço."""
    saida, x = [], 0
    for char in texto:
        if char != " ":
            saida.append(tarja.Letra(char, 0.9, x, TOPO_ALTA, x + 30, BASE))
        x += 32
    return saida


@pytest.mark.parametrize("lido, certo", [
    ("Kubbel X A.Troitzky", "Kubbel&A.Troitzky"),
    ("G.Sax X", "G.SaxX"),                               # no fim não há dois autores
])
def test_o_e_comercial_entre_dois_autores(lido, certo):
    letras = tarja._com_o_e_comercial(_letras(lido), ALTURA)
    assert "".join(x.char for x in letras) == certo


@pytest.mark.parametrize("lido, certo", [
    ("l.Kan", "I.Kan"), ("L.de Ia Bour", "L.delaBour"), ("M.JadouI", "M.Jadoul"),
    ("I.Bondarevsky", "I.Bondarevsky"),
])
def test_o_i_e_o_l_pela_palavra(lido, certo):
    letras = _letras(lido)
    tarja._acertar_o_i(letras, ALTURA)
    assert "".join(x.char for x in letras) == certo


def test_o_que_nao_se_le_nao_e_tarja():
    """A espiral do caderno: um retângulo escuro com vazados que a rede não reconhece."""
    assert _ler(_escrever(_pagina()), lambda _r: {"▼": 0.2}) == ""


@pytest.mark.parametrize("texto, confianca, certo", [
    ("N.N.-N.N.", 0.9, True),                            # quatro letras em nove glifos
    ("J.Rowson", 0.9, True),
    ("J.Rowson", 0.1, False),
    ("a.b", 0.9, False),
    ("a..b...c.", 0.9, False),
])
def test_o_que_e_nome(texto, confianca, certo):
    letras = [tarja.Letra(c, confianca, 20 * i, 0, 20 * i + 15, 30) for i, c in enumerate(texto)]
    assert tarja._e_nome(letras) is certo


# ---------------------------------------------------------------- na página

def test_separar_tira_a_tarja_e_a_sombra_e_devolve_as_letras():
    pagina = _escrever(_pagina())
    pagina[60:80, 400:500] = 0                           # o título, acima da sombra
    limpa, boxes = tarja.separar(pagina, _Leitor())
    assert (limpa[60:80, 400:500] == 0).all()
    assert (limpa[Y - 14:Y + ALTURA + 2] == 255).all()
    assert "".join(b.char for b in boxes) == "T.nn–T.nn"
    primeira = boxes[0]
    assert (primeira.x1, primeira.y1, primeira.x2, primeira.y2) == (
        X + 100, Y + TOPO_ALTA, X + 129, Y + BASE)
    assert primeira.negativo and primeira.source == FONTE_REDE and primeira.confidence > 0.9


def test_sem_rede_ou_sem_tarja_a_pagina_e_a_mesma():
    pagina = _escrever(_pagina())
    sem_rede = _Leitor()
    sem_rede.rede = None
    for matriz, leitor in ((pagina, None), (pagina, sem_rede),
                           (np.full((400, 1000), 255, np.uint8), _Leitor())):
        limpa, boxes = tarja.separar(matriz, leitor)
        assert limpa is matriz and boxes == []


@pytest.mark.parametrize("do_livro, char, fonte", [
    (None, "T", FONTE_REDE), ("F", "F", FONTE_LIVRO)])
def test_a_leitura_do_glifo_so_troca_a_letra_da_tarja_pelo_padrao_do_livro(do_livro, char, fonte):
    pagina = _escrever(_pagina())
    _limpa, boxes = tarja.separar(pagina, _Leitor())
    pg._ler_os_alvos(np.asarray(Image.fromarray(pagina)), boxes[:1], _Leitor(do_livro), None,
                     None, lambda: False)
    assert (boxes[0].char, boxes[0].source) == (char, fonte)
