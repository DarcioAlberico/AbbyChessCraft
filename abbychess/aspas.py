"""A aspa dupla que a segmentação deixa em dois traços ("freeze//"), junta pela forma (CA-6.17).

A aspa do *Panchenko* são dois traços soltos, e cada um vira um box: a que fecha sai "//", e a que
abre, dois glifos sem leitura. Nenhum sinal do texto são dois traços iguais, baixos, encostados e
no alto da linha; "//" de um endereço desce até a base.
"""
from __future__ import annotations

from typing import Collection, Iterator

from abbychess import contexto, procedencia
from abbychess import texto as tx

#: O que a rede vê em cada traço da aspa, e o sem leitura.
_TRACOS = frozenset(["", "/", "\\", "'", "’", "‘", "`", ",", ".", "|", "1", "l", "I"])
#: Em alturas do x: o pé do traço acima da base, a altura dele, o vão entre os dois e a
#: diferença de altura entre eles. No Panchenko: 0,87; 0,5; até 0,04; até 0,04.
PE_MINIMO, ALTURA_MAXIMA, VAO_MAXIMO, DESNIVEL_MAXIMO = 0.5, 0.8, 0.25, 0.15
#: A confiança da aspa: quem decide é a forma, não a rede, que aqui viu outra coisa.
CONFIANCA = 0.95


def juntar(boxes: list, fora: Collection[int] = ()) -> int:
    """Troca no lugar, em `boxes`, os dois traços de cada aspa por um box com `"`, e devolve
    quantas juntou. `fora`: os `id` dos boxes que ficam (os mantidos à mão). O traço que um
    padrão do livro leu também fica: quem o ensinou decidiu o que ele é."""
    sobram = set()
    for primeiro, segundo in _pares(tx.pagina_avulsa(list(boxes))):
        if id(primeiro) in fora or id(segundo) in fora or id(primeiro) in sobram:
            continue
        primeiro.x1, primeiro.x2 = min(primeiro.x1, segundo.x1), max(primeiro.x2, segundo.x2)
        primeiro.y1, primeiro.y2 = min(primeiro.y1, segundo.y1), max(primeiro.y2, segundo.y2)
        primeiro.char, primeiro.confidence, primeiro.source = '"', CONFIANCA, "neural"
        procedencia.registrar(primeiro, procedencia.NENHUMA)
        sobram.add(id(segundo))
    boxes[:] = [b for b in boxes if id(b) not in sobram]
    return len(sobram)


def _pares(pagina) -> Iterator[tuple]:
    for entries, x, base in contexto.linhas_medidas(pagina):
        for a, b in zip(entries, entries[1:]):
            if _e_traco(a, x, base) and _e_traco(b, x, base) and _lado_a_lado(a, b, x):
                yield a, b


def _e_traco(e, x: float, base: float) -> bool:
    return (e.char in _TRACOS and e.source != "livro" and not e.angulo and not e.negativo
            and e.y2 < base - PE_MINIMO * x and e.y2 - e.y1 < ALTURA_MAXIMA * x
            and e.x2 - e.x1 < e.y2 - e.y1)


def _lado_a_lado(a, b, x: float) -> bool:
    return (abs(a.y1 - b.y1) < DESNIVEL_MAXIMO * x and abs(a.y2 - b.y2) < DESNIVEL_MAXIMO * x
            and b.x1 - a.x2 < VAO_MAXIMO * x)
