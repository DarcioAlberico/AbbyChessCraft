"""As listas do modo editorial nas exportações: o número de cada item e as etiquetas que o
abrem e fecham.

O elemento guarda ``lista`` (o estilo: ``disc``, ``decimal``...) e ``nivel_lista``. Os itens
seguidos do mesmo estilo e nível são uma lista; o subitem não a interrompe, e o parágrafo
comum, a tabela, o objeto e a quebra de página, sim. É o que o editor mostra.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Dict, Hashable, Iterable, List, Mapping, Optional, Tuple

from abbychess.modelo_editorial import ElementoEditorial

MARCADORES = {"disc": "•", "circle": "◦", "square": "▪"}
NUMERADAS = ("decimal", "lower-alpha", "upper-alpha", "lower-roman", "upper-roman")
ESTILOS = frozenset((*MARCADORES, *NUMERADAS))
TIPOS = frozenset({"paragraph", "heading", "note", "caption", "text_run"})
#: O recuo de cada nível e o do marcador, em pontos.
RECUO_DO_NIVEL, RECUO_DO_MARCADOR = 36.0, 18.0
_ROMANOS = ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"),
            (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i"))


@dataclass(frozen=True)
class Item:
    """O lugar do parágrafo na lista. ``grupo`` é a lista dele; ``sozinho``, o título, que as
    saídas não deixam dentro da lista dos outros (ele pode abrir um capítulo)."""
    estilo: str
    nivel: int
    numero: int
    grupo: str
    sozinho: bool = False


def _estilo(elemento: ElementoEditorial) -> str:
    estilo = elemento.propriedades.get("lista")
    return estilo if elemento.tipo in TIPOS and isinstance(estilo, str) and estilo in ESTILOS else ""


def itens(elementos: Iterable[ElementoEditorial]) -> Dict[str, Item]:
    """O item de cada elemento que está numa lista, pelo id."""
    abertas: List[Item] = []                    # o último item de cada nível, do raso ao fundo
    saida: Dict[str, Item] = {}
    for e in elementos:
        estilo = _estilo(e)
        if not estilo:
            abertas.clear()
            continue
        nivel = max(1, int(e.propriedades.get("nivel_lista") or 1))
        anterior = _a_lista_do_nivel(abertas, nivel)
        if anterior is None or anterior.estilo != estilo:
            anterior = Item(estilo, nivel, 0, e.id)
        saida[e.id] = replace(anterior, numero=anterior.numero + 1, sozinho=e.tipo == "heading")
        abertas.append(saida[e.id])
    return saida


def _a_lista_do_nivel(abertas: List[Item], nivel: int) -> Optional[Item]:
    """Tira das abertas as mais fundas e a deste nível; devolve o último item desta."""
    while abertas and abertas[-1].nivel > nivel:
        abertas.pop()
    return abertas.pop() if abertas and abertas[-1].nivel == nivel else None


def _letras(numero: int) -> str:
    saida = ""
    while numero > 0:
        numero, resto = divmod(numero - 1, 26)
        saida = chr(ord("a") + resto) + saida
    return saida


def _romano(numero: int) -> str:
    saida = ""
    for valor, letras in _ROMANOS:
        vezes, numero = divmod(numero, valor)
        saida += letras * vezes
    return saida


def rotulo(item: Item) -> str:
    """O que se escreve antes do item: ``3.``, ``c.``, ``iii.`` ou o marcador."""
    if item.estilo in MARCADORES:
        return MARCADORES[item.estilo]
    texto = str(item.numero)
    if item.estilo.endswith("alpha"):
        texto = _letras(item.numero)
    elif item.estilo.endswith("roman"):
        texto = _romano(item.numero)
    return (texto.upper() if item.estilo.startswith("upper") else texto) + "."


def item_de(bloco) -> Optional[Item]:
    """O item que o exportador editorial pôs no bloco; ``None`` no que não é de lista."""
    return getattr(bloco, "item_de_lista", None)


# ---------------------------------------------------------------- HTML e EPUB

def formato_do_item(formato: Mapping[str, Any]) -> Dict[str, Any]:
    """A formatação do parágrafo dentro do ``<li>``: sem o recuo e os espaços da prosa, salvo
    os escolhidos no editor."""
    return {"recuo_primeira": 0, "espaco_antes": 0, "espaco_depois": 0, **formato}


def _etiqueta(item: Item) -> str:
    return "ul" if item.estilo in MARCADORES else "ol"


class _Molduras:
    def __init__(self):
        self.saida: Dict[Hashable, List[str]] = {}
        self.abertas: List[Item] = []
        self.ultima: Hashable = None

    def _fechar(self, ate: int = 0) -> None:
        """Fecha as listas mais fundas que o nível ``ate``."""
        while self.abertas and self.abertas[-1].nivel > ate:
            self.saida[self.ultima][1] += f"</li></{_etiqueta(self.abertas.pop())}>"

    def _abrir(self, item: Item) -> str:
        comeco = f' start="{item.numero}"' if item.numero > 1 and item.estilo in NUMERADAS else ""
        falta = (item.nivel - 1 - len(self.abertas)) * RECUO_DO_NIVEL
        margem = f";margin-left:{falta:g}pt" if falta > 0 and not self.abertas else ""
        return f'<{_etiqueta(item)}{comeco} style="list-style-type:{item.estilo}{margem}"><li>'

    def por(self, chave: Hashable, item: Optional[Item]) -> None:
        if item is None:
            self._fechar()
            return
        self._fechar(0 if item.sozinho else item.nivel)
        atual = self.abertas[-1] if self.abertas else None
        if atual is not None and atual.grupo == item.grupo:
            self.saida[self.ultima][1] += "</li>"
            pulou = item.numero != atual.numero + 1 and item.estilo in NUMERADAS
            antes = f'<li value="{item.numero}">' if pulou else "<li>"
            self.abertas[-1] = item
        else:
            self._fechar(item.nivel - 1)
            antes = self._abrir(item)
            self.abertas.append(item)
        self.saida[chave] = [antes, ""]
        self.ultima = chave
        if item.sozinho:
            self._fechar()

    def fim(self) -> Dict[Hashable, Tuple[str, str]]:
        self._fechar()
        return {chave: (antes, depois) for chave, (antes, depois) in self.saida.items()}


def molduras(entradas: Iterable[Tuple[Hashable, Optional[Item]]]) -> Dict[Hashable, Tuple[str, str]]:
    """As etiquetas antes e depois de cada item, na ordem em que saem; o que vem com ``None``
    fecha as listas. A lista de nível mais fundo fica dentro do item de cima."""
    escrita = _Molduras()
    for chave, item in entradas:
        escrita.por(chave, item)
    return escrita.fim()


def no_li(elemento: ElementoEditorial) -> ElementoEditorial:
    """O elemento para o HTML, com a formatação de dentro do ``<li>``."""
    return replace(elemento, propriedades=formato_do_item(elemento.propriedades))


def na_folha(elemento: ElementoEditorial, item: Item) -> ElementoEditorial:
    """O elemento para o PDF da CLI, cujo motor não numera: o recuo fica no parágrafo, e o
    ``rotulo`` é escrito na frente."""
    recuo = float(elemento.propriedades.get("recuo") or 0) + RECUO_DO_NIVEL * item.nivel
    return replace(elemento, propriedades={**elemento.propriedades, "recuo": recuo,
                                           "recuo_primeira": -RECUO_DO_MARCADOR})
