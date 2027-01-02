"""A aspa dupla que chega em dois traços ("freeze//", "□□One"), junta pela forma
(`aspas.juntar`, CA-6.17), e o apóstrofo lido como ponto ("king.s")."""
from __future__ import annotations

import pytest
from core.box_model import BoxEntry

from abbychess import aspas
from abbychess import contexto
from abbychess import procedencia
from abbychess import texto as tx

#: A linha do Panchenko a 300 dpi: o x tem 23 px e a maiúscula, 31; a base fica em y + 31.
BASE, X, ALTA = 31, 23, 31


def _palavra(texto: str, x: int, y: int) -> list:
    boxes = []
    for c in texto:
        alto = ALTA if c.isupper() or c in "bdfhkl" else X
        boxes.append(BoxEntry(c, x, y + BASE - alto, x + 20, y + BASE, 1.0, "neural"))
        x += 23
    return boxes


def _tracos(x: int, y: int, chars, *, pe: int = 11, altura: int = 12, vao: int = 0,
            largura: int = 8) -> list:
    return [BoxEntry(c, x + k * (largura + vao), y + pe - altura,
                     x + k * (largura + vao) + largura, y + pe, 0.96 if c else 0.0,
                     "neural" if c else "none") for k, c in enumerate(chars)]


def _linha(antes, depois, **forma) -> list:
    """`antes`freeze`depois`: os traços das aspas em volta da palavra, e outra palavra adiante."""
    abre, fecha = _tracos(30, 100, antes, **forma), _tracos(190, 100, depois, **forma)
    return abre + _palavra("freeze", 50, 100) + fecha + _palavra("Nowhere", 260, 100)


def _texto(boxes) -> str:
    return "".join(b.char or "□" for b in boxes)


@pytest.mark.parametrize("antes, depois", [(["", ""], "//"), ("//", ["", "/"]), ("''", "’’"),
                                           (",.", "|1"), ("lI", "//")])
def test_os_dois_traços_viram_uma_aspa(antes, depois):
    boxes = _linha(antes, depois)
    assert aspas.juntar(boxes) == 2
    assert _texto(boxes) == '"freeze"Nowhere'
    assert (boxes[0].x1, boxes[0].y1, boxes[0].x2, boxes[0].y2) == (30, 99, 46, 111)
    assert (boxes[0].source, boxes[0].confidence) == ("neural", aspas.CONFIANCA)
    assert procedencia.amostra_de(boxes[0]) == procedencia.NENHUMA


@pytest.mark.parametrize("forma", [
    {"pe": 31, "altura": 12},                       # na base: "..", ",,"
    {"pe": 25, "altura": 12},                       # abaixo do meio do x
    {"pe": 31, "altura": 31},                       # a barra dupla de "http://"
    {"pe": 11, "altura": 24},                       # alta demais para uma aspa
    {"vao": 8},                                     # dois apóstrofos separados
    {"largura": 14},                                # deitado: um traço de outra coisa
])
def test_o_que_não_tem_a_forma_da_aspa_fica(forma):
    boxes = _linha("//", "//", **forma)
    assert aspas.juntar(boxes) == 0
    assert _texto(boxes) == "//freeze//Nowhere"


def test_os_traços_em_alturas_diferentes_não_são_aspa():
    boxes = _linha("//", "//")
    for k in (1, 9):
        boxes[k].y1, boxes[k].y2 = boxes[k].y1 - 5, boxes[k].y2 - 5
    assert aspas.juntar(boxes) == 0


@pytest.mark.parametrize("ponta", ["y1", "y2"])
def test_os_traços_de_alturas_diferentes_não_são_aspa(ponta):
    """Só o alto, ou só o pé, desencontrado."""
    boxes = _linha("//", "")
    setattr(boxes[1], ponta, getattr(boxes[1], ponta) - 4)
    assert aspas.juntar(boxes) == 0


def test_a_aspa_cobre_os_dois_traços():
    boxes = _linha("//", "")
    boxes[1].y1, boxes[1].y2 = boxes[1].y1 - 1, boxes[1].y2 + 2
    assert aspas.juntar(boxes) == 1
    assert (boxes[0].y1, boxes[0].y2) == (98, 113)


@pytest.mark.parametrize("k", [0, 1])
def test_o_traço_lido_por_um_padrão_do_livro_fica(k):
    boxes = _linha("//", "")
    boxes[k].source = "livro"
    assert aspas.juntar(boxes) == 0


def test_outras_letras_pequenas_no_alto_e_o_traço_sozinho_ficam():
    assert aspas.juntar(_linha("oo", "a")) == 0
    assert aspas.juntar(_linha("/", "/")) == 0


@pytest.mark.parametrize("campo, valor", [("angulo", 90), ("negativo", True)])
def test_o_girado_e_o_da_tarja_ficam(campo, valor):
    boxes = _linha("//", "")
    setattr(boxes[1], campo, valor)
    assert aspas.juntar(boxes) == 0


@pytest.mark.parametrize("k", [0, 1])
def test_o_traço_mantido_à_mão_fica(k):
    boxes = _linha("//", "")
    assert aspas.juntar(boxes, {id(boxes[k])}) == 0


def test_três_traços_dão_uma_aspa_e_o_que_sobra():
    boxes = _linha("///", "")
    assert aspas.juntar(boxes) == 1
    assert _texto(boxes)[:2] == '"/'


def _sugestao(pe: int) -> dict:
    boxes = _palavra("king", 30, 100)
    boxes += _tracos(124, 100, ".", pe=pe, largura=6, altura=9) + _palavra("s", 134, 100)
    pagina = tx.pagina_avulsa(boxes)
    return {boxes[b.gid & 0xFFFF].char: contexto.julgar(pagina)[b.gid]
            for b in pagina.boxes if b.gid in contexto.julgar(pagina)}


def test_o_ponto_no_alto_da_linha_é_o_apóstrofo():
    assert _sugestao(pe=10) == {".": "'"}


@pytest.mark.parametrize("pe", [31, 22])
def test_o_ponto_na_base_e_o_abaixo_do_meio_das_letras_são_ponto(pe):
    assert _sugestao(pe=pe) == {}


def test_as_duas_vizinhas_medem_o_ponto():
    """O pé do ponto fica acima do meio do "s" e abaixo do meio do "k"."""
    for antes, depois in ("sk", "ks"):
        boxes = [*_palavra(antes, 30, 100), *_tracos(54, 100, ".", pe=18, largura=6, altura=5),
                 *_palavra(depois, 64, 100)]
        assert "'" not in contexto.julgar(tx.pagina_avulsa(boxes)).values()


@pytest.mark.parametrize("marcado, texto", [(False, '"freeze"Nowhere'),
                                            (True, '//freeze"Nowhere')])
def test_a_leitura_da_página_junta_as_aspas(tmp_path, monkeypatch, marcado, texto):
    from PIL import Image

    from abbychess import servidor_de_leitura as sl
    from abbychess import zonas
    from tests import leitor_falso

    monkeypatch.setenv("ABBY_FALSO_MS_POR_GLIFO", "0")
    pagina = Image.new("L", (460, 200), 255)
    boxes = _linha("//", "//")
    for b in boxes:
        pagina.paste(0, (b.x1, b.y1, b.x2, b.y2))
    segmentada = zonas.segmentar(pagina, [], None)
    segmentada.boxes, segmentada.tabuleiros = boxes, []
    monkeypatch.setattr(zonas, "segmentar", lambda *_: segmentada)
    monkeypatch.setattr("abbychess.pagina.ler_boxes", lambda *_, **__: None)
    monkeypatch.setattr("abbychess.editar_boxes.manter_marcados", lambda boxes, *_: boxes)
    lida = sl.ler_pagina(pagina, [], boxes[:1] if marcado else [],
                         leitor_falso.criar(tmp_path, None))
    assert _texto(lida.boxes) == texto
    assert len(lida.negritos) == len(lida.boxes)


def test_o_ponto_ao_lado_de_algarismo_ou_de_figurina_não_é_apóstrofo():
    """Na linha torta, "2.♔f1" e "1..." ficam com o ponto acima da base dela."""
    for antes, depois in ("2♔", "1s", "s1"):
        boxes = [*_palavra(antes, 30, 100), *_tracos(54, 100, ".", pe=5, largura=6, altura=5),
                 *_palavra(depois, 64, 100)]
        assert "'" not in contexto.julgar(tx.pagina_avulsa(boxes)).values()
