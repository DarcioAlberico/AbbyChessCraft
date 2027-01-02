"""O russo como idioma do livro e o leitor de linha dele (R1 do `plans/plano-russo.md`)."""

from __future__ import annotations

import inspect
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from abbychess import idioma as idm
from abbychess import leitor_de_linha as ll
from abbychess import servidor_de_leitura as sl
from abbychess.leitor import LeitorDoLivro

RAIZ = Path(__file__).resolve().parent.parent
RUSSO = ("После этого хода черные не успевают, и белые выигрывают пешку на ферзевом фланге. "
         "Но если он не это имел в виду, то как из этого следует, что ход за ним? ")


def test_o_texto_russo_diz_o_idioma_e_os_outros_nao_mudam():
    assert idm.provavel(RUSSO * 2) == "ru"
    assert idm.provavel("the move of the black king is not for white and that was it " * 2) == "en"
    assert ("Русский", "ru") in idm.IDIOMAS and idm.NOMES["ru"] == "russo"


def test_so_o_russo_tem_modelo_proprio():
    assert ll.pasta_do_modelo("ru").name == "eslav-ppocrv5-mobile-rec"
    for _rotulo, codigo in idm.IDIOMAS:
        if codigo != "ru":
            assert ll.pasta_do_modelo(codigo) == ll.pasta_do_modelo()


@pytest.fixture
def abertos(monkeypatch):
    """As pastas abertas por `leitor_de_linha.carregar`, que devolve o nome da pasta."""
    pastas = []

    def carregar(pasta=None):
        pastas.append(pasta)
        return pasta.name
    monkeypatch.setattr(ll, "carregar", carregar)
    return pastas


def test_o_leitor_abre_o_do_russo_uma_vez_e_so_no_livro_russo(tmp_path, abertos):
    leitor = LeitorDoLivro(tmp_path)
    leitor.linha, leitor.linhas = "o de sempre", {}
    assert [leitor.linha_do_idioma(i) for i in ("pt", "en", "", None)] == ["o de sempre"] * 4
    assert abertos == []
    assert leitor.linha_do_idioma("ru") == leitor.linha_do_idioma("ru") == "eslav-ppocrv5-mobile-rec"
    assert len(abertos) == 1


def test_sem_os_modelos_globais_o_russo_nao_le_pela_linha(tmp_path, abertos):
    assert LeitorDoLivro(tmp_path).linha_do_idioma("ru") is None and abertos == []


def test_o_pedido_leva_o_idioma_a_leitura(monkeypatch):
    """O sexto argumento do pedido; o de cinco, de antes, lê com o modelo de sempre."""
    idiomas = []
    monkeypatch.setattr(sl, "ler_pagina", lambda *a, idioma, **k: idiomas.append(idioma))
    laco = SimpleNamespace(leitor=None)
    sl._Laco._operar(laco, "ler_pagina", (None, [], [], None, frozenset(), "ru"))
    sl._Laco._operar(laco, "ler_pagina", (None, [], [], None, frozenset()))
    assert idiomas == ["ru", ""]


def test_a_leitura_usa_o_leitor_do_idioma(monkeypatch):
    from abbychess import italico_pela_linha as il

    usados = []
    monkeypatch.setattr(il, "encaixar", lambda *a: usados.append(a[4]) or il.Encaixe())
    leitor = SimpleNamespace(linha_do_idioma=lambda i: SimpleNamespace(ler=f"lê {i}"))
    efeitos = SimpleNamespace(italicos=[], negritos=[])
    sl._ler_o_italico(None, [], efeitos, leitor, [], "ru")
    assert usados == ["lê ru"]


def test_quem_pede_a_leitura_passa_o_idioma_do_projeto():
    """A janela, o lote e a linha de comando: um que esquecesse leria o russo com o outro modelo."""
    from abbychess import lote, ponte_de_leitura
    from abbychess.operacoes import ocr_worker

    for modulo in (lote, ponte_de_leitura, ocr_worker):
        fonte = inspect.getsource(modulo)
        assert "dados.idioma" in fonte and "idioma=" in fonte, modulo.__name__


@pytest.mark.parametrize(("idioma", "falta", "avisa"), [
    ("ru", "o arquivo x", True), ("ru", "", False), ("pt", "o arquivo x", False)])
def test_o_modelo_do_russo_que_falta_vai_a_avisos(monkeypatch, idioma, falta, avisa):
    from abbychess.app import dialogos

    monkeypatch.setattr(ll, "falta", lambda pasta=None: falta)
    monkeypatch.setattr(dialogos.lexicos, "falta_o_dicionario", lambda idioma: bool(falta) and idioma == "ru")
    avisos = []
    janela = SimpleNamespace(projeto=SimpleNamespace(dados=SimpleNamespace(idioma=idioma)),
                             registrar_aviso=lambda *a: avisos.append(a[2]))
    dialogos.avisar_do_idioma(janela)
    assert len(avisos) == 2 * avisa                 # o leitor de linha e o dicionário
    assert all("--russo" in a and "russo" in a for a in avisos)


def test_a_fonte_do_russo_esta_presa_num_commit():
    sys.path.insert(0, str(RAIZ / "ferramentas"))
    try:
        import instalar_modelos as im
    finally:
        sys.path.pop(0)
    assert im.FONTE_DO_RUSSO.startswith("https://huggingface.co/PaddlePaddle/")
    assert len(im.FONTE_DO_RUSSO.rstrip("/").rsplit("/", 1)[1]) == 40
    assert set(im.SHA_DO_RUSSO) == set(im.SHA_DA_LINHA)
