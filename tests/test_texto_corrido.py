"""A edição em texto corrido: as linhas do parágrafo juntas, o "Corpo" justificado e com recuo;
ou com as linhas do impresso, como era. A escolha fica no documento, e recriar uma página e o
aviso de página mudada leem do mesmo jeito."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication

from abbychess.app import editor_rico as er
from abbychess.app import pagina_editorial as pe
from abbychess.app.edicao_texto_na_janela import linhas_da_edicao_nova
from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.exportador_editorial import exportar_html
from abbychess.importador_editorial import importar_paginas
from abbychess.modelo_editorial import (LINHAS_CORRIDAS, LINHAS_IMPRESSAS, DocumentoEditorial,
                                        ElementoEditorial, novo_documento)
from core.pagina import PaginaExtraida, Paragrafo

from tests.ajudantes import _escrever, _esperar
from tests.fixturas_janela import janela  # noqa: F401


def _corrido(*textos):
    paginas = [PaginaExtraida(numero=0, blocos=[Paragrafo(t) for t in textos])]
    return importar_paginas("livro", paginas, linhas=LINHAS_CORRIDAS)


# ----------------------------------------------------------------------
# O documento
# ----------------------------------------------------------------------

def test_o_modo_vai_ao_arquivo_e_o_documento_de_antes_tem_as_linhas_impressas():
    corrido = _corrido("Um texto.")
    assert DocumentoEditorial.from_dict(corrido.to_dict()).linhas == LINHAS_CORRIDAS
    impresso = novo_documento("livro")
    assert "lines" not in impresso.to_dict()
    assert DocumentoEditorial.from_dict(impresso.to_dict()).linhas == LINHAS_IMPRESSAS
    assert impresso.styles["Corpo"]["align"] == "left"


def test_um_modo_desconhecido_e_recusado():
    with pytest.raises(ValueError, match="linhas"):
        DocumentoEditorial("livro", linhas="tortas")


def test_o_html_leva_o_justificado_so_ao_corpo():
    documento = _corrido("Um texto.")
    documento.inserir(ElementoEditorial("paragraph", propriedades={"text": "12"}, estilo="Rodapé"))
    html = exportar_html(documento, titulo="T")
    assert "p[data-corpo]{text-align:justify;text-indent:13.2pt}" in html
    assert html.count("<p class='editorial-style' data-corpo") == 1
    assert "p[data-corpo]{" not in exportar_html(
        importar_paginas("l", [PaginaExtraida(0, [Paragrafo("x")])]), titulo="T")


# ----------------------------------------------------------------------
# O editor
# ----------------------------------------------------------------------

def _bloco(ws, texto):
    bloco = ws.editor.document().begin()
    while bloco.isValid() and texto not in bloco.text():
        bloco = bloco.next()
    assert bloco.isValid()
    return bloco


def test_o_corpo_corrido_abre_justificado_e_a_leitura_nao_grava_o_que_e_do_estilo(qtbot):
    ws = WorkspaceEdicaoTexto(_corrido("Um texto."))
    qtbot.addWidget(ws)
    fmt = _bloco(ws, "Um texto").blockFormat()
    assert fmt.alignment() & Qt.AlignmentFlag.AlignJustify
    assert fmt.textIndent() == pytest.approx(13.2)
    [item] = pe.ler_pagina(ws.editor.document(), ws.documento.styles, 1.0)
    assert not item["props_bloco"]


def test_tirar_o_recuo_do_estilo_se_guarda_e_ligar_de_novo_volta_ao_dele(qtbot):
    ws = WorkspaceEdicaoTexto(_corrido("Um texto."))
    qtbot.addWidget(ws)
    corpo = er.aspecto(ws.documento.styles, "Corpo")
    ws.paragrafos.recuo_da_primeira_linha()
    assert er.props_do_bloco(_bloco(ws, "Um texto"), corpo, 1.0) == {"recuo_primeira": 0.0}
    ws.paragrafos.recuo_da_primeira_linha()
    assert er.props_do_bloco(_bloco(ws, "Um texto"), corpo, 1.0) == {}


def test_desfazer_a_troca_do_livro_volta_o_modo_e_o_estilo(qtbot):
    ws = WorkspaceEdicaoTexto(novo_documento("livro"))
    qtbot.addWidget(ws)
    ws.substituir_documento(_corrido("Um texto."))
    assert ws.documento.linhas == LINHAS_CORRIDAS
    ws.desfazer()
    assert ws.documento.linhas == LINHAS_IMPRESSAS
    assert ws.documento.styles["Corpo"]["align"] == "left"


# ----------------------------------------------------------------------
# Na janela
# ----------------------------------------------------------------------

def _abrir(app, janela, *linhas):
    janela.pagina._gravar(_escrever(janela, *linhas))
    janela.abrir_modo_edicao_texto()
    _esperar(app, janela)
    return janela._janela_edicao_texto


def _fechar(edicao):
    edicao.workspace.sujo = False
    edicao.close()


def test_a_edicao_nova_abre_corrida_sem_o_hifen_e_sem_aviso_de_pagina_mudada(app, janela):
    edicao = _abrir(app, janela, "as brancas ga-", "nham o final")
    ws = edicao.workspace
    assert "as brancas ganham o final" in ws.editor.toPlainText()
    QApplication.sendEvent(edicao, QEvent(QEvent.Type.WindowActivate))
    assert ws.aviso_de_origem.isHidden()
    _fechar(edicao)


def test_recriar_como_impresso_troca_as_linhas_e_a_escolha_e_lembrada(app, janela):
    edicao = _abrir(app, janela, "as brancas ga-", "nham o final")
    ws = edicao.workspace
    ws.acoes["reimportar_impresso"].trigger()               # a pergunta responde "sim" (fixture)
    _esperar(app, janela)
    assert "as brancas ga-\nnham o final" in ws.editor.toPlainText()
    assert ws.documento.linhas == LINHAS_IMPRESSAS
    assert linhas_da_edicao_nova(janela.config) == LINHAS_IMPRESSAS
    QApplication.sendEvent(edicao, QEvent(QEvent.Type.WindowActivate))
    _esperar(app, janela)
    assert ws.aviso_de_origem.isHidden()

    ws.acoes["reimportar_pagina"].trigger()                 # a página segue o modo do documento
    _esperar(app, janela)
    assert "as brancas ga-\nnham o final" in ws.editor.toPlainText()
    ws.acoes["reimportar_livro"].trigger()
    _esperar(app, janela)
    assert "as brancas ganham o final" in ws.editor.toPlainText()
    assert linhas_da_edicao_nova(janela.config) == LINHAS_CORRIDAS
    _fechar(edicao)
