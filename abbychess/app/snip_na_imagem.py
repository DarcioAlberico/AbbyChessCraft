"""O Snip na Imagem: os retângulos já marcados, numerados na ordem de leitura
(`abbychess/snip.py`), com a função escolhida para cada um, e o menu do botão que a escolhe.

O visor só emite o arraste (`snip_desenhado`) e as teclas (Enter, Backspace, as letras da função,
`snip_funcao`); a janela leva tudo ao `SnipDaPagina` e redesenha aqui a cada `snip_mudou`.
"""

from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from PySide6.QtCore import Qt
from PySide6.QtGui import QActionGroup, QBrush, QFont, QKeySequence, QPen
from PySide6.QtWidgets import QMenu, QToolButton
from shiboken6 import isValid

from abbychess import zonas as zn
from abbychess.app import estilo

#: Acima das áreas e dos boxes, abaixo do quadro em arraste (z 12).
Z = 11

#: Com o Snip ligado, a letra escolhe a função dos próximos pedaços (as mesmas do modo Áreas);
#: A volta à automática (a da área que o pedaço cobre). O aviso as cita (`snip.AS_LETRAS`).
TECLAS_DA_FUNCAO = {Qt.Key.Key_A: "", Qt.Key.Key_T: "texto", Qt.Key.Key_K: "capitulo",
                    Qt.Key.Key_H: "titulo", Qt.Key.Key_S: "subtitulo",
                    Qt.Key.Key_C: "cabecalho", Qt.Key.Key_R: "rodape",
                    Qt.Key.Key_P: "numero_de_pagina", Qt.Key.Key_N: "nota",
                    Qt.Key.Key_G: "titulo_do_diagrama", Qt.Key.Key_L: "legenda",
                    Qt.Key.Key_I: "figura", Qt.Key.Key_B: "tabela",
                    Qt.Key.Key_D: "diagrama", Qt.Key.Key_X: "ignorar"}
#: O nome curto da função no rótulo do pedaço ("3 · Cap.").
CURTOS = {"texto": "Texto", "capitulo": "Cap.", "titulo": "Tít.", "subtitulo": "Subtít.",
          "cabecalho": "Cab.",
          "rodape": "Rod.", "numero_de_pagina": "Nº pág.", "nota": "Nota",
          "titulo_do_diagrama": "Tít. diag.", "legenda": "Leg.", "figura": "Imagem",
          "tabela": "Tab.", "diagrama": "Diag.", "ignorar": "Ignorar"}


def tecla(visor, evento) -> bool:
    """Enter e Backspace no visor com o Snip ligado: aplica, tira o pedaço escolhido (sem
    escolha, o último); a letra sem modificador escolhe a função dos próximos. Verdadeiro se a
    tecla era dele. O Delete é a ação `snip_tirar_pedaco` do `atalhos.yaml`, e o Ctrl+Z, a do
    desfazer (`edicao_na_janela.desfazer`)."""
    if not visor.modo_snip:
        return False
    tecla = evento.key()
    if tecla in TECLAS_DA_FUNCAO and evento.modifiers() == Qt.KeyboardModifier.NoModifier:
        visor.snip_funcao.emit(TECLAS_DA_FUNCAO[tecla])
        return True
    if tecla in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
        visor.snip_concluido.emit()
        return True
    if tecla == Qt.Key.Key_Backspace:
        visor.snip_voltar.emit()
        return True
    return False


def desenhar(visor, caixas: Sequence[Tuple[int, int, int, int]],
             funcoes: Sequence[Optional[str]] = (), escolhido: Optional[int] = None) -> None:
    """Troca os retângulos do Snip no visor pelos de `caixas` (vazio apaga), com o número e,
    se escolhida, a função de cada um (`funcoes`) na cor dela; o pedaço `escolhido` (o que o
    Delete tira) com a borda mais grossa."""
    cena = visor.scene()
    antigos: List = getattr(visor, "_itens_do_snip", [])
    for item in antigos:
        if isValid(item) and item.scene() is cena:
            cena.removeItem(item)
    novos: List = []
    if cena is not None:
        escolhidas = list(funcoes) + [None] * (len(caixas) - len(funcoes))
        for numero, (caixa, funcao) in enumerate(zip(caixas, escolhidas), start=1):
            novos += _pedaco(cena, numero, caixa, funcao, numero - 1 == escolhido)
    visor._itens_do_snip = novos


def _pedaco(cena, numero: int, caixa: Tuple[int, int, int, int], funcao: Optional[str],
            escolhido: bool = False) -> list:
    """O retângulo de um pedaço e o rótulo dele ("3", ou "3 · Cap." com a função), na cor da
    função escolhida ou na do glifo marcado; o escolhido, com a borda tracejada e grossa."""
    x1, y1, x2, y2 = caixa
    cor = estilo.COR_DA_FUNCAO[funcao] if funcao else estilo.MARCADO
    caneta = QPen(cor)
    caneta.setCosmetic(True)
    caneta.setWidthF(5.0 if escolhido else 2.5)
    if escolhido:
        caneta.setStyle(Qt.PenStyle.DashLine)
    fonte = QFont()
    fonte.setBold(True)
    fonte.setPixelSize(28)
    retangulo = cena.addRect(x1, y1, x2 - x1, y2 - y1, caneta)
    rotulo = cena.addSimpleText(f"{numero} · {CURTOS[funcao]}" if funcao else str(numero), fonte)
    rotulo.setBrush(QBrush(estilo.BRANCO))
    margem = 4
    fundo = cena.addRect(rotulo.boundingRect().adjusted(-margem, -margem, margem, margem),
                         QPen(Qt.PenStyle.NoPen), QBrush(cor))
    for item in (fundo, rotulo):
        item.setPos(x1 + margem, y1 + margem)
    for z, item in enumerate((retangulo, fundo, rotulo)):
        item.setZValue(Z + z * 0.1)
    return [retangulo, fundo, rotulo]


def montar_o_menu(janela, barra) -> QMenu:
    """O menu do botão do Snip (a seta ao lado dele): a função dos próximos pedaços. Escolher
    liga o Snip, se estava desligado."""
    menu = QMenu(janela)
    grupo = QActionGroup(menu)
    letras = {f: QKeySequence(k).toString() for k, f in TECLAS_DA_FUNCAO.items()}
    janela.acoes_do_menu_do_snip = {}
    for funcao in ("",) + tuple(f for f in zn.FUNCOES if f in CURTOS):
        nome = zn.NOMES_DAS_FUNCOES[funcao] if funcao else "Automática (a da área)"
        acao = menu.addAction(f"{nome}\t{letras[funcao]}")
        acao.setCheckable(True)
        grupo.addAction(acao)
        acao.triggered.connect(lambda _=False, f=funcao: _escolher(janela, f))
        janela.acoes_do_menu_do_snip[funcao] = acao
    menu.addSeparator()
    limpar = menu.addAction("Limpar snips da página")
    limpar.triggered.connect(lambda _=False: janela.snip.limpar())
    janela.acao_limpar_snips = limpar
    janela.acao_snip.setMenu(menu)
    botao = barra.widgetForAction(janela.acao_snip)
    if isinstance(botao, QToolButton):
        botao.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
    marcar_no_menu(janela)
    return menu


def _escolher(janela, funcao: str) -> None:
    janela.snip.escolher_funcao(funcao)
    if not janela.acao_snip.isChecked():
        janela.acao_snip.trigger()


def gravar_antes_de_sair(janela, agora: bool = False) -> None:
    """O que está em curso na página e ficaria para trás ao sair dela: a sessão aberta do
    Documento e os pedaços marcados do Snip."""
    janela.confirmar_a_sessao_aberta(agora=agora)
    janela.snip.gravar_ao_sair()


def marcar_no_menu(janela) -> None:
    """A função do pedaço escolhido, ou a dos próximos, marcada no menu do botão (a cada `snip_mudou`)."""
    acoes = getattr(janela, "acoes_do_menu_do_snip", {})
    acao = acoes.get(janela.snip.funcao_no_menu or "")
    if acao is not None:
        acao.setChecked(True)
