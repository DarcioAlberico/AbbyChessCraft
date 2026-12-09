"""A área de tabela (§4.2): as réguas apagadas, a grade dos glifos e o bloco do Documento."""

from __future__ import annotations

import numpy as np
from core.box_model import BoxEntry
from PIL import Image

from abbychess import tabelas as tb
from abbychess import texto as tx
from abbychess import zonas as zn
from abbychess.modelo import Decisoes

#: O começo de cada coluna da tabela dos testes, em px.
COLUNAS = (10, 300, 600)


def _palavra(texto: str, x: int, y: int) -> list:
    """Um glifo por caractere, 20 px cada e 2 de vão; 16 px de vão nos espaços."""
    entries = []
    for c in texto:
        if c == " ":
            x += 14
            continue
        entries.append(BoxEntry(c, x, y, x + 20, y + 30, 0.9, "net"))
        x += 22
    return entries


def _fila(*celulas: str, y: int) -> list:
    return [e for texto, x in zip(celulas, COLUNAS) for e in _palavra(texto, x, y)]


def _texto(entries, grade) -> list:
    return [[" ".join("".join(entries[i].char for i in p) for p in celula) for celula in linha]
            for linha in grade]


def test_a_grade_le_linha_a_linha_e_coluna_a_coluna():
    entries = (_fila("1916", "Primera", "Circulo", y=100)
               + _fila("1917", "Mayor", "Club Argentino", y=150)
               + _fila("1918", "", "Paris", y=200))
    assert _texto(entries, tb.grade(entries)) == [["1916", "Primera", "Circulo"],
                                                  ["1917", "Mayor", "Club Argentino"],
                                                  ["1918", "", "Paris"]]


def test_o_glifo_pequeno_entra_na_linha_que_ele_cobre():
    """O "º" e a chamada de nota ficam no alto da linha: não abrem outra."""
    entries = _fila("1916", "Primera", "2", y=100) + _fila("1917", "Mayor", "1", y=150)
    entries.append(BoxEntry("o", 622, 98, 632, 112, 0.9, "net"))    # o º do "2"
    assert _texto(entries, tb.grade(entries)) == [["1916", "Primera", "2o"],
                                                  ["1917", "Mayor", "1"]]


def test_o_corte_da_coluna_fica_onde_ninguem_passa():
    """Uma linha que passa do vão das outras (a "Federación Argentina") não leva a última
    letra para a coluna seguinte."""
    def fila(segunda: str, y: int) -> list:
        return _palavra("1916", 10, y) + _palavra(segunda, 300, y) + _palavra("2", 800, y)

    longa = fila("Federacion Argentina", 400)          # vai até x = 730
    entries = [e for k in range(6) for e in fila("Circulo", 100 + 50 * k)] + longa
    cortes = tb._cortes_das_colunas(entries, tb._linhas(entries, 30), 30)
    grade = tb.grade(entries)
    assert len(cortes) == 2 and cortes[1] > max(e.x2 for e in longa if e.char == "a")
    assert _texto(entries, grade)[-1] == ["1916", "Federacion Argentina", "2"]


def _pagina_com_tabela(decisoes: Decisoes = Decisoes()):
    entries = (_palavra("Antes da tabela.", 10, 10)
               + _fila("1916", "Primera", "Circulo", y=100)
               + _fila("1917", "Mayor", "Club Argentino", y=150)
               + _palavra("Depois.", 10, 300))
    zonas = [zn.Zona(zn.TEXTO, 0, 0, 1000, 60, id="z0"),
             zn.Zona(zn.TEXTO, 0, 80, 1000, 200, id="z1", funcao="tabela"),
             zn.Zona(zn.TEXTO, 0, 280, 1000, 340, id="z2")]
    pagina = tx.pagina_avulsa(entries, zonas=zonas)
    pagina.decisoes = decisoes
    return pagina


def test_a_tabela_e_um_bloco_no_lugar_dela_com_as_colunas():
    doc = tx.montar(_pagina_com_tabela())
    assert [b.funcao for b in doc.blocos] == ["texto", "tabela", "texto"]
    assert [tx.texto_do_bloco(doc, b) for b in doc.blocos] == [
        "Antes da tabela.", "1916\tPrimera\tCirculo\n1917\tMayor\tClub Argentino", "Depois."]
    assert doc.blocos[1].zona_id == "z1"
    assert doc.blocos[1].linhas[1].celulas == (0, 1, 2, 2)


def test_as_decisoes_valem_dentro_da_tabela():
    """A junção do usuário junta duas palavras da mesma célula ("Club" e "Argentino")."""
    pagina = _pagina_com_tabela()
    doc = tx.montar(pagina)
    club, argentino = doc.blocos[1].linhas[1].palavras[2:4]
    pagina.decisoes = Decisoes(juncoes=frozenset({(club.gids[-1], argentino.gids[0])}))
    doc = tx.montar(pagina)
    assert tx.texto_do_bloco(doc, doc.blocos[1]).split("\n")[1] == "1917\tMayor\tClubArgentino"


def test_a_coluna_vazia_no_comeco_da_linha_leva_a_tabulacao():
    linha = tx.Linha((tx.Palavra((1,)), tx.Palavra((2,))), (1, 2))
    assert tx.texto_da_linha(linha, {1: "a", 2: "b"}, lambda c: c) == "\ta\tb"


def test_a_tabela_gravada_como_imagem_volta_como_texto():
    zona = zn.Zona.de_dict({"id": "z3", "tipo": "imagem", "funcao": "tabela",
                            "caixa": [0, 0, 100, 100]})
    assert (zona.tipo, zona.funcao) == (zn.TEXTO, "tabela")


def test_apagar_reguas_tira_a_grade_e_deixa_as_letras():
    matriz = np.full((400, 600), 255, np.uint8)
    matriz[50:53, 20:580] = 0                   # régua deitada
    matriz[350:353, 20:580] = 0
    matriz[50:353, 20:23] = 0                   # réguas de pé
    matriz[50:353, 300:303] = 0
    matriz[100:130, 60:80] = 0                  # uma "letra"
    imagem = Image.fromarray(matriz)
    limpa = np.asarray(tb.apagar_reguas(imagem, [(0, 0, 600, 400)]))
    assert (limpa[50:53, 100:280] == 255).all() and (limpa[100:300, 300:303] == 255).all()
    assert (limpa[100:130, 60:80] == 0).all()
    assert tb.apagar_reguas(imagem, []) is imagem


def test_a_exportacao_leva_a_tabela_no_lugar_dela(tmp_path):
    from core.pagina import Paragrafo, Tabela
    from docx import Document

    from abbychess import epub, escritor_docx
    from abbychess import exportar as ex
    from abbychess import montagem as mo

    entries, estrutura = mo.Estrutura.da_pagina(_pagina_com_tabela())
    pagina = mo.pagina_extraida(0, entries, estrutura=estrutura)
    assert [isinstance(b, Tabela) for b in pagina.blocos] == [False, True, False]
    assert all(isinstance(b, Paragrafo) for b in pagina.blocos[::2])
    assert pagina.blocos[1].linhas == [["1916", "Primera", "Circulo"],
                                       ["1917", "Mayor", "Club Argentino"]]
    assert "Primera" not in pagina.blocos[0].texto + pagina.blocos[2].texto
    assert ex.texto_do_livro([pagina]) == (
        "Antes da tabela.\n\n1916\tPrimera\tCirculo\n1917\tMayor\tClub Argentino\n\nDepois.\n")
    assert "<tr><td>1917</td><td>Mayor</td><td>Club Argentino</td></tr>" in \
        epub.xhtml_da_tabela(pagina.blocos[1])
    caminho = tmp_path / "livro.docx"
    escritor_docx.escrever([pagina], caminho, epub.Metadados(titulo="Livro", idioma="pt-BR"))
    [tabela] = Document(str(caminho)).tables
    assert [[c.text for c in fila.cells] for fila in tabela.rows] == pagina.blocos[1].linhas
