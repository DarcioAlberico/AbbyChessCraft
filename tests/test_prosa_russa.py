"""A prosa russa inteira lida pela linha (R2 do `plans/plano-russo.md`): as letras gêmeas, o que a
linha pode trocar e o que continua da rede de glifos."""

from __future__ import annotations

import pytest
from PIL import Image

from core.box_model import BoxEntry

from abbychess import escrita as es
from abbychess import italico_pela_linha as il
from abbychess.leitor import FONTE_LINHA, FONTE_MANUAL
from abbychess.leitor_de_linha import Letra

RUSSO = es.do_idioma("ru")
PASSO, LARGURA = 14, 12


@pytest.mark.parametrize(("lida", "certa"), [
    ("пapтия", "партия"), ("c", "с"), ("Oна", "Она"), ("чувствоваl", "чувствовал"),
    ("с5", "c5"), ("17.dе", "17.de"), ("Informаtor", "Informator"), ("55-лeтний", "55-летний"),
    ('"ь",', '"b",'), ('"с"', '"c"'), ("ka", "ка"), ("1916", "1916")])
def test_cada_trecho_fica_num_alfabeto_so(lida, certa):
    assert es.sem_gemeas_trocadas(lida) == certa
    assert len(lida) == len(certa)


def test_so_o_russo_tem_escrita_propria():
    assert all(es.do_idioma(i) is es.LATINA for i in ("", "pt", "en", "es", "de"))
    assert not es.LATINA.toda_a_prosa and not es.LATINA.do_livro("ж") and RUSSO.do_livro("ж")


def _boxes(texto: str, altura=None) -> list:
    """Uma linha; "□" é o glifo sem leitura. `altura` diz a de cada letra (20 sem ela)."""
    boxes = []
    for k, c in enumerate(texto):
        if c != " ":
            h = (altura or {}).get(k, 20)
            boxes.append(BoxEntry("" if c == "□" else c, 10 + k * PASSO, 60 - h,
                                  10 + k * PASSO + LARGURA, 60, 0.9, "neural"))
    return boxes


def _letras(texto: str, primeira: int = 10) -> list:
    """O que o modelo leria: cada caractere no meio do lugar dele, na coluna da tira."""
    return [Letra(c, 0.99, 10 + k * PASSO + LARGURA / 2 - primeira) for k, c in enumerate(texto)]


def _ler(da_rede: str, da_linha: str, escrita=RUSSO, altura=None, mudar=None, fora=()) -> list:
    boxes = _boxes(da_rede, altura)
    if mudar:
        mudar(boxes)
    imagem = Image.new("L", (40 + PASSO * len(da_rede), 90), 255)
    comeco = boxes[0].x1 - round(il.MARGEM * LARGURA)
    il.encaixar(imagem, boxes, [False] * len(boxes), [],
                lambda tira: _letras(da_linha, comeco), lambda linhas: lambda p: None,
                {id(boxes[i]) for i in fora}, escrita)
    return boxes


def _texto(boxes) -> str:
    return "".join(b.char or "□" for b in boxes)


def test_a_prosa_reta_e_lida_pela_linha_so_no_russo():
    boxes = _ler("□ap□□□", "партия")
    assert _texto(boxes) == "партия" and {b.source for b in boxes} == {FONTE_LINHA}
    assert _texto(_ler("□ap□□□", "партия", es.LATINA)) == "□ap□□□"


@pytest.mark.parametrize(("da_rede", "da_linha"), [
    ("♘f6", "Кf6"), ("♘f6", "жаб"), ("17.♕d5", "17.жд5"), ("c5", "с5"), ("e4", "е4"),
    ("C22", "С22"), ("♔", "К")])
def test_o_lance_e_a_figurina_ficam_da_rede(da_rede, da_linha):
    assert _texto(_ler(da_rede, da_linha)) == da_rede


def test_a_letra_que_a_rede_viu_como_figurina_volta():
    assert _texto(_ler("♔ep3□", "ферзя")) == "ферзя"


def test_o_numero_e_a_palavra_com_numero():
    assert _texto(_ler("12-□", "12-й")) == "12-й"
    assert _texto(_ler("191□", "1916")) == "1916"


def test_a_letra_sozinha_marcada_na_beira():
    boxes = _boxes("B")
    il.encaixar(Image.new("L", (80, 90), 255), boxes, [False], [],
                lambda tira: [Letra("в", 0.99, 5)], lambda linhas: lambda p: None, (), RUSSO)
    assert _texto(boxes) == "в"


def test_o_box_do_usuario_nao_muda():
    def manual(boxes):
        boxes[2].source = FONTE_MANUAL
    assert _texto(_ler("□ap□□□", "партия", mudar=manual)) == "□ap□□□"
    assert _texto(_ler("□ap□□□", "партия", fora=[0])) == "□ap□□□"


def test_a_maiuscula_falsa_cai_pela_altura():
    altura = {0: 30}
    assert _texto(_ler("□□□□□□", "ХИМИКИ", altura=altura)) == "ХИМИКИ"    # sem minúscula de régua
    assert _texto(_ler("□□□□□ □□", "Химик НИ", altura=altura)) == "Химик ни".replace(" ", "")


def test_as_reticencias_ficam_inteiras():
    assert _texto(_ler("xo□...", "ход.. ")).endswith("...")
