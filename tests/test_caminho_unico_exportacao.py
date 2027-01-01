"""Um caminho só na exportação (Dec-ED6): o DOCX, o EPUB, o TXT e a prévia saem da árvore
editorial. Sem `edicao/documento-editorial.json`, a leitura corrente é importada em memória;
com ele, a exportação sai dele, e o que foi editado no modo de edição chega ao arquivo.

A árvore importada da leitura tem de reproduzir as mesmas formas normalizadas do golden
(CA-12.1) que as páginas do OCR: é a prova de que o livro sem edição não muda. Os estilos
do editor (Nota, Cabeçalho...) são a única diferença da edição gravada, e ficam fora da conta."""

from __future__ import annotations

import pytest
from PIL import Image

from abbychess import epub
from abbychess import escritor_docx as ed
from abbychess import exportador_editorial as ee
from abbychess import exportar as ex
from abbychess import previa as pv
from abbychess.importador_editorial import importar_paginas
from abbychess.modelo import RECONHECIDA
from abbychess.modelo_editorial import abrir, salvar
from abbychess.projeto import ProjetoDeLivro

from tests.formas_do_golden import (_extraida, _pagina, forma_do_docx, forma_do_epub,
                                    forma_do_txt)


@pytest.fixture(autouse=True)
def _data_fixa(monkeypatch):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1700000000")


def _formas(tmp_path, opcoes: ex.Opcoes, paginas) -> dict:
    docx, livro, txt = tmp_path / "a.docx", tmp_path / "a.epub", tmp_path / "a.txt"
    metadados = epub.Metadados("Golden", autores=("A. Autor",), data="2026")
    ed.escrever(paginas, docx, metadados, quebras=opcoes.manter_quebras,
                realce=opcoes.realcar_duvidosos, analise=opcoes.links_de_analise)
    epub.escrever(paginas, livro, metadados, quebras=opcoes.manter_quebras,
                  analise=opcoes.links_de_analise)
    txt.write_text(ex.texto_do_livro(paginas, marcas_de_pagina=opcoes.marcas_de_pagina),
                   encoding="utf-8")
    previa = pv.html_do_livro(paginas, [], "Golden", quebras=opcoes.manter_quebras,
                              realce=opcoes.realcar_duvidosos, analise=opcoes.links_de_analise)
    return {"docx": forma_do_docx(docx), "epub": forma_do_epub(livro),
            "txt": forma_do_txt(txt), "previa": previa}


@pytest.mark.parametrize("margens", [False, True], ids=["sem-cabecalho", "com-cabecalho"])
@pytest.mark.parametrize("quebras", [False, True], ids=["refluido", "com-quebras"])
@pytest.mark.parametrize("origem", ["arvore", "arquivo"])
def test_a_arvore_reproduz_as_formas_do_ocr(tmp_path, margens, quebras, origem):
    opcoes = ex.Opcoes(manter_margens=margens, manter_quebras=quebras)
    paginas = _extraida(opcoes)
    recursos: dict = {}
    documento = importar_paginas("golden", paginas, recursos)
    if origem == "arquivo":
        caminho = tmp_path / "edicao" / "documento-editorial.json"
        salvar(documento, caminho, backup=False)
        documento = abrir(caminho)
    documento.styles.clear()
    da_arvore = ee.paginas_do_documento(documento, recursos)

    (tmp_path / "ocr").mkdir()
    (tmp_path / "arvore").mkdir()
    esperado = _formas(tmp_path / "ocr", opcoes, paginas)
    obtido = _formas(tmp_path / "arvore", opcoes, da_arvore)
    for formato in ("docx", "epub", "txt", "previa"):
        assert obtido[formato] == esperado[formato], formato


@pytest.fixture
def projeto(tmp_path):
    imagem = tmp_path / "pagina.png"
    Image.new("L", (1000, 1400), 255).save(imagem)
    projeto = ProjetoDeLivro.criar(tmp_path / "projetos", "Golden", imagem)
    try:
        pagina = _pagina()
        pagina.estado = RECONHECIDA
        projeto.salvar_modelo(pagina)
        yield projeto
    finally:
        projeto.fechar()


def _editar(projeto, antigo: str, novo: str) -> None:
    """Grava a edição do livro com um parágrafo trocado, como o modo de edição grava."""
    from abbychess import pagina as pg
    paginas = ex.paginas_do_projeto(projeto, pg.fonte_do_projeto(projeto))
    recursos: dict = {}
    documento = importar_paginas(projeto.pasta.name, paginas, recursos)
    alvo = next(e for e in documento.elements if antigo in e.texto)
    alvo.definir_texto(alvo.texto.replace(antigo, novo))
    pasta = projeto.pasta / "edicao"
    salvar(documento, pasta / "documento-editorial.json", backup=False)
    (pasta / "recursos").mkdir(exist_ok=True)
    for nome, dados in recursos.items():
        (pasta / "recursos" / nome).write_bytes(dados)


@pytest.mark.parametrize("formato", ["txt", "docx", "epub"])
def test_a_exportacao_leva_o_texto_editado(tmp_path, projeto, formato):
    _editar(projeto, "Depois do diagrama.", "Texto corrigido no editorial.")
    destino = tmp_path / f"livro.{formato}"
    ex.exportar(projeto, destino)
    forma = {"txt": forma_do_txt, "docx": forma_do_docx, "epub": forma_do_epub}[formato](destino)
    assert "Texto corrigido no editorial." in forma
    assert "Depois do diagrama." not in forma


@pytest.mark.parametrize("formato", ["txt", "docx", "epub"])
def test_a_previa_leva_o_texto_editado(projeto, formato):
    _editar(projeto, "Depois do diagrama.", "Texto corrigido no editorial.")
    html, _ = ex.previa(projeto, formato)
    assert "Texto corrigido no editorial." in html
    assert "Depois do diagrama." not in html


def test_sem_edicao_a_exportacao_nao_muda(tmp_path, projeto):
    from abbychess import pagina as pg
    opcoes = ex.Opcoes()
    destino = tmp_path / "livro.docx"
    ex.exportar(projeto, destino, opcoes=opcoes)
    paginas = ex.paginas_do_projeto(projeto, pg.fonte_do_projeto(projeto), opcoes=opcoes)
    (tmp_path / "ocr").mkdir()
    assert forma_do_docx(destino) == _formas(tmp_path / "ocr", opcoes, paginas)["docx"]
    assert not (projeto.pasta / "edicao").exists(), "exportar não grava a edição"


@pytest.mark.parametrize("editado, estilo", [(False, "Normal"), (True, "Cabeçalho")])
def test_o_estilo_do_cabecalho_so_vem_com_a_edicao(tmp_path, projeto, editado, estilo):
    if editado:
        _editar(projeto, "Depois do diagrama.", "Texto corrigido no editorial.")
        caminho = projeto.pasta / "edicao" / "documento-editorial.json"
        documento = abrir(caminho)
        corrido = next(e for e in documento.elements if "Texto corrigido" in e.texto)
        corrido.estilo, corrido.propriedades["papel"] = "Cabeçalho", "header"
        salvar(documento, caminho, backup=False)
    destino = tmp_path / "livro.docx"
    ex.exportar(projeto, destino, opcoes=ex.Opcoes(manter_margens=True))
    linhas = forma_do_docx(destino).splitlines()
    assert any(linha.startswith(f"{estilo}: ") for linha in linhas)
    assert editado or not any(linha.startswith("Cabeçalho") for linha in linhas)


def test_a_pagina_que_a_edicao_nao_tem_sai_da_leitura(tmp_path, projeto):
    """A edição foi criada quando a página ainda não estava lida: ela entra pela leitura,
    pela mesma árvore, em vez de sumir do livro exportado."""
    from abbychess.modelo_editorial import novo_documento
    salvar(novo_documento(projeto.pasta.name), projeto.pasta / "edicao" / "documento-editorial.json",
           backup=False)
    destino = tmp_path / "livro.txt"
    ex.exportar(projeto, destino)
    assert "Depois do diagrama." in forma_do_txt(destino)
