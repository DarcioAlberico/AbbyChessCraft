"""O Modo de Edição de Texto não perde texto nem edição: o PDF sai inteiro, a edição fica no
livro dela, fechar pergunta, e o diagrama recortado e colado continua no documento."""

from types import SimpleNamespace

import fitz
import pytest
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QFileDialog, QMainWindow, QMessageBox

from abbychess import exportador_editorial as ee
from abbychess.app import edicao_texto_na_janela
from abbychess.app.edicao_texto_na_janela import EdicaoTextoNaJanela, fechar_a_edicao
from abbychess.app.trabalho import Executor
from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.modelo_editorial import ElementoEditorial, abrir, novo_documento, salvar

FEN = "8/8/8/4k3/8/8/4K3/8 w - - 0 1"
LONGO = " ".join(f"palavra{i}" for i in range(900))
CURTOS = [f"PARAG{i:02d}" for i in range(60)]


def _paragrafo(texto):
    return ElementoEditorial("paragraph", propriedades={"text": texto})


def _documento(*elementos):
    documento = novo_documento("livro")
    for elemento in elementos:
        documento.inserir(elemento)
    return documento


def _texto_do_pdf(caminho):
    with fitz.open(caminho) as pdf:
        return "\n".join(pagina.get_text() for pagina in pdf)


def _conferir_o_pdf(caminho):
    texto = _texto_do_pdf(caminho)
    palavras = set(texto.split())
    assert not [p for p in LONGO.split() + CURTOS if p not in palavras]
    assert "♘f3" in texto and "♞c6" in texto


def _livro_longo():
    return _documento(_paragrafo("1.♘f3 ♞c6"), _paragrafo(LONGO), *map(_paragrafo, CURTOS))


# ---------------------------------------------------------------- o PDF

def test_o_pdf_traz_o_paragrafo_longo_e_o_que_passa_da_folha(tmp_path):
    ee.exportar_pdf(_livro_longo(), tmp_path / "a.pdf")
    _conferir_o_pdf(tmp_path / "a.pdf")


def test_o_pdf_comeca_cada_pagina_do_livro_numa_folha(tmp_path):
    documento = _documento(_paragrafo("um"), ElementoEditorial("page_break"), _paragrafo("dois"))
    ee.exportar_pdf(documento, tmp_path / "a.pdf", cabecalho="Cabeça", rodape="Pé")
    with fitz.open(tmp_path / "a.pdf") as pdf:
        textos = [pagina.get_text() for pagina in pdf]
    assert len(textos) == 2
    assert "um" in textos[0] and "dois" in textos[1]
    assert all("Cabeça" in t and "Pé" in t for t in textos)


def test_o_pdf_leva_a_imagem_e_a_tabela(tmp_path):
    imagem = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 40, 40), False)
    imagem.clear_with(90)
    figura = ElementoEditorial("image", propriedades={"resource": "x.png", "alt": "foto"})
    tabela = ElementoEditorial("table", propriedades={"rows": [["lance", "valor"], ["c4", "bom"]]})
    ee.exportar_pdf(_documento(figura, tabela), tmp_path / "a.pdf",
                    recursos={figura.id: imagem.tobytes("png")})
    with fitz.open(tmp_path / "a.pdf") as pdf:
        assert pdf[0].get_images()
        assert {"lance", "valor", "c4", "bom"} <= set(pdf[0].get_text().split())


@pytest.mark.parametrize("tipo", ["image", "diagram"])
def test_o_texto_depois_de_uma_imagem_do_tamanho_da_folha_fica(tmp_path, tipo):
    imagem = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 900, 2400), False)
    imagem.clear_with(90)
    figura = ElementoEditorial(tipo, propriedades={"resource": "x.png"})
    ee.exportar_pdf(_documento(_paragrafo("antes"), figura, _paragrafo("depois")),
                    tmp_path / "a.pdf", recursos={figura.id: imagem.tobytes("png")})
    assert {"antes", "depois"} <= set(_texto_do_pdf(tmp_path / "a.pdf").split())


# ---------------------------------------------------------------- a janela

class _Janela(EdicaoTextoNaJanela, QMainWindow):
    """A janela principal só com o que o modo de edição usa."""

    def __init__(self, projeto):
        super().__init__()
        self.projeto, self.fonte = projeto, None
        self.pagina = SimpleNamespace(tarefa=Executor(self), cache=None)


def _livro(pasta, texto="texto"):
    destino = pasta / "edicao" / "documento-editorial.json"
    documento = novo_documento(pasta.name)
    documento.inserir(_paragrafo(f"{texto} de {pasta.name}"))
    salvar(documento, destino)
    return SimpleNamespace(pasta=pasta, origem=SimpleNamespace(e_pdf=False),
                           dados=SimpleNamespace(idioma="pt")), destino


@pytest.fixture
def edicao(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(edicao_texto_na_janela, "_ler_a_revisao", lambda *_a: None)
    projeto, destino = _livro(tmp_path / "LivroA")
    principal = _Janela(projeto)
    qtbot.addWidget(principal)
    principal._mostrar_edicao(abrir(destino))
    principal.destino = destino
    yield principal
    aberta = principal._janela_edicao_texto
    if aberta is not None:
        aberta.workspace.sujo = False
        aberta.close()


def _responder(monkeypatch, resposta):
    perguntas = []
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **_k: perguntas.append(a[2]) or resposta)
    monkeypatch.setattr(QMessageBox, "warning", lambda *_a, **_k: None)
    return perguntas


def test_a_edicao_grava_no_livro_dela_com_outro_aberto(edicao, tmp_path):
    outro, destino_do_outro = _livro(tmp_path / "LivroB")
    antes = destino_do_outro.read_bytes()
    ws = edicao._janela_edicao_texto.workspace
    ws.editor.insertPlainText("NOVO ")
    edicao.projeto = outro
    ws.solicitar_salvamento()
    assert destino_do_outro.read_bytes() == antes
    assert abrir(edicao.destino).elements[0].texto == "NOVO texto de LivroA"


def test_sem_projeto_o_salvar_nao_diz_salvo(qtbot, monkeypatch):
    _responder(monkeypatch, None)
    principal = _Janela(None)
    qtbot.addWidget(principal)
    principal._mostrar_edicao(novo_documento("sem-projeto"))
    ws = principal._janela_edicao_texto.workspace
    ws.editor.insertPlainText("x")
    ws.solicitar_salvamento()
    assert ws.sujo and "Não salvo" in ws.rotulo_salvo.text()
    ws.sujo = False


def test_fechar_o_projeto_com_a_edicao_limpa_fecha_a_janela_dela(edicao, monkeypatch):
    perguntas = _responder(monkeypatch, None)
    assert fechar_a_edicao(edicao) is True
    assert not perguntas and edicao._janela_edicao_texto is None


def test_fechar_o_projeto_pergunta_e_cancelar_o_deixa_aberto(edicao, monkeypatch):
    perguntas = _responder(monkeypatch, QMessageBox.StandardButton.Cancel)
    edicao._janela_edicao_texto.workspace.editor.insertPlainText("NOVO ")
    assert fechar_a_edicao(edicao) is False
    assert len(perguntas) == 1 and edicao._janela_edicao_texto.workspace.sujo


def test_fechar_o_projeto_e_salvar_grava_a_edicao(edicao, monkeypatch):
    _responder(monkeypatch, QMessageBox.StandardButton.Save)
    edicao._janela_edicao_texto.workspace.editor.insertPlainText("NOVO ")
    assert fechar_a_edicao(edicao) is True
    assert abrir(edicao.destino).elements[0].texto.startswith("NOVO ")


def test_o_pdf_do_menu_sai_inteiro(edicao, qtbot, tmp_path, monkeypatch):
    destino = tmp_path / "livro.pdf"
    ws = edicao._janela_edicao_texto.workspace
    ws.substituir_documento(_livro_longo())
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a: (str(destino), ""))
    edicao._exportar_editorial("pdf")
    qtbot.waitUntil(lambda: not edicao.pagina.tarefa.ocupado, timeout=20000)
    _conferir_o_pdf(destino)


@pytest.mark.erro_esperado
def test_o_pdf_do_menu_que_nao_grava_avisa_e_guarda_o_anterior(
        edicao, qtbot, tmp_path, monkeypatch):
    destino = tmp_path / "livro.pdf"
    destino.write_bytes(b"anterior")
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: avisos.append(a[2]))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a: (str(destino), ""))
    impressao = edicao._janela_edicao_texto.workspace.impressao
    monkeypatch.setattr(type(impressao), "_escrever_pdf", lambda *_a: None, raising=False)
    edicao._exportar_editorial("pdf")
    qtbot.waitUntil(lambda: not edicao.pagina.tarefa.ocupado, timeout=20000)
    assert avisos and destino.read_bytes() == b"anterior"


# ---------------------------------------------------------------- o diagrama no editor

@pytest.fixture
def area(qtbot):
    ws = WorkspaceEdicaoTexto(_documento(
        _paragrafo("antes"), ElementoEditorial("diagram", propriedades={"fen": FEN}),
        _paragrafo("depois"), ElementoEditorial("page_break"), _paragrafo("outra página")))
    qtbot.addWidget(ws)
    return ws


def _selecionar(ws, ini, fim):
    cursor = ws.editor.textCursor()
    cursor.setPosition(ini)
    cursor.setPosition(fim, QTextCursor.MoveMode.KeepAnchor)
    ws.editor.setTextCursor(cursor)


def _cursor_em(ws, pos):
    _selecionar(ws, pos, pos)


def _resumo(ws):
    return [e.texto or e.propriedades.get("fen", e.tipo) for e in ws.documento.elements]


def _no_editor(ws):
    return ws.editor.document().toRawText().count(chr(0xFFFC))


def _sem_ids_repetidos(ws):
    ids = [e.id for e in ws.documento.elements]
    assert len(ids) == len(set(ids))


def test_recortar_e_colar_o_diagrama_no_fim_da_pagina(area):
    _selecionar(area, 6, 7)
    area.editor.cut()
    assert FEN not in _resumo(area)
    _cursor_em(area, area.editor.document().characterCount() - 1)
    area.editor.paste()
    assert _resumo(area) == ["antes", "depois", FEN, "page_break", "outra página"]
    assert _no_editor(area) == 1


def test_colar_o_diagrama_noutra_pagina(area):
    _selecionar(area, 6, 7)
    area.editor.cut()
    area.ir_para_pagina(1)
    area.editor.paste()
    assert _resumo(area) == ["antes", "depois", "page_break", FEN, "outra página"]


def test_colar_no_meio_do_paragrafo_o_parte(area):
    _selecionar(area, 6, 7)
    area.editor.copy()
    _cursor_em(area, 2)
    area.editor.paste()
    assert _resumo(area)[:5] == ["an", FEN, "tes", FEN, "depois"]
    _sem_ids_repetidos(area)


def test_colar_duas_vezes_e_desfazer(area):
    antes = _resumo(area)
    _selecionar(area, 0, area.editor.document().characterCount() - 1)
    area.editor.copy()
    _cursor_em(area, area.editor.document().characterCount() - 1)
    area.editor.paste()
    assert _resumo(area).count(FEN) == 2 and _no_editor(area) == 2
    _sem_ids_repetidos(area)
    area.desfazer()
    assert _resumo(area) == antes
    area.refazer()
    assert _resumo(area).count(FEN) == 2


def test_a_imagem_de_fora_que_nao_entra_nao_fica_na_tela(area):
    area.editor.textCursor().insertHtml("<img src='http://fora/x.png'>")
    area.colagem.acolher(None)
    assert _no_editor(area) == 1 and _resumo(area).count(FEN) == 1
    assert "imagem" in area.estado.text().lower()


def test_o_texto_digitado_ao_lado_do_diagrama_fica(area):
    _cursor_em(area, 7)
    area.editor.insertPlainText("ao lado")
    assert _resumo(area)[:4] == ["antes", FEN, "ao lado", "depois"]
    area.recarregar()
    assert "ao lado" in area.editor.toPlainText()


def test_o_enter_depois_do_diagrama_abre_um_paragrafo(area):
    _cursor_em(area, 7)
    area.editor.textCursor().insertBlock()
    for letra in "nova":
        area.editor.insertPlainText(letra)
    assert _resumo(area)[:4] == ["antes", FEN, "nova", "depois"]
    _sem_ids_repetidos(area)


def test_o_diagrama_inserido_por_fen_sai_no_docx(area):
    recursos = {}
    area.recurso_criado.connect(lambda nome, dados: recursos.update({nome: dados}))
    eid = area.insercao.diagrama(FEN)
    elemento = area.documento.elemento(eid)
    png = recursos[elemento.propriedades["resource"]]
    [figura] = [b for p in ee.paginas_do_documento(_documento(elemento), {eid: png})
                for b in p.blocos]
    assert figura.png == png and figura.largura > 100 and figura.fen == FEN
