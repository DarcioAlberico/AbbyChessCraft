"""A fonte da suíte é a do programa no Windows (o Segoe UI 9), e não a que o `offscreen` acha.

O Qt sem tela (`offscreen`) não pergunta ao Windows qual é a fonte da interface: a fonte do
aplicativo fica a genérica ("Sans Serif"), e o Qt escolhe uma família da pasta de fontes para
ela. Em 11/2026 ele passou a escolher "Šahš (Shahi)", uma fonte de diagramas de xadrez instalada
em `C:\\Windows\\Fonts` (`DiaTTShahi.ttf`): o texto dos botões sumia e as larguras dos painéis
mudavam (`test_espaco`, `test_estilo`). No programa de verdade, o Windows dá o Segoe UI 9; o
conftest dá o mesmo à suíte (`estilo.FONTE_DA_INTERFACE`, `estilo.CORPO_DA_INTERFACE`).
"""

from __future__ import annotations

from PySide6.QtGui import QFontInfo, QRawFont
from PySide6.QtWidgets import QApplication

from abbychess.app import estilo


def test_a_fonte_da_suite_e_a_da_interface_do_programa(app):
    fonte = QApplication.font()
    assert fonte.family() == estilo.FONTE_DA_INTERFACE
    assert fonte.pointSize() == estilo.CORPO_DA_INTERFACE


def test_a_fonte_da_suite_e_achada_e_tem_letras(app):
    """A família pedida existe na pasta de fontes do offscreen, e não cai numa de símbolos."""
    fonte = QApplication.font()
    assert QFontInfo(fonte).family() == estilo.FONTE_DA_INTERFACE
    bruta = QRawFont.fromFont(fonte)
    # Pelo código do caractere: o `str` do PySide troca o "ã" e o "ç" no caminho até o QChar.
    assert all(bruta.supportsCharacter(ord(c)) for c in "Mmãç0")
