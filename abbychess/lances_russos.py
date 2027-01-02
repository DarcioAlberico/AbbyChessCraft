"""Os lances do livro russo nos boxes (R3 do `plans/plano-russo.md`), antes e depois do encaixe da
linha (`italico_pela_linha`).

O livro captura com dois pontos ("♘:e5") e às vezes só com as colunas ("ed", "gf"). A rede de
glifos lê os dois pontos como dois pontos finais, um em cima do outro, ou como um `=` em pé
(`juntar_os_dois_pontos`). O lance é da rede, que conhece as figurinas; mas o que ela não leu, ou
leu de um jeito que não é lance ("♖□2", "♘f61", "2o.♗c4"), vale como a linha o leu, se com isso a
palavra passa a ser um lance (`consertar`). A figurina nunca muda."""

from __future__ import annotations

import itertools
import re
from dataclasses import replace
from typing import Callable, Dict, List, Sequence, Tuple

from core.box_model import BoxEntry

from abbychess import pagina as pg
from abbychess.escrita import para_latino
from abbychess.leitor_de_linha import Letra

NAO_LIDO = "□"
_FIGURINA = "[♔-♟]"
_NUMERO = r"\d{1,3}(?:\.\.\.|\.)"
_FIM = r"(?:[+#!?=]|\+-|-\+)*[.,;:)\]»\"]*"
_CURTA = "|".join(a + b for a, b in itertools.permutations("abcdefgh", 2)
                  if abs(ord(a) - ord(b)) == 1)
#: A palavra que é um lance inteiro, com o número e a pontuação em volta.
LANCE = re.compile(
    rf"[(\[«\"]*(?:{_NUMERO})?(?:{_FIGURINA}?[a-h]?[1-8]?:?[a-h][1-8]{_FIGURINA}?|0-0(?:-0)?)"
    rf"{_FIM}|[(\[«\"]*{_NUMERO}(?:{_CURTA}){_FIM}|[(\[]*{_NUMERO}")
#: A captura só com as colunas, sem número: é palavra, a não ser ao lado de um lance.
CAPTURA_CURTA = re.compile(rf"[(\[]*(?:{_CURTA}){_FIM}")
#: O que pode ser um lance mal lido: tem figurina, começa pelo número do lance, é o roque, ou é
#: o sem leitura com a fileira ("□5").
_SUSPEITA = re.compile(rf"{_FIGURINA}|^[(\[]*[\doOоО□]{{1,3}}\.|^[oOоО0]-[oOоО0]"
                       r"|^[(\[]*□{1,2}[1-8]")
#: Quantos caracteres de uma palavra a linha pode consertar.
MAXIMO = 3
#: As medidas do box, em alturas do box mais alto da palavra: a maior largura de uma letra, a
#: menor da figurina com uma letra colada, a altura da vírgula e a folga do lugar da letra.
LARGURA_POR_LETRA, FIGURINA_E_LETRA, ALTURA_DA_VIRGULA, MARGEM = 0.95, 1.25, 0.45, 0.25
#: No lugar da figurina que a rede ainda vai ler, depois do corte.
COLADA = "♘"
#: O box com a figurina e a letra que a rede leu juntas ("♗x" no lugar de "♘c").
_COLADA = re.compile(rf"{_FIGURINA}\S")
#: O que a linha lê no lugar do algarismo ou da coluna, além das letras gêmeas.
_NO_LANCE = str.maketrans({"ь": "b", "б": "b", "з": "3", "З": "3", "о": "0", "О": "0", "O": "0",
                           "o": "0", "д": "d", "г": "g", "ф": "f", "—": "-", "–": "-"})


def e_lance(texto: str) -> bool:
    return LANCE.fullmatch(texto) is not None


def juntar_os_dois_pontos(boxes: List[BoxEntry], listas: Sequence[list],
                          livre: Callable[[BoxEntry], bool]) -> None:
    """Junta os dois pontos empilhados num box só, e troca por eles o `=` em pé. Muda `boxes` e,
    com ele, as `listas` paralelas. `livre`: o box que pode mudar."""
    # De trás para diante, para os índices que faltam continuarem valendo.
    for i in range(len(boxes) - 1, -1, -1):
        a, b = boxes[i], boxes[i + 1] if i + 1 < len(boxes) else None
        if not livre(a):
            continue
        if _igual_em_pe(a):
            boxes[i] = replace(a, char=":")
        elif b is not None and _empilhados(a, b) and livre(b):
            boxes[i] = replace(a, char=":", x1=min(a.x1, b.x1), y1=min(a.y1, b.y1),
                               x2=max(a.x2, b.x2), y2=max(a.y2, b.y2))
            for lista in (boxes, *listas):
                del lista[i + 1]


def _igual_em_pe(box: BoxEntry) -> bool:
    return box.char == "=" and box.x2 - box.x1 < box.y2 - box.y1


def _empilhados(a: BoxEntry, b: BoxEntry) -> bool:
    """Dois pontos finais, um em cima do outro, com um vão entre eles da altura de uma letra
    baixa."""
    if not a.char == b.char == ".":
        return False
    largura = min(a.x2 - a.x1, b.x2 - b.x1)
    vao = max(a.y1, b.y1) - min(a.y2, b.y2)
    return min(a.x2, b.x2) - max(a.x1, b.x1) > largura / 2 and largura / 2 < vao < 5 * largura


def capturas_ao_lado_de_lance(textos: Sequence[str]) -> set:
    """As posições das palavras da linha que são captura curta por estarem junto de um lance."""
    achadas = set()
    for k, texto in enumerate(textos):
        vizinhas = [*textos[max(0, k - 1):k], *textos[k + 1:k + 2]]
        if CAPTURA_CURTA.fullmatch(texto) and any(
                e_lance(v) or re.search(_FIGURINA, v) for v in vizinhas):
            achadas.add(k)
    return achadas


def consertar(boxes: Sequence[BoxEntry], letras: Sequence[Letra]) -> Dict[int, List[Letra]]:
    """Da palavra que devia ser um lance e não é, o que a linha põe no lugar de cada box
    (posição na palavra): a menor troca que dá um lance. Vazio se não há, ou se ela já é um."""
    lido = [b.char or NAO_LIDO for b in boxes]
    if not _lance_mal_lido(lido):
        return {}
    opcoes = _opcoes(boxes, lido, letras)
    # As dos boxes sem leitura vêm antes.
    ordem = sorted(opcoes, key=lambda k: lido[k] != NAO_LIDO)
    for quantas in range(1, MAXIMO + 1):
        for onde in itertools.combinations(ordem, quantas):
            if e_lance(_com_as_trocas(lido, opcoes, onde)):
                return {k: opcoes[k] for k in onde}
    return {}


def _lance_mal_lido(lido: List[str]) -> bool:
    texto = "".join(NAO_LIDO if _COLADA.fullmatch(c) else c for c in lido)
    return not e_lance(texto) and _SUSPEITA.search("".join(lido)) is not None


def _com_as_trocas(lido: List[str], opcoes: Dict[int, List[Letra]], onde: Sequence[int]) -> str:
    return "".join("".join(x.char for x in opcoes[k]) if k in onde else c
                   for k, c in enumerate(lido))


def _opcoes(boxes, lido: List[str], letras: Sequence[Letra]) -> Dict[int, List[Letra]]:
    """O que a linha leu no lugar de cada box, onde é diferente da rede."""
    alta = max(b.y2 - b.y1 for b in boxes)
    saida = {}
    for k, box in enumerate(boxes):
        if re.fullmatch(_FIGURINA, lido[k]):
            continue
        novas = _pela_forma(box, lido[k], alta) or _no_lugar(box, letras, alta)
        if novas and "".join(x.char for x in novas) != lido[k]:
            saida[k] = novas
    return saida


def _pela_forma(box: BoxEntry, lido: str, alta: int) -> List[Letra]:
    """O que se sabe sem a linha: o "o" é zero, e o "1" baixo é a vírgula."""
    if lido in ("o", "O", "о", "О"):
        return [Letra("0", box.confidence, 0.0)]
    if lido == "1" and box.y2 - box.y1 < ALTURA_DA_VIRGULA * alta:
        return [Letra(",", box.confidence, 0.0)]
    return []


def _no_lugar(box: BoxEntry, letras: Sequence[Letra], alta: int) -> List[Letra]:
    """O que a linha leu no box, no alfabeto do lance: a letra mais perto do centro dele, ou,
    no box sem leitura, todas as que caem nele ("44"). O box largo demais para elas tem uma
    figurina colada, que a linha não lê: a `COLADA` e a última letra."""
    largura = box.x2 - box.x1
    dele = [replace(x, char=para_latino(x.char).translate(_NO_LANCE)) for x in letras
            if box.x1 - largura / 2 <= x.x <= box.x2 and not x.char.isspace()]
    if box.char and not _COLADA.fullmatch(box.char):
        return sorted(dele, key=lambda x: abs(x.x - (box.x1 + box.x2) / 2))[:1]
    return _do_sem_leitura(box, dele, alta)


def _do_sem_leitura(box: BoxEntry, dele: List[Letra], alta: int) -> List[Letra]:
    """As letras do box sem leitura, entre as que a linha leu perto dele (`_no_lugar`)."""
    largura = box.x2 - box.x1
    dele = [x for x in dele
            if x.x >= box.x1 - MARGEM * alta and (x.char.isalnum() or x.char == ":")]
    if dele and largura > max(FIGURINA_E_LETRA, LARGURA_POR_LETRA * len(dele)) * alta:
        return [Letra(COLADA, 0.0, box.x1), dele[-1]]
    return dele if largura <= LARGURA_POR_LETRA * len(dele) * alta else []


def coluna_da_colada(box: BoxEntry) -> Tuple[int, int]:
    """Entre que colunas da página fica o corte entre a figurina e a letra colada nela."""
    alta = box.y2 - box.y1
    return box.x2 - round(0.75 * alta), box.x2 - round(0.4 * alta)


def ler_as_figurinas(imagem, boxes: List[BoxEntry], separadas: Sequence[BoxEntry], leitor) -> None:
    """Lê pela rede as figurinas que o encaixe separou da letra colada; o que não sai figurina
    fica sem leitura, para a revisão."""
    delas = {id(b) for b in separadas}
    pg.ler_boxes(imagem, boxes, leitor, so_pendentes=True,
                 pendentes=[id(b) in delas for b in boxes])
    for b in separadas:
        if not re.fullmatch(_FIGURINA, b.char):
            b.char, b.confidence = "", 0.0
