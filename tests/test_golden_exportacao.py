"""O golden normalizado da exportação (CA-12.1) e a diferença declarada de cada opção (CA-12.3).

A forma normalizada: no DOCX, o `word/document.xml` em C14N sem os `w:rsid*`, uma linha por
parágrafo com o estilo e o texto (o negrito entre `**`, o itálico entre `_`, o realce entre
`[[ ]]`, a quebra dentro do parágrafo como `⏎`, a figura pelo texto alternativo); no EPUB,
cada XHTML da espinha em C14N e o OPF sem `dc:identifier` nem `dcterms:modified`, uma linha
por bloco; no TXT, as linhas não vazias. Os nomes das imagens (a soma do PNG) saem.

Os golden ficam em `tests/golden/exportacao/` (as 4 combinações cabeçalhos × quebras, em DOCX
e EPUB) e a diferença das opções em `tests/golden/opcoes.yaml`. Para regravar os golden depois
de uma mudança decidida: `pytest tests/test_golden_exportacao.py --atualizar-golden`. O
`opcoes.yaml` não é regravado: ele é a declaração, e se a diferença mudou, ele muda à mão.
"""

from __future__ import annotations

import difflib
import os
import re
from dataclasses import fields, replace
from pathlib import Path

import pytest
import yaml
from abbychess import epub
from abbychess import validacao_do_epub as validacao
from abbychess import escritor_docx as ed
from abbychess import exportar as ex
from abbychess import montagem as mo

from tests.formas_do_golden import (_extraida, forma_do_docx, forma_do_epub,  # noqa: F401
                                    forma_do_txt)

GOLDEN = Path(__file__).with_name("golden")
def _formas(tmp_path: Path, opcoes: ex.Opcoes) -> dict:
    paginas = _extraida(opcoes)
    docx, livro, txt = tmp_path / "a.docx", tmp_path / "a.epub", tmp_path / "a.txt"
    metadados = epub.Metadados("Golden", autores=("A. Autor",), data="2026")
    ed.escrever(paginas, docx, metadados, quebras=opcoes.manter_quebras,
                realce=opcoes.realcar_duvidosos, analise=opcoes.links_de_analise)
    epub.escrever(paginas, livro, metadados, quebras=opcoes.manter_quebras,
                  analise=opcoes.links_de_analise)
    txt.write_text(ex.texto_do_livro(paginas, marcas_de_pagina=opcoes.marcas_de_pagina),
                   encoding="utf-8")
    assert ed.conferir(docx) == [] and validacao.conferir(livro) == []
    if os.environ.get("ABBY_EPUBCHECK"):
        assert validacao.epubcheck(livro) == []
    return {"docx": forma_do_docx(docx), "epub": forma_do_epub(livro), "txt": forma_do_txt(txt)}


@pytest.fixture(autouse=True)
def _data_fixa(monkeypatch):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1700000000")


# ----------------------------------------------------------------------
# CA-12.1: as 4 combinações cabeçalhos × quebras
# ----------------------------------------------------------------------

@pytest.mark.parametrize("margens", [False, True], ids=["sem-cabecalho", "com-cabecalho"])
@pytest.mark.parametrize("quebras", [False, True], ids=["refluido", "com-quebras"])
def test_ca_12_1_golden_normalizado(request, tmp_path, margens, quebras):
    formas = _formas(tmp_path, ex.Opcoes(manter_margens=margens, manter_quebras=quebras))
    sufixo = f"{'com' if margens else 'sem'}-cabecalho-{'com-quebras' if quebras else 'refluido'}"
    for formato in ("docx", "epub"):
        caminho = GOLDEN / "exportacao" / f"{formato}-{sufixo}.txt"
        if request.config.getoption("--atualizar-golden"):
            caminho.parent.mkdir(parents=True, exist_ok=True)
            caminho.write_text(formas[formato] + "\n", encoding="utf-8", newline="\n")
            continue
        assert caminho.is_file(), f"golden ausente: rode com --atualizar-golden ({caminho.name})"
        assert formas[formato] + "\n" == caminho.read_text(encoding="utf-8"), \
            f"mudou: {caminho.name}"


def test_a_forma_normalizada_tira_o_que_muda_entre_exportacoes(tmp_path, monkeypatch):
    """Outro instante e outro identificador dão a mesma forma: ela compara o conteúdo."""
    a = _formas(tmp_path, ex.Opcoes())
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1800000000")
    b = _formas(tmp_path, ex.Opcoes())
    assert a == b
    assert "rsid" not in a["docx"] and "dcterms:modified" not in a["epub"]
    assert "Heading1: Capitulo um" in a["docx"].replace("Heading 1", "Heading1")


# ----------------------------------------------------------------------
# CA-12.3: cada opção, exatamente a diferença declarada
# ----------------------------------------------------------------------

def _declaracao() -> dict:
    return yaml.safe_load((GOLDEN / "opcoes.yaml").read_text(encoding="utf-8"))


def test_toda_opcao_esta_declarada():
    declaradas = set(_declaracao())
    assert declaradas == {f.name for f in fields(ex.Opcoes)}


@pytest.mark.parametrize("nome", sorted(_declaracao()))
def test_ca_12_3_a_opcao_produz_so_a_diferenca_declarada(tmp_path, nome):
    declarada = _declaracao()[nome]
    if declarada.get("escopo") == "livro":
        # A opção escolhe páginas do projeto, não muda a página: os testes que ela cita.
        import ast

        arquivo = Path(__file__).with_name("test_exportar_documento.py")
        existentes = {no.name for no in ast.parse(arquivo.read_text(encoding="utf-8")).body
                      if isinstance(no, ast.FunctionDef)}
        for teste in declarada["testes"]:
            assert teste in existentes, teste
        return
    padrao = getattr(ex.Opcoes(), nome)
    ligada = declarada.get("valor", not padrao)
    for pasta in ("padrao", "ligada"):
        (tmp_path / pasta).mkdir()
    antes = _formas(tmp_path / "padrao", ex.Opcoes())
    depois = _formas(tmp_path / "ligada", replace(ex.Opcoes(), **{nome: ligada}))
    for formato in ("docx", "epub", "txt"):
        esperado = declarada.get(formato) or {}
        diferenca = list(difflib.ndiff(antes[formato].splitlines(), depois[formato].splitlines()))
        removidas = [linha[2:] for linha in diferenca if linha.startswith("- ")]
        acrescentadas = [linha[2:] for linha in diferenca if linha.startswith("+ ")]
        for tipo, linhas in (("remove", removidas), ("acrescenta", acrescentadas)):
            padroes = [re.compile(p) for p in esperado.get(tipo, [])]
            for linha in linhas:
                assert any(p.search(linha) for p in padroes), \
                    f"{nome}/{formato}: linha que a declaração não prevê ({tipo}): {linha!r}"
            for p in padroes:
                assert any(p.search(linha) for linha in linhas), \
                    f"{nome}/{formato}: a declaração prevê ({tipo}) {p.pattern!r} e não veio"


# ----------------------------------------------------------------------
# As opções novas, por si
# ----------------------------------------------------------------------

def test_manter_quebras_fica_com_as_linhas_e_o_hifen():
    textos = [b.texto for b in _extraida(ex.Opcoes(manter_quebras=True))[0].blocos
              if isinstance(b, ex.Paragrafo)]
    assert "O texto vai em negrito e o hi-\nFen termina aqui." in textos
    assert "Uma duvida" in textos               # a linha de cima é curta: outro parágrafo


def test_manter_quebras_na_camada_nativa_volta_pelos_inicios():
    paragrafo = ex.Paragrafo("uma linha outra linha", inicios=[0, 10])
    pagina = ex.PaginaExtraida(numero=0, blocos=[paragrafo])
    mo._quebras_da_camada(pagina)
    assert paragrafo.texto == "uma linha\noutra linha"
    # A camada guarda o hífen colado (`inter-essante`): o `\n` entra depois dele, e o
    # negrito de "essante" e o da linha de antes seguem nas letras deles.
    partida = ex.Paragrafo("o inter-essante fim", inicios=[0, 8], negrito=[(2, 8), (8, 15)])
    mo._quebras_da_camada(ex.PaginaExtraida(numero=0, blocos=[partida]))
    assert partida.texto == "o inter-\nessante fim"
    assert [partida.texto[a:z] for a, z in partida.negrito] == ["inter-", "essante"]
    assert partida.inicios == [0, 9] and partida.pesos is None


def test_manter_quebras_na_camada_nativa_devolve_o_hifen_que_o_core_tirou():
    """O core tira o hífen da palavra partida quando o dicionário diz que era quebra, e o
    hífen brando: sem espaço nem hífen no início da linha, a quebra volta com o hífen, como
    impressa, e o hífen fica no negrito da sílaba de antes."""
    partida = ex.Paragrafo("o interessante fim e mais", inicios=[0, 7, 19],
                           negrito=[(2, 14)], italico=[(15, 18)])
    mo._quebras_da_camada(ex.PaginaExtraida(numero=0, blocos=[partida]))
    assert partida.texto == "o inter-\nessante fim\ne mais"
    assert [partida.texto[a:z] for a, z in partida.negrito] == ["inter-\nessante"]
    assert [partida.texto[a:z] for a, z in partida.italico] == ["fim"]
    assert partida.inicios == [0, 9, 21]
    # Sem letra dos dois lados, não é palavra partida: nada entra.
    numero = ex.Paragrafo("lance 12.e4", inicios=[0, 8])
    mo._quebras_da_camada(ex.PaginaExtraida(numero=0, blocos=[numero]))
    assert numero.texto == "lance 12.e4"


@pytest.mark.parametrize("com_dicionario", [False, True])
def test_manter_quebras_com_a_camada_de_um_pdf_que_parte_palavras(tmp_path, com_dicionario):
    """Pela camada de verdade (`core.pdf_nativo`): a palavra partida volta partida, com o
    dicionário que tira o hífen ou sem ele (o hífen fica colado), e as outras quebras viram
    `\\n`."""
    import fitz

    from core import lexico, pdf_nativo

    caminho = tmp_path / "partido.pdf"
    doc = fitz.open()
    pagina = doc.new_page(width=300, height=200)
    for k, linha in enumerate(["Then came a very beauti-", "ful combination in the game and",
                               "it ends here."]):
        pagina.insert_text((20, 40 + 14 * k), linha, fontsize=11)
    doc.save(caminho)
    doc.close()
    lex = lexico.Lexico(palavras={"beautiful"}) if com_dicionario else None
    extraida = pdf_nativo.extrair(str(caminho), [0], idioma="en", lex=lex).paginas[0]
    textos = [b.texto for b in extraida.blocos if isinstance(b, ex.Paragrafo)]
    assert any(("beautiful" if com_dicionario else "beauti-ful") in t for t in textos), textos
    mo._quebras_da_camada(extraida)
    textos = [b.texto for b in extraida.blocos if isinstance(b, ex.Paragrafo)]
    assert "Then came a very beauti-\nful combination in the game and\nit ends here." in textos


def test_o_realce_marca_so_a_palavra_duvidosa_e_atravessa_a_pagina():
    corpo = next(b for b in _extraida(ex.Opcoes(realcar_duvidosos=True))[0].blocos
                 if isinstance(b, ex.Paragrafo) and "duvida" in b.texto)
    assert [corpo.texto[a:z] for a, z in corpo.duvidosos] == ["duvida"]
    # O parágrafo que a paginação partiu volta com os duvidosos dele no lugar certo.
    antes = mo.ParagrafoExportado("fim da pagina sem ponto")
    depois = mo.ParagrafoExportado("e segue duvida", duvidosos=[(8, 14)])
    paginas = [ex.PaginaExtraida(numero=0, blocos=[antes]),
               ex.PaginaExtraida(numero=1, blocos=[depois])]
    mo._juntar_entre_paginas(paginas)
    assert [antes.texto[a:z] for a, z in antes.duvidosos] == ["duvida"]


def test_o_dialogo_oferece_as_opcoes_novas_so_onde_valem():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from abbychess.app.dialogo_exportacao import DialogoDeExportacao

    QApplication.instance() or QApplication([])
    for formato, quebras, realce in (("docx", True, True), ("epub", True, False),
                                     ("txt", True, False), ("pgn", False, False)):
        dialogo = DialogoDeExportacao(None, formato, ex.Opcoes(), {}, Path("."), "T")
        assert dialogo.manter_quebras.isEnabled() is quebras
        assert dialogo.realcar.isEnabled() is realce
        dialogo.manter_quebras.setChecked(True)
        dialogo.realcar.setChecked(True)
        opcoes = dialogo.opcoes()
        # A marcada vale só onde o formato a oferece; no controle cinza, o padrão.
        assert opcoes.manter_quebras is quebras and opcoes.realcar_duvidosos is realce
        dialogo.deleteLater()
    # A lembrada de outro formato não muda, escondida, este: o desenho desligado no EPUB
    # vale no TXT (o controle fica ativo), e o PGN fica no padrão.
    lembradas = ex.Opcoes(desenhar_diagramas=False, manter_quebras=True)
    txt = DialogoDeExportacao(None, "txt", lembradas, {}, Path("."), "T")
    assert txt.desenhar.isEnabled() and txt.opcoes().desenhar_diagramas is False
    pgn = DialogoDeExportacao(None, "pgn", lembradas, {}, Path("."), "T")
    assert pgn.opcoes() == ex.Opcoes()
    txt.deleteLater()
    pgn.deleteLater()
