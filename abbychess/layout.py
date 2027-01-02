"""Análise de layout compartilhada pelo Documento e pela exportação.

O primeiro estágio público é a ordem de leitura em colunas. Ele divide a página em trechos
independentes antes de formar linhas, para que o rodapé de uma coluna nunca se misture ao
topo da seguinte. Faixas que atravessam a calha, como títulos, ficam entre os trechos.
"""

from __future__ import annotations

import re
import copy
import statistics
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from core.box_model import BoxEntry

from abbychess.capitular import na_primeira_linha
from abbychess.modelo import FIGURINAS

#: Quanto da calha, de cada lado, não conta para um box atravessar: o `9` que abre a coluna
#: da direita encosta na calha sem atravessá-la.
MARGEM_DA_CALHA = 0.25
#: Filas de texto que cada coluna precisa ter para a página ser lida em colunas. Com três (a
#: exportação até 2026-10-23), filas curtas apareciam por acaso depois de dividir ou juntar
#: boxes, e páginas de diagramas viravam colunas que cortavam os tabuleiros (3 de 160
#: páginas de 8 livros, `docs/revisoes/pendencias.md`); com seis, nenhuma página real perde
#: as colunas que tem. O Documento e a exportação usam a mesma, e leem a página igual.
FILAS_DE_COLUNA = 6
#: A linha que atravessa a calha (`_linhas_que_atravessam`): o vão dela na calha, em larguras
#: da calha. No Mirkovic (calha de 48 px), as linhas de largura total têm de -10 a 21 px ali
#: e o título centrado 13; entre as duas colunas o vão é a calha inteira ou mais.
VAO_DA_LINHA_NA_CALHA = 0.6
#: Quantos tabuleiros empilhados fazem uma coluna (`_coluna_dos_tabuleiros`). Um só é o que o
#: parágrafo contorna, e o lugar dele é decidido pelo fim de frase (`texto._lugar_do_diagrama`).
TABULEIROS_DA_COLUNA = 2
#: Quanto da altura da pilha de tabuleiros o texto ao lado precisa acompanhar para ser coluna.
COBERTURA_DA_PILHA = 0.5
#: O título do comentário de um diagrama ("Diagram 1-10"), tolerando o OCR no meio da palavra
#: ("Di ram 23–4", "Dia am l-5", "Diagram 19-1o"; Yusupov completo).
TITULO_DO_DIAGRAMA = re.compile(r"^\s*(?:Di[a-zà-ú ]{0,9}|Диа[а-я ]{0,8})\s*[\dlIoO—–-][\dlIoO—–\- ]*[\s.]*$",
                                re.IGNORECASE)
FIM_DE_FRASE = re.compile(r"[.:!?]\s*$")
ChaveDeLeitura = Tuple[int, int]
Caixa = Tuple[int, int, int, int]
#: Uma linha lida: o trecho, o topo e o texto.
LinhaLida = Tuple[ChaveDeLeitura, float, str]
#: Um lugar na leitura: o trecho e o topo da linha diante da qual se entra.
Lugar = Tuple[ChaveDeLeitura, float]


def _coluna_de(x: float, colunas: Sequence[Tuple[int, int]]) -> int:
    """A coluna que contém ``x`` ou, na calha, a coluna mais próxima."""
    for i, (inicio, fim) in enumerate(colunas):
        if inicio <= x <= fim:
            return i
    return min(range(len(colunas)),
               key=lambda i: min(abs(x - colunas[i][0]), abs(x - colunas[i][1])))


@dataclass(frozen=True)
class OrdemDeLeitura:
    """Colunas e faixas transversais de uma página, numa interface sem detalhes do core: a
    ordem de leitura em trechos de uma coluna só, `(faixa, coluna)`, do Documento e da
    exportação.

    **As linhas se montam dentro de cada trecho.** O `core.notacao` monta a linha pela
    altura, na ordem de leitura do `BoxService`; quando ela passa do pé de uma coluna para o
    alto da seguinte, o caractere de cima "não está abaixo" da linha corrente e entra nela
    (no Odds & Ends, `isfantastic:16...d3`, a linha de uma coluna colada à da outra).

    O que atravessa a calha (o título centrado sobre as duas colunas) é uma faixa sozinha,
    na altura dele; entre duas dessas, as colunas da esquerda para a direita. Página de uma
    coluna é um trecho só. A mesma chave ordena as figuras da exportação (`chave` de um
    ponto): o diagrama da coluna da esquerda fica entre os parágrafos dela.

    Os glifos não veem a coluna feita só de tabuleiros (a p. 12 do Yusupov, três diagramas de um
    lado e o comentário do outro): `tabuleiros`, as caixas deles, a mostram."""

    colunas: Tuple[Tuple[int, int], ...] = ()
    faixas: Tuple[Tuple[float, float], ...] = ()
    #: A detecção do core sobre a página inteira; quando a página é um trecho só, o core a
    #: reaproveita (`deteccao_do_trecho`) em vez de refazê-la: ela é a parte mais cara de
    #: montar o texto, e o índice da busca monta o de todas as páginas.
    deteccao: object = field(default=None, compare=False, repr=False)
    #: A coluna feita só de tabuleiros (`_coluna_dos_tabuleiros`), se houver: quem a lê é
    #: `lugares_da_pilha`.
    coluna_da_pilha: Optional[int] = None

    @classmethod
    def da_pagina(cls, boxes: Sequence[BoxEntry], tabuleiros: Sequence[Caixa] = ()
                  ) -> "OrdemDeLeitura":
        from core.services.box_service import BoxService

        if len(boxes) < 2:
            return cls()
        deteccao = BoxService.detectar_colunas_e_transversais(list(boxes))
        colunas = deteccao[0]
        altura = statistics.median(b.y2 - b.y1 for b in boxes)
        pilha = None
        if len(colunas) < 2 or _filas_de_cada_coluna(boxes, colunas, altura) < FILAS_DE_COLUNA:
            colunas = _coluna_dos_tabuleiros(boxes, tabuleiros, altura)
            pilha = _coluna_de((tabuleiros[0][0] + tabuleiros[0][2]) / 2, colunas) if colunas else None
        if len(colunas) < 2:
            return cls(deteccao=deteccao)
        grupos = _grupos_pela_altura(_na_calha(boxes, _calhas(colunas), altura))
        faixas = _faixas_dos_grupos(grupos, altura)
        faixas += _linhas_que_atravessam(boxes, colunas, altura)
        return cls(tuple(tuple(c) for c in colunas), _unidas(faixas), coluna_da_pilha=pilha)

    def chave(self, x: float, y: float) -> ChaveDeLeitura:
        if not self.colunas:
            return 0, 0
        faixa = 2 * len(self.faixas)
        for k, (topo, pe) in enumerate(self.faixas):
            if topo <= y <= pe:
                faixa = 2 * k + 1
                break
            if y < topo:
                faixa = 2 * k
                break
        return faixa, 0 if faixa % 2 else _coluna_de(x, self.colunas)

    def trechos(self, boxes: Sequence[BoxEntry]) -> List[Tuple[ChaveDeLeitura, List[int]]]:
        """Índices agrupados por trecho, na ordem em que a página deve ser lida."""
        por_trecho: Dict[ChaveDeLeitura, List[int]] = {}
        for i, box in enumerate(boxes):
            chave = self.chave((box.x1 + box.x2) / 2, (box.y1 + box.y2) / 2)
            por_trecho.setdefault(chave, []).append(i)
        return [(chave, por_trecho[chave]) for chave in sorted(por_trecho)]

    def deteccao_do_trecho(self, indices: Sequence[int], boxes: Sequence[BoxEntry]):
        """A detecção para `palavras_da_pagina` do trecho: a da página, quando o trecho é a
        página inteira (os mesmos boxes, na mesma ordem); senão, a do trecho, que só fica com
        as colunas que ela acha nele se cada uma tem `FILAS_DE_COLUNA` filas, como as da
        página (`_deteccao_do_trecho`)."""
        if len(indices) == len(boxes):
            return self.deteccao
        return _deteccao_do_trecho([boxes[i] for i in indices], boxes)

    def linhas_do_trecho(self, indices: Sequence[int], boxes: Sequence[BoxEntry],
                         gancho_do_livro: float = 0.0) -> list:
        """As linhas de palavras do trecho (`palavras_da_pagina` do core, com os índices dos
        símbolos relativos ao trecho), com a capitular na primeira linha dela, partidas depois do gancho do "f" (`partir_depois_do_f`)
        e nos vãos largos demais (`partir_nos_vaos`)."""
        from core.notacao import LIMIAR_ESPACO, Palavra, palavras_da_pagina

        trecho = [boxes[i] for i in indices]
        deteccao = self.deteccao_do_trecho(indices, boxes)
        trocados = {**_os_de_duas_linhas(trecho), **na_primeira_linha(trecho)}
        if trocados:
            trecho = [trocados.get(id(b), b) for b in trecho]
            if deteccao is not None:            # os transversais vêm por identidade
                deteccao = (deteccao[0], [[trocados.get(id(b), b) for b in e]
                                          for e in deteccao[1]])
        linhas = palavras_da_pagina(trecho, deteccao)
        if len(indices) < len(boxes):
            linhas = partir_pela_pagina(linhas, trecho, boxes)
        linhas = refazer_os_titulos(linhas, trecho, boxes, Palavra, LIMIAR_ESPACO)

        def gancho_da_pagina() -> float:
            """O da página; sem amostras nela, o do livro (`Pagina.gancho_do_livro`)."""
            return (gancho_relativo(palavras_da_pagina(list(boxes), self.deteccao), boxes)
                    or gancho_do_livro)

        return partir_nos_vaos(partir_depois_do_f(linhas, trecho, gancho_da_pagina), trecho)


#: A caixa de duas linhas, em alturas de letra alta do trecho: daqui para cima é candidata. O
#: "g" com o rei da linha de baixo tem ~2,2 no Aagaard, e a figurina sozinha, ~1,2.
ALTURA_DE_DUAS_LINHAS = 1.5
#: A letra alta é este percentil das alturas: a mediana, numa página de prosa, é a da letra
#: baixa (20 px contra 32), e deixava os algarismos de fora dos vizinhos (Aagaard, p. 239).
PERCENTIL_DA_LETRA_ALTA = 80
#: Até onde, em alturas de letra alta, vão os vizinhos que mostram as duas linhas.
VIZINHOS_DA_CAIXA = 8


def _os_de_duas_linhas(trecho: Sequence[BoxEntry]) -> Dict[int, BoxEntry]:
    """`id` da caixa que cobre duas linhas -> a cópia dela só com a altura de uma: a de baixo,
    se foi lida como figurina (que não tem descendente: o resto é da letra de cima); senão, a
    de cima.

    O descendente de uma linha que encosta no glifo de baixo sai do contorno numa caixa só (o
    "g5" sobre o "♔h3" na p. 105 do Aagaard). Ela tem o topo das letras baixas e o meio na
    outra linha: abria uma linha nova, e o "e", o "x" e o ponto que faltavam entrar na de cima
    iam com ela ("53 5 ♕ 4+" e, embaixo, ". □ e")."""
    if len(trecho) < 5:
        return {}
    caixas = np.array([(b.x1, b.y1, b.x2, b.y2) for b in trecho], dtype=float)
    alturas = caixas[:, 3] - caixas[:, 1]
    altura = float(np.percentile(alturas, PERCENTIL_DA_LETRA_ALTA))
    trocados = {}
    for k in np.flatnonzero(alturas > ALTURA_DE_DUAS_LINHAS * altura):
        entre = _entre_as_linhas(caixas, alturas, int(k), altura)
        if entre is not None:
            copia = copy.copy(trecho[k])
            if copia.char and copia.char[0] in FIGURINAS:
                copia.y1 = entre[1]
            else:
                copia.y2 = entre[0]
            trocados[id(trecho[k])] = copia
    return trocados


def _entre_as_linhas(caixas, alturas, k: int, altura: float) -> Optional[Tuple[int, int]]:
    """O pé da linha de cima e o topo da de baixo, se os vizinhos da caixa `k` estão em duas linhas, uma em cada
    metade dela; senão None. A capitular, que também cobre duas, não tem texto à esquerda."""
    x1, y1, x2, y2 = caixas[k]
    longe = VIZINHOS_DA_CAIXA * altura
    dentro = np.minimum(caixas[:, 3], y2) - np.maximum(caixas[:, 1], y1)
    perto = ((caixas[:, 0] < x2 + longe) & (caixas[:, 2] > x1 - longe)
             & (alturas > 0.5 * altura) & (alturas <= ALTURA_DE_DUAS_LINHAS * altura)
             & (dentro > 0.4 * alturas))
    perto[k] = False
    de_cima = perto & ((caixas[:, 1] + caixas[:, 3]) / 2 < (y1 + y2) / 2)
    de_baixo = perto & ~de_cima
    if de_cima.sum() < 2 or de_baixo.sum() < 2 or not (perto & (caixas[:, 2] <= x1 + 2)).any():
        return None
    pe, topo = float(np.median(caixas[de_cima, 3])), float(np.median(caixas[de_baixo, 1]))
    return (int(pe), int(topo)) if y1 < pe < topo < y2 else None


def _filas_de_cada_coluna(boxes: Sequence[BoxEntry], colunas, altura: float) -> int:
    """Quantas filas de texto (alturas de glifo) tem a coluna que tem menos."""
    return min(_filas_do_lado([b for b in boxes if inicio <= (b.x1 + b.x2) / 2 <= fim], altura)
               for inicio, fim in colunas)


#: A detecção de uma coluna só: o core lê os glifos pelas linhas (`sort_boxes_reading_order`).
UMA_COLUNA: tuple = ((), ())


def _deteccao_do_trecho(trecho: Sequence[BoxEntry], pagina: Sequence[BoxEntry]) -> tuple:
    """A detecção do core no trecho, ou `UMA_COLUNA` quando as colunas que ela acha não têm
    `FILAS_DE_COLUNA` filas cada uma. O vão que atravessa as poucas linhas de um trecho não é
    calha: na p. 157 do Seirawan, acima da faixa do lance, "sivamente ou" e "vitorioso." à
    esquerda de um vão de 24 px viravam coluna, e o core, ao passar do pé dela ao alto da
    seguinte, juntava "vitorioso." (y 1480) ao cabeçalho (y 160) numa linha só."""
    from core.services.box_service import BoxService

    deteccao = BoxService.detectar_colunas_e_transversais(list(trecho))
    colunas = deteccao[0]
    if len(colunas) < 2:
        return deteccao
    altura = statistics.median(b.y2 - b.y1 for b in pagina)
    if _filas_de_cada_coluna(trecho, colunas, altura) < FILAS_DE_COLUNA:
        return UMA_COLUNA
    return deteccao


def _coluna_dos_tabuleiros(boxes: Sequence[BoxEntry], tabuleiros: Sequence[Caixa], altura: float
                           ) -> Tuple[Tuple[int, int], ...]:
    """As duas colunas (a dos tabuleiros e a do texto) da página cujos tabuleiros, todos
    empilhados, têm o texto de um lado só, em `FILAS_DE_COLUNA` filas ou mais, sem nada que
    atravesse a calha na altura deles; `()` se não for assim."""
    pilha = sorted(tabuleiros, key=lambda c: c[1])
    if not _empilhados(pilha):
        return ()
    topo, pe = pilha[0][1], pilha[-1][3]
    na_altura = [b for b in boxes if b.y1 < pe and b.y2 > topo]
    return _colunas_dos_lados(na_altura, min(c[0] for c in pilha), max(c[2] for c in pilha),
                              altura, pe - topo)


def _colunas_dos_lados(na_altura: Sequence[BoxEntry], inicio: int, fim: int, altura: float,
                       altura_da_pilha: int) -> Tuple[Tuple[int, int], ...]:
    """A pilha em x (`inicio`, `fim`) e o texto do único lado que é coluna; `()` se nenhum
    lado for, se os dois forem ou se algum glifo cruzar a borda da pilha."""
    if _cruza_a_borda(na_altura, inicio, fim):
        return ()
    antes = [b for b in na_altura if b.x2 <= inicio]
    depois = [b for b in na_altura if b.x1 >= fim]
    coluna_antes = _e_coluna_ao_lado(antes, altura, altura_da_pilha)
    coluna_depois = _e_coluna_ao_lado(depois, altura, altura_da_pilha)
    if coluna_antes == coluna_depois:
        return ()
    if coluna_depois:
        return (inicio, fim), _extensao_em_x(depois)
    return _extensao_em_x(antes), (inicio, fim)


def _cruza_a_borda(boxes: Sequence[BoxEntry], inicio: int, fim: int) -> bool:
    return any(b.x1 < fim < b.x2 or b.x1 < inicio < b.x2 for b in boxes)


def _empilhados(pilha: Sequence[Caixa]) -> bool:
    """Os tabuleiros (de cima para baixo) bastam para uma coluna, um sobre o outro."""
    return (len(pilha) >= TABULEIROS_DA_COLUNA
            and all(a[3] <= b[1] for a, b in zip(pilha, pilha[1:])))


def _extensao_em_x(boxes: Sequence[BoxEntry]) -> Tuple[int, int]:
    return min(b.x1 for b in boxes), max(b.x2 for b in boxes)


def _e_coluna_ao_lado(boxes: Sequence[BoxEntry], altura: float, altura_da_pilha: int) -> bool:
    """O texto ao lado da pilha é uma coluna: tem as filas e acompanha a altura dela. As poucas
    linhas entre dois tabuleiros centrados não são (Odds & Ends, i177)."""
    if _filas_do_lado(boxes, altura) < FILAS_DE_COLUNA:
        return False
    extensao = max(b.y2 for b in boxes) - min(b.y1 for b in boxes)
    return extensao >= COBERTURA_DA_PILHA * altura_da_pilha


def _filas_do_lado(boxes: Sequence[BoxEntry], altura: float) -> int:
    """Quantas filas de texto (alturas de glifo) os glifos ocupam."""
    return len({round(((b.y1 + b.y2) / 2) / max(1.0, altura)) for b in boxes})


def lugares_da_pilha(ordem: OrdemDeLeitura, tabuleiros: Sequence[Caixa],
                     linhas: Sequence[LinhaLida], altura: float
                     ) -> Tuple[List[Lugar], Dict[Lugar, Lugar]]:
    """Onde a coluna só de tabuleiros entra no texto: o lugar de cada tabuleiro, de cima para
    baixo, e o de cada legenda lida na coluna deles, pelo lugar dela.

    O comentário fica ao lado do tabuleiro, e lê-los por colunas agruparia os diagramas longe
    dele: com um título por tabuleiro, cada um entra antes do seu. Sem isso (o OCR perdeu um),
    na altura dele, depois de um fim de frase. A legenda acompanha o tabuleiro mais perto."""
    pilha = sorted(tabuleiros, key=lambda c: (c[1], c[0]))
    # A faixa ímpar atravessa a calha: não é de coluna nenhuma.
    na_pilha = [ln for ln in linhas if ln[0][0] % 2 == 0 and ln[0][1] == ordem.coluna_da_pilha]
    do_texto = [ln for ln in linhas if ln[0][0] % 2 == 1 or ln[0][1] != ordem.coluna_da_pilha]
    lugares = _lugares_dos_tabuleiros(pilha, do_texto, altura)
    legendas = {ln[:2]: lugares[_tabuleiro_mais_perto(ln[1], pilha)] for ln in na_pilha
                if TITULO_DO_DIAGRAMA.match(ln[2])}
    return lugares, legendas


def _lugares_dos_tabuleiros(pilha: Sequence[Caixa], do_texto: Sequence[LinhaLida], altura: float
                            ) -> List[Lugar]:
    titulos = [ln[:2] for ln in do_texto if TITULO_DO_DIAGRAMA.match(ln[2])]
    if len(titulos) == len(pilha):
        return titulos
    return [_lugar_pela_altura(c, do_texto, altura) for c in pilha]


def _lugar_pela_altura(caixa: Caixa, do_texto: Sequence[LinhaLida], altura: float) -> Lugar:
    """A primeira linha do texto na altura do tabuleiro ou abaixo, ou a primeira depois dela que
    segue um fim de frase, para não partir o parágrafo; depois da última, se não houver."""
    k = next((k for k, ln in enumerate(do_texto) if ln[1] >= caixa[1] - altura), None)
    if k is None:
        return do_texto[-1][0], do_texto[-1][1] + 1
    depois = next((j for j in range(k, len(do_texto))
                   if j == 0 or FIM_DE_FRASE.search(do_texto[j - 1][2])), k)
    return do_texto[depois][:2]


def _tabuleiro_mais_perto(topo: float, pilha: Sequence[Caixa]) -> int:
    """O índice do tabuleiro cuja caixa fica mais perto da altura `topo`."""
    return min(range(len(pilha)),
               key=lambda k: max(pilha[k][1] - topo, topo - pilha[k][3], 0))


def partes_pelas_areas(areas_das_palavras: Sequence[Sequence[Optional[int]]]) -> List[List[int]]:
    """Os índices das palavras de uma linha repartidos pela área ordenada de cada uma, as partes
    na ordem em que a linha as lê. `areas_das_palavras[k]` é a área de cada glifo da palavra
    `k` (a ordem dela; `None`: sem área ordenada), e a da palavra é a da maioria deles.

    A página de exercícios em grade (Aagaard, "Exercises to Chapter 1": três diagramas por
    fila, as estrelas em cima e a solução embaixo) é lida como uma coluna só, e as estrelas da
    fila inteira formam uma linha; com um snip em volta de cada exercício, cada pedaço da linha
    vai com o snip dele, e não todos com o da maioria. A palavra sem área fica com a parte da
    anterior (a primeira, com a da seguinte). Com menos de duas áreas, a linha inteira."""
    areas = [_area_da_maioria(glifos) for glifos in areas_das_palavras]
    distintas = list(dict.fromkeys(a for a in areas if a is not None))
    if len(distintas) < 2:
        return [list(range(len(areas)))]
    partes: Dict[int, List[int]] = {a: [] for a in distintas}
    atual = distintas[0]
    for k, area in enumerate(areas):
        atual = atual if area is None else area
        partes[atual].append(k)
    return list(partes.values())


def _area_da_maioria(glifos: Sequence[Optional[int]]) -> Optional[int]:
    """A área da maioria dos glifos com área (o empate: a primeira); `None` se nenhum tem."""
    com_area = [a for a in glifos if a is not None]
    return max(dict.fromkeys(com_area), key=com_area.count) if com_area else None


def _calhas(colunas) -> List[Tuple[float, float, float]]:
    """(início, fim, meio) de cada calha, sem `MARGEM_DA_CALHA` de cada lado."""
    calhas = []
    for esquerda, direita in zip(colunas, colunas[1:]):
        largura = direita[0] - esquerda[1]
        calhas.append((esquerda[1] + MARGEM_DA_CALHA * largura,
                       direita[0] - MARGEM_DA_CALHA * largura,
                       (esquerda[1] + direita[0]) / 2))
    return calhas


def _na_calha(boxes: Sequence[BoxEntry], calhas, altura: float) -> List[BoxEntry]:
    """Os glifos de meia altura ou mais com o centro numa calha, ou por cima do meio dela,
    de cima para baixo."""
    return sorted(
        (b for b in boxes if b.height >= 0.5 * altura and any(
            inicio < (b.x1 + b.x2) / 2 < fim or b.x1 < meio < b.x2
            for inicio, fim, meio in calhas)),
        key=lambda b: b.y1)


def _grupos_pela_altura(na_calha: Sequence[BoxEntry]) -> List[List[BoxEntry]]:
    """Os glifos (de cima para baixo) em grupos: o que começa antes do pé do grupo de cima
    entra nele."""
    grupos: List[List[BoxEntry]] = []
    for box in na_calha:
        if grupos and box.y1 <= max(outro.y2 for outro in grupos[-1]):
            grupos[-1].append(box)
        else:
            grupos.append([box])
    return grupos


def _faixas_dos_grupos(grupos: Sequence[List[BoxEntry]], altura: float
                       ) -> List[Tuple[float, float]]:
    """A faixa de cada grupo da calha com dois glifos ou mais, ou com um de 1,5 altura."""
    return [(min(b.y1 for b in grupo), max(b.y2 for b in grupo)) for grupo in grupos
            if len(grupo) >= 2 or max(b.height for b in grupo) >= 1.5 * altura]


def _linhas_que_atravessam(boxes: Sequence[BoxEntry], colunas, altura: float
                           ) -> List[Tuple[float, float]]:
    """As faixas das linhas que passam de uma coluna à outra sem o vão da calha.

    O parágrafo de largura total no alto de uma página de duas colunas (Mirkovic, p. 160:
    "…where bish|op is sacrificed…") tem um box só, ou nenhum, no meio da calha; como faixa
    pelos boxes da calha ele não entrava, e cada linha virava metade de uma coluna e metade
    da outra. Aqui vale a linha: perto da calha, com texto dos dois lados, e o vão nela menor
    que `VAO_DA_LINHA_NA_CALHA` da largura da calha. O título centrado com o espaço bem na
    calha ("NO PAIN | NO GAIN", p. 10) também."""
    faixas: List[Tuple[float, float]] = []
    for esquerda, direita in zip(colunas, colunas[1:]):
        if direita[0] - esquerda[1] > 0:
            faixas += _atravessam_a_calha(boxes, esquerda, direita, altura)
    return faixas


def _atravessam_a_calha(boxes: Sequence[BoxEntry], esquerda, direita, altura: float
                        ) -> List[Tuple[float, float]]:
    """As faixas das linhas que atravessam a calha entre as colunas `esquerda` e `direita`."""
    largura = direita[0] - esquerda[1]
    meio = (esquerda[1] + direita[0]) / 2
    perto = sorted((b for b in boxes if b.x2 >= esquerda[1] - 3 * altura
                    and b.x1 <= direita[0] + 3 * altura and b.height > 0),
                   key=lambda b: (b.y1 + b.y2) / 2)
    return [_faixa_da_linha(boxes, fila) for fila in _filas(perto)
            if _sem_o_vao_da_calha(fila, meio, largura)]


def _filas(perto: Sequence[BoxEntry]) -> List[List[BoxEntry]]:
    """Os glifos, na ordem do centro vertical, em filas: o que tem o centro dentro da fila
    anterior a continua."""
    filas: List[List[BoxEntry]] = []
    for box in perto:
        centro = (box.y1 + box.y2) / 2
        if filas and min(b.y1 for b in filas[-1]) <= centro <= max(b.y2 for b in filas[-1]):
            filas[-1].append(box)
        else:
            filas.append([box])
    return filas


def _sem_o_vao_da_calha(fila: Sequence[BoxEntry], meio: float, largura: float) -> bool:
    """A fila com texto dos dois lados do meio da calha e o vão nela menor que
    `VAO_DA_LINHA_NA_CALHA` da largura da calha."""
    antes, depois = _dos_lados(fila, meio)
    if not antes or not depois:
        return False
    return min(b.x1 for b in depois) - max(b.x2 for b in antes) < VAO_DA_LINHA_NA_CALHA * largura


def _dos_lados(fila: Sequence[BoxEntry], meio: float) -> Tuple[list, list]:
    """Os glifos da fila com o centro antes do meio, e os do meio em diante."""
    return ([b for b in fila if (b.x1 + b.x2) / 2 < meio],
            [b for b in fila if (b.x1 + b.x2) / 2 >= meio])


def _faixa_da_linha(boxes: Sequence[BoxEntry], fila: Sequence[BoxEntry]) -> Tuple[float, float]:
    """O topo e o pé da linha inteira da página na altura da fila (todos os glifos com o centro
    entre o topo e o pé dela)."""
    topo, pe = min(f.y1 for f in fila), max(f.y2 for f in fila)     # uma vez por fila
    linha = [b for b in boxes if topo <= (b.y1 + b.y2) / 2 <= pe]
    return (min(b.y1 for b in linha), max(b.y2 for b in linha))


def _unidas(faixas: Sequence[Tuple[float, float]]) -> Tuple[Tuple[float, float], ...]:
    """As faixas em ordem, as que se sobrepõem juntas numa só."""
    saida: List[Tuple[float, float]] = []
    for topo, pe in sorted(faixas):
        if saida and topo <= saida[-1][1]:
            saida[-1] = (saida[-1][0], max(saida[-1][1], pe))
        else:
            saida.append((topo, pe))
    return tuple(saida)


#: O trecho cujos glifos são, na mediana, mais largos que isto vezes os da página mede o espaço
#: pela página (`partir_pela_pagina`).
LARGURA_DO_TRECHO_ISOLADO = 1.25


def partir_pela_pagina(linhas: list, trecho: Sequence[BoxEntry], pagina: Sequence[BoxEntry]
                       ) -> list:
    """As palavras do trecho partidas pelo limiar de espaço da página quando o trecho só tem
    glifos largos: o core mede o espaço pela largura mediana do trecho, e o cabeçalho ou o
    título que viram um trecho sozinho (a faixa que atravessa a calha) perdiam os espaços
    ("GMNIK0LAsEDLAK", Mirkovic p. 10: letras a 1–3 px, palavras a 11–13, o limiar do trecho
    15 e o da página 9)."""
    from core.notacao import LIMIAR_ESPACO, Palavra

    da_pagina = largura_mediana(pagina)
    if largura_mediana(trecho) <= LARGURA_DO_TRECHO_ISOLADO * da_pagina:
        return linhas
    limiar = LIMIAR_ESPACO * da_pagina
    saida = []
    for linha in linhas:
        palavras = []
        for palavra in linha:
            atual = []
            for s in palavra.simbolos:
                if atual and trecho[s.indice].x1 - trecho[atual[-1].indice].x2 > limiar:
                    palavras.append(Palavra(atual))
                    atual = []
                atual.append(s)
            palavras.append(Palavra(atual))
        saida.append(palavras)
    return saida


#: Quantas lacunas depois do "f", dentro da palavra, o trecho precisa ter para o gancho valer.
AMOSTRAS_DO_GANCHO = 3


def partir_depois_do_f(linhas: list, trecho: Sequence[BoxEntry],
                       gancho_da_pagina: Callable[[], float] = lambda: 0.0) -> list:
    """Cada palavra do core partida entre um "f" e a letra seguinte quando a lacuna, somada ao
    gancho do "f", passa do limiar de espaço do core (`notacao.LIMIAR_ESPACO`).

    **O gancho do "f" passa da haste para a direita**, e o box acaba alguns pixels depois da
    tinta do corpo: a lacuna até a palavra seguinte sai menor, e o espaço depois de "of"
    sumia. Na p. 15 do Aagaard ("A Matter of Endgame Technique", largura 16, limiar 8), a
    lacuna depois do "f" é de -4 a -3 dentro da palavra ("after", "for") e de 5 a 8 entre
    palavras: "ofthe", "ofexercises", "yourselfa".

    O gancho é medido no trecho: a lacuna comum dentro da palavra menos a mediana das lacunas
    depois do "f" que não passam dela, com ao menos `AMOSTRAS_DO_GANCHO` delas. Sem gancho (a
    fonte sem ele, o texto espaçado) ou sem amostras, o limiar é o do core e nada muda: na p.
    1045 do Yusupov uma amostra só (-4) dava um gancho de 7 px, e "fr" ("for" com o "o"
    perdido) saía partido.

    **O trecho curto não tem amostras** (o parágrafo de pontuação do fim de capítulo do
    Yusupov, uma linha só): aí vale o gancho da página (`gancho_da_pagina`, em larguras
    medianas, `gancho_relativo`), medido só se o trecho tem alguma lacuna depois do "f" acima
    de zero. No vol. 7 do Yusupov, "ofthe" (lacuna 7, limiar do core 8,5) e "ofpoints"
    ficavam colados: com o da página, 47 palavras partidas a mais, todas certas ("of a" 20,
    "of the" 14, "Of course", "of pieces").

    **Com um box sem leitura entre o "f" e a letra** ("fo|llowed" sem o "o"), a palavra fica
    como o core a fez: ele não faz símbolo do box, mas mede a lacuna por ele. **Com a casa de
    um lance depois do "f"** ("15.♖fb1", a torre da coluna f para b1; "fxe5"), também fica."""
    from core.notacao import LIMIAR_ESPACO

    largura = largura_mediana(trecho)
    gancho = _gancho_do_f(linhas, trecho)
    emprestado = gancho <= 0
    if emprestado and _ha_lacuna_depois_do_f(linhas, trecho):
        gancho = gancho_da_pagina() * largura
    if gancho <= 0:
        return linhas
    return _partidas_depois_do_f(linhas, trecho, LIMIAR_ESPACO * largura - gancho, emprestado)


def gancho_relativo(linhas: list, boxes: Sequence[BoxEntry]) -> float:
    """O gancho do "f" (`_gancho_do_f`) nas linhas, em larguras medianas dos `boxes`."""
    return _gancho_do_f(linhas, boxes) / largura_mediana(boxes)


def gancho_das_palavras(palavras: Sequence[Sequence[BoxEntry]], boxes: Sequence[BoxEntry]
                        ) -> float:
    """O gancho do "f" relativo (`gancho_relativo`) medido em palavras já montadas, listas de
    boxes (as do Documento): o que cada página guarda no resumo do livro, de onde sai o
    gancho do livro (`ResumoDoLivro.gancho_do_livro`)."""
    comuns: List[int] = []
    do_f: List[int] = []
    for palavra in palavras:
        for a, b in zip(palavra, palavra[1:]):
            (do_f if _depois_do_f(a, b) else comuns).append(b.x1 - a.x2)
    return _gancho_das_lacunas(comuns, do_f) / largura_mediana(boxes)


def _ha_lacuna_depois_do_f(linhas: list, trecho: Sequence[BoxEntry]) -> bool:
    """Alguma palavra tem lacuna acima de zero depois de um "f" (sem ela, nada a partir)."""
    return any(_depois_do_f(a, b) and _lacuna(trecho, a, b) > 0
               for linha in linhas for p in linha for a, b in zip(p.simbolos, p.simbolos[1:]))


def _depois_do_f(a, b) -> bool:
    return a.char == "f" and b.char[:1].isalpha()


def _lacuna(trecho: Sequence[BoxEntry], a, b) -> int:
    return trecho[b.indice].x1 - trecho[a.indice].x2


def _nada_no_meio(trecho: Sequence[BoxEntry], a, b) -> bool:
    """Nenhum box entre os dois (só para quem vai ser partido)."""
    esquerdo, direito = trecho[a.indice], trecho[b.indice]
    return not any(c.x1 < direito.x1 and c.x2 > esquerdo.x2
                   and c.y1 < esquerdo.y2 and c.y2 > esquerdo.y1
                   and c is not esquerdo and c is not direito for c in trecho)


def _gancho_do_f(linhas: list, trecho: Sequence[BoxEntry]) -> float:
    """O gancho do "f" no trecho: a lacuna comum dentro da palavra menos a mediana das
    lacunas depois do "f" que não passam dela; 0 sem lacuna comum ou com menos de
    `AMOSTRAS_DO_GANCHO` amostras."""
    return _gancho_das_lacunas(*_lacunas_dentro_da_palavra(linhas, trecho))


def _gancho_das_lacunas(comuns: List[int], do_f: List[int]) -> float:
    """A lacuna comum dentro da palavra menos a mediana das depois do "f" que não passam dela;
    0 sem lacuna comum ou com menos de `AMOSTRAS_DO_GANCHO` amostras."""
    if not comuns:
        return 0
    comum = statistics.median(comuns)
    dentro = [lacuna for lacuna in do_f if lacuna <= comum]
    return comum - statistics.median(dentro) if len(dentro) >= AMOSTRAS_DO_GANCHO else 0


def _lacunas_dentro_da_palavra(linhas: list, trecho: Sequence[BoxEntry]
                               ) -> Tuple[List[int], List[int]]:
    """As lacunas entre letras vizinhas de cada palavra, em ordem: as comuns e as depois do
    "f"."""
    comuns: List[int] = []
    do_f: List[int] = []
    for linha in linhas:
        for p in linha:
            for a, b in zip(p.simbolos, p.simbolos[1:]):
                (do_f if _depois_do_f(a, b) else comuns).append(_lacuna(trecho, a, b))
    return comuns, do_f


def _e_lance(antes: list, depois: list) -> bool:
    """O "f" é a coluna de um lance, e não o do "of": depois dele vem a casa ("♖f|b1") ou a
    captura ("f|xe5"), e antes dele não vem letra minúscula (a peça, "♖f", "Nf"). "of|h2-h4"
    (minúscula antes), "of|♖g6#" e "130f|Buila" (sem casa depois) partem."""
    texto = "".join(s.char for s in depois)
    casa = texto[:1] == "x" or (len(texto) == 2 and texto[0] in "abcdefgh" and texto[1] in "12345678")
    return casa and not (len(antes) >= 2 and antes[-2].char.islower())


def _parte_depois_do_f(trecho: Sequence[BoxEntry], a, b, limiar: float) -> bool:
    return (_depois_do_f(a, b) and _lacuna(trecho, a, b) > limiar
            and _nada_no_meio(trecho, a, b))


def _partidas_depois_do_f(linhas: list, trecho: Sequence[BoxEntry], limiar: float,
                          emprestado: bool = False) -> list:
    """Cada palavra partida entre o "f" e a letra seguinte com a lacuna acima do `limiar` e
    nenhum box entre os dois. Com o gancho `emprestado` (da página ou do livro), o "f"
    sozinho no começo da palavra fica: é a coluna, e o hífen pode estar no box dele ("f-pawn"
    do Aagaard, p. 102, lacuna 3 como a do "f file" do Yusupov, que o gancho do trecho parte)."""
    from core.notacao import Palavra

    saida = []
    for linha in linhas:
        palavras = []
        for palavra in linha:
            atual = []
            for k, s in enumerate(palavra.simbolos):
                if (atual and not (emprestado and k == 1)
                        and not _e_lance(atual, palavra.simbolos[k:k + 2])
                        and _parte_depois_do_f(trecho, atual[-1], s, limiar)):
                    palavras.append(Palavra(atual))
                    atual = []
                atual.append(s)
            palavras.append(Palavra(atual))
        saida.append(palavras)
    return saida


#: A linha de título (`refazer_os_titulos`): a largura mediana das letras dela, em larguras
#: da letra minúscula da página, daqui para cima. No Yusupov, o "CHAPTER" tem 78 contra 17
#: (4,6); o cabeçalho do Mirkovic que `partir_pela_pagina` parte é de letras de tamanho de
#: texto. A régua é a minúscula, e não a mediana de tudo: a página de ciscos e pontos tem
#: mediana de 4 a 5, e a linha de texto (18) virava título ("Morphywas", Yusupov p. 1796).
LARGURA_DO_TITULO = 3.0
#: As letras que a linha de título precisa ter, em fração dos símbolos: a legenda de
#: exercício ("⮞ Ex. 20-4 ⮜ ★ ★", setas e estrelas largas) não é título.
LETRAS_DO_TITULO = 0.75
#: As minúsculas que a página precisa ter para a régua dela valer.
MINUSCULAS_DA_REGUA = 10


def largura_da_minuscula(pagina: Sequence[BoxEntry]) -> float:
    """A largura mediana das minúsculas da página; sem elas que bastem, a de tudo."""
    minusculas = [b for b in pagina if len(b.char) == 1 and b.char.islower()]
    if len(minusculas) < MINUSCULAS_DA_REGUA:
        return largura_mediana(pagina)
    return largura_mediana(minusculas)


def refazer_os_titulos(linhas: list, trecho: Sequence[BoxEntry], pagina: Sequence[BoxEntry],
                       palavra, limiar_do_core: float) -> list:
    """Cada linha de letras grandes (`LARGURA_DO_TITULO`) refeita em palavras pelo limiar de
    espaço dela: o do core (`notacao.LIMIAR_ESPACO`) vezes a largura mediana das letras da
    linha, e não a do trecho ou da página.

    **O título espaçado saía partido**: o "CHAPTER" do Yusupov (letras de 78 px) mede o espaço
    pelo texto do trecho (largura 18, limiar 9), e as lacunas do "C" e do "R", de lados
    abertos, passam disso (10 e 11): "C HAPTE R". Pelo limiar da linha (39) ele fica inteiro,
    e o "1" depois dele, a 59, fica à parte. `palavra` é a `core.notacao.Palavra`, e
    `limiar_do_core`, o `LIMIAR_ESPACO` dela."""
    da_pagina = largura_da_minuscula(pagina)
    saida = []
    for linha in linhas:
        simbolos = [s for p in linha for s in p.simbolos]
        largura = _largura_do_titulo([trecho[s.indice] for s in simbolos], da_pagina)
        saida.append(_palavras_pelo_limiar(simbolos, trecho, limiar_do_core * largura, palavra)
                     if largura else linha)
    return saida


def _largura_do_titulo(glifos: Sequence[BoxEntry], da_pagina: float) -> float:
    """A largura mediana da linha, se ela é título (letras grandes, quase só letras); 0 se
    não é."""
    if len(glifos) < 2:
        return 0.0
    letras = sum(1 for b in glifos if b.char[:1].isalpha())
    largura = largura_mediana(glifos)
    if letras < LETRAS_DO_TITULO * len(glifos) or largura < LARGURA_DO_TITULO * da_pagina:
        return 0.0
    return largura


def _palavras_pelo_limiar(simbolos: list, trecho: Sequence[BoxEntry], limiar: float,
                          palavra) -> list:
    """Os símbolos da linha, em ordem, em palavras partidas onde a lacuna passa do `limiar`."""
    palavras, atual = [], [simbolos[0]]
    for a, b in zip(simbolos, simbolos[1:]):
        if _lacuna(trecho, a, b) > limiar:
            palavras.append(palavra(atual))
            atual = []
        atual.append(b)
    palavras.append(palavra(atual))
    return palavras


#: O vão entre palavras que parte uma linha, em alturas de glifo (a mediana da linha), e as
#: palavras que cada parte precisa ter. Nas p. 21–27 do Xadrez Vitorioso, as legendas de dois
#: diagramas lado a lado saíam numa linha só, com 10,5 alturas entre elas (entre palavras, ~0,6).
#: Em 135 páginas de 9 livros, só passam dos dois as legendas lado a lado, as colunas de um
#: índice e títulos com ornamentos, que também são linhas à parte; a tabela de lances (o
#: número de um lado, o lance do outro) fica em 6,3, e por isso o limiar é 8.
VAO_QUE_PARTE, PALAVRAS_DE_CADA_LADO = 8.0, 3


def largura_mediana(boxes: Sequence[BoxEntry]) -> float:
    """A largura mediana dos glifos lidos (a régua de espaço do core, que a deixa privada:
    `core.notacao._largura_mediana`, refeita aqui pelo contrato)."""
    larguras = sorted(b.x2 - b.x1 for b in boxes if b.char)
    return float(larguras[len(larguras) // 2]) or 1.0 if larguras else 1.0


def partir_nos_vaos(linhas: list, trecho: Sequence[BoxEntry]) -> list:
    """Cada linha do core partida onde o vão entre duas palavras passa de `VAO_QUE_PARTE`
    alturas de glifo, com ao menos `PALAVRAS_DE_CADA_LADO` palavras em cada parte: o core
    junta numa linha o que está na mesma altura, e as legendas lado a lado viravam uma frase."""
    saida = []
    for linha in linhas:
        saida.extend(_linha_partida_nos_vaos(linha, trecho))
    return saida


def _linha_partida_nos_vaos(linha: list, trecho: Sequence[BoxEntry]) -> list:
    """As partes da linha (a linha inteira, se ela não parte)."""
    palavras = [p for p in linha if p.simbolos]
    if len(palavras) < 2 * PALAVRAS_DE_CADA_LADO:
        return [linha]
    altura = statistics.median(trecho[s.indice].y2 - trecho[s.indice].y1
                               for p in palavras for s in p.simbolos)

    def vao(atual: list, q) -> float:
        """Da última palavra da parte até a palavra `q`."""
        return (min(trecho[s.indice].x1 for s in q.simbolos)
                - max(trecho[s.indice].x2 for s in atual[-1].simbolos))

    partes = partes_pelo_vao(palavras, vao, VAO_QUE_PARTE * max(1, altura), PALAVRAS_DE_CADA_LADO)
    return partes if len(partes) > 1 else [linha]


def partes_pelo_vao(itens: Sequence, vao, limite: float, de_cada_lado: int) -> List[list]:
    """Os itens, em ordem, partidos antes de cada um cujo `vao(parte, item)` até a parte
    corrente passa de `limite`, com `de_cada_lado` itens ou mais de cada lado do corte. A
    regra das linhas do Documento (`partir_nos_vaos`, entre palavras) e da linha das zonas
    automáticas (`blocos_de_texto._partir_no_vao`, entre glifos)."""
    partes, atual = [], [itens[0]]
    for k, item in enumerate(itens[1:], start=1):
        if (vao(atual, item) > limite and len(atual) >= de_cada_lado
                and len(itens) - k >= de_cada_lado):
            partes.append(atual)
            atual = []
        atual.append(item)
    partes.append(atual)
    return partes
