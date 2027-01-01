"""O painel "Estrutura do livro" do Modo de Edição de Texto: os títulos, na árvore que vai para
o sumário do PDF e do HTML. O clique leva ao título; o menu de contexto muda o nível dos
escolhidos, ou tira o que não é título, num passo só do desfazer."""
from __future__ import annotations

from typing import List

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QMenu, QTreeWidget, QTreeWidgetItem

from abbychess import formatacao_editorial as fe
from abbychess import sumario_editorial as se
from abbychess.app import editor_rico as er

CORPO = "Corpo"
_ID, _NIVEL = Qt.ItemDataRole.UserRole, Qt.ItemDataRole.UserRole + 1


class PainelDaEstrutura(QTreeWidget):
    elemento_escolhido = Signal(str)
    #: Os ids dos títulos e o estilo que eles passam a ter.
    estilo_pedido = Signal(object, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderLabels(["Estrutura", "p."])
        cabecalho = self.header()                   # o título fica com a largura que sobra
        cabecalho.setStretchLastSection(False)
        cabecalho.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        cabecalho.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.setMinimumWidth(120)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setToolTip("Clique para ir ao título. Com Ctrl ou Shift, escolha vários; o botão "
                        "direito muda o nível ou tira o que não é título.")
        self.itemClicked.connect(self._escolhido)
        self.itemActivated.connect(self._escolhido)

    def _escolhido(self, item, _coluna=0):
        if len(self.selectedItems()) <= 1:          # com vários, o clique só os escolhe
            self.elemento_escolhido.emit(item.data(0, _ID))

    # ---------------------------------------------------------------- a árvore

    def itens(self) -> List[QTreeWidgetItem]:
        """Todos os títulos, na ordem do livro."""
        saida, pilha = [], [self.topLevelItem(n) for n in reversed(range(self.topLevelItemCount()))]
        while pilha:
            item = pilha.pop()
            saida.append(item)
            pilha += [item.child(n) for n in reversed(range(item.childCount()))]
        return saida

    def atualizar(self, documento, pagina_atual: int):
        """Refaz a árvore. Os escolhidos continuam, se são vários ou da página atual; senão, a
        escolha vai para o primeiro título dela."""
        antes = {i.data(0, _ID) for i in self.selectedItems()}
        rolagem = self.verticalScrollBar().value()
        paginas = _paginas_dos_titulos(documento)
        ids = self._montar(se.titulos(documento), paginas)
        da_pagina = [eid for eid in ids if paginas[eid] == pagina_atual]
        ficam = antes & set(ids)
        if len(ficam) > 1 or ficam & set(da_pagina):
            self._escolher(ficam)
            self.verticalScrollBar().setValue(rolagem)
        elif da_pagina:
            self._escolher({da_pagina[0]})

    def _montar(self, titulos: List[se.Titulo], paginas: dict) -> List[str]:
        """A árvore de novo, aberta; devolve os ids, na ordem."""
        self.clear()
        galho: List[QTreeWidgetItem] = []
        for titulo, fundo in zip(titulos, se.profundidades(t.nivel for t in titulos)):
            item = _item(titulo, paginas[titulo.id])
            del galho[fundo - 1:]
            if galho:
                galho[-1].addChild(item)
            else:
                self.addTopLevelItem(item)
            galho.append(item)
        self.expandAll()
        return [t.id for t in titulos]

    def _escolher(self, ids) -> None:
        itens = [i for i in self.itens() if i.data(0, _ID) in ids]
        if itens:
            self.setCurrentItem(itens[0])
        for item in itens:
            item.setSelected(True)

    # ---------------------------------------------------------------- o menu

    def contextMenuEvent(self, evento):
        if self.selectedItems():
            menu = self.menu()
            menu.exec(evento.globalPos())
            menu.deleteLater()

    def menu(self) -> QMenu:
        """O menu dos títulos escolhidos."""
        escolhidos = self.selectedItems()
        niveis = {i.data(0, _NIVEL) for i in escolhidos}
        menu = QMenu(self)
        for nivel in range(1, fe.NIVEL_MAXIMO + 1):
            estilo = f"Título {nivel}"
            acao = menu.addAction(estilo + (" (capítulo)" if nivel == 1 else ""))
            acao.setCheckable(True)
            acao.setChecked(niveis == {nivel})
            acao.triggered.connect(lambda _ligada=False, e=estilo: self._pedir(e))
        menu.addSeparator()
        menu.addAction("Não é título" if len(escolhidos) == 1 else f"Não são títulos ({len(escolhidos)})",
                       lambda: self._pedir(CORPO))
        iguais = self._de_mesmo_texto()
        if len(iguais) > len(escolhidos):
            menu.addSeparator()
            menu.addAction(f"Escolher os {len(iguais)} de mesmo texto",
                           lambda: self._escolher({i.data(0, _ID) for i in iguais}))
        return menu

    def _de_mesmo_texto(self) -> List[QTreeWidgetItem]:
        textos = {i.text(0).casefold() for i in self.selectedItems()}
        return [i for i in self.itens() if i.text(0).casefold() in textos]

    def _pedir(self, estilo: str) -> None:
        escolhidos = {i.data(0, _ID) for i in self.selectedItems()}
        self.estilo_pedido.emit([i.data(0, _ID) for i in self.itens() if i.data(0, _ID) in escolhidos],
                                estilo)


def _paginas_dos_titulos(documento) -> dict:
    pagina, saida = 0, {}
    for e in documento.elements:
        pagina += e.tipo == "page_break"
        if e.tipo == "heading":
            saida[e.id] = pagina
    return saida


def _item(titulo: se.Titulo, pagina: int) -> QTreeWidgetItem:
    item = QTreeWidgetItem([titulo.texto, str(pagina + 1)])
    item.setData(0, _ID, titulo.id)
    item.setData(0, _NIVEL, titulo.nivel)
    item.setToolTip(0, titulo.texto)
    fonte = item.font(0)
    fonte.setBold(titulo.nivel <= 1)
    item.setFont(0, fonte)
    return item


def mudar_titulos(area, ids, estilo: str) -> None:
    """Os títulos de ``ids``, em qualquer página, com outro estilo; o cursor não sai do lugar."""
    ids = set(ids)
    alvos = [e for e in area.documento.elementos_do_tipo("heading")
             if e.id in ids and er.estilo_do_elemento(e) != estilo]
    if not alvos:
        area.estado.setText("Nada mudou nos títulos")
        return

    def mudar():
        for e in alvos:
            er.aplicar_estilo_ao_elemento(e, estilo)
    quantos = "1 título" if len(alvos) == 1 else f"{len(alvos)} títulos"
    area.mudar_modelo(f"{quantos} → {estilo} (Ctrl+Z desfaz)", mudar)
    area.estrutura.atualizar(area.documento, area.pagina_atual)
