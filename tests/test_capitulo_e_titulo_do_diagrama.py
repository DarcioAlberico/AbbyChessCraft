"""As funções capítulo e título do diagrama (Fase 1): o capítulo abre capítulo e faz o título
descer a seção; o título do diagrama ("Diagrama 36", "Exercício 1") fica ligado ao diagrama
como a legenda e não entra no texto que segue o diagrama."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from core.box_model import BoxEntry
from core.pagina import PaginaExtraida

from abbychess import exportador_editorial as ee
from abbychess import lances as lc
from abbychess import montagem as mo
from abbychess import snip
from abbychess import texto as tx
from abbychess import zonas as zn
from abbychess.app import editor_rico as er
from abbychess.importador_editorial import importar_paginas
from abbychess.leitor import FONTE_MANUAL


def _linha(texto: str, y: int, x: int = 40):
    boxes, cursor = [], x
    for char in texto:
        if char != " ":
            boxes.append(BoxEntry(char, cursor, y, cursor + 10, y + 20, 1.0, FONTE_MANUAL))
        cursor += 14
    return boxes


def _paragrafos(linhas, zonas):
    entries = [b for texto, y in linhas for b in _linha(texto, y)]
    pagina = tx.pagina_avulsa(entries, zonas=zonas)
    entries, estrutura = mo.Estrutura.da_pagina(pagina)
    extraida = mo.pagina_extraida(0, entries, estrutura=estrutura)
    return extraida, [b for b in extraida.blocos if isinstance(b, mo.ParagrafoExportado)]


# ----------------------------------------------------------------------
# O modelo
# ----------------------------------------------------------------------

def test_as_funcoes_novas_sao_de_texto_e_tem_nome():
    for funcao in ("capitulo", "titulo_do_diagrama"):
        assert funcao in zn.FUNCOES
        assert zn.TIPO_DA_FUNCAO[funcao] == zn.TEXTO
        assert zn.NOMES_DAS_FUNCOES[funcao]


def test_o_titulo_do_diagrama_guarda_a_ligacao_e_ela_persiste():
    zona = zn.Zona(zn.TEXTO, 100, 420, 300, 450, id="z0", funcao="titulo_do_diagrama",
                   diagrama_id="d3")
    assert zona.diagrama_id == "d3"
    assert zn.Zona.de_dict(zona.como_dict()) == zona
    # O capítulo não é de diagrama: a ligação cai.
    assert zn.Zona(zn.TEXTO, 0, 0, 50, 50, funcao="capitulo", diagrama_id="d3").diagrama_id is None


def test_trocar_entre_legenda_e_titulo_do_diagrama_mantem_a_ligacao():
    zonas = [zn.Zona(zn.TEXTO, 100, 420, 300, 450, funcao="legenda", diagrama_id="d1")]
    zn.trocar_funcao(zonas, 0, "titulo_do_diagrama")
    assert (zonas[0].funcao, zonas[0].diagrama_id) == ("titulo_do_diagrama", "d1")
    zn.trocar_funcao(zonas, 0, "capitulo")
    assert (zonas[0].funcao, zonas[0].diagrama_id) == ("capitulo", None)


def test_o_titulo_do_diagrama_e_ligado_ao_diagrama_mais_perto():
    zonas = [zn.Zona(zn.TEXTO, 100, 60, 300, 90, id="z0", funcao="titulo_do_diagrama"),
             zn.Zona(zn.TEXTO, 500, 420, 700, 450, id="z1", funcao="legenda")]
    diagramas = [SimpleNamespace(id="d0", caixa=(100, 100, 300, 400)),
                 SimpleNamespace(id="d1", caixa=(500, 100, 700, 400))]
    ligadas = zn.vincular_legendas(zonas, diagramas)
    assert [z.diagrama_id for z in ligadas] == ["d0", "d1"]


def test_o_snip_sobre_um_titulo_do_diagrama_herda_a_funcao_e_a_ligacao():
    entries = [BoxEntry(c, 100 + 22 * k, 100, 120 + 22 * k, 130, 0.9, "net")
               for k, c in enumerate("Diagrama36")]
    zonas = [zn.Zona(zn.TEXTO, 50, 50, 950, 200, id="z0", funcao="titulo_do_diagrama",
                     diagrama_id="d0", automatica=True)]
    numeros = tx.numeros_das_areas(tx.pagina_avulsa(entries, [], zonas))
    novas = snip.aplicar(zonas, [(60, 90, 400, 180)], entries, 1000, 1200, numeros)
    assert [(z.funcao, z.diagrama_id) for z in novas] == [("titulo_do_diagrama", "d0")]


# ----------------------------------------------------------------------
# Lances: o texto que segue o diagrama
# ----------------------------------------------------------------------

def test_o_titulo_do_diagrama_fica_fora_do_texto_e_o_capitulo_o_encerra():
    assert "titulo_do_diagrama" in lc.FORA_DO_TEXTO
    assert "capitulo" in lc.FIM_DO_TEXTO and "titulo" in lc.FIM_DO_TEXTO


# ----------------------------------------------------------------------
# A exportação: o nível dos títulos
# ----------------------------------------------------------------------

LINHAS = [("Capitulo 3", 20), ("A abertura", 100), ("O corpo do texto.", 200),
          ("Diagrama 36", 300)]
ZONAS = [zn.Zona(zn.TEXTO, 0, 10, 1000, 50, funcao="capitulo"),
         zn.Zona(zn.TEXTO, 0, 90, 1000, 130, funcao="titulo"),
         zn.Zona(zn.TEXTO, 0, 190, 1000, 230),
         zn.Zona(zn.TEXTO, 0, 290, 1000, 330, funcao="titulo_do_diagrama")]


def test_o_capitulo_sai_como_titulo_de_nivel_1_e_guarda_a_funcao():
    _, (capitulo, titulo, corpo, rotulo) = _paragrafos(LINHAS, ZONAS)
    assert (capitulo.texto, capitulo.titulo, capitulo.nivel) == ("Capitulo 3", True, 1)
    assert [p.funcao for p in (capitulo, titulo, corpo, rotulo)] == [
        "capitulo", "titulo", "texto", "titulo_do_diagrama"]
    assert not corpo.titulo and not rotulo.titulo


def test_com_capitulo_no_livro_o_titulo_desce_a_secao():
    extraida, (capitulo, titulo, _corpo, _rotulo) = _paragrafos(LINHAS, ZONAS)
    assert titulo.nivel == 1                       # a página sozinha ainda não sabe
    mo.niveis_dos_titulos([extraida])
    assert (capitulo.nivel, titulo.titulo, titulo.nivel) == (1, True, 2)


def test_o_capitulo_de_outra_pagina_tambem_faz_o_titulo_descer():
    com_capitulo, _ = _paragrafos(LINHAS[:1], ZONAS[:1])
    so_titulo, (titulo,) = _paragrafos([("A abertura", 100)], [ZONAS[1]])
    mo.niveis_dos_titulos([com_capitulo, so_titulo])
    assert titulo.nivel == 2


def test_sem_capitulo_no_livro_o_titulo_continua_no_nivel_1():
    extraida, (titulo, _corpo) = _paragrafos(LINHAS[1:3], ZONAS[1:3])
    mo.niveis_dos_titulos([extraida, PaginaExtraida(1, [])])
    assert (titulo.titulo, titulo.nivel) == (True, 1)


COM_SUBTITULO = [zn.Zona(zn.TEXTO, 0, 10, 1000, 50, funcao="capitulo"),
                 zn.Zona(zn.TEXTO, 0, 90, 1000, 130, funcao="titulo"),
                 zn.Zona(zn.TEXTO, 0, 190, 1000, 230, funcao="subtitulo")]


@pytest.mark.parametrize("de, niveis", [(0, [1, 2, 3]), (1, [1, 2])])
def test_o_subtitulo_fica_um_nivel_abaixo_do_titulo(de, niveis):
    """Com capítulo no livro (1, 2, 3) e sem (1, 2)."""
    extraida, paragrafos = _paragrafos(LINHAS[de:3], COM_SUBTITULO[de:])
    mo.niveis_dos_titulos([extraida])
    assert [(p.titulo, p.nivel) for p in paragrafos] == [(True, n) for n in niveis]
    documento = importar_paginas("p", [extraida])
    titulos = [e for e in documento.elements if e.tipo == "heading"]
    assert [er.estilo_do_elemento(e) for e in titulos] == [f"Título {n}" for n in niveis]
    assert {e.estilo for e in titulos} <= set(documento.styles)
    assert f"<h{niveis[-1]}" in "".join(ee._html_estrutura(e, "", e.texto, "") for e in titulos)


# ----------------------------------------------------------------------
# A classificação automática (Fase 2)
# ----------------------------------------------------------------------

def _boxes_de(texto, x, y, altura=10, passo=8):
    return [BoxEntry(c, x + i * passo, y, x + i * passo + 6, y + altura)
            for i, c in enumerate(texto) if c != " "]


def _embaixo_do_diagrama(*linhas, tabuleiros=((20, 100, 700, 400),)):
    """As áreas de texto automáticas, de cima para baixo, com as `linhas` logo embaixo do
    diagrama, 30 px uma da outra."""
    boxes = [b for k, texto in enumerate(linhas) for b in _boxes_de(texto, 20, 410 + 30 * k)]
    zonas = zn.automaticas(boxes, list(tabuleiros), 2000, 1000, escala=10)
    return sorted((z for z in zonas if z.tipo == zn.TEXTO), key=lambda z: z.y1)


def test_so_o_rotulo_perto_do_diagrama_e_o_titulo_do_diagrama():
    for texto in ("Diagrama 36", "Exercício 1", "Exercicio 12.", "Teste 2", "Diag. 5",
                  "Diagram No. 7", "Dia9rama 5."):
        assert [z.funcao for z in _embaixo_do_diagrama(texto)] == ["titulo_do_diagrama"], texto


def test_o_rotulo_com_mais_texto_e_o_lado_a_jogar_continuam_legenda():
    for texto in ("Diagrama 6. Jogam as brancas.", "Jogam as pretas", "White to play"):
        assert [z.funcao for z in _embaixo_do_diagrama(texto)] == ["legenda"], texto


def test_o_rotulo_longe_de_diagrama_e_texto():
    zonas = zn.automaticas(_boxes_de("Diagrama 36", 20, 300), [], 2000, 1000, escala=10)
    assert [z.funcao for z in zonas] == ["texto"]


def test_a_linha_embaixo_do_titulo_do_diagrama_e_a_legenda_e_as_duas_vao_ao_diagrama():
    zonas = _embaixo_do_diagrama("Diagrama 36", "Gormon-Silman")
    assert [z.funcao for z in zonas] == ["titulo_do_diagrama", "legenda"]
    ligadas = zn.vincular_legendas(zonas, [SimpleNamespace(id="d0", caixa=(20, 100, 700, 400))])
    assert [z.diagrama_id for z in ligadas] == ["d0", "d0"]


def test_o_f5_reclassifica_o_titulo_do_diagrama_que_virou_legenda():
    """O título do diagrama automático é da classificação local: o texto lido de novo o
    decide outra vez."""
    diagrama = zn.Zona(zn.DIAGRAMA, 20, 100, 700, 400, id="z0", automatica=True)
    rotulo = zn.Zona(zn.TEXTO, 16, 406, 400, 424, id="z1", funcao="titulo_do_diagrama",
                     automatica=True)
    lidos = _boxes_de("Diagrama 6. Jogam as brancas.", 20, 410)
    novas = zn.reclassificar_automaticas([diagrama, rotulo], lidos, 2000, 1000)
    assert [z.funcao for z in novas] == ["diagrama", "legenda"]


def test_a_medida_le_as_funcoes_novas_como_o_gabarito_as_rotula():
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ferramentas"))
    import medir

    assert medir.FUNCAO_NO_GABARITO == {"capitulo": "titulo", "subtitulo": "titulo",
                                          "titulo_do_diagrama": "legenda"}
    assert set(medir.FUNCAO_NO_GABARITO.values()) <= set(medir.FUNCOES_MEDIDAS)
