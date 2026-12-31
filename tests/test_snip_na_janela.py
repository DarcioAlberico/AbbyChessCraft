"""O Snip na janela: o botão liga o modo, cada arraste na Imagem marca um pedaço numerado, o
Backspace tira o último, o Enter (ou o botão de novo) aplica num passo do desfazer, e o Esc
cancela sem mudar a página."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from tests.ajudantes import _esperar, sem_modelo  # noqa: E402
from tests.fixturas_paginas_na_janela import janela  # noqa: E402,F401,F811

ALTO, BAIXO = (40, 60, 500, 200), (40, 400, 500, 560)


def _arrastar(j, caixa):
    porta = j.visor.viewport()
    inicio = j.visor.mapFromScene(QPointF(*caixa[:2]))
    fim = j.visor.mapFromScene(QPointF(*caixa[2:]))
    QTest.mousePress(porta, Qt.MouseButton.LeftButton, pos=inicio)
    QTest.mouseMove(porta, fim)
    QTest.mouseRelease(porta, Qt.MouseButton.LeftButton, pos=fim)
    QApplication.processEvents()


def _ligar(j):
    j.acao_snip.trigger()
    QApplication.processEvents()
    assert j.acao_snip.isChecked() and j.visor.modo_snip


def _do_usuario(j):
    return sorted((z.ordem, z.caixa) for z in j.areas.zonas if not z.automatica)


def test_o_botao_liga_o_modo_com_rotulo_e_cursor(janela):  # noqa: F811
    j = janela
    assert j.acao_snip.isEnabled()
    _ligar(j)
    assert j.modo_do_arraste.rotulo.text() == "Snip · Esc sai"
    assert j.visor.viewport().cursor().shape() == Qt.CursorShape.BitmapCursor


def test_cada_arraste_marca_um_pedaco_numerado(janela):  # noqa: F811
    j = janela
    _ligar(j)
    _arrastar(j, ALTO)
    _arrastar(j, BAIXO)
    assert len(j.snip.caixas) == 2
    rotulos = [i.text() for i in j.visor._itens_do_snip if hasattr(i, "text")]
    assert rotulos == ["1", "2"]
    aviso = j.statusBar().currentMessage()
    assert aviso.startswith("Snip 2 marcado") and "Esc cancela" in aviso and "{" not in aviso
    assert j.areas.zonas == [] or all(z.automatica for z in j.areas.zonas)   # nada aplicado


def test_o_backspace_tira_o_ultimo(janela):  # noqa: F811
    j = janela
    _ligar(j)
    _arrastar(j, ALTO)
    _arrastar(j, BAIXO)
    QTest.keyClick(j.visor, Qt.Key.Key_Backspace)
    assert len(j.snip.caixas) == 1
    assert [i.text() for i in j.visor._itens_do_snip if hasattr(i, "text")] == ["1"]


def test_o_enter_aplica_na_ordem_marcada_e_o_desfazer_volta(janela):  # noqa: F811
    j = janela
    antes = list(j.areas.zonas)
    _ligar(j)
    _arrastar(j, BAIXO)                                      # o de baixo primeiro
    _arrastar(j, ALTO)
    QTest.keyClick(j.visor, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert not j.acao_snip.isChecked() and not j.visor.modo_snip
    usuario = _do_usuario(j)
    assert len(usuario) == 2
    (o1, c1), (o2, c2) = usuario
    assert o1 < o2 and c1[1] > c2[1]                         # o de baixo lê antes
    assert j.visor._itens_do_snip == []
    assert j.acao_desfazer.text().startswith("Desfazer: Snip")
    j.acao_desfazer.trigger()
    assert list(j.areas.zonas) == antes


def test_o_botao_de_novo_tambem_aplica(janela):  # noqa: F811
    j = janela
    _ligar(j)
    _arrastar(j, ALTO)
    j.acao_snip.trigger()
    assert len(_do_usuario(j)) == 1


def test_o_esc_cancela_sem_mudar_a_pagina(janela):  # noqa: F811
    j = janela
    antes = list(j.areas.zonas)
    _ligar(j)
    _arrastar(j, ALTO)
    j.fechar_sobreposicao()                                  # o Esc
    QApplication.processEvents()
    assert not j.acao_snip.isChecked()
    assert list(j.areas.zonas) == antes and j.snip.caixas == []
    assert j.visor._itens_do_snip == []


def test_trocar_de_modo_aplica_o_que_foi_marcado(janela):  # noqa: F811
    j = janela
    _ligar(j)
    _arrastar(j, ALTO)
    j.acao_borracha.trigger()
    QApplication.processEvents()
    assert not j.acao_snip.isChecked() and j.acao_borracha.isChecked()
    assert len(_do_usuario(j)) == 1


def test_reconhecer_com_o_snip_ligado_le_pelos_pedacos_marcados(janela, monkeypatch):  # noqa: F811
    """Os pedaços marcados e, sem Enter, Reconhecer página (Aagaard p. 16, a grade refeita na
    vertical): a leitura ia pelas áreas de antes, os pedaços ficavam só desenhados, e o
    Documento voltava à ordem antiga. Eles viram as áreas antes de ler, na ordem marcada."""
    j = janela
    lidas = []
    monkeypatch.setattr(j.pagina.leitura, "reconhecer",
                        lambda: lidas.append(_do_usuario(j)))
    _ligar(j)
    _arrastar(j, BAIXO)                                      # o de baixo primeiro
    _arrastar(j, ALTO)
    j.reconhecer()
    QApplication.processEvents()
    assert not j.acao_snip.isChecked() and j.snip.caixas == []
    assert len(lidas) == 1 and len(lidas[0]) == 2            # leu já com os dois snips
    (o1, c1), (o2, c2) = lidas[0]
    assert o1 < o2 and c1[1] > c2[1]                         # o de baixo lê antes


def test_a_tecla_i_marca_imagem_e_os_glifos_dela_saem_num_passo(janela):  # noqa: F811
    """A capa com o título em letras grandes (Aagaard, p. 1): o pedaço marcado como imagem
    vira área de imagem, e os glifos lidos nele saem da página no mesmo passo do desfazer."""
    from abbychess import zonas as zn
    from tests.ajudantes import _escrever

    j = janela
    pagina = _escrever(j, "alfa", "beta", "gama", "delta")    # linhas em y 20, 80, 140, 200
    antes = [(b.gid, b.entry.char) for b in pagina.boxes]
    assert j.acoes_do_menu_do_snip["figura"].text() == "Imagem\tI"
    _ligar(j)
    QTest.keyClick(j.visor, Qt.Key.Key_I)
    assert j.snip.funcao_seguinte == "figura"
    _arrastar(j, (10, 70, 500, 180))                          # beta e gama
    assert [i.text() for i in j.visor._itens_do_snip if hasattr(i, "text")] == ["1 · Imagem"]
    QTest.keyClick(j.visor, Qt.Key.Key_Return)
    QApplication.processEvents()
    imagens = [z for z in j.areas.zonas if z.snip]
    assert [(z.tipo, z.funcao) for z in imagens] == [(zn.IMAGEM, "figura")]
    assert "".join(b.entry.char for b in j.pagina.modelo.boxes) == "alfadelta"
    j.acao_desfazer.trigger()
    assert [(b.gid, b.entry.char) for b in j.pagina.modelo.boxes] == antes
    assert not any(z.snip for z in j.areas.zonas)


def _marcar(j, tecla, caixa):
    _ligar(j)
    QTest.keyClick(j.visor, tecla)
    _arrastar(j, caixa)


def _texto(j) -> str:
    return "".join(b.entry.char for b in j.pagina.modelo.boxes)


def test_a_tecla_x_ignora_o_pedaco_com_os_glifos_e_o_diagrama_num_passo(janela):  # noqa: F811
    from abbychess import diagramas as dg, zonas as zn
    from tests.ajudantes import _escrever

    j = janela
    pagina = _escrever(j, "alfa", "beta", "gama", "delta")
    falso, bom = (100, 80, 180, 160), (100, 300, 300, 500)
    pagina.tabuleiros = [falso, bom]
    pagina.diagramas = dg.com_ids(dg.para_caixas([falso, bom], []))
    _marcar(j, Qt.Key.Key_X, (10, 70, 500, 180))              # beta, gama e o falso diagrama
    assert [i.text() for i in j.visor._itens_do_snip if hasattr(i, "text")] == ["1 · Ignorar"]
    QTest.keyClick(j.visor, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert [(z.tipo, z.funcao) for z in j.areas.zonas if z.snip] == [(zn.IGNORAR, "ignorar")]
    assert _texto(j) == "alfadelta"
    assert list(j.pagina.modelo.tabuleiros) == [bom]
    assert [tuple(d.caixa) for d in j.pagina.modelo.diagramas] == [bom]
    j.acao_desfazer.trigger()
    assert _texto(j) == "alfabetagamadelta"
    assert list(j.pagina.modelo.tabuleiros) == [falso, bom]
    assert len(j.pagina.modelo.diagramas) == 2


def _diagrama_marcado(j, monkeypatch, estado):
    """A página no `estado` com beta e gama sob um snip de diagrama; as áreas mandadas ler."""
    from tests.ajudantes import _escrever

    _escrever(j, "alfa", "beta", "gama", "delta").estado = estado
    lidas = []
    monkeypatch.setattr(j.pagina.leitura, "reconhecer_zona", lidas.append)
    _marcar(j, Qt.Key.Key_D, (10, 70, 500, 180))
    assert [i.text() for i in j.visor._itens_do_snip if hasattr(i, "text")] == ["1 · Diag."]
    return lidas


def test_a_tecla_d_marca_o_diagrama_e_o_enter_o_le(janela, monkeypatch):  # noqa: F811
    from abbychess import modelo, zonas as zn

    j = janela
    lidas = _diagrama_marcado(j, monkeypatch, modelo.RECONHECIDA)
    QTest.keyClick(j.visor, Qt.Key.Key_Return)
    QApplication.processEvents()
    marcadas = [z for z in j.areas.zonas if z.snip]
    assert [(z.tipo, z.funcao) for z in marcadas] == [(zn.DIAGRAMA, "diagrama")]
    assert _texto(j) == "alfadelta"
    assert lidas == marcadas


@sem_modelo
def test_o_diagrama_marcado_e_lido_de_verdade_onde_a_deteccao_nao_acha_nada(app, janela):  # noqa: F811
    """O tabuleiro nasce da área desenhada, o texto de fora fica, e o desfazer volta tudo."""
    from abbychess import modelo
    from tests.ajudantes import _escrever

    j = janela
    _escrever(j, "alfa", "beta", "gama", "delta").estado = modelo.RECONHECIDA
    _marcar(j, Qt.Key.Key_D, (100, 300, 400, 600))
    marcada = j.snip.caixas[0]
    QTest.keyClick(j.visor, Qt.Key.Key_Return)
    _esperar(app, j, 60)
    pagina = j.pagina.modelo
    assert [tuple(t) for t in pagina.tabuleiros] == [marcada]
    assert [tuple(d.caixa) for d in pagina.diagramas] == [marcada]
    assert _texto(j) == "alfabetagamadelta"
    j.acao_desfazer.trigger()                                # a leitura
    assert list(j.pagina.modelo.tabuleiros) == []
    assert any(z.snip for z in j.areas.zonas)
    j.acao_desfazer.trigger()                                # o Snip
    assert not any(z.snip for z in j.areas.zonas)


def test_o_diagrama_da_pagina_nao_lida_espera_o_reconhecer_dela(janela, monkeypatch):  # noqa: F811
    from abbychess import modelo

    j = janela
    lidas = _diagrama_marcado(j, monkeypatch, modelo.NAO_RECONHECIDA)
    QTest.keyClick(j.visor, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert lidas == []                                       # ler só a área a daria por lida
    aviso = j.statusBar().currentMessage()
    assert "lê o diagrama marcado" in aviso and "{" not in aviso


def test_sair_da_pagina_grava_o_diagrama_sem_o_ler(janela, monkeypatch):  # noqa: F811
    from abbychess import modelo, zonas as zn

    j = janela
    lidas = _diagrama_marcado(j, monkeypatch, modelo.RECONHECIDA)
    j.acao_seguinte.trigger()
    QApplication.processEvents()
    assert lidas == []
    j.acao_anterior.trigger()
    QApplication.processEvents()
    assert [z.tipo for z in j.areas.zonas if z.snip] == [zn.DIAGRAMA]


def test_trocar_de_pagina_aplica_o_que_foi_marcado_e_segue_ligado(janela):  # noqa: F811
    j = janela
    antes = list(j.areas.zonas)
    _ligar(j)
    QTest.keyClick(j.visor, Qt.Key.Key_S)
    _arrastar(j, BAIXO)
    _arrastar(j, ALTO)
    baixo, alto = j.snip.caixas
    j.acao_seguinte.trigger()
    QApplication.processEvents()
    assert j.pagina.indice == 1
    assert j.snip.caixas == [] and j.visor._itens_do_snip == []
    assert not any(z.snip for z in j.areas.zonas)            # nada passa para a outra página
    assert j.acao_snip.isChecked() and j.snip.ligado
    assert j.snip.funcao_seguinte == "subtitulo"
    j.pagina.ir_para(0)
    QApplication.processEvents()
    snips = sorted((z for z in j.areas.zonas if z.snip), key=lambda z: z.ordem)
    assert [(z.caixa, z.funcao) for z in snips] == [(baixo, "subtitulo"), (alto, "subtitulo")]
    j.acao_desfazer.trigger()
    assert list(j.areas.zonas) == antes


def test_trocar_de_pagina_sem_pedacos_nao_mexe_nas_areas(janela):  # noqa: F811
    j = janela
    antes = list(j.areas.zonas)
    _ligar(j)
    j.acao_seguinte.trigger()
    j.pagina.ir_para(0)
    assert list(j.areas.zonas) == antes


def test_fechar_o_projeto_grava_os_pedacos_marcados(janela):  # noqa: F811
    j = janela
    projeto = j.projeto
    _ligar(j)
    _arrastar(j, ALTO)
    assert j._fechar_projeto()
    assert [z.snip for z in projeto.carregar_zonas(0) if z.snip] == [True]


# ----------------------------------------------------------------------
# Trocar a função de um pedaço marcado
# ----------------------------------------------------------------------

def _rotulos(j):
    return [i.text() for i in j.visor._itens_do_snip if hasattr(i, "text")]


def test_a_letra_troca_a_funcao_do_pedaco_escolhido(janela):  # noqa: F811
    j = janela
    caixas = _tres(j)
    _clicar(j, 270, 300)                                 # o do meio
    QTest.keyClick(j.visor, Qt.Key.Key_H)
    QTest.keyClick(j.visor, Qt.Key.Key_S)                # segue escolhido: corrige de novo
    assert j.snip.caixas == caixas and j.snip.escolhido == 1
    assert _rotulos(j) == ["1", "2 · Subtít.", "3"]
    assert j.acoes_do_menu_do_snip["subtitulo"].isChecked()
    assert j.snip.funcao_seguinte is None                # a dos próximos não mudou
    j.acao_desfazer.trigger()
    assert j.snip.funcoes == [None, "titulo", None]
    j.acao_desfazer.trigger()
    assert j.snip.funcoes == [None, None, None] and j.snip.caixas == caixas
    j.acao_refazer.trigger()
    assert j.snip.funcoes == [None, "titulo", None]
    _clicar(j, 700, 700)                                 # solta: a letra volta aos próximos
    assert j.acoes_do_menu_do_snip[""].isChecked()
    QTest.keyClick(j.visor, Qt.Key.Key_K)
    assert j.snip.funcoes == [None, "titulo", None] and j.snip.funcao_seguinte == "capitulo"


def test_o_menu_troca_a_funcao_do_escolhido_e_o_enter_a_grava(janela):  # noqa: F811
    j = janela
    _tres(j)
    _clicar(j, 270, 300)
    j.acoes_do_menu_do_snip["legenda"].trigger()
    j.acoes_do_menu_do_snip["legenda"].trigger()         # a mesma: sem passo no histórico
    assert j.acao_snip.isChecked() and j.snip.funcoes == [None, "legenda", None]
    j.acao_desfazer.trigger()
    assert j.snip.funcoes == [None, None, None]
    j.acao_refazer.trigger()
    QTest.keyClick(j.visor, Qt.Key.Key_Return)
    QApplication.processEvents()
    snips = sorted((z for z in j.areas.zonas if z.snip), key=lambda z: z.ordem)
    assert [z.funcao for z in snips][1] == "legenda"


# ----------------------------------------------------------------------
# Desfazer um pedaço sem perder os outros
# ----------------------------------------------------------------------

MEIO = (40, 230, 500, 370)


def _clicar(j, x, y):
    ponto = j.visor.mapFromScene(QPointF(x, y))
    QTest.mouseClick(j.visor.viewport(), Qt.MouseButton.LeftButton, pos=ponto)
    QApplication.processEvents()


def _tres(j):
    _ligar(j)
    for caixa in (ALTO, MEIO, BAIXO):
        _arrastar(j, caixa)
    caixas = list(j.snip.caixas)
    assert len(caixas) == 3
    return caixas


def test_o_ctrl_z_tira_so_o_ultimo_pedaco_e_o_ctrl_y_o_devolve(janela):  # noqa: F811
    j = janela
    antes = list(j.areas.zonas)
    alto, meio, baixo = _tres(j)
    j.acao_desfazer.trigger()
    assert j.snip.caixas == [alto, meio]
    assert list(j.areas.zonas) == antes                  # a página não mudou
    assert j.acao_snip.isChecked()                       # o Snip continua ligado
    j.acao_refazer.trigger()
    assert j.snip.caixas == [alto, meio, baixo]


def test_o_clique_escolhe_um_pedaco_e_o_delete_tira_so_ele(janela):  # noqa: F811
    j = janela
    alto, meio, baixo = _tres(j)
    _clicar(j, 270, 300)                                 # dentro do do meio
    assert j.snip.escolhido == 1
    grossas = [i for i in j.visor._itens_do_snip if hasattr(i, "pen")
               and i.pen().widthF() > 3]
    assert len(grossas) == 1                             # o escolhido em destaque
    assert j.acao_snip_tirar.isEnabled()
    QTest.keyClick(j.visor, Qt.Key.Key_Delete)
    QApplication.processEvents()
    assert j.snip.caixas == [alto, baixo] and j.snip.escolhido is None
    rotulos = [i.text() for i in j.visor._itens_do_snip if hasattr(i, "text")]
    assert rotulos == ["1", "2"]                         # renumerados
    j.acao_desfazer.trigger()                            # volta no lugar dele
    assert j.snip.caixas == [alto, meio, baixo]


def test_o_backspace_com_um_pedaco_escolhido_tira_o_escolhido(janela):  # noqa: F811
    j = janela
    alto, meio, baixo = _tres(j)
    _clicar(j, 270, 100)
    QTest.keyClick(j.visor, Qt.Key.Key_Backspace)
    assert j.snip.caixas == [meio, baixo]


def test_o_clique_fora_dos_pedacos_desfaz_a_escolha_sem_aviso(janela):  # noqa: F811
    j = janela
    _tres(j)
    _clicar(j, 270, 300)
    _clicar(j, 700, 700)
    assert j.snip.escolhido is None and len(j.snip.caixas) == 3
    assert "pequena demais" not in j.statusBar().currentMessage()


def test_aplicado_o_snip_sem_os_pedacos_tirados(janela):  # noqa: F811
    j = janela
    alto, meio, baixo = _tres(j)
    _clicar(j, 270, 300)
    QTest.keyClick(j.visor, Qt.Key.Key_Delete)
    QTest.keyClick(j.visor, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert [c for _o, c in _do_usuario(j)] == [alto, baixo]


def test_fora_do_snip_o_delete_e_o_ctrl_z_sao_os_de_antes(janela):  # noqa: F811
    """A ação do Delete do Snip fica desabilitada fora dele (no modo Áreas o Delete apaga a
    área), e o Ctrl+Z depois de aplicar desfaz o Snip inteiro, como antes."""
    j = janela
    assert not j.acao_snip_tirar.isEnabled()
    antes = list(j.areas.zonas)
    _tres(j)
    QTest.keyClick(j.visor, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert not j.acao_snip_tirar.isEnabled()
    assert len(_do_usuario(j)) == 3
    j.acao_desfazer.trigger()
    assert list(j.areas.zonas) == antes
