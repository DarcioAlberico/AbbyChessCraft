"""O livro russo que imprime a letra da peça ("Крe8") no lugar da figurina (R7 do
`plans/plano-russo.md`): a leitura pela linha, os lances, a busca, a edição e as legendas."""

from __future__ import annotations

import pytest

from abbychess import busca, captura, contexto, diagramas
from abbychess import figurinas_da_edicao as fe
from abbychess import italico_pela_linha as il
from abbychess import lances as lc
from abbychess import lances_com_letra as ll
from abbychess import textos_das_areas as ta
from abbychess import tokens as tk
from abbychess.modelo import PECAS, letras_das_pecas
from tests.linha_russa import _boxes, _ler, _letras, _texto


@pytest.mark.parametrize("lida, certa", [
    ("Kpa7", "Крa7"), ("Φc7+", "Фc7+"), ("Jf7-d7", "Лf7-d7"), ("Ла5хеб", "Лa5xe6"),
    ("Фс8-еб", "Фc8-e6"), ("5.Cе4", "5.Сe4"), ("c8Φ+", "c8Ф+"), ("h×g3", "hxg3"), ("Крд3,", "Крg3,"),
    ("K:е5", "К:e5"), ("(Сc1", "(Сc1"), ("Крf8-", "Крf8-")])
def test_cada_letra_do_lance_no_alfabeto_dela(lida, certa):
    assert ll.acertar(lida) == certa and len(certa) == len(lida)
    assert ll.acertar(certa) == certa


@pytest.mark.parametrize("palavra", ["Ссз", "Саб", "a6", "C60", "Каб", "слон", "1972", "0-0", "Кр", "e5"])
def test_o_que_nao_e_lance_com_letra(palavra):
    assert ll.acertar(palavra) is None


def test_a_pagina_de_figurinas_nao_e_de_letras():
    letras = ["Kpa7", "Φc7", "Cd4"]
    assert ll.e_de_letras(["□pa7", "□c7", "Cd4"], letras)
    assert ll.e_de_letras(["♔a7", "□c7", "Cd4"], letras)            # uma figurina falsa
    assert not ll.e_de_letras(["♔a7", "♕c7", "□d4"], letras)
    assert not ll.e_de_letras(["□a7"], ["Kpa7"])                     # um lance só não diz


def test_a_linha_da_o_lance_com_letra():
    assert _texto(_ler("1. □pd8 2. □c7+ cd4", "1. Kpd8 2. Φc7+ Cd4")) == "1.Крd82.Фc7+Сd4"


def test_a_figurina_falsa_da_pagina_de_letras_sai():
    assert _texto(_ler("□pd8 ♔c7 cd4 Kpe5", "Kpd8 Φc7 Cd4 Kpe5")) == "Крd8Фc7Сd4Крe5"


def test_no_livro_de_figurinas_o_lance_sem_leitura_fica_sem_leitura():
    lida = _texto(_ler("♔d8 ♕c7 □d4 ♘e5", "Kd8 Φc7 Cd4 Ke5"))
    assert lida == "♔d8♕c7□d4♘e5"


def test_a_casa_que_a_linha_leu_como_letras_e_da_rede():
    assert _texto(_ler("nemka a6;", "пешка аб;")) == "пешкаa6;"
    assert _texto(_ler("g2-nemka", "g2-пешка")) == "g2-пешка"


def test_os_pontos_sem_numero_e_a_casa_grudada():
    assert ll.acertar("...Кф6") == "...Кf6" and ll.acertar("..Фа5+:") == "..Фa5+:"
    assert _texto(_ler("□pd8 □c7 c□o□□4, 6", "Kpd8 Φc7 слонаf4, 6")) == "Крd8Фc7c□o□□4,6"
    assert ll.e_casa("f4,") and ll.e_casa("h8-f8") and not ll.e_casa("f4слон")


def test_as_reticencias_antes_do_lance_ficam_inteiras():
    ponto, letra = _boxes(".")[0], _boxes("□")[0]
    conta = il._pontos_que_a_linha_perdeu
    assert conta([ponto, letra], _letras("Л"), ponto) == 1
    assert conta([ponto, letra], _letras("Л"), letra) == 0          # o ponto é um pedaço da letra
    assert conta([ponto, ponto], _letras("Л"), ponto) == conta([ponto], _letras("."), ponto) == 0


def test_o_de_italico_e_g_ou_d_pela_rede():
    assert _texto(_ler("cd2 □pg3 □c7", "Сд2 Kpд3 Φc7")) == "Сd2Крg3Фc7"


def test_o_lance_do_usuario_fica():
    assert _texto(_ler("Kpd8 □c7 cd4", "Kpd8 Φc7 Cd4", fora=range(4))) == "Kpd8Фc7Сd4"


def test_o_lance_que_a_linha_nao_deu_fica_com_a_letra_russa():
    assert ll.da_rede("□pd8") == "Крd8" and ll.da_rede("cc3") == "Сc3" and ll.da_rede("c3") is None
    assert ll.da_rede("12.Kpe5+") == "12.Крe5+"


@pytest.mark.parametrize("token, san, peca", [
    ("Крe2", "Ke2", "K"), ("Кe2", "Ne2", "N"), ("Ф:d5+", "Qxd5", "Q"), ("12.Лad1", "Rad1", "R"),
    ("Сb5", "Bb5", "B"), ("e8=Ф", "e8=Q", "")])
def test_o_token_com_letras_russas(token, san, peca):
    lido = tk.classificar_token(token, "ru")
    assert (lido.classe, lido.san, lido.peca) == (tk.LANCE, san, peca)


def test_as_letras_russas_e_as_dos_outros():
    assert letras_das_pecas("ru") == PECAS["ru"] and letras_das_pecas("RDTBC") == "RDTBC"
    assert [x.san for x in lc.primeira_linha("1.e4 e5 2.Кf3 Кc6 3.Сb5 Кf6 4.0-0 К:e4", "ru")] == [
        "e4", "e5", "Nf3", "Nc6", "Bb5", "Nf6", "O-O", "Nxe4"]
    assert tk.normalizar("♔e2 ♘f3", tk.SEMANTICA, "ru") == "Крe2 Кf3"


def _acha(texto: str, no: str, **opcoes) -> list:
    regra, _dica = busca.compilar(busca.Opcoes(texto, idioma="ru", maiusculas=True, **opcoes))
    return [m[0] for m in regra.finditer(no)]


def test_a_busca_distingue_o_rei_do_cavalo():
    livro = "Крe2 Кe2 ♔e2 ♘e2 К:e5 Кроме"
    assert _acha("Крe2", livro, figurina_letra=True) == ["Крe2", "♔e2"]
    assert _acha("Кe2", livro, figurina_letra=True) == ["Кe2", "♘e2"]
    assert _acha("Кроме", livro, figurina_letra=True) == ["Кроме"]
    assert _acha(r"\L", livro, regex=True) == ["Крe2", "Кe2", "♔e2", "♘e2", "К:e5"]


def test_o_lance_digitado_vira_figurina():
    assert fe.figurinas("12.Крe2,", "ru") == "12.♔e2," and fe.figurinas("К:e5", "ru") == "♘:e5"
    assert fe.figurinas("e8=Ф+", "ru") == "e8=Ф+" and fe.figurinas("Фe8", "ru") == "♕e8"


def test_o_lance_russo_nao_e_palavra_estranha_nem_titulo():
    assert contexto._e_lance("Крe2") and contexto._e_lance("К:e5") and not contexto._e_lance("Кроме")
    assert ta.parece_lances("Крe2Фd4") and not ta.pode_ser_titulo("Крe2+Фd4")
    assert captura.corrigida("КрXf2") == "Крxf2"


def test_a_legenda_com_lance_russo_diz_a_vez():
    assert diagramas._e_lance_de_algum_livro("23...Крh8")
