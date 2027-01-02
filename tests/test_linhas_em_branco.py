"""A linha em branco, os espaços seguidos e a tabulação postos no editor: ficam no documento e
saem em cada formato."""
import zipfile

import fitz
import pytest
from docx import Document
from PySide6.QtCore import Qt

from abbychess import exportador_editorial as ee
from abbychess import exportar as ex
from abbychess import previa
from abbychess.app import editor_rico as er
from abbychess.app.workspace_edicao_texto import JanelaEdicaoTexto
from abbychess.modelo_editorial import LINHAS_CORRIDAS, ElementoEditorial, novo_documento

FIXO = chr(0xA0)
ORIGEM = {"pid": 0, "gid_inicio": 0, "gid_fim": 1}


def _p(texto, tipo="paragraph", estilo="Corpo", origem=None, **props):
    return ElementoEditorial(tipo, estilo=estilo, origem=origem, propriedades={"text": texto, **props})


def _documento(*elementos):
    doc = novo_documento("p", linhas=LINHAS_CORRIDAS)
    for e in elementos:
        doc.inserir(e)
    return doc


# ---------------------------------------------------------------- o editor

@pytest.fixture
def area(qtbot):
    janela = JanelaEdicaoTexto(_documento(_p("um dois", origem=ORIGEM), ElementoEditorial("page_break"), _p("outra")))
    qtbot.addWidget(janela)
    yield janela.workspace
    janela.workspace.sujo = False                   # fechar sem a pergunta de gravar


def _por_o_cursor(area, posicao):
    cursor = area.editor.textCursor()
    cursor.setPosition(posicao)
    area.editor.setTextCursor(cursor)


def _na_tela(area):
    blocos, bloco = [], area.editor.document().begin()
    while bloco.isValid():
        blocos.append((bloco.text(), bloco.blockFormat().stringProperty(er.PROP_ID)))
        bloco = bloco.next()
    return blocos


def test_a_linha_em_branco_nao_some_ao_virar_a_pagina(area, qtbot):
    _por_o_cursor(area, 7)
    for _ in range(3):
        qtbot.keyClick(area.editor, Qt.Key.Key_Return)
    qtbot.keyClicks(area.editor, "tres")
    primeira = area.documento.elements[:4]
    assert [e.texto for e in primeira] == ["um dois", "", "", "tres"]
    assert len({e.id for e in primeira}) == 4 and primeira[0].origem == ORIGEM
    antes = _na_tela(area)
    area.ir_para_pagina(1)
    area.ir_para_pagina(0)
    assert _na_tela(area) == antes
    while area.pode_desfazer:
        area.desfazer()
    assert [e.texto for e in area.documento.elements] == ["um dois", "", "outra"]
    assert area.documento.elements[1].tipo == "page_break"


def test_enter_no_comeco_deixa_a_origem_com_o_texto(area, qtbot):
    antes = area.documento.elements[0].id
    _por_o_cursor(area, 0)
    qtbot.keyClick(area.editor, Qt.Key.Key_Return)
    branca, texto = area.documento.elements[:2]
    assert (branca.texto, branca.origem) == ("", None)
    assert (texto.texto, texto.id, texto.origem) == ("um dois", antes, ORIGEM)
    assert [eid for _t, eid in _na_tela(area)] == [branca.id, texto.id]


def test_enter_no_meio_deixa_o_id_na_primeira_metade(area, qtbot):
    antes = area.documento.elements[0].id
    _por_o_cursor(area, 3)
    qtbot.keyClick(area.editor, Qt.Key.Key_Return)
    assert [(e.texto, e.id == antes) for e in area.documento.elements[:2]] == [("um ", True), ("dois", False)]


# ---------------------------------------------------------------- junto de tabelas e diagramas

def _tabela():
    return ElementoEditorial("table", propriedades={"rows": [["a"]]})


def _diagrama():
    return ElementoEditorial("diagram", propriedades={"fen": "8/8/8/8/8/8/8/K1k5 w - - 0 1"})


@pytest.fixture
def abrir(qtbot):
    abertas = []

    def abre(*elementos):
        janela = JanelaEdicaoTexto(_documento(*elementos))
        qtbot.addWidget(janela)
        abertas.append(janela)
        return janela.workspace
    yield abre
    for janela in abertas:
        janela.workspace.sujo = False


def _resumo(area):
    nomes = {"table": "T", "diagram": "D"}
    return [nomes.get(e.tipo, e.texto) for e in area.documento.elements]


def _digitar_em(area, qtbot, bloco, enters, texto=""):
    b = area.editor.document().findBlockByNumber(bloco)
    _por_o_cursor(area, b.position() + b.length() - 1)
    for _ in range(enters):
        qtbot.keyClick(area.editor, Qt.Key.Key_Return)
    qtbot.keyClicks(area.editor, texto)


@pytest.mark.parametrize("feitos", [[], [_tabela], [_tabela, _tabela], [lambda: _p("x"), _tabela],
                                    [_tabela, lambda: _p("x")]])
def test_o_bloco_que_o_qt_exige_nao_vira_linha(abrir, feitos):
    area = abrir(*(f() for f in feitos))
    antes = _resumo(area)
    area.sincronizar_pagina()
    area.recarregar()
    area.sincronizar_pagina()
    assert _resumo(area) == antes


@pytest.mark.parametrize("elementos, bloco, esperado", [
    ([_tabela], 0, ["", "z", "T"]),
    ([_tabela], 2, ["T", "", "z"]),
    ([_tabela, _tabela], 2, ["T", "", "z", "T"]),
    ([_diagrama], 0, ["D", "z"]),
])
def test_o_paragrafo_junto_do_objeto_e_do_corpo_e_guarda_as_linhas(abrir, qtbot, elementos, bloco, esperado):
    area = abrir(*(f() for f in elementos))
    _digitar_em(area, qtbot, bloco, 1, "z")
    assert _resumo(area) == esperado
    novo = next(e for e in area.documento.elements if e.texto == "z")
    assert novo.estilo in (None, "", "Corpo") and not {"alinhamento", "recuo_primeira"} & set(novo.propriedades)
    area.ir_para_pagina(0)
    area.recarregar()
    area.sincronizar_pagina()
    assert _resumo(area) == esperado


def test_a_linha_em_branco_entre_dois_diagramas(abrir, qtbot):
    area = abrir(_diagrama(), _diagrama())
    _digitar_em(area, qtbot, 0, 2)
    assert _resumo(area) == ["D", "", "", "D"]
    _por_o_cursor(area, area.editor.document().lastBlock().position())
    qtbot.keyClick(area.editor, Qt.Key.Key_Return)                       # antes do segundo
    assert _resumo(area) == ["D", "", "", "", "D"]


def test_apagar_o_diagrama_tira_o_elemento_e_nao_deixa_linha(abrir, qtbot):
    area = abrir(_p("x"), _diagrama(), _p("y"))
    _por_o_cursor(area, 3)
    qtbot.keyClick(area.editor, Qt.Key.Key_Backspace)
    assert _resumo(area) == ["x", "y"]


@pytest.mark.parametrize("antes, depois", [([], []), (["x"], []), (["x"], ["y"])])
def test_apagar_a_tabela_nao_deixa_linhas(abrir, antes, depois):
    area = abrir(*map(_p, antes), _tabela(), *map(_p, depois))
    _por_o_cursor(area, area.editor.document().find("a").position())
    assert area.tabelas.apagar()
    area.sincronizar_pagina()
    assert _resumo(area) == antes + depois
    area.desfazer()
    assert _resumo(area) == [*antes, "T", *depois]


# ---------------------------------------------------------------- as saídas

@pytest.fixture
def documento():
    return _documento(_p("antes"), _p(""), _p("a  b   c\td", negrito=[[0, 2]]), _p("  recuado"),
                      _p("", origem=ORIGEM), _p("", "heading", "Título 1", nivel=1),
                      _p("", lista="disc"), _p("depois"),
                      ElementoEditorial("table", propriedades={"rows": [["x  y", "z"]]}))


def test_docx(documento, tmp_path):
    ee.exportar_docx(documento, tmp_path / "a.docx", titulo="T")
    doc = Document(str(tmp_path / "a.docx"))
    assert [p.text for p in doc.paragraphs] == ["antes", "", "a  b   c\td", "  recuado", "depois"]
    assert doc.tables[0].cell(0, 0).text == "x  y"
    assert ee.validar_exportacao(tmp_path / "a.docx", "docx") == []


def test_epub_html_e_previa(documento, tmp_path):
    ee.exportar_epub(documento, tmp_path / "a.epub", titulo="T")
    assert ee.validar_exportacao(tmp_path / "a.epub", "epub") == []
    with zipfile.ZipFile(tmp_path / "a.epub") as z:
        epub = "".join(z.read(n).decode() for n in z.namelist() if "capitulo-" in n)
    html = ee.exportar_html(documento, titulo="T")
    for saida in (epub, html, previa.html_do_livro(ee.paginas_do_documento(documento), [], "T")):
        assert saida.count("&#160;") == 1, "só a linha em branco do editor"
        assert f"<strong>a{FIXO}</strong> b{FIXO}{FIXO} c&#8195;&#8195;d" in saida
        assert f">{FIXO}{FIXO}recuado<" in saida and f">x{FIXO} y<" in saida


def test_pdf_da_cli(documento, tmp_path):
    def alturas(doc):
        ee.exportar_pdf(doc, tmp_path / "a.pdf", titulo="T")
        with fitz.open(tmp_path / "a.pdf") as pdf:
            return {p[4]: p for p in pdf[0].get_text("words")}
    com = alturas(_documento(_p("antes"), _p(""), _p("  depois  disso")))
    sem = alturas(_documento(_p("antes"), _p("depois disso")))
    assert com["depois"][1] > sem["depois"][1] + 11
    assert com["depois"][0] > sem["depois"][0] + 4
    assert com["disso"][0] - com["depois"][2] > 1.5 * (sem["disso"][0] - sem["depois"][2])


def test_o_livro_sem_edicao_nao_muda():
    """Sem estilos é a leitura pura (`exportar._da_leitura_pela_arvore`)."""
    doc = _documento(_p("a  b"), _p(""), ElementoEditorial("table", propriedades={"rows": [["x  y"]]}))
    doc.styles.clear()
    saida = previa.html_do_livro(ee.paginas_do_documento(doc), [], "T")
    assert "a  b" in saida and "x  y" in saida and "&#160;" not in saida


def test_o_txt_separa_os_paragrafos_do_jeito_dele(documento):
    assert ex.texto_do_livro(ee.paginas_do_documento(documento)).startswith("antes\n\na  b")
