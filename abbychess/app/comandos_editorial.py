"""Os comandos do editor rico do modo editorial, sobre a área (``WorkspaceEdicaoTexto``):

- ``Caracteres``: negrito, itálico, sublinhado, tachado, sobrescrito, subscrito, fonte, corpo,
  cor, realce, maiúsculas e minúsculas, limpar formatação;
- ``Paragrafos``: alinhamento, recuos, espaçamento, listas, juntar as linhas impressas;
- ``Busca``: localizar (na página e no livro, dando a volta) e substituir (um, todos);
- ``Insercao``: colar sem formatação, quebra de página, tabela, diagrama.

Cada comando é um passo do desfazer (``area.comando()``); o que muda o modelo direto passa por
``area.mudar_modelo``.
"""
from __future__ import annotations

import re
from typing import Optional

from PySide6.QtGui import (QColor, QFont, QGuiApplication, QTextBlockFormat, QTextCharFormat,
                           QTextCursor, QTextDocument, QTextListFormat)
from PySide6.QtWidgets import QTextEdit

from abbychess.app import editor_rico as er
from abbychess.app import estilo as tema
from abbychess.app import pagina_editorial as pe
from abbychess.modelo_editorial import ElementoEditorial, inserir_quebra_de_pagina
from abbychess.paragrafos import e_hifen_de_quebra

PASSO_DO_RECUO = 18                 # pontos


def selecao_ou_palavra(editor) -> QTextCursor:
    """A seleção; sem ela, a palavra em que o cursor está (como no Word): no fim da palavra
    ou fora dela, o cursor só (a formatação vale para o que se digitar)."""
    cursor = editor.textCursor()
    if not cursor.hasSelection():
        palavra = QTextCursor(cursor)
        palavra.select(QTextCursor.SelectionType.WordUnderCursor)
        if palavra.hasSelection() and palavra.selectionStart() <= cursor.position() < palavra.selectionEnd():
            return palavra
    return cursor


def _iniciais(texto: str) -> str:
    return "".join(p.capitalize() if p[:1].isalpha() else p for p in re.split(r"(\s+)", texto))


CAIXAS = {
    "maiusculas": str.upper,
    "minusculas": str.lower,
    "iniciais": _iniciais,
    "frase": lambda t: t[:1].upper() + t[1:].lower(),
}


class Caracteres:
    """A formatação de caractere: na seleção, ou na palavra do cursor, e no que se digitar."""

    def __init__(self, area):
        self.area = area

    @property
    def editor(self):
        return self.area.editor

    def formatar(self, fmt: QTextCharFormat) -> None:
        with self.area.comando():
            cursor = selecao_ou_palavra(self.editor)
            if cursor.hasSelection():
                cursor.mergeCharFormat(fmt)
            self.editor.mergeCurrentCharFormat(fmt)
        self.area.atualizar_controles()

    def negrito(self, ligado: bool):
        fmt = QTextCharFormat()
        fmt.setFontWeight(QFont.Weight.Bold if ligado else QFont.Weight.Normal)
        self.formatar(fmt)

    def italico(self, ligado: bool):
        fmt = QTextCharFormat()
        fmt.setFontItalic(ligado)
        self.formatar(fmt)

    def sublinhado(self, ligado: bool):
        fmt = QTextCharFormat()
        fmt.setFontUnderline(ligado)
        self.formatar(fmt)

    def tachado(self, ligado: bool):
        fmt = QTextCharFormat()
        fmt.setFontStrikeOut(ligado)
        self.formatar(fmt)

    def altura(self, qual: str, ligado: bool):
        """Sobrescrito (``super``) ou subscrito (``sub``)."""
        fmt = QTextCharFormat()
        alinhamento = QTextCharFormat.VerticalAlignment.AlignNormal
        if ligado:
            alinhamento = (QTextCharFormat.VerticalAlignment.AlignSuperScript if qual == "super"
                           else QTextCharFormat.VerticalAlignment.AlignSubScript)
        fmt.setVerticalAlignment(alinhamento)
        self.formatar(fmt)

    def fonte(self, familia: str):
        fmt = QTextCharFormat()
        fmt.setFontFamilies([familia])
        self.formatar(fmt)
        self.editor.setFocus()

    def tamanho(self, texto: str):
        try:
            valor = float(texto.replace(",", "."))
        except ValueError:
            return
        if 1 <= valor <= 400:
            fmt = QTextCharFormat()
            fmt.setFontPointSize(valor * self.area.escala)
            self.formatar(fmt)
            self.editor.setFocus()

    def cor(self, cor: str):
        """A cor do texto; vazia, a do estilo do parágrafo."""
        fmt = QTextCharFormat()
        if cor:
            fmt.setForeground(QColor(cor))
        else:
            asp = er.aspecto_do_bloco(self.area.documento.styles, self.editor.textCursor().block())
            fmt.setForeground(QColor(asp.cor or er.COR_PADRAO))
        self.formatar(fmt)
        self.editor.setFocus()

    def realce(self, cor: str):
        """O fundo do texto; vazio, sem realce."""
        if cor:
            fmt = QTextCharFormat()
            fmt.setBackground(QColor(cor))
            self.formatar(fmt)
        else:
            with self.area.comando():
                self._tirar_realce(selecao_ou_palavra(self.editor))
        self.editor.setFocus()

    def _tirar_realce(self, cursor: QTextCursor):
        if not cursor.hasSelection():
            fmt = self.editor.currentCharFormat()
            fmt.clearBackground()
            self.editor.setCurrentCharFormat(fmt)
            return
        for pos in range(cursor.selectionStart(), cursor.selectionEnd()):
            c = QTextCursor(self.editor.document())
            c.setPosition(pos)
            c.movePosition(QTextCursor.MoveOperation.NextCharacter, QTextCursor.MoveMode.KeepAnchor)
            fmt = c.charFormat()
            fmt.clearBackground()
            c.setCharFormat(fmt)

    def limpar(self):
        """O formato do estilo de cada parágrafo, na seleção (ou na palavra)."""
        cursor = selecao_ou_palavra(self.editor)
        estilos = self.area.documento.styles
        with self.area.comando():
            if not cursor.hasSelection():
                asp = er.aspecto_do_bloco(estilos, cursor.block())
                self.editor.setCurrentCharFormat(er.formato_base(asp, self.area.escala))
            else:
                self._limpar_trecho(cursor.selectionStart(), cursor.selectionEnd())
        self.area.estado.setText("Formatação limpa")

    def _limpar_trecho(self, ini: int, fim: int):
        doc = self.editor.document()
        bloco = doc.findBlock(ini)
        while bloco.isValid() and bloco.position() <= fim:
            c = QTextCursor(doc)
            c.setPosition(max(ini, bloco.position()))
            c.setPosition(min(fim, bloco.position() + bloco.length() - 1), QTextCursor.MoveMode.KeepAnchor)
            if c.hasSelection() and not bloco.blockFormat().stringProperty(er.PROP_OBJETO):
                asp = er.aspecto_do_bloco(self.area.documento.styles, bloco)
                c.setCharFormat(er.formato_base(asp, self.area.escala))
            bloco = bloco.next()

    def caixa(self, modo: str):
        """Maiúsculas, minúsculas, iniciais ou frase, caractere a caractere: cada um fica com
        o formato dele."""
        cursor = selecao_ou_palavra(self.editor)
        if not cursor.hasSelection():
            return
        ini = cursor.selectionStart()
        original = cursor.selectedText()
        novo = CAIXAS[modo](original)
        if novo == original:
            return
        with self.area.comando():
            if len(novo) != len(original):        # "ß" -> "SS": o trecho todo, um formato
                cursor.insertText(novo, cursor.charFormat())
            else:
                self._trocar_letras(ini, original, novo)
        selecao = QTextCursor(self.editor.document())
        selecao.setPosition(ini)
        selecao.setPosition(ini + len(novo), QTextCursor.MoveMode.KeepAnchor)
        self.editor.setTextCursor(selecao)

    def _trocar_letras(self, ini: int, original: str, novo: str):
        doc = self.editor.document()
        for k, (a, b) in enumerate(zip(original, novo)):
            if a != b:
                c = QTextCursor(doc)
                c.setPosition(ini + k)
                c.setPosition(ini + k + 1, QTextCursor.MoveMode.KeepAnchor)
                c.insertText(b, c.charFormat())


class Paragrafos:
    """A formatação de parágrafo, nos parágrafos da seleção."""

    def __init__(self, area):
        self.area = area

    @property
    def editor(self):
        return self.area.editor

    def blocos_da_selecao(self):
        cursor = self.editor.textCursor()
        doc = self.editor.document()
        bloco = doc.findBlock(cursor.selectionStart())
        fim = doc.findBlock(cursor.selectionEnd())
        while bloco.isValid():
            yield bloco
            if bloco == fim:
                break
            bloco = bloco.next()

    def formatar(self, mudar, objetos: bool = False) -> None:
        """``mudar`` em cada parágrafo da seleção; nos diagramas e imagens, só com ``objetos``."""
        with self.area.comando():
            for bloco in list(self.blocos_da_selecao()):
                if objetos or not bloco.blockFormat().stringProperty(er.PROP_OBJETO):
                    fmt = bloco.blockFormat()
                    mudar(fmt, bloco)
                    QTextCursor(bloco).setBlockFormat(fmt)
        self.area.atualizar_controles()

    def alinhar(self, nome: str):
        chave = {"esquerda": "left", "centro": "center", "direita": "right", "justificar": "justify"}[nome]
        self.formatar(lambda fmt, _b: fmt.setAlignment(er.ALINHAMENTOS[chave]),
                      objetos=chave != "justify")

    def recuo(self, direcao: int):
        lista = self.editor.textCursor().block().textList()
        if lista is not None:
            with self.area.comando():
                fmt = lista.format()
                fmt.setIndent(max(1, fmt.indent() + direcao))
                lista.setFormat(fmt)
            return
        passo = PASSO_DO_RECUO * self.area.escala
        self.formatar(lambda fmt, _b: fmt.setLeftMargin(max(0.0, fmt.leftMargin() + direcao * passo)))

    def recuo_da_primeira_linha(self):
        """Liga (com o recuo do estilo, se ele tem um) e desliga o recuo da primeira linha."""
        estilos = self.area.documento.styles

        def mudar(fmt, bloco):
            passo = er.aspecto_do_bloco(estilos, bloco).primeira or PASSO_DO_RECUO
            fmt.setTextIndent(0 if fmt.textIndent() > 0 else passo * self.area.escala)
        self.formatar(mudar)

    def espaco(self, onde: str):
        """Liga e desliga o espaço antes (12 pt) ou depois (o do estilo, 6 pt no mínimo)."""
        escala = self.area.escala
        estilos = self.area.documento.styles

        def mudar(fmt, bloco):
            if onde == "antes":
                fmt.setTopMargin(0 if fmt.topMargin() > 0.5 else 12 * escala)
            else:
                depois = max(6.0, er.aspecto_do_bloco(estilos, bloco).depois)
                fmt.setBottomMargin(0 if fmt.bottomMargin() > 0.5 else depois * escala)
        self.formatar(mudar)

    def espacamento(self, valor: float):
        self.formatar(lambda fmt, _b: fmt.setLineHeight(
            valor * 100, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value))
        self.area.estado.setText(f"Espaçamento entre linhas: {valor:g}")

    def lista(self, estilo: str):
        """Liga a lista (``disc``, ``decimal``...), troca o estilo dela, ou a desliga."""
        cursor = self.editor.textCursor()
        lista = cursor.block().textList()
        alvo = er.ESTILOS_DE_LISTA[estilo]
        with self.area.comando():
            if lista is None:
                fmt = QTextListFormat()
                fmt.setStyle(alvo)
                fmt.setIndent(1)
                cursor.createList(fmt)
            elif lista.format().style() != alvo:
                fmt = lista.format()
                fmt.setStyle(alvo)
                lista.setFormat(fmt)
            else:
                self._tirar_da_lista()
        self.area.atualizar_controles()

    def _tirar_da_lista(self):
        for bloco in list(self.blocos_da_selecao()):
            if bloco.textList() is not None:
                bloco.textList().remove(bloco)
            fmt = bloco.blockFormat()
            fmt.setIndent(0)
            QTextCursor(bloco).setBlockFormat(fmt)

    def _trecho(self):
        cursor = self.editor.textCursor()
        if cursor.hasSelection():
            return cursor.selectionStart(), cursor.selectionEnd()
        bloco = cursor.block()
        return bloco.position(), bloco.position() + bloco.length() - 1

    def juntar_linhas(self) -> int:
        """Troca as quebras de linha do impresso (U+2028) por espaço; o hífen de quebra entre
        letras some ("pala-|vra" vira "palavra"). Devolve quantas juntou."""
        doc = self.editor.document()
        ini, fim = self._trecho()
        trecho = QTextCursor(doc)
        trecho.setPosition(ini)
        trecho.setPosition(fim, QTextCursor.MoveMode.KeepAnchor)
        posicoes = [ini + i for i, c in enumerate(trecho.selectedText()) if c == er.SEPARADOR_DE_LINHA]
        if not posicoes:
            self.area.estado.setText("Não há quebras de linha para juntar")
            return 0
        with self.area.comando():
            for pos in reversed(posicoes):
                _juntar_em(doc, pos)
        self.area.estado.setText(f"{len(posicoes)} quebra(s) de linha juntada(s)")
        return len(posicoes)


def _juntar_em(doc, pos: int) -> None:
    c = QTextCursor(doc)
    c.setPosition(pos)
    c.setPosition(pos + 1, QTextCursor.MoveMode.KeepAnchor)
    antes = doc.characterAt(pos - 1) if pos > 0 else ""
    ate_aqui = "".join(doc.characterAt(p) for p in range(max(0, pos - 3), pos))
    depois = doc.characterAt(pos + 1)
    if e_hifen_de_quebra(ate_aqui, depois):
        c.setPosition(pos - 1)
        c.setPosition(pos + 1, QTextCursor.MoveMode.KeepAnchor)
        c.removeSelectedText()
    elif " " in (antes, depois):
        c.removeSelectedText()
    else:
        c.insertText(" ")


def _procurado(texto: str) -> str:
    """O texto com o espaço comum no lugar do que não quebra: para o `QTextDocument.find` o
    comum acha os dois, e o que não quebra não acha nenhum."""
    return texto.replace("\xa0", " ")


def _regra_do_editor(texto: str, flags) -> re.Pattern:
    """O `QTextDocument.find` numa regex: o espaço acha também o que não quebra, e a palavra
    inteira não tem letra nem algarismo ao lado."""
    regra = re.escape(_procurado(texto)).replace("\\ ", "[ \xa0]")
    if flags & QTextDocument.FindFlag.FindWholeWords:
        regra = rf"(?<![^\W_]){regra}(?![^\W_])"
    return re.compile(regra, 0 if flags & QTextDocument.FindFlag.FindCaseSensitively else re.IGNORECASE)


class Busca:
    """Localizar e substituir, na página e no livro."""

    def __init__(self, area):
        self.area = area

    def _flags(self, para_frente: bool = True):
        flags = self.area.busca.flags()
        if not para_frente:
            flags |= QTextDocument.FindFlag.FindBackward
        return flags

    def _contem(self, pagina: int, texto: str, flags) -> bool:
        """Se o editor acharia o texto na página, sem ter de abri-la."""
        return _regra_do_editor(texto, flags).search(
            pe.texto_da_pagina(self.area.documento, pagina)) is not None

    def localizar(self, texto: str, para_frente: bool = True) -> bool:
        if not texto:
            self.limpar_realce()
            return False
        texto, flags = _procurado(texto), self._flags(para_frente)
        editor = self.area.editor
        achado = editor.document().find(texto, editor.textCursor(), flags)
        if not achado.isNull():
            editor.setTextCursor(achado)
            self._contar(texto, "")
            return True
        pagina = self._pagina_seguinte_com(texto, flags, para_frente)
        if pagina is None or not self._achar_na_pagina(pagina, texto, flags, para_frente):
            self.limpar_realce()
            self.area.busca.resultado.setText("Não encontrado")
            return False
        self._contar(texto, f"Na página {pagina + 1}: ")
        return True

    def realcar(self, texto: str) -> int:
        """Pinta todas as ocorrências da página; devolve quantas são."""
        doc = self.area.editor.document()
        fmt = QTextCharFormat()
        fmt.setBackground(tema.REALCE_PADRAO_EDITORIAL)
        selecoes = []
        achado = doc.find(texto, QTextCursor(doc), self._flags())
        while not achado.isNull():
            selecao = QTextEdit.ExtraSelection()
            selecao.cursor, selecao.format = achado, fmt
            selecoes.append(selecao)
            achado = doc.find(texto, achado, self._flags())
        self.area.editor.setExtraSelections(selecoes)
        return len(selecoes)

    def _contar(self, texto: str, prefixo: str) -> None:
        total = self.realcar(texto)
        self.area.busca.resultado.setText(f"{prefixo}{total} nesta página")

    def limpar_realce(self) -> None:
        self.area.editor.setExtraSelections([])

    def _pagina_seguinte_com(self, texto, flags, para_frente: bool) -> Optional[int]:
        """A próxima página (na direção, dando a volta no livro) que tem o texto."""
        total = self.area.documento.paginas
        atual = self.area.pagina_atual
        for passo in range(1, total + 1):
            pagina = (atual + (passo if para_frente else -passo)) % total
            if self._contem(pagina, texto, flags):
                return pagina
        return None

    def _achar_na_pagina(self, pagina: int, texto: str, flags, para_frente: bool) -> bool:
        self.area.ir_para_pagina(pagina)
        doc = self.area.editor.document()
        cursor = QTextCursor(doc)
        if not para_frente:
            cursor.movePosition(QTextCursor.MoveOperation.End)
        achado = doc.find(texto, cursor, flags)
        if achado.isNull():
            return False
        self.area.editor.setTextCursor(achado)
        return True

    def _selecao_confere(self, texto: str) -> bool:
        selecionado = self.area.editor.textCursor().selectedText()
        return _regra_do_editor(texto, self._flags()).fullmatch(selecionado) is not None

    def substituir(self, texto: str, troca: str) -> bool:
        if not texto:
            return False
        if self._selecao_confere(texto):
            with self.area.comando():
                cursor = self.area.editor.textCursor()
                cursor.insertText(troca, cursor.charFormat())
        return self.localizar(texto, True)

    def substituir_tudo(self, texto: str, troca: str, no_livro: bool = True) -> int:
        """Troca todas as ocorrências, na página ou no livro, num passo só do desfazer; cada
        troca fica com o formato do trecho trocado."""
        if not texto:
            return 0
        texto, flags = _procurado(texto), self._flags()
        volta = self.area.pagina_atual
        paginas = range(self.area.documento.paginas) if no_livro else [volta]
        total = 0
        with self.area.passo_unico():
            for pagina in paginas:
                if self._contem(pagina, texto, flags):
                    total += self._trocar_na_pagina(pagina, texto, troca, flags)
        if self.area.pagina_atual != volta:
            self.area.ir_para_pagina(volta)
        if total:
            self.area.marcar_alterado(f"{total} substituição(ões)")
        else:
            self.area.historico.descartar_ultimo()
        self.area.busca.resultado.setText(f"{total} substituída(s)")
        return total

    def _trocar_na_pagina(self, pagina: int, texto: str, troca: str, flags) -> int:
        if pagina != self.area.pagina_atual:
            self.area.mostrar_pagina(pagina)
        doc = self.area.editor.document()
        total = 0
        achado = doc.find(texto, QTextCursor(doc), flags)
        while not achado.isNull():
            achado.insertText(troca, achado.charFormat())
            total += 1
            achado = doc.find(texto, achado, flags)
        return total


class Insercao:
    """Colar sem formatação, quebra de página, tabela e diagrama."""

    def __init__(self, area):
        self.area = area

    def texto(self, texto: str):
        self.area.editor.textCursor().insertText(texto)
        self.area.editor.setFocus()

    def colar_sem_formatacao(self):
        texto = QGuiApplication.clipboard().text()
        if texto:
            self.area.editor.textCursor().insertText(texto)

    def indice_depois_do_cursor(self) -> int:
        """O índice, em ``documento.elements``, logo depois do elemento do cursor."""
        documento = self.area.documento
        ids = self.area.ids_da_selecao()
        ini, fim = pe.faixa_da_pagina(documento, self.area.pagina_atual)
        if ids:
            return next((i + 1 for i in range(ini, fim) if documento.elements[i].id == ids[-1]), fim)
        return fim

    def _alvo_da_quebra(self) -> str:
        """O id do primeiro elemento que vai para a página nova."""
        cursor = self.area.editor.textCursor()
        bloco = cursor.block()
        if cursor.atBlockEnd() and bloco.length() > 1:
            bloco = bloco.next()
        return bloco.blockFormat().stringProperty(er.PROP_ID) if bloco.isValid() else ""

    def quebra_de_pagina(self):
        """Ctrl+Enter: o que vem depois do cursor passa para uma página nova."""
        area = self.area
        cursor = area.editor.textCursor()
        with area.passo_unico():
            if not cursor.atBlockEnd() and not cursor.atBlockStart():
                cursor.insertBlock()               # o parágrafo partido no cursor
            area.sincronizar_pagina()
            alvo = self._alvo_da_quebra()
            ini, fim = pe.faixa_da_pagina(area.documento, area.pagina_atual)
            indice = next((i for i in range(ini, fim) if area.documento.elements[i].id == alvo), fim)
            inserir_quebra_de_pagina(area.documento, indice)
        area.marcar_alterado("Quebra de página inserida")
        area.ir_para_pagina(area.pagina_atual + 1)

    def tabela(self, linhas: int, colunas: int) -> str:
        indice = self.indice_depois_do_cursor()
        elemento = ElementoEditorial("table", propriedades={"rows": [[""] * colunas for _ in range(linhas)]})
        self.area.mudar_modelo("Tabela inserida", lambda: self.area.documento.inserir(elemento, indice))
        return elemento.id

    def diagrama(self, fen: str) -> Optional[str]:
        fen = fen.strip()
        if pe.casas_do_fen(fen) is None:
            return None
        indice = self.indice_depois_do_cursor()
        partes = fen.split()
        elemento = ElementoEditorial("diagram", propriedades={
            "fen": fen, "lado_a_jogar": partes[1] if len(partes) > 1 else "w",
            "alt": f"Diagrama de xadrez: {fen}"})
        # Os exportadores levam o diagrama pela imagem dele: a do FEN, desenhada, vira recurso.
        imagem = pe.imagem_do_fen(fen, lado=60)
        nome = f"{elemento.id}.png"
        elemento.propriedades.update(resource=nome, largura=imagem.width(), altura=imagem.height())
        self.area.guardar_recurso(nome, pe.png_da_imagem(imagem))
        self.area.mudar_modelo("Diagrama inserido", lambda: self.area.documento.inserir(elemento, indice))
        return elemento.id
