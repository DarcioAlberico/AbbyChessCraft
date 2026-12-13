"""Os ícones da interface (SPEC §13 e §18.5): SVG do Lucide 0.460.0 (licença ISC, em
`icones/LICENSE`), sem marca nenhuma, pintados com a cor do texto do tema de agora.

O SVG do Lucide desenha com `currentColor`: aqui ele vira a cor do tema (a do texto; a
secundária no ícone desabilitado; a do texto sobre o destaque no selecionado) antes de
rasterizar, em vários tamanhos para a tela de alta densidade. O tema mudou, `aplicar` os faz
de novo. Só os SVG usados moram no pacote (o pacote do Lucide tem 1.500).
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Dict

from PySide6.QtCore import QByteArray
from PySide6.QtGui import QCursor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer

from abbychess.app import estilo

PASTA = Path(__file__).with_name("icones")
#: O atributo da ação na janela -> o nome do ícone no Lucide.
DA_JANELA: Dict[str, str] = {
    "acao_novo": "file-plus", "acao_abrir": "folder-open", "acao_exportar": "file-output",
    "acao_localizar": "search", "acao_substituir": "replace", "acao_opcoes": "settings",
    "acao_teclado": "keyboard", "acao_sair": "log-out",
    "acao_desfazer": "undo-2", "acao_refazer": "redo-2",
    "acao_anterior": "chevron-left", "acao_seguinte": "chevron-right",
    "acao_primeira": "chevrons-left", "acao_ultima": "chevrons-right",
    "acao_reconhecer": "scan-text", "acao_reler": "refresh-cw", "acao_lote": "book-open-check",
    "acao_ajustar": "maximize", "acao_zoom_mais": "zoom-in", "acao_zoom_menos": "zoom-out",
    "acao_modo_treino": "square-dashed-mouse-pointer", "acao_areas": "layout-dashboard",
    "acao_borracha": "eraser", "acao_snip": "scissors",
    "acao_diagramas": "grid-3x3", "acao_realce": "highlighter", "acao_margens": "panel-top",
}
#: Os lados rasterizados: o Qt escolhe o mais perto do pedido vezes a densidade da tela.
LADOS = (16, 20, 24, 32, 40)


@lru_cache(maxsize=None)
def _svg(nome: str) -> bytes:
    return (PASTA / f"{nome}.svg").read_bytes()


def _pixmap(svg: bytes, lado: int) -> QPixmap:
    pixmap = QPixmap(lado, lado)
    pixmap.fill(estilo.TRANSPARENTE)
    pintor = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg)).render(pintor)
    pintor.end()
    return pixmap


#: O modo do arraste do visor -> o ícone da ação dele (o cursor de cada modo, CA-U2).
DOS_MODOS = {"treino": DA_JANELA["acao_modo_treino"], "areas": DA_JANELA["acao_areas"],
             "borracha": DA_JANELA["acao_borracha"], "snip": DA_JANELA["acao_snip"]}
#: O cursor do modo: 32 px, a mira no canto de cima (o ponto quente) e o ícone embaixo.
LADO_DO_CURSOR, MIRA = 32, 7


@lru_cache(maxsize=None)
def cursor(modo: str) -> QCursor:
    """O cursor do modo do arraste `modo` ("treino", "areas", "borracha"): a mira, onde o
    arraste começa, e o ícone da ação ao lado, em preto sobre um quadro branco: a página é
    papel nos dois temas."""
    tela = QPixmap(LADO_DO_CURSOR, LADO_DO_CURSOR)
    tela.fill(estilo.TRANSPARENTE)
    pintor = QPainter(tela)
    for cor, largura in ((estilo.BRANCO, 3), (estilo.PRETO, 1)):
        caneta = QPen(cor)
        caneta.setWidth(largura)
        pintor.setPen(caneta)
        pintor.drawLine(MIRA, 1, MIRA, 2 * MIRA - 1)
        pintor.drawLine(1, MIRA, 2 * MIRA - 1, MIRA)
    lado = LADO_DO_CURSOR - 2 * MIRA
    canto = 2 * MIRA
    pintor.fillRect(canto - 1, canto - 1, lado, lado, estilo.BRANCO)
    svg = _svg(DOS_MODOS[modo]).replace(b"currentColor", estilo.PRETO.name().encode("ascii"))
    pintor.drawPixmap(canto, canto, _pixmap(svg, lado - 2))
    pintor.end()
    return QCursor(tela, MIRA, MIRA)


def icone(nome: str) -> QIcon:
    """O ícone `nome` do Lucide nas cores do tema de agora."""
    tema = estilo.tema()
    return _icone(nome, tema.texto.name(), tema.texto_secundario.name(),
                  tema.texto_do_destaque.name())


@lru_cache(maxsize=256)
def _icone(nome: str, texto: str, secundario: str, destaque: str) -> QIcon:
    """O ícone rasterizado nestas cores: 15 pixmaps (3 modos × `LADOS`), ~2 ms. Guardado pelas
    cores: a janela nova, e a que volta a um tema já visto, não rasterizam de novo (o `QIcon`
    é compartilhado implicitamente pelo Qt, e ninguém o altera depois de pronto)."""
    resultado = QIcon()
    # O Active, sem pixmap próprio, usa o Normal.
    for modo, cor in ((QIcon.Mode.Normal, texto), (QIcon.Mode.Disabled, secundario),
                      (QIcon.Mode.Selected, destaque)):
        svg = _svg(nome).replace(b"currentColor", cor.encode("ascii"))
        for lado in LADOS:
            resultado.addPixmap(_pixmap(svg, lado), modo)
    return resultado


def aplicar(janela) -> None:
    """Os ícones nas ações da janela, no tema de agora (de novo quando ele muda)."""
    feitos: Dict[str, QIcon] = {}
    for atributo, nome in DA_JANELA.items():
        acao = getattr(janela, atributo, None)
        if acao is not None:
            if nome not in feitos:
                feitos[nome] = icone(nome)
            acao.setIcon(feitos[nome])
