"""Copiar e colar os objetos (diagramas e imagens) no editor do modo editorial.

O Qt copia o texto como HTML: a imagem chega ao destino, mas sem o que faz dela um objeto do
documento, e a leitura da página não a via (o diagrama recortado e colado se perdia). Aqui, o
que se copia leva junto os elementos (``FORMATO``), e o que se cola os põe de novo no modelo,
cada um entre os parágrafos de onde caiu. A imagem que não é um deles sai do editor, com aviso:
o que está na tela é o que se grava.
"""
from __future__ import annotations

import json
from copy import deepcopy
from typing import Dict, List, Optional, Tuple
from uuid import uuid4

from PySide6.QtGui import QTextCursor

from abbychess.app import editor_rico as er
from abbychess.app import pagina_editorial as pe
from abbychess.modelo_editorial import ElementoEditorial

FORMATO = "application/x-abbychess-objetos"


def _imagens_soltas(doc) -> List[Tuple[int, str]]:
    """(posição, nome) de cada imagem que não é o objeto do bloco dela, na ordem."""
    soltas = []
    bloco = doc.begin()
    while bloco.isValid():
        fmt = bloco.blockFormat()
        dono = pe.PREFIXO_DO_OBJETO + fmt.stringProperty(er.PROP_ID)
        if not fmt.stringProperty(er.PROP_OBJETO):
            dono = ""
        it = bloco.begin()
        while not it.atEnd():
            fragmento = it.fragment()
            formato = fragmento.charFormat()
            if formato.isImageFormat():
                nome = formato.toImageFormat().name()
                for n in range(fragmento.length()):
                    if nome == dono:
                        dono = ""                       # o objeto do bloco: um só
                    else:
                        soltas.append((fragmento.position() + n, nome))
            it += 1
        bloco = bloco.next()
    return soltas


def _tirar(doc, posicao: int) -> Tuple[QTextCursor, bool]:
    """Tira a imagem e parte o parágrafo ali. Devolve um cursor na parte da esquerda, e se ela
    tem algo (sem nada, o objeto vai depois do bloco anterior)."""
    cursor = QTextCursor(doc)
    cursor.setPosition(posicao)
    cursor.setPosition(posicao + 1, QTextCursor.MoveMode.KeepAnchor)
    cursor.removeSelectedText()
    esquerda = QTextCursor(cursor)
    if cursor.currentTable() is not None or cursor.atBlockStart():
        return esquerda, cursor.currentTable() is not None
    if not cursor.atBlockEnd():
        cursor.insertBlock()
        esquerda.setPosition(posicao)
    return esquerda, True


class Colagem:
    def __init__(self, area):
        self.area = area

    def empacotar(self, cursor: QTextCursor) -> Optional[bytes]:
        """Os objetos da seleção, para irem com o texto copiado; ``None`` sem nenhum."""
        elementos = {e.id: e for e in self.area.documento.elements if e.tipo in er.TIPOS_OBJETO}
        ini, fim = cursor.selectionStart(), cursor.selectionEnd()
        bloco = self.area.editor.document().findBlock(ini)
        saida = []
        while bloco.isValid() and bloco.position() < fim:
            e = elementos.get(bloco.blockFormat().stringProperty(er.PROP_ID))
            if e is not None:
                saida.append(e.to_dict())
            bloco = bloco.next()
        return json.dumps(saida).encode("utf-8") if saida else None

    def acolher(self, dados: Optional[bytes]) -> None:
        """Depois de colar: os objetos colados entram no modelo, no mesmo passo do desfazer do
        texto que veio com eles."""
        area = self.area
        doc = area.editor.document()
        soltas = _imagens_soltas(doc)
        if not soltas:
            return
        copiados = {d["id"]: d for d in json.loads(dados or b"[]")}
        achados, fora = [], 0
        for posicao, nome in reversed(soltas):
            lugar = _tirar(doc, posicao)
            elemento = self._elemento(copiados, nome)
            if elemento is None:
                fora += 1
            else:
                achados.append((elemento, *lugar))
        area.sincronizar_pagina()
        self._inserir(achados)
        area.recarregar()
        area.marcar_alterado("Colado" if not fora else
                             "A imagem colada não entrou no documento: use Inserir > Imagem de um arquivo")

    def _inserir(self, achados) -> None:
        """Do último ao primeiro: os que caíram no mesmo lugar ficam na ordem. O que ainda está
        no documento (copiado, e não recortado) entra com id novo."""
        documento = self.area.documento
        lugares = [(elemento, self._indice(cursor, inclui)) for elemento, cursor, inclui in achados]
        for elemento, indice in lugares:
            if any(e.id == elemento.id for e in documento.elements):
                elemento.id = str(uuid4())
            documento.inserir(elemento, indice)

    def _elemento(self, copiados: Dict[str, dict], nome: str) -> Optional[ElementoEditorial]:
        """O elemento copiado de que a imagem é a tela; ``None`` se não é um, ou se a imagem
        dele não existe neste livro."""
        dados = copiados.get(nome.removeprefix(pe.PREFIXO_DO_OBJETO))
        if dados is None or not nome.startswith(pe.PREFIXO_DO_OBJETO):
            return None
        elemento = ElementoEditorial.from_dict(deepcopy(dados))
        desenhavel = pe.casas_do_fen(str(elemento.propriedades.get("fen") or "")) is not None
        return elemento if desenhavel or self.area.imagem_do_objeto(elemento) is not None else None

    def _indice(self, cursor: QTextCursor, inclui: bool) -> int:
        """O índice, no modelo, logo depois do bloco do cursor (ou do anterior a ele)."""
        ini, fim = pe.faixa_da_pagina(self.area.documento, self.area.pagina_atual)
        indices = {e.id: n for n, e in enumerate(self.area.documento.elements[ini:fim], ini)}
        bloco = cursor.block() if inclui else cursor.block().previous()
        while bloco.isValid():
            tabela = QTextCursor(bloco).currentTable()
            formato = bloco.blockFormat() if tabela is None else tabela.format()
            indice = indices.get(formato.stringProperty(er.PROP_ID))
            if indice is not None:
                return indice + 1
            bloco = bloco.previous()
        return ini
