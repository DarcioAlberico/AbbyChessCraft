"""A peça colada à casa num box só ("♔f7" lido "♕f"), separada pela forma (`figurina_colada`,
CA-6.16), e a que fica colada, na revisão (`figurina_larga`)."""
from __future__ import annotations

import numpy as np
import pytest
from core.box_model import BoxEntry

from abbychess import contexto
from abbychess import figurina_colada as fc
from abbychess import procedencia
from abbychess import texto as tx

ALTURA = 40
#: As larguras do negrito do Panchenko, com a peça em 40 px de altura.
PECA, LETRA, ALGARISMO = 42, 20, 20


def _pagina(*larguras, x: int = 30, y: int = 30) -> tuple:
    """A página com um desenho só: blocos das larguras dadas, unidos por uma ponte fina de 3
    colunas (a cruz do rei na letra). Devolve `(página, a caixa do desenho)`."""
    cinza = np.full((120, 400), 255, np.uint8)
    fim = x
    for k, largura in enumerate(larguras):
        if k:
            cinza[y + 20:y + 22, fim:fim + 3] = 0
            fim += 3
        topo = y if k == 0 else y + 8                # a letra é mais baixa que a peça
        cinza[topo:y + ALTURA, fim:fim + largura] = 0
        fim += largura
    return cinza, (x, y, fim, y + ALTURA)


def _box(char: str, caixa, source="neural", **campos) -> BoxEntry:
    return BoxEntry(char, *caixa, 1.0, source, **campos)


def _rede(*leituras):
    """A rede que lê cada parte pela ordem, e só se ela tem a largura do bloco inteiro: o corte
    no meio de um bloco não é lido."""
    larguras = (PECA, LETRA, ALGARISMO)

    def ver(partes):
        return [leituras[k] if abs(p.x2 - p.x1 - larguras[k]) <= 3 else {"~": 0.9}
                for k, p in enumerate(partes)]
    return ver


def _separada(char, cinza, caixa, rede, **campos):
    boxes = [_box("1", (5, 40, 15, 70)), _box(char, caixa, **campos), _box("!", (300, 30, 306, 70))]
    n = fc.separar(cinza, boxes, rede)
    assert (boxes[0].char, boxes[-1].char) == ("1", "!")
    return n, boxes[1:-1]


@pytest.mark.parametrize("lido", ["♕f", "♗x", "♔", ""])
def test_a_peça_e_a_coluna_viram_dois_boxes(lido):
    cinza, caixa = _pagina(PECA, LETRA)
    n, partes = _separada(lido, cinza, caixa, _rede({"♔": 0.99}, {"f": 0.98}))
    assert n == 1
    assert [(p.char, p.source, p.confidence) for p in partes] == [
        ("♔", "neural", 0.99), ("f", "neural", 0.98)]
    peca, letra = partes
    assert (peca.x1, peca.y1, peca.y2) == (30, 30, 70)
    assert peca.x2 <= letra.x1 and letra.x2 == caixa[2]
    assert letra.y1 == 38, "a caixa da letra é justa na tinta dela"


def test_a_peça_a_coluna_e_a_linha_viram_três():
    cinza, caixa = _pagina(PECA, LETRA, ALGARISMO)
    n, partes = _separada("♕f", cinza, caixa, _rede({"♔": 1.0}, {"b": 0.9}, {"6": 0.95}))
    assert (n, "".join(p.char for p in partes)) == (1, "♔b6")


def test_o_c_dividido_com_o_C_ainda_vale():
    cinza, caixa = _pagina(PECA, LETRA)
    _n, partes = _separada("♔e", cinza, caixa, _rede({"♔": 1.0}, {"c": 0.6, "C": 0.2}))
    assert "".join(p.char for p in partes) == "♔c"


@pytest.mark.parametrize("depois", ["a", "h", "1", "8", "x"])
def test_depois_da_peça_vem_a_coluna_a_linha_ou_a_captura(depois):
    """"♔f7", "♖1a3" e "♗xh7"."""
    cinza, caixa = _pagina(PECA, LETRA)
    _n, partes = _separada("♗x", cinza, caixa, _rede({"♗": 1.0}, {depois: 1.0}))
    assert [p.char for p in partes] == ["♗", depois]


def test_as_partes_registram_que_não_vieram_do_livro():
    cinza, caixa = _pagina(PECA, LETRA)
    _n, partes = _separada("♕f", cinza, caixa, _rede({"♔": 1.0}, {"f": 1.0}))
    assert [procedencia.amostra_de(p) for p in partes] == [procedencia.NENHUMA] * 2


def _com_um_vao_na_peça(larguras=(PECA, LETRA)) -> tuple:
    """A página com um vão sem tinta de 4 colunas dentro da peça, mais claro que a ponte: os
    primeiros cortes tentados são os errados."""
    cinza, caixa = _pagina(*larguras)
    cinza[:, 30 + 35:30 + 39] = 255
    return cinza, caixa


def test_vale_o_corte_mais_certo_e_não_o_primeiro():
    """O corte no vão também dá peça e casa, com menos certeza na casa."""
    cinza, caixa = _com_um_vao_na_peça()
    larguras = []

    def ver(partes):
        larguras.append(partes[0].x2 - partes[0].x1)
        certo = larguras[-1] >= PECA
        return [{"♔": 1.0}, {"f": 0.99}] if certo else [{"♕": 1.0}, {"h": 0.6}]
    _n, partes = _separada("♕f", cinza, caixa, ver)
    assert larguras[0] < PECA <= max(larguras), "o teste precisa dos dois cortes"
    assert "".join(p.char for p in partes) == "♔f"


def test_o_corte_certo_lido_antes_não_é_trocado_pelo_pior():
    cinza, caixa = _pagina(PECA, LETRA)
    chamadas = []

    def ver(partes):
        chamadas.append(partes)
        return [{"♔": 1.0}, {"f": 0.99}] if len(chamadas) == 1 else [{"♕": 1.0}, {"h": 0.6}]
    _n, partes = _separada("♕f", cinza, caixa, ver)
    assert len(chamadas) > 1
    assert "".join(p.char for p in partes) == "♔f"


def test_cada_divisão_em_três_tem_a_peça_dela():
    """A mesma peça vale para vários cortes da casa: a leitura de um não muda a do outro."""
    cinza, caixa = _pagina(PECA, LETRA, ALGARISMO)
    chamadas = []

    def ver(partes):
        chamadas.append(partes)
        peca = {"♔": 1.0} if len(chamadas) == 1 else {"♕": 0.8}
        return [peca, {"b": 0.95}, {"6": 0.95}]
    _n, partes = _separada("♕f", cinza, caixa, ver)
    assert len(chamadas) > 1 and (partes[0].char, partes[0].confidence) == ("♔", 1.0)


@pytest.mark.parametrize("largura, separa", [(3, False), (10, True)])
def test_a_largura_que_pede_o_corte(largura, separa):
    """A "♕" do Suba tem 1,26 e é lida à parte; abaixo de 1,15 nem se pergunta à rede."""
    cinza, caixa = _pagina(40, largura - 3) if largura > 3 else _pagina(43)
    boxes = [_box("♕", caixa)]
    chamou = []
    fc.separar(cinza, boxes, lambda ps: chamou.append(1) or [{}] * len(ps))
    assert bool(chamou) is separa


@pytest.mark.parametrize("peca, resto", [
    ({"W": 0.99}, {"f": 0.99}),                      # a esquerda não é peça
    ({"♔": 0.6}, {"f": 0.99}),                       # é, sem certeza
    ({"♔": 0.99}, {"m": 0.99}),                      # a direita não vem depois de uma peça
    ({"♔": 0.99}, {"f": 0.4}),
    ({}, {}),                                        # sem rede
])
def test_sem_peça_e_casa_o_box_fica_como_estava(peca, resto):
    cinza, caixa = _pagina(PECA, LETRA)
    n, (box,) = _separada("♕f", cinza, caixa, _rede(peca, resto))
    assert (n, box.char, box.confidence) == (0, "♕f", 1.0)
    assert (box.x1, box.y1, box.x2, box.y2) == caixa


def test_na_casa_de_dois_glifos_a_ordem_é_letra_e_algarismo():
    cinza, caixa = _pagina(PECA, LETRA, ALGARISMO)
    assert _separada("♕f", cinza, caixa, _rede({"♔": 1.0}, {"6": 0.9}, {"b": 0.9}))[0] == 0


@pytest.mark.parametrize("lido, larguras, campos", [
    ("♔", (PECA,), {}),                              # a peça sozinha
    ("W", (PECA, LETRA), {}),                        # a letra larga
    ("♕f", (PECA, LETRA), {"angulo": 90}),
    ("♕f", (PECA, LETRA), {"negativo": True}),
    ("♔f", (PECA, LETRA), {"source": "livro"}),      # o padrão que o usuário ensinou
])
def test_o_que_não_é_peça_colada_nem_é_cortado(lido, larguras, campos):
    cinza, caixa = _pagina(*larguras)

    def ver(_partes):
        raise AssertionError("a rede não devia ser consultada")
    assert _separada(lido, cinza, caixa, ver, **campos)[0] == 0


def test_o_box_mantido_à_mão_fica():
    cinza, caixa = _pagina(PECA, LETRA)
    boxes = [_box("♕f", caixa)]
    assert fc.separar(cinza, boxes, _rede({"♔": 1.0}, {"f": 1.0}), {id(boxes[0])}) == 0


def test_vários_colados_saem_na_ordem():
    cinza, caixa = _pagina(PECA, LETRA)
    outra, caixa2 = _pagina(PECA, LETRA, x=200)
    boxes = [_box("♕f", caixa), _box("7", (110, 40, 125, 70)), _box("♕f", caixa2)]
    assert fc.separar(np.minimum(cinza, outra), boxes, _rede({"♔": 1.0}, {"f": 1.0})) == 2
    assert "".join(b.char for b in boxes) == "♔f7♔f"
    assert [b.x1 for b in boxes] == sorted(b.x1 for b in boxes)


def test_a_leitura_da_página_separa_a_peça(tmp_path, monkeypatch):
    """`ler_pagina` passa por aqui, com os glifos da página e antes dos efeitos."""
    from PIL import Image

    from tests import leitor_falso
    from abbychess import servidor_de_leitura as sl
    from abbychess import zonas

    monkeypatch.setenv("ABBY_FALSO_MS_POR_GLIFO", "0")
    cinza, caixa = _pagina(PECA, LETRA)
    outra, caixa2 = _pagina(PECA, LETRA, x=200)
    cinza = np.minimum(cinza, outra)
    marcado = _box("♕f", caixa2)
    segmentada = zonas.segmentar(Image.fromarray(cinza), [], None)
    segmentada.boxes, segmentada.tabuleiros = [_box("", caixa), marcado], []
    monkeypatch.setattr(zonas, "segmentar", lambda *_: segmentada)
    monkeypatch.setattr("abbychess.editar_boxes.manter_marcados", lambda boxes, *_: boxes)
    leitor = leitor_falso.criar(tmp_path, None)
    leitor._ler_global = lambda *_: leitor_falso.Leitura("♕f", "neural", 1.0)
    leitor.alternativas = lambda r, _k: {"♔": 1.0} if r.shape[1] >= PECA else {"f": 1.0}
    lida = sl.ler_pagina(Image.fromarray(cinza), [], [marcado], leitor)
    assert [b.char for b in lida.boxes] == ["♔", "f", "♕f"]
    assert len(lida.negritos) == len(lida.italicos) == 3


# ----------------------------------------------------------------------
# A que fica colada vai à revisão
# ----------------------------------------------------------------------

def _julgada(*glifos, **campos) -> dict:
    """{índice: sugestão} dos improváveis de uma linha de `(char, largura)`."""
    boxes, x = [], 10
    for char, largura in glifos:
        boxes.append(_box(char, (x, 30, x + largura, 70), **campos))
        x += largura + 30
    pagina = tx.pagina_avulsa(boxes)
    indice = {b.gid: i for i, b in enumerate(pagina.boxes)}
    return {indice[g]: s for g, s in contexto.julgar(pagina).items()}


def test_a_página_em_que_a_maioria_está_colada_manda_todas_à_revisão():
    """A mediana das "♕" é a largura do "♔f": comparada com ela, nenhuma passava."""
    assert _julgada(*[("♕", 65)] * 4, ("♕", 42)) == {0: "", 1: "", 2: "", 3: ""}


def test_o_par_da_rede_com_peça_vai_à_revisão():
    assert _julgada(("♕f", 65), ("♔", 42)) == {0: ""}


def test_a_peça_em_pé_de_largura_comum_não_vai():
    assert _julgada(("♔", 42), ("♗", 44), ("♘", 40)) == {}


@pytest.mark.parametrize("campos", [{"source": "livro"}, {"angulo": 90}])
def test_o_par_ensinado_ao_livro_e_o_girado_não_vão(campos):
    """"♔f" ensinado num box só é decisão do usuário, e vale nas repetições."""
    assert _julgada(("♔f", 65), ("♔f", 65), ("♔f", 65), **campos) == {}


@pytest.mark.parametrize("fontes", [("neural", "livro"), ("livro", "neural")])
def test_a_propagação_que_só_muda_a_fonte_muda_o_julgamento(fontes):
    """Ensinar "♔f" muda a fonte dos iguais sem mudar o caractere: o julgamento guardado da
    página não pode valer para a outra fonte."""
    boxes = [_box("♔f", (10, 30, 75, 70)), _box("♔", (110, 30, 152, 70))]
    pagina, vai = tx.pagina_avulsa(boxes), {}
    for fonte in fontes:
        boxes[0].source = fonte
        vai[fonte] = len(contexto.julgar(pagina))
    assert vai == {"neural": 1, "livro": 0}


def test_a_mais_larga_que_as_iguais_vai_mesmo_abaixo_da_largura_de_duas():
    """A regra da página (Mirkovic): 50 px entre "♘" de 36 não chega a 1,27 da altura."""
    assert _julgada(*[("♘", 36)] * 3, ("♘", 50)) == {3: ""}
    assert _julgada(*[("♘", 36)] * 3, ("♘", 42)) == {}


def test_com_poucas_figurinas_a_página_não_mede():
    assert _julgada(("♘", 36), ("♘", 50)) == {}


def test_o_par_ensinado_não_entra_na_medida_das_iguais():
    assert _julgada(("♘", 36), ("♘", 36), ("♘", 36), ("♔f", 65), source="livro") == {}
