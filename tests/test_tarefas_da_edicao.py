"""Recriar o livro e exportar a edição rodam no executor: a tela não para, e o que se digita
enquanto isso não se perde."""

from __future__ import annotations

import threading
import zipfile

import fitz
import pytest
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QFileDialog, QMessageBox

from abbychess import exportador_editorial as ee
from abbychess import exportar
from abbychess.app import edicao_texto_na_janela
from abbychess.app import tarefas_da_edicao as te
from abbychess.app import extras_editorial as extras
from abbychess.app.edicao_texto_na_janela import CHAVE_DAS_LINHAS
from abbychess.app.rascunho_da_edicao import caminho_antes_de_recriar
from abbychess.modelo_editorial import ElementoEditorial, abrir, salvar
from tests.ajudantes import _escrever, _esperar
from tests.fixturas_janela import janela  # noqa: F401


@pytest.fixture
def edicao(app, janela):  # noqa: F811
    janela.pagina._gravar(_escrever(janela, "Texto da leitura"))
    janela.abrir_modo_edicao_texto()
    _esperar(app, janela)
    aberta = janela._janela_edicao_texto
    yield aberta
    janela.config.remove(CHAVE_DAS_LINHAS)      # a escolha lembrada é das outras janelas também
    _fechar(janela)


def _fechar(principal):
    aberta = getattr(principal, "_janela_edicao_texto", None)
    if aberta is not None:
        aberta.workspace.sujo = False
        aberta.close()


def _texto(edicao):
    return edicao.workspace.editor.toPlainText()


def _copia(principal):
    destino = principal.projeto.pasta / "edicao" / "documento-editorial.json"
    return " ".join(e.propriedades.get("text", "")
                    for e in abrir(caminho_antes_de_recriar(destino)).elements)


def _escolher(monkeypatch, destino):
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a: (str(destino), ""))


def _anotar_a_thread(monkeypatch, alvo, nome):
    """A função roda como antes e deixa anotado em que thread rodou."""
    original, threads = getattr(alvo, nome), []

    def anotada(*a, **k):
        if "indices" not in k:                  # a revisão de uma página é outra leitura
            threads.append(threading.current_thread())
        return original(*a, **k)
    monkeypatch.setattr(alvo, nome, anotada)
    return threads


def test_recriar_o_livro_le_fora_da_tela(app, janela, edicao, monkeypatch):  # noqa: F811
    edicao.workspace.editor.insertPlainText("DIGITADO ")
    threads = _anotar_a_thread(monkeypatch, exportar, "paginas_do_projeto")
    janela._reimportar_editorial("impressas")
    _esperar(app, janela)
    assert threads and threads[0] is not threading.main_thread()
    assert "Texto da leitura" in _texto(edicao) and "DIGITADO" not in _texto(edicao)
    assert edicao.workspace.documento.linhas == "impressas"
    assert "DIGITADO" in _copia(janela)


def test_o_que_se_digita_durante_a_leitura_vai_para_a_copia(app, janela, edicao):  # noqa: F811
    janela._reimportar_editorial("impressas")
    assert "Recriando" in edicao.workspace.estado.text()
    edicao.workspace.editor.insertPlainText("NO MEIO ")
    _esperar(app, janela)
    assert "NO MEIO" not in _texto(edicao)
    assert "NO MEIO" in _copia(janela)


def test_se_a_copia_da_chegada_falha_nao_recria(app, janela, edicao, monkeypatch):  # noqa: F811
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: avisos.append(a[2]))
    janela._reimportar_editorial("impressas")
    edicao.workspace.editor.insertPlainText("NO MEIO ")

    def disco_cheio(*_a, **_k):
        raise OSError("disco cheio")
    with monkeypatch.context() as m:            # só a cópia falha: o projeto ainda grava ao fechar
        m.setattr(edicao_texto_na_janela, "salvar", disco_cheio)
        _esperar(app, janela)
    assert avisos and "NO MEIO" in _texto(edicao)


def test_recriar_duas_vezes_le_uma(app, janela, edicao, monkeypatch):  # noqa: F811
    threads = _anotar_a_thread(monkeypatch, exportar, "paginas_do_projeto")
    janela._reimportar_editorial("impressas")
    janela._reimportar_editorial("impressas")
    _esperar(app, janela)
    assert len(threads) == 1
    janela._reimportar_editorial("impressas")       # acabou: dá para pedir de novo
    _esperar(app, janela)
    assert len(threads) == 2


@pytest.mark.erro_esperado
def test_recriar_que_falha_avisa_e_deixa_a_edicao(app, janela, edicao, monkeypatch):  # noqa: F811
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: avisos.append(a[2]))
    edicao.workspace.editor.insertPlainText("DIGITADO ")

    def quebrada(*_a, **_k):
        raise ValueError("a página 3 não abriu")
    with monkeypatch.context() as m:
        m.setattr(exportar, "paginas_do_projeto", quebrada)
        janela._reimportar_editorial("impressas")
        _esperar(app, janela)
    assert "a página 3 não abriu" in avisos[0]
    assert "DIGITADO" in _texto(edicao) and not edicao.recriando


# ---------------------------------------------------------------- uma página só

def _anotar_a_leitura(monkeypatch):
    """A thread em que cada página foi lida sozinha (a recriada e a conferida)."""
    original, threads = exportar.paginas_do_projeto, []

    def anotada(*a, **k):
        threads.append(threading.current_thread())
        return original(*a, **k)
    monkeypatch.setattr(exportar, "paginas_do_projeto", anotada)
    return threads


def test_recriar_a_pagina_le_fora_da_tela(app, janela, edicao, monkeypatch):  # noqa: F811
    threads = _anotar_a_leitura(monkeypatch)
    ws = edicao.workspace
    pid = ws.pid_da_pagina(0)
    dados = ws.documento.paginas_de_origem[pid]
    ws.documento.paginas_de_origem[pid] = {}            # os de uma leitura de antes
    janela._reimportar_editorial(0)
    assert "Recriando a página 1" in ws.estado.text()
    ws.editor.insertPlainText("NO MEIO ")
    _esperar(app, janela)
    assert threads and threading.main_thread() not in threads
    assert "Texto da leitura" in _texto(edicao) and "NO MEIO" not in _texto(edicao)
    assert "NO MEIO" in _copia(janela)
    assert ws.documento.paginas_de_origem[pid] == dados
    assert ws.aviso_de_origem.isHidden() and not edicao.recriando
    ws.desfazer()
    assert "NO MEIO" in _texto(edicao)


def test_a_pagina_recriada_e_achada_se_a_numeracao_mudou(app, janela, edicao):  # noqa: F811
    ws = edicao.workspace
    janela._reimportar_editorial(0)
    ws.documento.elements[:0] = [ElementoEditorial("paragraph", propriedades={"text": "Capa"}),
                                 ElementoEditorial("page_break")]
    ws.ir_para_pagina(0)
    assert ws.pid_da_pagina(0) == ws.pid_da_pagina(1)   # a capa, sem origem, também se diz a 0
    _esperar(app, janela)
    assert _texto(edicao) == "Capa"
    ws.ir_para_pagina(1)
    assert "Texto da leitura" in _texto(edicao)


def test_a_pagina_que_saiu_no_meio_da_leitura_nao_troca_outra(app, janela, edicao):  # noqa: F811
    ws = edicao.workspace
    janela._reimportar_editorial(0)
    ws.documento.elements[:] = [ElementoEditorial("paragraph", propriedades={"text": "Outra"})]
    ws.ir_para_pagina(0)
    _esperar(app, janela)
    assert _texto(edicao) == "Outra"
    assert "não foi recriada" in ws.estado.text() and not edicao.recriando


@pytest.mark.erro_esperado
def test_recriar_a_pagina_que_falha_avisa_e_a_deixa(app, janela, edicao, monkeypatch):  # noqa: F811
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: avisos.append(a[2]))
    edicao.workspace.editor.insertPlainText("DIGITADO ")

    def quebrada(*_a, **_k):
        raise ValueError("a página não abriu")
    with monkeypatch.context() as m:
        m.setattr(exportar, "paginas_do_projeto", quebrada)
        janela._reimportar_editorial(0)
        _esperar(app, janela)
    assert "a página não abriu" in avisos[0]
    assert "DIGITADO" in _texto(edicao) and not edicao.recriando


def test_conferir_a_leitura_nao_para_a_tela(app, janela, edicao, monkeypatch):  # noqa: F811
    _esperar(app, janela)
    threads = _anotar_a_leitura(monkeypatch)
    aviso = edicao.workspace.aviso_de_origem
    aviso.esquecer()
    aviso.conferir()
    _esperar(app, janela)
    assert threads and threading.main_thread() not in threads
    aviso.esquecer()
    aviso.conferir()
    _fechar(janela)                                     # a resposta chega sem a janela
    app.processEvents()
    _esperar(app, janela)


def test_fechar_a_edicao_durante_a_leitura_nao_a_reabre(app, janela, edicao):  # noqa: F811
    janela._reimportar_editorial("impressas")
    _fechar(janela)
    _esperar(app, janela)
    assert getattr(janela, "_janela_edicao_texto", None) is not edicao


@pytest.mark.parametrize("formato", ["docx", "epub", "html", "pdf"])
def test_exportar_sai_fora_da_tela(app, janela, edicao, tmp_path, monkeypatch, formato):  # noqa: F811
    destino = tmp_path / f"saida.{formato}"
    _escolher(monkeypatch, destino)
    threads = []
    original = te._EXPORTADORES[formato]
    monkeypatch.setitem(te._EXPORTADORES, formato, lambda *a, **k: (
        threads.append(threading.current_thread()), original(*a, **k)))
    edicao.workspace.editor.insertPlainText("ANTES ")
    janela._exportar_editorial(formato)
    edicao.workspace.editor.insertPlainText("DEPOIS ")
    _esperar(app, janela)
    assert threads[0] is not threading.main_thread()
    assert ee.validar_exportacao(destino, formato) == []
    texto = _texto_do_arquivo(destino, formato)
    assert "ANTES" in texto and "DEPOIS" not in texto
    assert "DEPOIS" in _texto(edicao)
    assert "Exportado" in edicao.workspace.estado.text()


def _texto_do_arquivo(caminho, formato):
    if formato == "html":
        return caminho.read_text(encoding="utf-8")
    if formato == "pdf":
        with fitz.open(caminho) as pdf:
            return "".join(pagina.get_text() for pagina in pdf)
    with zipfile.ZipFile(caminho) as z:
        return "".join(z.read(n).decode("utf-8") for n in z.namelist()
                       if n.endswith(("xml", "html")))


@pytest.mark.parametrize("formato", ["docx", "epub", "html", "pdf"])
def test_exportar_avisa_do_que_faltou(app, janela, edicao, tmp_path, monkeypatch, formato):  # noqa: F811
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: avisos.append(a[2]))
    monkeypatch.setattr(te.QFontDatabase, "hasFamily", lambda nome: nome != "Fonte Rara")
    documento = edicao.workspace.documento
    documento.inserir(ElementoEditorial("image", propriedades={"resource": "sumiu.png"}))
    documento.inserir(ElementoEditorial("paragraph", propriedades={
        "text": "rara", "formatos": [[0, 4, {"fonte": "Fonte Rara"}]]}))
    _escolher(monkeypatch, tmp_path / f"saida.{formato}")
    janela._exportar_editorial(formato)
    _esperar(app, janela)
    assert len(avisos) == 1
    assert "1 imagem(ns) sem o arquivo" in avisos[0] and "Fonte Rara" in avisos[0]
    assert "1 imagem(ns) sem o arquivo" in edicao.workspace.estado.text()


def test_exportar_sem_falta_nao_abre_aviso(app, janela, edicao, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: pytest.fail(a[2]))
    edicao.workspace.documento.inserir(ElementoEditorial(
        "diagram", propriedades={"fen": "8/8/8/4k3/8/8/4K3/8 w - - 0 1", "resource": "x.png"}))
    _escolher(monkeypatch, tmp_path / "saida.docx")
    janela._exportar_editorial("docx")
    _esperar(app, janela)
    assert "1 diagrama(s) desenhado(s) de novo" in edicao.workspace.estado.text()


@pytest.mark.erro_esperado
def test_exportar_que_falha_avisa(app, janela, edicao, tmp_path, monkeypatch):  # noqa: F811
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: avisos.append(a[2]))
    _escolher(monkeypatch, tmp_path / "saida.docx")

    def quebrado(*_a, **_k):
        raise OSError("sem espaço")
    monkeypatch.setitem(te._EXPORTADORES, "docx", quebrado)
    janela._exportar_editorial("docx")
    _esperar(app, janela)
    assert "sem espaço" in avisos[0]
    assert "Não foi exportado" in edicao.workspace.estado.text()


def test_fechar_a_edicao_durante_a_exportacao_termina_o_arquivo(
        app, janela, edicao, tmp_path, monkeypatch):  # noqa: F811
    destino = tmp_path / "saida.docx"
    _escolher(monkeypatch, destino)
    janela._exportar_editorial("docx")
    _fechar(janela)
    _esperar(app, janela)
    assert ee.validar_exportacao(destino, "docx") == []


def test_o_pdf_de_fora_da_tela_e_igual_ao_da_tela(app, janela, edicao, tmp_path, monkeypatch):  # noqa: F811
    ws = edicao.workspace
    foto = QImage(60, 40, QImage.Format.Format_RGB32)
    foto.fill(QColor("#a03050"))
    foto.save(str(tmp_path / "foto.png"))
    assert extras.inserir_imagem(ws, tmp_path / "foto.png")
    ws.documento.inserir(ElementoEditorial(
        "diagram", propriedades={"fen": "8/8/8/4k3/8/8/4K3/8 w - - 0 1", "legenda": "Reis"}))
    ws.impressao.gravar_pdf(str(tmp_path / "tela.pdf"))
    _escolher(monkeypatch, tmp_path / "fora.pdf")
    janela._exportar_editorial("pdf")
    _esperar(app, janela)
    folhas = [_folhas(tmp_path / nome) for nome in ("tela.pdf", "fora.pdf")]
    assert folhas[0] == folhas[1]
    with fitz.open(tmp_path / "fora.pdf") as pdf:
        assert any(pagina.get_images() for pagina in pdf)


def _folhas(caminho):
    with fitz.open(caminho) as pdf:
        return [pagina.get_pixmap(dpi=72).samples for pagina in pdf]


# ---------------------------------------------------------------- a edição de um importador antigo

@pytest.fixture
def antiga(app, janela):  # noqa: F811
    """Um livro lido, com a edição gravada pelo importador 1; o arquivo dela."""
    janela.pagina._gravar(_escrever(janela, "Texto da leitura"))
    janela.abrir_modo_edicao_texto()
    _esperar(app, janela)
    documento = janela._janela_edicao_texto.workspace.documento.clonar()
    _fechar(janela)
    app.processEvents()
    for elemento in documento.elements:
        elemento.metadados["importador"] = 1
        if elemento.propriedades.get("text"):
            elemento.propriedades["text"] = elemento.metadados["texto_origem"] = "Texto antigo"
    destino = janela.projeto.pasta / "edicao" / "documento-editorial.json"
    salvar(documento, destino, backup=False)
    yield destino
    _fechar(janela)


def _editar_a_antiga(destino):
    documento = abrir(destino)
    for elemento in documento.elements:
        if elemento.propriedades.get("text"):
            elemento.propriedades["text"] = "Texto antigo editado"
    salvar(documento, destino, backup=False)


def _perguntas(monkeypatch, resposta):
    feitas = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **_k: feitas.append(a[2]) or resposta)
    return feitas


def test_a_edicao_antiga_e_atualizada_fora_da_tela(app, janela, antiga, monkeypatch):  # noqa: F811
    perguntas = _perguntas(monkeypatch, QMessageBox.StandardButton.No)
    threads = _anotar_a_thread(monkeypatch, exportar, "paginas_do_projeto")
    janela.abrir_modo_edicao_texto()
    assert getattr(janela, "_janela_edicao_texto", None) is None      # abre quando o livro chega
    janela.abrir_modo_edicao_texto()                                  # e pedir de novo não lê duas
    _esperar(app, janela)
    assert not perguntas
    assert [t is threading.main_thread() for t in threads] == [False]
    assert "Texto da leitura" in _texto(janela._janela_edicao_texto)
    assert "Texto antigo" in _copia(janela)
    assert "Texto antigo" not in antiga.read_text(encoding="utf-8")


def test_a_edicao_antiga_mexida_so_e_trocada_com_o_sim(app, janela, antiga, monkeypatch):  # noqa: F811
    _editar_a_antiga(antiga)
    perguntas = _perguntas(monkeypatch, QMessageBox.StandardButton.No)
    janela.abrir_modo_edicao_texto()
    assert len(perguntas) == 1
    assert "Texto antigo editado" in _texto(janela._janela_edicao_texto)
    _fechar(janela)
    app.processEvents()
    _perguntas(monkeypatch, QMessageBox.StandardButton.Yes)
    janela.abrir_modo_edicao_texto()
    _esperar(app, janela)
    assert "Texto da leitura" in _texto(janela._janela_edicao_texto)
    assert "Texto antigo editado" in _copia(janela)


def test_sem_a_copia_a_edicao_antiga_nao_e_trocada(app, janela, antiga, monkeypatch):  # noqa: F811
    avisos, antes = [], antiga.read_bytes()
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: avisos.append(a[2]))

    def disco_cheio(*_a, **_k):
        raise OSError("disco cheio")
    with monkeypatch.context() as m:
        m.setattr(edicao_texto_na_janela, "salvar", disco_cheio)
        janela.abrir_modo_edicao_texto()
        _esperar(app, janela)
    assert "disco cheio" in avisos[0] and antiga.read_bytes() == antes


@pytest.mark.erro_esperado
def test_a_edicao_antiga_que_nao_da_para_recriar_abre_como_esta(
        app, janela, antiga, monkeypatch):  # noqa: F811
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: avisos.append(a[2]))

    def quebrada(*_a, **_k):
        raise ValueError("a página 3 não abriu")
    with monkeypatch.context() as m:
        m.setattr(exportar, "paginas_do_projeto", quebrada)
        janela.abrir_modo_edicao_texto()
        _esperar(app, janela)
    assert "a página 3 não abriu" in avisos[0]
    assert "Texto antigo" in _texto(janela._janela_edicao_texto)
