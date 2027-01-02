"""O dicionário russo e a verificação de texto do livro russo (R5 do `plans/plano-russo.md`), com um
dicionário de brinquedo: o de verdade é baixado."""

from __future__ import annotations

import re

import pytest
from PIL import Image

from core.box_model import BoxEntry

from abbychess import italico_pela_linha as il
from abbychess import letra_pela_palavra as lp
from abbychess import lexicos as lx
from abbychess import verificacao as vf
from abbychess import vocabulario_russo as vr

from tests.linha_russa import RUSSO, _letras

AFF = """SET UTF-8
SFX G Y 2
SFX G 0 а [внй]
SFX G 0 у [внй]
SFX J Y 1
SFX J 0 а [^ьй]
SFX F Y 1
SFX F ёнок ята ёнок
"""
DIC = "5\nход\nещё\nребёнок/F\nпартия\nреванш/J\nматч/J\nбелый\n"


@pytest.fixture
def lexico(tmp_path, monkeypatch):
    """O léxico russo, com o dicionário de brinquedo no lugar do baixado."""
    monkeypatch.setattr(lx, "pasta_do_dicionario", lambda idioma: tmp_path / idioma)
    (tmp_path / "ru").mkdir()
    (tmp_path / "ru" / "ru_RU.aff").write_text(AFF, encoding="utf-8")
    (tmp_path / "ru" / "ru_RU.dic").write_text(DIC, encoding="utf-8")
    lp._lexico.cache_clear()
    yield lx.carregar_lexico("ru")
    lp._lexico.cache_clear()


def test_sem_o_dicionario_nada_e_sinalizado(tmp_path, monkeypatch):
    monkeypatch.setattr(lx, "pasta_do_dicionario", lambda idioma: tmp_path / idioma)
    assert lx.falta_o_dicionario("ru") and not lx.falta_o_dicionario("pt")
    assert not lx.carregar_lexico("ru").sinaliza


@pytest.mark.parametrize("palavra, conhece", [
    ("Ход", True), ("хот", False),
    ("ещё", True), ("еще", True), ("ребенок", True), ("ребята", True),     # o livro imprime "е"
    ("Чигорина", True), ("Алехину", True), ("Алёхину", True), ("Ласкера", True), ("т.д", True)])
def test_o_que_o_dicionario_conhece(lexico, palavra, conhece):
    assert lexico.conhece(palavra) is conhece
    assert not lx.falta_o_dicionario("ru")


def test_o_vocabulario_so_tem_cirilico_e_nao_se_repete():
    raizes = [entrada.partition("/")[0] for entrada in vr.entradas()]
    assert [r for r in raizes if not re.fullmatch(r"[а-яёА-ЯЁ.]+", r)] == []
    assert len(raizes) == len(set(raizes))


def _pagina(*linhas: str) -> list:
    """Os boxes das linhas; o espaço é um vão da largura de uma letra."""
    return [BoxEntry(c, 10 + 14 * k, 20 + 40 * n, 22 + 14 * k, 40 + 40 * n, 0.95, "linha")
            for n, linha in enumerate(linhas) for k, c in enumerate(linha) if c != " "]


def _mostradas(lexico, *linhas: str) -> list:
    boxes = _pagina(*linhas)
    return [d.palavra for d in vf.desconhecidas(boxes, lexico)]


def test_a_palavra_desconhecida_aparece_e_o_lance_nao(lexico):
    assert _mostradas(lexico, "белый ход партея") == ["партея"]
    assert _mostradas(lexico, "белый ход ed партия") == []


@pytest.mark.parametrize("hifen", "-–")
def test_as_metades_da_palavra_partida_no_fim_da_linha(lexico, hifen):
    assert _mostradas(lexico, f"белый пар{hifen}", "тия белый") == []
    assert _mostradas(lexico, f"белый пур{hifen}", "тия белый") != []


def test_a_composta_de_partes_conhecidas(lexico):
    assert _mostradas(lexico, "белый матч-реванш", "белый матч–реванш") == []


def test_o_conhece_do_encaixe():
    conhece = lp.com_as_metades({"партия", "матч", "реванш"}.__contains__, ["белый пар-", "тия, ход"])
    assert conhece("пар-") and conhece("тия,") and conhece("матч-реванш")
    assert conhece("пур-") is False and conhece("матч-риванш") is False
    assert lp.com_as_metades(lambda p: None, ["пар-", "тия"])("пар-") is None


def test_no_encaixe_so_a_palavra_desconhecida_vai_para_a_revisao():
    texto = "белый партея"
    boxes = _pagina(texto)
    comeco = boxes[0].x1 - round(il.MARGEM * 12)
    il.encaixar(Image.new("L", (300, 90), 255), boxes, [False] * len(boxes), [],
                lambda tira: _letras(texto, comeco), lambda linhas: {"белый"}.__contains__,
                (), RUSSO)
    duvidosos = [k for k, b in enumerate(boxes) if b.confidence == il.CONFIANCA_DUVIDOSA]
    assert len(duvidosos) == 1 and duvidosos[0] >= len("белый")
