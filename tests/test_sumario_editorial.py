"""O sumário da edição no PDF e no HTML (CA-ED10): os marcadores levam à folha e à altura do
título, nos dois motores, e os links da lista do HTML acham o título."""
import re

import fitz
import pytest

from abbychess import exportador_editorial as ee
from abbychess import sumario_editorial as se
from abbychess.app.extras_editorial import AreaForaDaTela, Impressao
from abbychess.layout_editorial import LayoutEditorial
from abbychess.modelo_editorial import ElementoEditorial, novo_documento


def _titulo(texto, nivel, **mais):
    return ElementoEditorial("heading", propriedades={"text": texto, "nivel": nivel}, **mais)


def _livro():
    """Três capítulos; o segundo passa de uma folha e tem uma seção no fim dela."""
    doc = novo_documento("Meu livro")
    prosa = "A torre fica atrás do peão passado. " * 12
    doc.acrescentar([_titulo("Um & dois", 1), ElementoEditorial("paragraph", propriedades={"text": prosa}),
                     ElementoEditorial("page_break"), _titulo("Torres", 1)]
                    + [ElementoEditorial("paragraph", propriedades={"text": prosa}) for _ in range(14)]
                    + [_titulo("A ponte\nde Lucena", 2), ElementoEditorial("page_break"),
                       _titulo("   ", 1), _titulo("Damas", 1)])
    return doc


def _pela_janela(doc, caminho, titulo="Livro"):
    Impressao(AreaForaDaTela(doc, {})).gravar_pdf(str(caminho), titulo=titulo)


def _sem_interface(doc, caminho, titulo="Livro"):
    ee.exportar_pdf(doc, caminho, titulo=titulo)


@pytest.mark.parametrize("gravar", [_pela_janela, _sem_interface])
@pytest.mark.parametrize("orientacao", ["retrato", "paisagem"])
def test_os_marcadores_do_pdf_levam_ao_titulo(qtbot, tmp_path, gravar, orientacao):
    doc = _livro()
    doc.folha = LayoutEditorial(orientacao=orientacao, margem_superior=3.0)
    gravar(doc, tmp_path / "a.pdf")
    with fitz.open(tmp_path / "a.pdf") as pdf:
        marcas = pdf.get_toc(simple=False)
        assert [m[:2] for m in marcas] == [[1, "Um & dois"], [1, "Torres"], [2, "A ponte de Lucena"],
                                           [1, "Damas"]]
        assert marcas[2][2] > marcas[1][2]              # a seção caiu noutra folha
        for _nivel, texto, folha, destino in marcas:
            onde = pdf[folha - 1].search_for(texto.split()[-1])
            assert min(abs(r.y0 - destino["to"].y) for r in onde) < 25, texto
        assert pdf.metadata["title"] == "Livro"
        assert pdf.pagemode == "UseOutlines"


@pytest.mark.parametrize("gravar", [_pela_janela, _sem_interface])
def test_sem_titulos_o_pdf_sai_sem_marcadores(qtbot, tmp_path, gravar):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": "só prosa"}))
    gravar(doc, tmp_path / "a.pdf")
    with fitz.open(tmp_path / "a.pdf") as pdf:
        assert pdf.get_toc() == [] and pdf.page_count == 1


def test_o_pdf_de_uma_pagina_so_marca_os_titulos_dela(qtbot, tmp_path):
    area = AreaForaDaTela(_livro(), {})
    area.pagina_atual = 2
    Impressao(area).gravar_pdf(str(tmp_path / "a.pdf"), livro=False)
    with fitz.open(tmp_path / "a.pdf") as pdf:
        assert pdf.get_toc() == [[1, "Damas", 1]]


@pytest.mark.parametrize("niveis, fundos", [
    ([1, 2, 3, 2, 1], [1, 2, 3, 2, 1]),
    ([2, 1, 3, 3, 2], [1, 1, 2, 2, 2]),          # começa na seção, e pula do 1 ao 3
    ([3, 2, 1], [1, 1, 1]),
    ([], [])])
def test_a_arvore_do_pdf_comeca_em_um_e_nao_pula(niveis, fundos):
    assert se.profundidades(niveis) == fundos


def test_os_links_do_sumario_do_html_acham_os_titulos():
    saida = ee.exportar_html(_livro(), titulo="Livro")
    sumario = re.search(r"<nav class='sumario'.*?</nav>", saida, re.S).group()
    links = re.findall(r'<a href="#([^"]+)">([^<]+)</a>', sumario)
    assert [texto for _alvo, texto in links] == ["Um &amp; dois", "Torres", "A ponte de Lucena", "Damas"]
    for alvo, _texto in links:
        assert saida.count(f" id='{alvo}'") == 1
    assert 'Torres</a><ol><li><a href="#' in sumario     # a seção dentro do capítulo
    assert "aria-label='Contents'" in ee.exportar_html(_livro(), titulo="L", idioma="en")


def test_o_html_de_um_titulo_so_nao_leva_sumario():
    doc = novo_documento("p")
    doc.inserir(_titulo("Único", 1))
    assert "class='sumario'" not in ee.exportar_html(doc, titulo="L")
