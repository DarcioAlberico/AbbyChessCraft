"""O subtítulo: a função de área entre o título e o texto, dada no Snip (S, ou o menu do botão)
ou no modo Áreas: o tipo e o nível dele nas saídas. O Snip está em `test_capitulo_na_tela.py`,
e o nível pelas áreas, em `test_capitulo_e_titulo_do_diagrama.py`."""

from __future__ import annotations

import re

import docx
import pytest
from core.pagina import PaginaExtraida, Paragrafo

from abbychess import epub, previa, snip
from abbychess import lances as lc
from abbychess import zonas as zn
from abbychess.exportar import exportar_docx


def test_o_subtitulo_e_de_texto_e_encerra_o_texto_do_diagrama():
    assert zn.TIPO_DA_FUNCAO["subtitulo"] == zn.TEXTO
    assert "subtitulo" in snip.FUNCOES_DO_SNIP and "subtitulo" in lc.FIM_DO_TEXTO
    zona = zn.Zona(zn.TEXTO, 0, 190, 1000, 230, funcao="subtitulo")
    assert zn.Zona.de_dict(zona.como_dict()) == zona


def test_o_nivel_3_sai_no_docx_e_na_previa(tmp_path):
    blocos = [Paragrafo(t, titulo=True, nivel=n) for t, n in (("Um", 1), ("Dois", 2), ("Três", 3))]
    destino = tmp_path / "livro.docx"
    exportar_docx([PaginaExtraida(0, blocos)], destino, titulo="Livro", idioma="pt-BR")
    estilos = {p.text: p.style.name for p in docx.Document(str(destino)).paragraphs if p.text}
    assert (estilos["Um"], estilos["Dois"], estilos["Três"]) == (
        "Heading 1", "Heading 2", "Heading 3")
    assert previa._html_do_paragrafo(blocos[2], False, False) == "<h4>Três</h4>"


@pytest.mark.parametrize("niveis, esperado", [
    ([1, 2, 2, 1], "<li>0<ol><li>1</li><li>2</li></ol></li><li>3</li>"),
    ([2, 1, 2], "<li>0</li><li>1<ol><li>2</li></ol></li>"),
    ([1, 2, 3, 3, 2, 1],
     "<li>0<ol><li>1<ol><li>2</li><li>3</li></ol></li><li>4</li></ol></li><li>5</li>"),
    ([1, 3, 2], "<li>0<ol><li>1</li><li>2</li></ol></li>"),
    ([3, 2, 1], "<li>0</li><li>1</li><li>2</li>"),
    ([], "")])
def test_o_sumario_do_epub_aninha_os_tres_niveis(niveis, esperado):
    lista = epub.lista_do_sumario([("a", n, "t", str(k)) for k, n in enumerate(niveis)])
    assert re.sub(r"</?a[^>]*>", "", lista) == esperado
