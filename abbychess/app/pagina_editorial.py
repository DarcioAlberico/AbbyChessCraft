"""Uma página do documento editorial no ``QTextDocument`` do editor rico, e de volta.

- ``escrever_pagina``: os elementos da página viram parágrafos (o texto com a formatação),
  tabelas (``QTextTable``) e objetos (diagramas e imagens: um parágrafo com uma imagem só,
  U+FFFC, atômico). As seções não aparecem: o título delas é o do heading seguinte.
- ``ler_pagina``: o editor lido de novo, item a item, com o id de cada um.
- ``atualizar_pagina``: os itens lidos aplicados ao modelo. O elemento de id conhecido é o
  mesmo objeto; o parágrafo novo (Enter, colar) ganha id e nenhuma origem; o que nasce de
  dividir um parágrafo guarda ``dividido_de``; as seções voltam ao lugar.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt, QUrl
from PySide6.QtGui import (QFont, QFontMetricsF, QImage, QPainter, QPen, QTextBlockFormat, QTextCursor,
                           QTextDocument, QTextFrameFormat, QGuiApplication, QTextImageFormat, QTextLength,
                           QTextListFormat, QTextTableFormat)

from abbychess import formatacao_editorial as fe
from abbychess import tabela_editorial as te
from abbychess.app import editor_rico as er
from abbychess.app import estilo as tema
from abbychess.modelo_editorial import DocumentoEditorial, ElementoEditorial

FIGURINAS = {**dict(zip("KQRBNP", "♔♕♖♗♘♙")), **dict(zip("kqrbnp", "♚♛♜♝♞♟"))}
#: O nome da imagem de um objeto no editor: o prefixo e o id do elemento.
PREFIXO_DO_OBJETO = "abbychess-objeto://"
#: A largura máxima, em pontos da escala 1, do diagrama e da imagem no editor.
LARGURA_DO_DIAGRAMA, LARGURA_DA_IMAGEM = 250, 420


# ---------------------------------------------------------------- páginas do modelo

def faixa_da_pagina(documento: DocumentoEditorial, pagina: int) -> Tuple[int, int]:
    """Os índices ``[ini, fim)`` dos elementos da página, sem a quebra."""
    atual, ini = 0, 0
    for i, elemento in enumerate(documento.elements):
        if elemento.tipo != "page_break":
            continue
        if atual == pagina:
            return ini, i
        atual += 1
        ini = i + 1
    if atual == pagina:
        return ini, len(documento.elements)
    return len(documento.elements), len(documento.elements)


def elementos_da_pagina(documento: DocumentoEditorial, pagina: int) -> List[ElementoEditorial]:
    ini, fim = faixa_da_pagina(documento, pagina)
    return documento.elements[ini:fim]


def pagina_do_elemento(documento: DocumentoEditorial, elemento_id: str) -> int:
    pagina = 0
    for elemento in documento.elements:
        if elemento.id == elemento_id:
            return pagina
        pagina += elemento.tipo == "page_break"
    return 0


def _pid_pelas_quebras(documento: DocumentoEditorial, pagina: int) -> Optional[int]:
    quebras = [e.metadados.get("source_pid") for e in documento.elements if e.tipo == "page_break"]
    if pagina < len(quebras) and quebras[pagina] is not None:
        return int(quebras[pagina])
    if 0 < pagina <= len(quebras) and quebras[pagina - 1] is not None:
        return int(quebras[pagina - 1]) + 1
    return None


def pid_da_pagina(documento: DocumentoEditorial, pagina: int) -> Optional[int]:
    """O índice da página do projeto que a página ``pagina`` do editorial reproduz: a origem
    de um elemento dela, a quebra gravada na importação ou, por último, o próprio número."""
    for elemento in elementos_da_pagina(documento, pagina):
        if elemento.origem and elemento.origem.get("pid") is not None:
            return int(elemento.origem["pid"])
    pid = _pid_pelas_quebras(documento, pagina)
    if pid is not None:
        return pid
    return pagina if pagina < documento.paginas else None


def texto_da_pagina(documento: DocumentoEditorial, pagina: int) -> str:
    """O texto que o editor mostra na página: os parágrafos e as células das tabelas."""
    return "\n".join(texto_do_elemento(e) for e in elementos_da_pagina(documento, pagina)
                     if e.tipo in er.TIPOS_TEXTO or e.tipo == "table")


def texto_do_elemento(e: ElementoEditorial) -> str:
    """O texto do elemento; o da tabela, uma célula por linha."""
    if e.tipo != "table":
        return e.texto
    return "\n".join(str(celula) for linha in e.propriedades.get("rows") or () for celula in linha)


# ---------------------------------------------------------------- imagens dos objetos

def casas_do_fen(fen: str) -> Optional[List[str]]:
    campo = (fen or "").split()[0] if (fen or "").split() else ""
    linhas = campo.split("/")
    if len(linhas) != 8:
        return None
    casas: List[str] = []
    for c in campo.replace("/", ""):
        casas.extend([""] * int(c) if c.isdigit() else [c])
    return casas if len(casas) == 64 else None


def imagem_do_fen(fen: str, lado: int = 30) -> Optional[QImage]:
    """O tabuleiro do FEN desenhado: casas claras e escuras e as figurinas."""
    casas = casas_do_fen(fen)
    if casas is None:
        return None
    borda = 2
    imagem = QImage(8 * lado + 2 * borda, 8 * lado + 2 * borda, QImage.Format.Format_RGB32)
    imagem.fill(tema.PAPEL)
    pintor = QPainter(imagem)
    pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
    fonte = QFont("Segoe UI Symbol")
    fonte.setPixelSize(int(lado * 0.82))
    pintor.setFont(fonte)
    for n, peca in enumerate(casas):
        linha, coluna = divmod(n, 8)
        r = QRectF(borda + coluna * lado, borda + linha * lado, lado, lado)
        pintor.fillRect(r, tema.CASA_ESCURA_DO_EDITORIAL if (linha + coluna) % 2
                        else tema.CASA_CLARA_DO_EDITORIAL)
        if peca:
            pintor.setPen(tema.TINTA)
            pintor.drawText(r, Qt.AlignmentFlag.AlignCenter, FIGURINAS.get(peca, "?"))
    pintor.setPen(QPen(tema.MOLDURA_DO_EDITORIAL, 2))
    pintor.drawRect(QRectF(1, 1, 8 * lado + 2 * borda - 2, 8 * lado + 2 * borda - 2))
    pintor.end()
    return imagem


def png_da_imagem(imagem: QImage) -> bytes:
    dados = QByteArray()
    buffer = QBuffer(dados)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    imagem.save(buffer, "PNG")
    buffer.close()
    return bytes(dados.data())


def imagem_de_espaco(texto: str, largura: int = 240, altura: int = 150) -> QImage:
    imagem = QImage(largura, altura, QImage.Format.Format_RGB32)
    imagem.fill(tema.FUNDO_DO_OBJETO_SEM_IMAGEM)
    pintor = QPainter(imagem)
    pintor.setPen(QPen(tema.BORDA_DO_OBJETO_SEM_IMAGEM, 1, Qt.PenStyle.DashLine))
    pintor.drawRect(0, 0, largura - 1, altura - 1)
    pintor.setPen(tema.TEXTO_DO_OBJETO_SEM_IMAGEM)
    pintor.drawText(QRectF(0, 0, largura, altura), Qt.AlignmentFlag.AlignCenter, texto)
    pintor.end()
    return imagem


def imagem_do_elemento(e: ElementoEditorial, carregar: Optional[Callable]) -> QImage:
    """O diagrama desenhado do FEN; a imagem do recurso; ou o lugar dela, marcado."""
    imagem = carregar(e) if carregar is not None else None
    if (imagem is None or imagem.isNull()) and e.tipo == "diagram":
        imagem = imagem_do_fen(str(e.propriedades.get("fen") or ""))
    if imagem is None or imagem.isNull():
        rotulo = "Diagrama" if e.tipo == "diagram" else "Imagem"
        imagem = imagem_de_espaco(f"{rotulo}\n(sem imagem)")
    return imagem


def imagem_com_legenda(imagem: QImage, largura: float, altura: float, legenda: str,
                       escala: float) -> Tuple[QImage, float]:
    """A imagem na largura do editor com a legenda desenhada embaixo, e a altura das duas."""
    fonte = QFont("Georgia")
    fonte.setPixelSize(max(8, round(12 * escala)))
    fonte.setItalic(True)
    quebra = Qt.AlignmentFlag.AlignHCenter | Qt.TextFlag.TextWordWrap
    espaco = 4 * escala
    texto = QFontMetricsF(fonte).boundingRect(QRectF(0, 0, largura, 10_000), int(quebra), legenda)
    total = altura + espaco + texto.height()
    # Na resolução da tela: o Qt reduz a imagem maior sem suavizar, e a letra sai serrilhada.
    nitidez = QGuiApplication.primaryScreen().devicePixelRatio()
    saida = QImage(max(1, round(largura * nitidez)), max(1, round(total * nitidez)),
                   QImage.Format.Format_RGB32)
    saida.fill(tema.PAPEL)
    pintor = QPainter(saida)
    pintor.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    pintor.scale(nitidez, nitidez)
    pintor.drawImage(QRectF(0, 0, largura, altura), imagem)
    pintor.setFont(fonte)
    pintor.setPen(tema.TINTA)
    pintor.drawText(QRectF(0, altura + espaco, largura, texto.height()), int(quebra), legenda)
    pintor.end()
    return saida, total


# ---------------------------------------------------------------- escrever a página

class _Escritor:
    """Escreve os elementos, em ordem, num ``QTextDocument`` limpo."""

    def __init__(self, doc: QTextDocument, estilos, escala: float, imagem_do_objeto,
                 para_imprimir: bool = False):
        self.para_imprimir = para_imprimir
        self.doc = doc
        self.estilos = estilos
        self.escala = escala
        self.imagem_do_objeto = imagem_do_objeto
        self.cursor = QTextCursor(doc)
        self.livre = True                  # o bloco do cursor está vazio e ainda sem elemento
        self.listas: list = []             # (nível, estilo, lista) das abertas, do raso ao fundo

    def escrever(self, e: ElementoEditorial) -> None:
        if e.tipo == "table":
            self._tabela(e)
        elif e.tipo in er.TIPOS_TEXTO:
            self._texto(e)
        elif e.tipo in er.TIPOS_OBJETO:
            self._objeto(e)

    def _abrir_bloco(self, bfmt: QTextBlockFormat, base) -> None:
        if self.livre:
            self.cursor.setBlockFormat(bfmt)
            self.cursor.setBlockCharFormat(base)
        else:
            self.cursor.insertBlock(bfmt, base)
        self.livre = False

    def _texto(self, e: ElementoEditorial) -> None:
        nome = er.estilo_do_elemento(e)
        asp = er.aspecto(self.estilos, nome)
        base = er.formato_base(asp, self.escala)
        self._abrir_bloco(er.formato_do_bloco(asp, e.propriedades, self.escala, e.id, nome), base)
        for pedaco, atributos in er.segmentos_das_props(e.propriedades):
            if pedaco:
                self.cursor.insertText(pedaco.replace("\n", er.SEPARADOR_DE_LINHA),
                                       er.formato_com(base, atributos, self.escala))
        self._lista(e.propriedades)

    def _lista(self, props: Dict[str, Any]) -> None:
        lista = props.get("lista")
        if lista not in er.ESTILOS_DE_LISTA:
            self.listas.clear()
            return
        nivel = max(1, int(props.get("nivel_lista") or 1))
        while self.listas and self.listas[-1][0] > nivel:
            self.listas.pop()
        if self.listas and self.listas[-1][:2] == (nivel, lista):       # continua, mesmo depois
            self.listas[-1][2].add(self.cursor.block())                 # de um subitem
            return
        if self.listas and self.listas[-1][0] == nivel:
            self.listas.pop()
        fmt = QTextListFormat()
        fmt.setStyle(er.ESTILOS_DE_LISTA[lista])
        fmt.setIndent(nivel)
        self.listas.append((nivel, lista, self.cursor.createList(fmt)))

    def _objeto(self, e: ElementoEditorial) -> None:
        asp = er.aspecto(self.estilos, "Corpo")
        escolhido = fe.apresentacao_das_props(e.propriedades)
        lado = {"alinhamento": escolhido.get("alinhamento", "center"), "recuo_primeira": 0.0}
        bfmt = er.formato_do_bloco(asp, lado,
                                   self.escala, e.id, "")
        bfmt.setProperty(er.PROP_OBJETO, e.tipo)
        self._abrir_bloco(bfmt, er.formato_base(asp, self.escala))
        imagem = imagem_do_elemento(e, self.imagem_do_objeto)
        nome = f"{PREFIXO_DO_OBJETO}{e.id}"
        largura, altura = self._medida(e, imagem, escolhido.get("largura_pt"))
        legenda = escolhido.get("legenda", "")
        if legenda and not self.para_imprimir:
            imagem, altura = imagem_com_legenda(imagem, largura, altura, legenda, self.escala)
        self.doc.addResource(QTextDocument.ResourceType.ImageResource.value, QUrl(nome), imagem)
        fmt = QTextImageFormat()
        fmt.setName(nome)
        fmt.setWidth(largura)
        fmt.setHeight(altura)
        self.cursor.insertImage(fmt)
        if legenda and self.para_imprimir:
            asp = er.aspecto(self.estilos, "Legenda")
            base = er.formato_base(asp, self.escala)
            self._abrir_bloco(er.formato_do_bloco(asp, lado, self.escala, "", "Legenda"), base)
            self.cursor.insertText(legenda, base)
        self.listas.clear()

    def _medida(self, e: ElementoEditorial, imagem: QImage, largura_pt) -> Tuple[float, float]:
        """A largura e a altura no documento do Qt: a escolhida, ou a da imagem até o máximo."""
        if largura_pt:
            largura = largura_pt * QGuiApplication.primaryScreen().logicalDotsPerInchX() / 72 * self.escala
        else:
            maximo = (LARGURA_DO_DIAGRAMA if e.tipo == "diagram" else LARGURA_DA_IMAGEM) * self.escala
            largura = min(float(imagem.width()), maximo)
        return largura, largura * imagem.height() / max(1, imagem.width())

    def _tabela(self, e: ElementoEditorial) -> None:
        cabecalho = bool(e.propriedades.get("cabecalho"))
        if not self.livre:
            base = er.formato_base(er.aspecto(self.estilos, "Tabela"), self.escala)
            self.cursor.insertBlock(QTextBlockFormat(), base)
        self.corpo_no_bloco()
        linhas = [list(map(str, linha)) for linha in (e.propriedades.get("rows") or [])] or [[""]]
        colunas = max(len(linha) for linha in linhas)
        fmt = QTextTableFormat()
        fmt.setProperty(er.PROP_ID, e.id)
        fmt.setCellPadding(4)
        fmt.setCellSpacing(0)
        fmt.setBorder(1)
        fmt.setBorderBrush(tema.GRADE_DA_TABELA_EDITORIAL)
        fmt.setBorderStyle(QTextFrameFormat.BorderStyle.BorderStyle_Solid)
        fmt.setWidth(QTextLength(QTextLength.Type.PercentageLength, 100))
        fmt.setHeaderRowCount(int(cabecalho))           # na impressão, repete em cada folha
        tabela = self.cursor.insertTable(len(linhas), colunas, fmt)
        for r, linha in enumerate(linhas):
            asp = _aspecto_da_linha(self.estilos, cabecalho, r)
            for c in range(colunas):
                texto = linha[c] if c < len(linha) else ""
                self._celula(tabela.cellAt(r, c).firstCursorPosition(), asp,
                             te.props_da_celula(e.propriedades, r, c, texto))
        self.cursor.setPosition(tabela.lastPosition() + 1)
        self.livre = True
        self.corpo_no_bloco()
        self.listas.clear()

    def corpo_no_bloco(self) -> None:
        """O bloco ainda sem elemento, no editor, com o estilo do texto que se digitar nele."""
        if not self.para_imprimir:
            asp = er.aspecto(self.estilos, "Corpo")
            self.cursor.setBlockFormat(er.formato_do_bloco(asp, {}, self.escala, "", "Corpo"))
            self.cursor.setBlockCharFormat(er.formato_base(asp, self.escala))

    def _celula(self, cursor: QTextCursor, asp: er.Aspecto, props: Dict[str, Any]) -> None:
        base = er.formato_base(asp, self.escala)
        bfmt = QTextBlockFormat()
        bfmt.setAlignment(er.ALINHAMENTOS.get(str(props.get("alinhamento") or asp.alinhamento),
                                              Qt.AlignmentFlag.AlignLeft))
        cursor.setBlockFormat(bfmt)
        cursor.setBlockCharFormat(base)
        for pedaco, atributos in er.segmentos_das_props(props):
            cursor.insertText(pedaco, er.formato_com(base, atributos, self.escala))


def _aspecto_da_linha(estilos, cabecalho: bool, linha: int) -> er.Aspecto:
    """O do estilo "Tabela"; na linha de cabeçalho, em negrito (que assim não é formatação
    direta: desmarcar o cabeçalho o tira)."""
    asp = er.aspecto(estilos, "Tabela")
    return replace(asp, negrito=True) if cabecalho and linha == 0 else asp


def escrever_pagina(doc: QTextDocument, elementos: Sequence[ElementoEditorial],
                    estilos: Dict[str, Dict[str, Any]], escala: float = 1.0,
                    imagem_do_objeto: Optional[Callable[[ElementoEditorial], Optional[QImage]]] = None,
                    para_imprimir: bool = False) -> None:
    """Escreve os elementos no documento do Qt (que é limpo antes). A legenda do objeto é texto
    ``para_imprimir``; no editor vai desenhada na imagem, que continua um objeto só."""
    doc.clear()
    escritor = _Escritor(doc, estilos, escala, imagem_do_objeto, para_imprimir)
    escritor.cursor.beginEditBlock()
    escritor.corpo_no_bloco()
    for e in elementos:
        escritor.escrever(e)
    escritor.cursor.endEditBlock()


# ---------------------------------------------------------------- ler a página

def _ler_celula(celula, asp: er.Aspecto, escala: float) -> Dict[str, Any]:
    """O texto da célula, cada parágrafo numa linha, e a formatação; o alinhamento é o do
    primeiro parágrafo."""
    bloco, fim = celula.firstCursorPosition().block(), celula.lastCursorPosition().position()
    alinhamento = er.nome_do_alinhamento(bloco.blockFormat().alignment())
    segmentos: list = []
    while bloco.isValid() and bloco.position() <= fim:
        segmentos += ([("\n", {})] if segmentos or bloco.position() > celula.firstPosition() else [])
        segmentos += _segmentos_do_bloco(bloco, asp, escala)
        bloco = bloco.next()
    props = er.props_dos_segmentos(segmentos)
    if alinhamento != asp.alinhamento:
        props["alinhamento"] = alinhamento
    return props


def _ler_tabela(tabela, estilos, escala: float) -> Dict[str, Any]:
    cabecalho = tabela.format().headerRowCount() > 0
    linhas, celulas = [], {}
    for r in range(tabela.rows()):
        asp = _aspecto_da_linha(estilos, cabecalho, r)
        lidas = [_ler_celula(tabela.cellAt(r, c), asp, escala) for c in range(tabela.columns())]
        linhas.append([props["text"] for props in lidas])
        celulas.update({te.chave(r, c): formato for c, props in enumerate(lidas)
                        if (formato := {k: props[k] for k in te.PROPS_DA_CELULA if props.get(k)})})
    return {"tipo": "tabela", "id": str(tabela.format().property(er.PROP_ID) or ""),
            "linhas": linhas, "celulas": celulas, "cabecalho": cabecalho, "tabela": tabela}


def _segmentos_do_bloco(bloco, asp: er.Aspecto, escala: float) -> list:
    segmentos = []
    it = bloco.begin()
    while not it.atEnd():
        fragmento = it.fragment()
        texto = fragmento.text().replace(er.SEPARADOR_DE_LINHA, "\n").replace(er.OBJETO, "")
        if fragmento.isValid() and texto:
            segmentos.append((texto, er.atributos_do_formato(fragmento.charFormat(), asp, escala)))
        it += 1
    return segmentos


def _ler_bloco(bloco, estilos, escala: float, objetos) -> List[Dict[str, Any]]:
    """Os itens do bloco; ``objetos`` são os ids dos que continuam na página."""
    fmt = bloco.blockFormat()
    eid = fmt.stringProperty(er.PROP_ID)
    if not fmt.stringProperty(er.PROP_OBJETO):
        return [] if _e_do_qt(bloco, eid) else [_ler_texto(bloco, eid, estilos, escala)]
    if er.OBJETO in bloco.text():
        return _ler_objeto(bloco, eid, estilos, escala)
    if not bloco.text() and eid not in objetos:
        return []                          # o objeto apagado (o U+FFFC saiu) apaga o elemento
    return [_ler_ao_lado_do_objeto(bloco, estilos, escala)]


def _tem_tabela(bloco) -> bool:
    return bloco.isValid() and QTextCursor(bloco).currentTable() is not None


def _e_do_qt(bloco, eid: str) -> bool:
    """O bloco vazio que o Qt exige antes e depois de uma tabela, ou na página sem nada: não é
    uma linha em branco do usuário."""
    if eid or bloco.text():
        return False
    antes, depois = bloco.previous(), bloco.next()
    return _tem_tabela(depois) or (not depois.isValid() and (not antes.isValid() or _tem_tabela(antes)))


def _ler_ao_lado_do_objeto(bloco, estilos, escala: float) -> Dict[str, Any]:
    """O parágrafo que o Enter abriu junto do objeto: o Qt copia nele o id, a marca e o
    alinhamento do objeto, e ele é um parágrafo do Corpo."""
    asp = er.aspecto(estilos, "Corpo")
    item = er.props_dos_segmentos(_segmentos_do_bloco(bloco, asp, escala))
    item.update(tipo="texto", id="", estilo="Corpo", bloco=bloco, props_bloco={},
                formato=er.formato_do_bloco(asp, {}, escala, "", "Corpo"))
    return item


def _ler_objeto(bloco, eid: str, estilos, escala: float) -> List[Dict[str, Any]]:
    """O objeto e o que se digitou ao lado dele no mesmo bloco: um parágrafo antes, outro
    depois. Sem o ``bloco``, que é do objeto e fica com o id dele."""
    asp = er.aspecto(estilos, "Corpo")
    lados: Tuple[list, list] = ([], [])
    passou = False
    it = bloco.begin()
    while not it.atEnd():
        fragmento = it.fragment()
        antes, objeto, depois = fragmento.text().partition(er.OBJETO)
        atributos = er.atributos_do_formato(fragmento.charFormat(), asp, escala)
        for lado, texto in ((passou, antes), (True, depois)):
            texto = texto.replace(er.OBJETO, "").replace(er.SEPARADOR_DE_LINHA, "\n")
            if texto:
                lados[lado].append((texto, atributos))
        passou = passou or bool(objeto)
        it += 1
    itens = [{**er.props_dos_segmentos(s), "tipo": "texto", "id": "", "estilo": "Corpo",
              "props_bloco": {}} if s else None for s in lados]
    return [i for i in (itens[0], {"tipo": "objeto", "id": eid, "bloco": bloco}, itens[1]) if i]


def _ler_texto(bloco, eid: str, estilos, escala: float) -> Dict[str, Any]:
    estilo = bloco.blockFormat().stringProperty(er.PROP_ESTILO) or "Corpo"
    asp = er.aspecto(estilos, estilo)
    item = er.props_dos_segmentos(_segmentos_do_bloco(bloco, asp, escala))
    item.update(tipo="texto", id=eid, estilo=estilo, bloco=bloco,
                props_bloco=er.props_do_bloco(bloco, asp, escala))
    return item


def _objetos_da_pagina(doc: QTextDocument) -> set:
    ids, bloco = set(), doc.begin()
    while bloco.isValid():
        if bloco.blockFormat().stringProperty(er.PROP_OBJETO) and er.OBJETO in bloco.text():
            ids.add(bloco.blockFormat().stringProperty(er.PROP_ID))
        bloco = bloco.next()
    return ids


def ler_pagina(doc: QTextDocument, estilos: Dict[str, Dict[str, Any]],
               escala: float = 1.0) -> List[Dict[str, Any]]:
    """Os itens da página na ordem: ``texto``, ``objeto`` e ``tabela``, cada um com o bloco
    (ou a tabela) do Qt de onde veio, para quem precisar gravar nele o id atribuído."""
    itens: List[Dict[str, Any]] = []
    objetos = _objetos_da_pagina(doc)
    tabelas = set()
    bloco = doc.begin()
    while bloco.isValid():
        tabela = QTextCursor(bloco).currentTable()
        if tabela is None:
            itens.extend(_ler_bloco(bloco, estilos, escala, objetos))
        elif tabela.firstPosition() not in tabelas:
            tabelas.add(tabela.firstPosition())
            itens.append(_ler_tabela(tabela, estilos, escala))
        bloco = bloco.next()
    return itens


# ---------------------------------------------------------------- aplicar ao modelo

def _gravar_texto(e: ElementoEditorial, item: Dict[str, Any]) -> None:
    props = e.propriedades
    props["text"] = item["text"]
    for chave in (*er.TRECHOS, "formatos"):
        if item.get(chave):
            props[chave] = item[chave]
        else:
            props.pop(chave, None)
    blocos = item.get("props_bloco") or {}
    for chave in er.PROPS_DE_BLOCO:
        if chave in blocos:
            props[chave] = blocos[chave]
        else:
            props.pop(chave, None)


class _Atualizacao:
    """Os itens lidos de uma página aplicados aos elementos dela."""

    def __init__(self, documento: DocumentoEditorial, pagina: int):
        self.documento = documento
        self.ini, self.fim = faixa_da_pagina(documento, pagina)
        self.antigos = documento.elements[self.ini:self.fim]
        self.por_id = {e.id: e for e in self.antigos}
        self.ordem = {e.id: i for i, e in enumerate(self.antigos)}
        self.textos_antes = {e.id: e.texto for e in self.antigos}
        self.novos: List[ElementoEditorial] = []
        self.vistos = set()
        #: Em que item cada id fica: no primeiro com texto, senão no primeiro.
        self.lugares: Dict[str, int] = {}
        self.atribuidos: Dict[int, str] = {}

    def aplicar(self, itens: List[Dict[str, Any]]) -> Dict[int, str]:
        self._por_os_ids(itens)
        for n, item in enumerate(itens):
            if item["tipo"] == "texto":
                self._texto(n, item)
            elif item["tipo"] == "objeto":
                self._objeto(item)
            elif item["tipo"] == "tabela":
                self._tabela(n, item)
        resultado = list(self.novos)
        for i, e in enumerate(self.antigos):
            if e.tipo == "section":
                resultado.insert(self._lugar_da_secao(i, e, resultado), e)
        self.documento.elements[self.ini:self.fim] = resultado
        return self.atribuidos

    def _aceitar(self, e: ElementoEditorial) -> None:
        self.vistos.add(e.id)
        self.novos.append(e)

    def _por_os_ids(self, itens) -> None:
        """O Enter no começo do parágrafo deixa o id dele na linha vazia de cima e o copia no
        texto: o id, com a origem do OCR, é do texto."""
        textos = [(n, item) for n, item in enumerate(itens) if item["tipo"] == "texto" and item.get("id")]
        for n, item in [par for par in textos if par[1]["text"]] + textos:
            self.lugares.setdefault(item["id"], n)

    def _id_e_pai(self, n: int, item) -> Tuple[str, Optional[str]]:
        """O id do item; o repetido (o Enter copia o formato do bloco) ou desconhecido é
        novo, e o elemento de onde ele veio é o pai."""
        eid = item.get("id") or ""
        if eid and (self.lugares[eid] != n or eid in self.vistos or eid not in self.por_id):
            return "", (eid if eid in self.por_id else None)
        return eid, None

    def _novo_paragrafo(self, pai: Optional[str]) -> ElementoEditorial:
        e = ElementoEditorial("paragraph", metadados={"dividido_de": pai} if pai else {})
        origem = self.por_id[pai].origem if pai else None
        if origem:
            e.metadados["origem_do_pai"] = dict(origem)
        return e

    def _texto(self, n: int, item) -> None:
        eid, pai = self._id_e_pai(n, item)
        e = self.por_id.get(eid)
        if e is None or e.tipo not in er.TIPOS_TEXTO:
            e = self._novo_paragrafo(pai)
            self.atribuidos[n] = e.id
        _gravar_texto(e, item)
        if er.estilo_do_elemento(e) != item["estilo"]:
            er.aplicar_estilo_ao_elemento(e, item["estilo"])
        self._aceitar(e)

    def _objeto(self, item) -> None:
        e = self.por_id.get(item.get("id") or "")
        if e is not None and e.id not in self.vistos:
            lado = er.nome_do_alinhamento(item["bloco"].blockFormat().alignment())
            if lado in ("left", "right"):
                e.propriedades["alinhamento"] = lado
            else:
                e.propriedades.pop("alinhamento", None)
            self._aceitar(e)

    def _tabela(self, n: int, item) -> None:
        eid = item.get("id") or ""
        e = self.por_id.get(eid) if eid not in self.vistos else None
        if e is None:
            e = ElementoEditorial("table", propriedades={})
            self.atribuidos[n] = e.id
        e.propriedades["rows"] = item["linhas"]
        for chave in te.PROPS_DA_TABELA:
            if item[chave]:
                e.propriedades[chave] = item[chave]
            else:
                e.propriedades.pop(chave, None)
        self._aceitar(e)

    def _lugar_da_secao(self, i: int, secao: ElementoEditorial, resultado) -> int:
        """Antes do elemento que a seguia (e o título dela acompanha o do heading); sem ele,
        onde a ordem de antes a punha."""
        seguinte = next((x for x in self.antigos[i + 1:] if x.tipo != "section"), None)
        if seguinte is None or seguinte not in resultado:
            return next((k for k, x in enumerate(resultado) if self.ordem.get(x.id, -1) > i),
                        len(resultado))
        if seguinte.tipo == "heading" and secao.propriedades.get("title") == self.textos_antes.get(seguinte.id):
            secao.propriedades["title"] = seguinte.texto.replace("\n", " ")
        return resultado.index(seguinte)


def atualizar_pagina(documento: DocumentoEditorial, pagina: int,
                     itens: List[Dict[str, Any]]) -> Dict[int, str]:
    """Troca os elementos da página pelos lidos do editor. Devolve, por índice do item, o id
    que ele ganhou e que o editor deve gravar no bloco ("" para tirar um id repetido)."""
    return _Atualizacao(documento, pagina).aplicar(itens)
