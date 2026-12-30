"""O glifo sem leitura encostado numa área automática da página lida entra nela.

**As áreas da página lida são desenhadas pelos glifos lidos** (`zonas.depois_de_ler`),
porque é o texto lido que diz se a área é título, legenda ou nota, e com os sem leitura
junto o desenho muda: eles ligam blocos vizinhos (o título funde com o parágrafo) e mudam a
régua do título. Medido em 650 páginas de 6 projetos, desenhar com todos os boxes mudava o
número de títulos em 31 delas (no Odds & Ends p. 116, de 19 para 9).

**Mas o glifo sem leitura na ponta da linha ficava de fora**, e a releitura com as áreas
gravadas só aceita o glifo com o centro numa área: ele sumia. No Aagaard (*A Matter of
Endgame Technique*, p. 10) era o "es" de "themes" e o "k" de "book" dos títulos; nas 650
páginas, 295 glifos do tamanho de letra. Esticada aqui, a área os cobre (sobram 82, os
soltos longe de toda área, como o número de um diagrama), sem nascer área nova, sem fundir
duas e sem mudar função nenhuma.

O glifo precisa estar encostado na área **como ela saiu**, e não na já esticada: senão a
área anda de glifo em glifo pelas casas hachuradas de um diagrama não reconhecido (no Grau
p. 156, um título engolia a fileira). E a área não estica para encostar noutra.
"""

from __future__ import annotations

from dataclasses import replace
from statistics import median
from typing import Callable, List, Optional, Sequence

from core.box_model import BoxEntry

#: Até esta distância de um lado da área, em alturas de letra.
ALCANCE_DO_SEM_LEITURA = 1.0
#: Só com tamanho de letra: até esta altura, em alturas de letra, e até 1,5 vez isso de
#: largura, que é o par colado (o "es").
TAMANHO_DO_SEM_LEITURA = 2.0
LARGURA_DO_PAR = 1.5
#: Na área gravada, a partir desta altura, em alturas de letra: o cisco ao lado do título, de
#: 2 px, entrava na área e a rede o lia "L" (Chess Evolution 1, p. 1833).
ALTURA_MINIMA = 0.5


def com_os_sem_leitura(zonas: Sequence, boxes: Sequence[BoxEntry], largura: int,
                       altura: int, folga_do_bloco: float,
                       e_texto: Callable[[object], bool], todos: bool = False) -> List:
    """As áreas automáticas (`zonas.Zona`) esticadas até o glifo sem leitura encostado
    nelas; só as de texto (`e_texto`), com a folga do bloco em volta do glifo. Recebe as
    duas de `zonas`, que importa este módulo.

    Com `todos`, também o glifo lido, ou ainda por ler, ao lado da área: é a releitura com as
    áreas gravadas por uma versão que não esticava. O "g" de "Scoring" (Chess Evolution 1)
    tinha saído sem leitura, ficou fora da área do título, e reler não o trazia de volta."""
    lidos = [b for b in boxes if b.char or todos]
    if not lidos:
        return list(zonas)
    escala = median(b.y2 - b.y1 for b in lidos)
    folga = max(2, int(round(escala * folga_do_bloco)))
    originais = list(zonas)
    saida = list(zonas)
    for b in _candidatos(boxes, saida, escala, todos):
        i = _area_que_estica(originais, saida, b, ALCANCE_DO_SEM_LEITURA * escala, e_texto)
        if i is not None:
            saida[i] = _sem_encostar(saida, i, b, _esticada(saida[i], b, folga, largura, altura))
    return saida


def _sem_encostar(zonas: Sequence, i: int, box: BoxEntry, nova):
    """A área `i` esticada para a `nova`, ou só para o lado, se a perna do "g" tocaria a segunda
    linha do título; como estava, se nem assim ela deixa de encostar noutra."""
    velha = zonas[i]
    for tentativa in (nova, replace(nova, y1=velha.y1, y2=velha.y2)):
        if tentativa.contem_o_centro(box) and not _encostaria_noutra(zonas, i, tentativa):
            return tentativa
    return velha


def _candidatos(boxes: Sequence[BoxEntry], zonas: Sequence, escala: float,
                todos: bool) -> List[BoxEntry]:
    """Os glifos sem leitura (ou `todos`) do tamanho de letra que nenhuma área cobre."""
    maximo = TAMANHO_DO_SEM_LEITURA * escala
    soltos = [b for b in boxes if not _coberto(b, zonas)]
    if not todos:
        return _que_cabem([b for b in soltos if not b.char], maximo)
    # A letra do título passa do tamanho da prosa: vale o da vizinha.
    return [b for b in soltos if b.y2 - b.y1 >= ALTURA_MINIMA * escala
            and _cabe(b, max(maximo, _altura_ao_lado(b, boxes)))]


def _que_cabem(boxes: Sequence[BoxEntry], maximo: float) -> List[BoxEntry]:
    return [b for b in boxes if _cabe(b, maximo)]


def _coberto(box: BoxEntry, zonas: Sequence) -> bool:
    return any(z.contem_o_centro(box) for z in zonas)


def _cabe(b: BoxEntry, maximo: float) -> bool:
    return b.y2 - b.y1 <= maximo and b.x2 - b.x1 <= LARGURA_DO_PAR * maximo


def _altura_ao_lado(box: BoxEntry, boxes: Sequence[BoxEntry]) -> float:
    """A altura do glifo à esquerda do box, na mesma linha e quase encostado; 0 sem ele."""
    altura = box.y2 - box.y1
    ao_lado = [b.y2 - b.y1 for b in boxes
               if b is not box and 0 <= box.x1 - b.x2 + altura / 4 <= altura / 2
               and _vao(b.y1, b.y2, box.y1, box.y2) == 0]
    return TAMANHO_DO_SEM_LEITURA * max(ao_lado, default=0)


def _area_que_estica(originais: Sequence, saida: Sequence, box: BoxEntry, alcance: float,
                     e_texto: Callable[[object], bool]) -> Optional[int]:
    """A área que estica até o box: a encostada nele como saiu, se outra área já esticada
    não o cobriu."""
    if _coberto(box, saida):
        return None
    return _area_encostada(originais, box, alcance, e_texto)


def _area_encostada(zonas: Sequence, box: BoxEntry, alcance: float,
                    e_texto: Callable[[object], bool]) -> Optional[int]:
    """A área de texto encostada no box, ou `None`: primeiro a da linha dele (a perna do "g"
    toca a de baixo), e depois a mais perto."""
    meio = (box.y1 + box.y2) / 2
    perto = [(not z.y1 <= meio <= z.y2,
              _vao(z.x1, z.x2, box.x1, box.x2) + _vao(z.y1, z.y2, box.y1, box.y2), i)
             for i, z in enumerate(zonas) if e_texto(z) and _encostado(z, box, alcance)]
    return min(perto)[2] if perto else None


def _esticada(zona, box: BoxEntry, folga: int, largura: int, altura: int):
    return replace(zona, x1=max(0, min(zona.x1, box.x1 - folga)),
                   y1=max(0, min(zona.y1, box.y1 - folga)),
                   x2=min(largura, max(zona.x2, box.x2 + folga)),
                   y2=min(altura, max(zona.y2, box.y2 + folga)))


def _encostaria_noutra(zonas: Sequence, i: int, nova) -> bool:
    """A área `i`, esticada, passaria a tocar outra que ela não tocava."""
    return any(k != i and _tocam(nova, o) and not _tocam(zonas[i], o)
               for k, o in enumerate(zonas))


def _vao(a1: float, a2: float, b1: float, b2: float) -> float:
    """O vão entre dois intervalos; 0 quando se tocam ou se sobrepõem."""
    return max(0, max(a1, b1) - min(a2, b2))


def _encostado(zona, box: BoxEntry, alcance: float) -> bool:
    """O box encostado num lado da área: dentro da faixa dela num eixo, e a até `alcance`
    no outro."""
    vx, vy = _vao(zona.x1, zona.x2, box.x1, box.x2), _vao(zona.y1, zona.y2, box.y1, box.y2)
    return (vy == 0 and vx <= alcance) or (vx == 0 and vy <= alcance)


def _tocam(a, b) -> bool:
    return _vao(a.x1, a.x2, b.x1, b.x2) == 0 and _vao(a.y1, a.y2, b.y1, b.y2) == 0
