"""A página cuja leitura mudou depois da edição ganha aviso, com "Manter" ou "Recriar esta
página" (roadmap M6). A revisão de cada página (`source_revision`) é a do texto que a edição
importou; a da leitura de agora vem de quem abre o modo, por página, quando ela aparece."""

from __future__ import annotations

from core.pagina import PaginaExtraida, Paragrafo

from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.importador_editorial import importar_paginas
from abbychess.pagina_mudada import manter_pagina, pagina_mudou, revisao_da_leitura

from tests.ajudantes import _esperar
from tests.fixturas_janela import janela  # noqa: F401


def _paginas(*textos):
    return [PaginaExtraida(numero=n, blocos=[Paragrafo(t)]) for n, t in enumerate(textos)]


def _documento():
    return importar_paginas("livro", _paginas("Primeira página.", "Segunda página."))


# ----------------------------------------------------------------------
# A regra, sem Qt
# ----------------------------------------------------------------------

def test_a_pagina_mudou_quando_a_revisao_da_leitura_e_outra():
    documento = _documento()
    igual = revisao_da_leitura(_paginas("Primeira página.")[0])
    outra = revisao_da_leitura(_paginas("Primeira página corrigida.")[0])
    assert not pagina_mudou(documento, 0, igual)
    assert pagina_mudou(documento, 0, outra)


def test_a_pagina_que_a_edicao_nao_tem_nao_mudou():
    assert not pagina_mudou(_documento(), 7, "qualquer")
    assert not pagina_mudou(_documento(), 0, None)


def test_manter_guarda_a_revisao_nova():
    documento = _documento()
    manter_pagina(documento, 1, "nova")
    assert documento.source_revision[1] == "nova"
    assert not pagina_mudou(documento, 1, "nova")


# ----------------------------------------------------------------------
# A barra no workspace
# ----------------------------------------------------------------------

def _workspace(qtbot, revisoes):
    pedidas = []

    def ler(pid, _gravada, _linhas, chegou):
        pedidas.append(pid)
        chegou(revisoes.get(pid))

    documento = _documento()
    ws = WorkspaceEdicaoTexto(documento)
    qtbot.addWidget(ws)
    ws.ler_revisao = ler
    ws.aviso_de_origem.conferir()
    return ws, documento, pedidas


def test_a_pagina_mudada_mostra_o_aviso(qtbot):
    ws, _documento_, _ = _workspace(qtbot, {0: "outra"})
    assert not ws.aviso_de_origem.isHidden()
    assert "página 1" in ws.aviso_de_origem.texto.text()


def test_a_pagina_sem_mudanca_nao_mostra_o_aviso(qtbot):
    documento = _documento()
    ws, _d, _ = _workspace(qtbot, {0: documento.source_revision[0]})
    assert ws.aviso_de_origem.isHidden()


def test_o_aviso_acompanha_a_pagina_e_le_cada_uma_uma_vez(qtbot):
    ws, _d, pedidas = _workspace(qtbot, {1: "outra"})
    assert ws.aviso_de_origem.isHidden()
    ws.ir_para_pagina(1)
    assert not ws.aviso_de_origem.isHidden()
    ws.ir_para_pagina(0)
    ws.ir_para_pagina(1)
    assert pedidas.count(1) == 1
    ws.aviso_de_origem.esquecer()             # a janela voltou a ter o foco: a leitura pode ter mudado
    ws.aviso_de_origem.conferir()
    assert pedidas.count(1) == 2


def test_manter_tira_o_aviso_e_se_desfaz(qtbot):
    ws, documento, _ = _workspace(qtbot, {0: "outra"})
    antes = documento.source_revision[0]
    ws.aviso_de_origem.manter.click()
    assert ws.aviso_de_origem.isHidden()
    assert documento.source_revision[0] == "outra"
    assert ws.sujo
    ws.desfazer()
    assert ws.documento.source_revision[0] == antes
    assert not ws.aviso_de_origem.isHidden()


def test_recriar_pede_a_pagina_a_quem_abriu_o_modo(qtbot):
    ws, _d, _ = _workspace(qtbot, {0: "outra"})
    with qtbot.waitSignal(ws.reimportar_solicitado) as sinal:
        ws.aviso_de_origem.recriar.click()
    assert sinal.args == [0]


def test_recriar_a_pagina_guarda_a_revisao_da_leitura(qtbot):
    ws, documento, _ = _workspace(qtbot, {0: "outra"})
    from abbychess.importador_editorial import elementos_da_pagina
    nova = _paginas("Primeira página corrigida.")[0]
    ws.substituir_pagina(0, elementos_da_pagina("livro", nova), revisao=revisao_da_leitura(nova))
    assert documento.source_revision[0] == revisao_da_leitura(nova)
    assert "corrigida" in ws.editor.toPlainText()


def _workspace_que_espera(qtbot):
    """A leitura que demora: cada pedido fica em `pedidos`, e o teste responde."""
    pedidos = []
    ws = WorkspaceEdicaoTexto(_documento())
    qtbot.addWidget(ws)
    ws.ler_revisao = lambda pid, _gravada, _linhas, chegou: pedidos.append((pid, chegou))
    ws.aviso_de_origem.conferir()
    return ws, pedidos


def _responder(pedidos, revisao):
    pid, chegou = pedidos.pop(0)
    chegou(revisao)
    return pid


def test_um_pedido_por_vez_e_depois_so_a_pagina_da_tela(qtbot):
    ws, pedidos = _workspace_que_espera(qtbot)
    ws.ir_para_pagina(1)
    ws.ir_para_pagina(0)
    ws.ir_para_pagina(1)
    assert [pid for pid, _c in pedidos] == [0]
    assert _responder(pedidos, "outra") == 0
    assert ws.aviso_de_origem.isHidden()                # a resposta era da página 0
    assert _responder(pedidos, "outra") == 1
    assert not ws.aviso_de_origem.isHidden() and not pedidos
    ws.ir_para_pagina(0)
    assert not ws.aviso_de_origem.isHidden() and not pedidos


def test_de_volta_ao_foco_o_aviso_fica_ate_a_leitura_chegar(qtbot):
    ws, pedidos = _workspace_que_espera(qtbot)
    igual = ws.documento.source_revision[0]
    _responder(pedidos, "outra")
    ws.aviso_de_origem.esquecer()
    ws.aviso_de_origem.conferir()
    assert not ws.aviso_de_origem.isHidden()
    _responder(pedidos, igual)
    assert ws.aviso_de_origem.isHidden() and not pedidos


def test_a_leitura_pedida_antes_do_foco_e_refeita(qtbot):
    ws, pedidos = _workspace_que_espera(qtbot)
    ws.aviso_de_origem.esquecer()                       # com a primeira ainda no meio
    ws.aviso_de_origem.conferir()
    _responder(pedidos, ws.documento.source_revision[0])
    assert len(pedidos) == 1
    _responder(pedidos, "outra")
    assert not ws.aviso_de_origem.isHidden() and not pedidos


def test_a_leitura_que_falha_nao_e_pedida_sem_parar(qtbot):
    ws, pedidos = _workspace_que_espera(qtbot)
    _responder(pedidos, None)
    assert ws.aviso_de_origem.isHidden() and not pedidos


def test_recriar_outra_pagina_nao_mexe_na_da_tela(qtbot):
    from abbychess.importador_editorial import elementos_da_pagina

    ws = WorkspaceEdicaoTexto(_documento())
    qtbot.addWidget(ws)
    ws.ir_para_pagina(1)
    ws.editor.insertPlainText("DIGITADO ")
    cursor = ws.editor.textCursor().position()
    nova = _paginas("Primeira corrigida.")[0]
    ws.substituir_pagina(0, elementos_da_pagina("livro", nova), dados={"colunas": 3})
    assert ws.pagina_atual == 1 and ws.editor.textCursor().position() == cursor
    assert ws.editor.toPlainText() == "DIGITADO Segunda página."
    assert ws.documento.paginas_de_origem[0] == {"colunas": 3}
    ws.ir_para_pagina(0)
    assert ws.editor.toPlainText() == "Primeira corrigida."


# ----------------------------------------------------------------------
# Na janela: a leitura de verdade, o foco de volta e o Recriar
# ----------------------------------------------------------------------

def _ler(janela, texto):
    """A página do livro com `texto` na leitura, gravada no projeto."""
    from tests.ajudantes import _escrever
    janela.pagina._gravar(_escrever(janela, texto))


def test_na_janela_a_pagina_corrigida_no_ocr_ganha_aviso_e_se_recria(app, janela):
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication

    _ler(janela, "Texto da leitura")
    janela.abrir_modo_edicao_texto()
    _esperar(app, janela)                              # a primeira abertura importa fora da tela
    edicao = janela._janela_edicao_texto
    ws = edicao.workspace
    assert ws.aviso_de_origem.isHidden()

    _ler(janela, "Texto corrigido depois")             # na janela do OCR, com a edição aberta
    QApplication.sendEvent(edicao, QEvent(QEvent.Type.WindowActivate))
    _esperar(app, janela)
    assert not ws.aviso_de_origem.isHidden()

    ws.aviso_de_origem.recriar.click()                 # a pergunta responde "sim" (fixture)
    _esperar(app, janela)
    assert "corrigido" in ws.editor.toPlainText()
    assert ws.aviso_de_origem.isHidden()
    ws.sujo = False                                    # fechar sem a pergunta de gravar
    edicao.close()
