"""Os blocos de texto das áreas automáticas (`zonas.automaticas`): os glifos em linhas, as
linhas partidas nos vãos largos e entre os tabuleiros lado a lado, e as linhas seguidas juntas
em blocos (um por parágrafo, título ou número de página), dentro de cada coluna da página.

É só geometria, sem a função das áreas (essa é de `zonas.classificar_funcoes`). Sem Qt.
"""

from __future__ import annotations

from statistics import median
from typing import List, Sequence, Tuple

from core.box_model import BoxEntry

from abbychess.layout import OrdemDeLeitura, partes_pelo_vao

Caixa = Tuple[int, int, int, int]

#: Um vão maior que isto entre duas linhas, em alturas de linha, começa outro bloco.
VAO_ENTRE_BLOCOS = 1.2
#: A linha recuada mais que isto (em alturas) começa outro bloco: o parágrafo novo.
RECUO_DE_PARAGRAFO = 1.2
#: O vão que parte uma linha em duas zonas (em alturas de glifo) e os glifos de cada lado.
VAO_QUE_PARTE, GLIFOS_DE_CADA_LADO = 8.0, 3
#: O vão (em alturas de glifo, de cada lado) que a linha precisa ter no meio do vão entre dois
#: tabuleiros lado a lado para partir ali (`_partir_nos_tabuleiros`): a frase que atravessa
#: os dois tem o espaço entre palavras, de 0,3 altura.
VAO_ENTRE_TABULEIROS = 1.0
#: O espaço, em alturas, que a primeira palavra da linha de baixo precisa a mais para caber no
#: fim da linha de cima (`_comecos_de_paragrafo`): um espaço entre palavras e folga de
#: justificação.
ESPACO_QUE_CABE = 0.6


def blocos_por_trecho(boxes: Sequence[BoxEntry], tabuleiros: Sequence[Caixa],
                      escala: float) -> List[Caixa]:
    """Os blocos de texto de cada trecho da página (`layout.OrdemDeLeitura`: cada coluna entre
    duas faixas que atravessam a calha, e cada faixa), de cima para baixo e da esquerda para a
    direita.

    Na página de duas colunas do Aagaard (*A Matter of Endgame Technique*, p. 28) a linha de
    uma coluna e a da outra ficam na mesma altura, com a calha (~1,5 altura de letra) menor que
    o vão que parte uma linha (`VAO_QUE_PARTE`): elas viravam uma linha só, e o bloco
    automático atravessava a calha, com as duas colunas dentro (11 das 15 páginas medidas). O
    Snip em volta de uma coluna deixava a área da outra metade cobrindo a página inteira, e o
    título curto de uma coluna caía dentro do parágrafo da outra. As colunas são as que o
    Documento lê (a mesma `OrdemDeLeitura`), e o cabeçalho corrido, que atravessa a calha,
    fica numa faixa inteiro."""
    ordem = OrdemDeLeitura.da_pagina(boxes, tabuleiros)
    por_trecho: dict = {}
    for b in boxes:
        por_trecho.setdefault(ordem.chave((b.x1 + b.x2) / 2, (b.y1 + b.y2) / 2), []).append(b)
    return [bloco for chave in sorted(por_trecho)
            for bloco in _blocos_do_trecho(por_trecho[chave], tabuleiros, escala)]


def _blocos_do_trecho(boxes: Sequence[BoxEntry], tabuleiros: Sequence[Caixa],
                      escala: float) -> List[Caixa]:
    linhas = sorted(_linhas(boxes, tabuleiros), key=lambda c: c[1])
    return _blocos(linhas, escala, _comecos_de_paragrafo(linhas, boxes, tabuleiros))


def _comecos_de_paragrafo(linhas: List[List[int]], boxes: Sequence[BoxEntry],
                          tabuleiros: Sequence[Caixa]) -> List[bool]:
    """Se cada linha (de cima para baixo) começa parágrafo porque a primeira palavra dela
    caberia no fim da linha de cima: quem compõe o texto só a passa para baixo se não cabe,
    justificado ou não.

    No Aagaard o comentário é recuado e a linha principal que vem depois dele não ("…prepare
    for it (40.♔f6?). / 40...c4", p. 29; "Mate is near. For example: / 65...♗c4 66.h7",
    p. 499): sem o recuo, o lance entrava na área do comentário. Nas 15 páginas medidas foram
    24 linhas assim, todas começo de parágrafo de verdade. O fim da linha de cima é a borda
    direita do trecho, ou o tabuleiro à direita dela (o texto que contorna o diagrama)."""
    direita = max(ln[2] for ln in linhas)
    comecos = [False]
    for de_cima, linha in zip(linhas, linhas[1:]):
        dela = [b for b in boxes if linha[0] <= (b.x1 + b.x2) / 2 <= linha[2]
                and linha[1] <= (b.y1 + b.y2) / 2 <= linha[3]]
        sobra = _borda_direita(de_cima, direita, tabuleiros) - de_cima[2]
        comecos.append(bool(dela) and sobra > _largura_da_primeira_palavra(dela))
    return comecos


def _borda_direita(linha: List[int], direita: int, tabuleiros: Sequence[Caixa]) -> int:
    """Até onde a linha poderia ir: a borda do trecho, ou o tabuleiro à direita dela."""
    return min([direita] + [t[0] for t in tabuleiros
                            if t[0] >= linha[2] and t[1] < linha[3] and linha[1] < t[3]])


def _largura_da_primeira_palavra(boxes: Sequence[BoxEntry]) -> float:
    """A largura da primeira palavra da linha mais um espaço folgado (`ESPACO_QUE_CABE`
    alturas). A palavra acaba no primeiro vão de um quarto de altura; com as palavras que o
    OCR cola ela sai mais larga, e a regra, mais cautelosa."""
    altura = median(b.y2 - b.y1 for b in boxes)
    ordem = sorted(boxes, key=lambda b: b.x1)
    fim = ordem[0].x2
    for a, b in zip(ordem, ordem[1:]):
        if b.x1 - a.x2 > 0.25 * altura:
            break
        fim = max(fim, b.x2)
    return fim - ordem[0].x1 + ESPACO_QUE_CABE * altura


def _linhas(boxes: Sequence[BoxEntry], tabuleiros: Sequence[Caixa] = ()) -> List[List[int]]:
    """As linhas de texto, como caixas [x1, y1, x2, y2], de cima para baixo, partidas nos vãos
    largos e entre os tabuleiros lado a lado colados a elas (`_partir_nos_tabuleiros`).

    Um box entra na linha cujo meio da altura ele cobre. Basta para agrupar em
    blocos; a ordem de leitura de verdade é a do `BoxService`.
    """
    linhas: List[List[int]] = []
    membros: List[List[BoxEntry]] = []
    for b in sorted(boxes, key=lambda b: (b.y1 + b.y2) / 2):
        meio = (b.y1 + b.y2) / 2
        for linha, dela in zip(reversed(linhas[-3:]), reversed(membros[-3:])):
            if linha[1] <= meio <= linha[3] or b.y1 <= (linha[1] + linha[3]) / 2 <= b.y2:
                linha[0], linha[1] = min(linha[0], b.x1), min(linha[1], b.y1)
                linha[2], linha[3] = max(linha[2], b.x2), max(linha[3], b.y2)
                dela.append(b)
                break
        else:
            linhas.append([b.x1, b.y1, b.x2, b.y2])
            membros.append([b])
    saida: List[List[int]] = []
    for dela in membros:
        for parte in _partir_nos_tabuleiros(dela, tabuleiros):
            saida.extend(_partir_no_vao(parte))
    return saida


def _partir_nos_tabuleiros(boxes: Sequence[BoxEntry],
                           tabuleiros: Sequence[Caixa]) -> List[List[BoxEntry]]:
    """A linha partida no meio do vão entre dois tabuleiros lado a lado colados a ela (logo
    acima ou logo abaixo), onde ela também tem um vão de `VAO_ENTRE_TABULEIROS` alturas.

    Na página de exercícios do Aagaard (p. 15, três tabuleiros por fileira e só duas
    fileiras: a `OrdemDeLeitura` não vê colunas) as estrelas da dificuldade de cada exercício
    ("★★★☆☆   ★★★☆☆   ★★★★★") ficam numa linha só, de glifos altos, e o vão entre elas não
    chega ao `VAO_QUE_PARTE`: a área atravessava os três exercícios."""
    cortes = _cortes_dos_tabuleiros(boxes, tabuleiros)
    partes: List[List[BoxEntry]] = [[] for _ in range(len(cortes) + 1)]
    for b in boxes:
        partes[sum(1 for c in cortes if c < (b.x1 + b.x2) / 2)].append(b)
    return [p for p in partes if p]


def _cortes_dos_tabuleiros(boxes: Sequence[BoxEntry], tabuleiros: Sequence[Caixa]) -> list:
    """Os meios dos vãos entre os tabuleiros lado a lado colados à linha, onde a linha não
    tem glifo a menos de `VAO_ENTRE_TABULEIROS` alturas."""
    topo, pe = min(b.y1 for b in boxes), max(b.y2 for b in boxes)
    perto = sorted((t for t in tabuleiros if _colada_ao_tabuleiro(topo, pe, t)),
                   key=lambda t: t[0])
    meios = [(a[2] + b[0]) / 2 for a, b in zip(perto, perto[1:]) if b[0] > a[2]]
    return [m for m in meios if _sem_glifo_perto(boxes, m)]


def _sem_glifo_perto(boxes: Sequence[BoxEntry], x: float) -> bool:
    """Nenhum glifo da linha com o centro a menos de `VAO_ENTRE_TABULEIROS` alturas de `x`."""
    folga = VAO_ENTRE_TABULEIROS * median(b.y2 - b.y1 for b in boxes)
    return all(abs((b.x1 + b.x2) / 2 - x) >= folga for b in boxes)


def _colada_ao_tabuleiro(topo: float, pe: float, tabuleiro: Caixa) -> bool:
    """A linha (de `topo` a `pe`) fica a menos de 1,5 casa acima ou abaixo do tabuleiro."""
    x1, y1, x2, y2 = tabuleiro
    casa = (x2 - x1) / 8
    return y1 - 1.5 * casa <= pe and topo <= y2 + 1.5 * casa


def _partir_no_vao(boxes: Sequence[BoxEntry]) -> List[List[int]]:
    """A linha partida onde o vão entre dois glifos passa de `VAO_QUE_PARTE` alturas, com
    ao menos `GLIFOS_DE_CADA_LADO` glifos de cada lado: as legendas de dois diagramas lado a
    lado ("Diagrama 6…   Diagrama 7…") ficam numa linha só da mesma altura, e viravam uma
    zona só ligada a um diagrama só (a mesma regra da `layout.partir_nos_vaos`)."""
    ordem = sorted(boxes, key=lambda b: b.x1)
    altura = max(1, median(b.y2 - b.y1 for b in ordem))
    antes, meio, depois = _numeros_nas_pontas(ordem, VAO_QUE_PARTE * altura)
    partes = partes_pelo_vao(meio, lambda atual, b: b.x1 - max(x.x2 for x in atual),
                             VAO_QUE_PARTE * altura, GLIFOS_DE_CADA_LADO)
    return [[min(x.x1 for x in p), min(x.y1 for x in p), max(x.x2 for x in p), max(x.y2 for x in p)]
            for p in [antes] + partes + [depois] if p]


def _numeros_nas_pontas(ordem: List[BoxEntry], vao: float) -> Tuple[list, list, list]:
    """O número de página na ponta da linha do cabeçalho corrido, longe do resto (mais que
    `vao`), separado dela mesmo com menos de `GLIFOS_DE_CADA_LADO` glifos: no Aagaard
    ("1. Promotion and underpromotion      29", p. 29; "28      Chapter 1 – Endgame
    Elements", p. 28) as páginas de dois algarismos ficavam dentro do cabeçalho, e só as de
    três ("300") saíam número de página. Devolve (número do começo, o resto, número do fim)."""
    antes: list = []
    depois: list = []
    k = _algarismos_na_ponta(ordem)
    if k and _vao_entre(ordem[:k], ordem[k:]) > vao:
        antes, ordem = ordem[:k], ordem[k:]
    k = _algarismos_na_ponta(ordem[::-1])
    if k and _vao_entre(ordem[:-k], ordem[-k:]) > vao:
        ordem, depois = ordem[:-k], ordem[-k:]
    return antes, ordem, depois


def _algarismos_na_ponta(ordem: Sequence[BoxEntry]) -> int:
    """Quantos glifos do começo de `ordem` (até 3) são algarismos, com glifos depois deles
    (`GLIFOS_DE_CADA_LADO` ou mais); 0 se não são."""
    k = 0
    while k < min(3, len(ordem)) and (ordem[k].char or "").isdigit():
        k += 1
    return k if len(ordem) - k >= GLIFOS_DE_CADA_LADO else 0


def _vao_entre(esquerda: Sequence[BoxEntry], direita: Sequence[BoxEntry]) -> float:
    return min(b.x1 for b in direita) - max(b.x2 for b in esquerda)


def _blocos(linhas: List[List[int]], escala: float,
            comecos: Sequence[bool] = ()) -> List[Caixa]:
    """Junta linhas seguidas que se sobrepõem na horizontal e não têm vão grande; a linha que
    começa parágrafo (`comecos`, alinhado às `linhas` já de cima para baixo) abre outro bloco."""
    blocos: List[List[int]] = []
    if not comecos:
        linhas = sorted(linhas, key=lambda c: c[1])
    for k, linha in enumerate(linhas):
        alvo = None
        for bloco in (() if k < len(comecos) and comecos[k] else blocos):
            if _continua_o_bloco(linha, bloco, escala):
                alvo = bloco
        if alvo is None:
            blocos.append(list(linha))
        else:
            alvo[0], alvo[1] = min(alvo[0], linha[0]), min(alvo[1], linha[1])
            alvo[2], alvo[3] = max(alvo[2], linha[2]), max(alvo[3], linha[3])
    return [tuple(b) for b in blocos]


def _continua_o_bloco(linha: List[int], bloco: List[int], escala: float) -> bool:
    """A linha logo embaixo do bloco, sem recuo de parágrafo, sobrepondo-o na horizontal."""
    return (linha[1] - bloco[3] <= escala * VAO_ENTRE_BLOCOS
            and linha[0] - bloco[0] < escala * RECUO_DE_PARAGRAFO
            and min(linha[2], bloco[2]) > max(linha[0], bloco[0]))
