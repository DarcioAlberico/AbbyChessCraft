"""A figurina larga demais, que engoliu o glifo ao lado e vai à revisão (`contexto.julgar`)."""
from __future__ import annotations

from statistics import median
from typing import Dict, FrozenSet, List, Sequence

from core.notacao import FIGURINAS

#: Acima desta largura, em alturas do box, não há peça sozinha: a mais larga medida, a "♕" do Suba,
#: tem 1,26.
LARGURA_DA_PECA = 1.27
#: Quanto a figurina pode passar da largura das outras iguais da página, em frações da altura
#: dela: as do Mirkovic variam 2 px em 36, e uma letra colada acrescenta pelo menos um "l".
FOLGA_DA_FIGURINA = 0.2
#: Quantas figurinas iguais a página precisa ter para a mediana delas medir a largura; com
#: menos, a medida é a de todas as figurinas da página.
FIGURINAS_DA_MEDIDA = 3


def proporcao(entry) -> float:
    """A largura do box em alturas dele."""
    return (entry.x2 - entry.x1) / max(1, entry.y2 - entry.y1)


def figurinas_largas(pagina) -> FrozenSet[int]:
    """Os gids das figurinas mais largas que as outras da página (`FOLGA_DA_FIGURINA`) e dos boxes
    que a rede leu como peça, mais largos que uma sozinha (`LARGURA_DA_PECA`): esta medida vê a
    página em que a maioria das "♕" é "♔f". O que um padrão do livro leu ("♔f" ensinado
    num box só) segue quem o ensinou."""
    return (frozenset(b.gid for b in pagina.boxes
                      if _peca_da_rede(b.entry) and proporcao(b.entry) > LARGURA_DA_PECA)
            | _mais_largas_que_as_iguais([b for b in pagina.boxes if b.entry.char
                                          and b.entry.char in FIGURINAS]))


def _peca_da_rede(entry) -> bool:
    return (entry.char[:1] in tuple(FIGURINAS) and entry.source != "livro"
            and not entry.angulo)


def _mais_largas_que_as_iguais(figurinas: Sequence) -> FrozenSet[int]:
    if len(figurinas) < FIGURINAS_DA_MEDIDA:
        return frozenset()
    medida = _largura_de_cada_figurina(figurinas)
    return frozenset(b.gid for b in figurinas
                     if b.entry.x2 - b.entry.x1
                     > medida[b.entry.char] + FOLGA_DA_FIGURINA * (b.entry.y2 - b.entry.y1))


def _largura_de_cada_figurina(figurinas: Sequence) -> Dict[str, float]:
    """{figurina: a largura dela na página}: a mediana das iguais, ou a de todas as figurinas
    quando as iguais são menos de `FIGURINAS_DA_MEDIDA`."""
    larguras: Dict[str, List[int]] = {}
    for b in figurinas:
        larguras.setdefault(b.entry.char, []).append(b.entry.x2 - b.entry.x1)
    todas = median(w for ws in larguras.values() for w in ws)
    return {c: median(ws) if len(ws) >= FIGURINAS_DA_MEDIDA else todas
            for c, ws in larguras.items()}
