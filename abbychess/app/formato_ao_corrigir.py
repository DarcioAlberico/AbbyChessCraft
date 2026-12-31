"""Apagar uma letra e digitar outra no lugar não perde a formatação dela.

O Qt dá ao que se digita o formato do caractere de antes do cursor: apagada a primeira letra
de um trecho em negrito, a nova saía sem ele. Aqui, a letra apagada deixa o formato dela para
o que se digitar em seguida; mover o cursor volta à regra do Qt.
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QTextCharFormat, QTextCursor


def _posicao_do_que_sai(cursor: QTextCursor, evento) -> Optional[int]:
    """A posição da letra que a tecla apaga (numa seleção, a primeira); None se não apaga."""
    tecla = evento.key()
    recorta = evento.matches(QKeySequence.StandardKey.Cut)
    if tecla not in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete) and not recorta:
        return None
    if cursor.hasSelection():
        return None if cursor.hasComplexSelection() else cursor.selectionStart()
    if recorta:
        return None
    return cursor.position() - (tecla == Qt.Key.Key_Backspace)


def _formato_da_letra(documento, posicao: int) -> Optional[QTextCharFormat]:
    """O formato da letra na posição; None no espaço, na quebra, na imagem ou fora do texto."""
    if not 0 <= posicao < documento.characterCount() - 1:
        return None
    if not str(documento.characterAt(posicao)).strip():
        return None
    cursor = QTextCursor(documento)
    cursor.setPosition(posicao + 1)             # o formato é o do caractere antes do cursor
    formato = cursor.charFormat()
    return None if formato.isImageFormat() else formato


@contextmanager
def formato_mantido(editor, evento):
    """Em volta do `keyPressEvent` do Qt: se a tecla apagou uma letra, o que se digitar em
    seguida, ali, sai com o formato dela."""
    documento = editor.document()
    posicao = _posicao_do_que_sai(editor.textCursor(), evento)
    formato = None if posicao is None else _formato_da_letra(documento, posicao)
    antes = documento.characterCount()
    yield
    if formato is not None and documento.characterCount() < antes:
        editor.setCurrentCharFormat(formato)
