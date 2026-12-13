"""O Snip na Imagem: os retângulos já marcados, numerados na ordem de leitura (`abbychess/snip.py`).

O visor só emite o arraste (`snip_desenhado`) e as teclas (Enter, Backspace); a janela leva tudo
ao `SnipDaPagina` e redesenha aqui a cada `snip_mudou`.
"""

from __future__ import annotations

from typing import List, Sequence, Tuple

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QFont, QPen
from shiboken6 import isValid

from abbychess.app import estilo

#: Acima das áreas e dos boxes, abaixo do quadro em arraste (z 12).
Z = 11


def tecla(visor, tecla) -> bool:
    """Enter e Backspace no visor com o Snip ligado: aplica, tira o último. Verdadeiro se
    a tecla era dele."""
    if not visor.modo_snip:
        return False
    if tecla in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
        visor.snip_concluido.emit()
        return True
    if tecla == Qt.Key.Key_Backspace:
        visor.snip_voltar.emit()
        return True
    return False


def desenhar(visor, caixas: Sequence[Tuple[int, int, int, int]]) -> None:
    """Troca os retângulos do Snip no visor pelos de `caixas` (vazio apaga)."""
    cena = visor.scene()
    antigos: List = getattr(visor, "_itens_do_snip", [])
    for item in antigos:
        if isValid(item) and item.scene() is cena:
            cena.removeItem(item)
    novos: List = []
    if cena is not None:
        caneta = QPen(estilo.MARCADO)
        caneta.setCosmetic(True)
        caneta.setWidthF(2.5)
        fonte = QFont()
        fonte.setBold(True)
        fonte.setPixelSize(28)
        for numero, (x1, y1, x2, y2) in enumerate(caixas, start=1):
            retangulo = cena.addRect(x1, y1, x2 - x1, y2 - y1, caneta)
            rotulo = cena.addSimpleText(str(numero), fonte)
            rotulo.setBrush(QBrush(estilo.BRANCO))
            margem = 4
            fundo = cena.addRect(rotulo.boundingRect().adjusted(-margem, -margem, margem, margem),
                                 QPen(Qt.PenStyle.NoPen), QBrush(estilo.MARCADO))
            for item in (fundo, rotulo):
                item.setPos(x1 + margem, y1 + margem)
            for z, item in enumerate((retangulo, fundo, rotulo)):
                item.setZValue(Z + z * 0.1)
            novos += [retangulo, fundo, rotulo]
    visor._itens_do_snip = novos
