"""As edições da página por gid (SPEC §4.1, §4.2): cada uma devolve a `Diferenca`.

As operações de caixa (dividir, juntar, marcar um quadro, ajustar, descartar) usam as
funções de `abbychess.pagina`, que trabalham sobre a lista de `BoxEntry`, e dizem os
sucessores explicitamente: aqui não há adivinhação por sobreposição (essa é da releitura da
página inteira, `modelo.reconciliar`). As decisões (quebrar e juntar palavras, o glifo
virtual, o parágrafo) não mexem nos boxes. Toda edição passa por `Pagina.aplicar`, que leva
as decisões aos sucessores.

**Nada é mudado no lugar** (desde o 2a): um glifo que muda vira um `Box` novo com um
`BoxEntry` novo, e a lista `pagina.boxes` é trocada. O instantâneo que o gravador e o
desfazer guardam (uma tupla dos `Box`) continua valendo sem cópia funda.

Só a thread da interface edita a página (§4.1). Sem Qt.
"""

from __future__ import annotations

from dataclasses import replace
from typing import List, Optional, Sequence, Tuple

from core.box_model import BoxEntry

from abbychess import pagina as pg
from abbychess import editar_boxes as eb
from abbychess import procedencia
from abbychess.modelo import SEM_ESTILO, Box, Decisoes, Diferenca, Estilo, GlifoVirtual, Pagina


def _novos(pagina: Pagina, entries, de: int, ate: int, estilo: Estilo) -> List[Box]:
    return [Box(pagina.alocar(), e, procedencia.amostra_de(e) or None, estilo)
            for e in entries[de:ate]]


def dividir(pagina: Pagina, imagem, gid: int, leitor=None, *, x: Optional[int] = None) -> Diferenca:
    """O glifo `gid` em dois (ver `pagina.dividir`); as partes são os sucessores dele."""
    i = pagina.indice_de(gid)
    entries = pagina.entries()
    eb.dividir(imagem, entries, i, leitor, x=x)
    partes = _novos(pagina, entries, i, i + 2, pagina.boxes[i].estilo)
    dif = Diferenca(removidos={gid}, novos=partes, sucessores={gid: [b.gid for b in partes]})
    return pagina.aplicar(dif, pagina.boxes[:i] + partes + pagina.boxes[i + 1:])


def juntar(pagina: Pagina, imagem, gid_a: int, gid_b: int, leitor=None) -> Diferenca:
    """Os dois glifos num só (ver `pagina.juntar`), sucessor dos dois."""
    i, j = sorted((pagina.indice_de(gid_a), pagina.indice_de(gid_b)))
    velhos = (pagina.boxes[i].gid, pagina.boxes[j].gid)
    estilo = _estilo_comum([pagina.boxes[i], pagina.boxes[j]])
    entries = pagina.entries()
    eb.juntar(imagem, entries, i, j, leitor)
    [novo] = _novos(pagina, entries, i, i + 1, estilo)
    boxes = list(pagina.boxes)
    boxes[i] = novo
    del boxes[j]
    dif = Diferenca(removidos=set(velhos), novos=[novo],
                    sucessores={g: [novo.gid] for g in velhos})
    return pagina.aplicar(dif, boxes)


def juntar_varios(pagina: Pagina, gids: Sequence[int], char: str) -> Diferenca:
    """Junta boxes contíguos numa caixa manual, para a edição ``k -> 1`` do Documento."""
    indices = _contiguos(pagina, gids, char)
    antigos = [pagina.boxes[i] for i in indices]
    entry = _juntados(antigos, char)
    novo = Box(pagina.alocar(), entry, estilo=_estilo_comum(antigos), revisado=True)
    inicio, fim = indices[0], indices[-1] + 1
    boxes = pagina.boxes[:inicio] + [novo] + pagina.boxes[fim:]
    dif = Diferenca(removidos=set(gids), novos=[novo],
                    sucessores={g: [novo.gid] for g in gids})
    return pagina.aplicar(dif, boxes)


def _contiguos(pagina: Pagina, gids: Sequence[int], char: str) -> List[int]:
    """Os índices dos glifos a juntar: dois ou mais, contíguos, com um caractere."""
    if len(gids) < 2 or not char:
        raise ValueError("A junção estrutural exige dois boxes e um caractere.")
    indices = [pagina.indice_de(g) for g in gids]
    if indices != list(range(min(indices), max(indices) + 1)):
        raise ValueError("Só é possível juntar boxes contíguos.")
    return indices


def _juntados(antigos: Sequence[Box], char: str) -> BoxEntry:
    """Uma cópia dos glifos numa caixa só, com o caractere confirmado."""
    entries = [copia(b.entry) for b in antigos]
    while len(entries) > 1:
        eb.juntar(None, entries, 0, 1)  # sem leitor: a correção manual vem logo abaixo
    pg.confirmar(entries, 0, char)
    return entries[0]


def _estilo_comum(antigos: Sequence[Box]) -> Estilo:
    """O estilo do glifo que fica no lugar destes: em cada eixo, o que o usuário decidiu
    (Ctrl+B, Ctrl+I) ou, sem decisão, o da maioria dos medidos (no empate, com o efeito)."""
    estilos = [b.estilo for b in antigos]
    decidido = 0
    for estilo in estilos:
        decidido |= estilo.decidido
    return Estilo(_eixo_comum(estilos, "negrito", 1), _eixo_comum(estilos, "italico", 2),
                  any(e.sublinhado for e in estilos), decidido)


def _eixo_comum(estilos: Sequence[Estilo], campo: str, decisao: int) -> Optional[bool]:
    decididos = [e for e in estilos if e.decidido & decisao]
    medidas = [getattr(e, campo) for e in decididos or estilos]
    valores = [v for v in medidas if v is not None]
    return 2 * sum(valores) >= len(valores) if valores else None


def _estilo_do_marcado(boxes: Sequence[Box], sairam: Sequence[Box], entry: BoxEntry) -> Estilo:
    """O estilo do glifo marcado: o dos que ele substitui; sem eles, o do vizinho mais perto
    na mesma palavra (um vão de até meia altura). Sem vizinho, não medido."""
    if sairam:
        return _estilo_comum(sairam)
    perto = [b for b in boxes if _na_mesma_palavra(b.entry, entry)]
    if not perto:
        return SEM_ESTILO
    vizinho = min(perto, key=lambda b: _vao(b.entry, entry))
    return replace(vizinho.estilo, decidido=0)                  # copiado, não decidido


def _vao(a: BoxEntry, b: BoxEntry) -> int:
    return max(a.x1 - b.x2, b.x1 - a.x2, 0)


def _na_mesma_palavra(a: BoxEntry, b: BoxEntry) -> bool:
    return min(a.y2, b.y2) > max(a.y1, b.y1) and _vao(a, b) <= max(1, b.y2 - b.y1) / 2


def dividir_em(pagina: Pagina, imagem, gid: int, chars: str, leitor=None) -> Diferenca:
    """Divide um box em ``len(chars)`` partes pela tinta; sem cortes, guarda a ligadura."""
    if len(chars) < 2:
        raise ValueError("A divisão estrutural exige mais de um caractere.")
    i = pagina.indice_de(gid)
    antigo = pagina.boxes[i]
    entries = partes_pela_tinta(imagem, antigo.entry, len(chars))
    if len(entries) == len(chars):
        for k, char in enumerate(chars):
            pg.confirmar(entries, k, char)
        partes = [Box(pagina.alocar(), e, estilo=antigo.estilo, revisado=True) for e in entries]
        dif = Diferenca(removidos={gid}, novos=partes,
                        sucessores={gid: [b.gid for b in partes]})
        return pagina.aplicar(dif, pagina.boxes[:i] + partes + pagina.boxes[i + 1:])
    # Tinta colada (ou imagem indisponível): uma caixa com vários caracteres, não ensinável.
    pg.confirmar(entries, 0, chars)
    novo = Box(pagina.alocar(), entries[0], estilo=antigo.estilo, revisado=True)
    dif = Diferenca(removidos={gid}, novos=[novo], sucessores={gid: [novo.gid]})
    return pagina.aplicar(dif, pagina.boxes[:i] + [novo] + pagina.boxes[i + 1:])


def partes_pela_tinta(imagem, entry: BoxEntry, n: int) -> List[BoxEntry]:
    """As `n` partes do box cortado pela tinta, em cópias (a página não muda); só a cópia do
    box, uma parte, se não há imagem ou se um corte deixa um lado sem tinta."""
    entries = [copia(entry)]
    if imagem is None:
        return entries
    try:
        while len(entries) < n:
            # O maior pedaço ainda é o candidato mais provável a conter outro vão.
            k = max(range(len(entries)), key=lambda m: ((entries[m].x2 - entries[m].x1)
                                                         * (entries[m].y2 - entries[m].y1)))
            eb.dividir(imagem, entries, k, None, x=eb.corte_entre_letras(imagem, entries[k]))
    except ValueError:
        return [copia(entry)]
    return entries


def estilizar(pagina: Pagina, gids: Sequence[int], campo: str) -> Diferenca:
    """Alterna um campo de :class:`Estilo` nos boxes indicados."""
    if campo not in ("negrito", "italico", "sublinhado"):
        raise ValueError(f"Estilo desconhecido: {campo}")
    gids = list(dict.fromkeys(gids))
    if not gids:
        raise ValueError("Selecione ao menos um glifo.")
    valor = not all(getattr(pagina.box(g).estilo, campo) for g in gids)
    alvo = set(gids)
    decisao = {"negrito": 1, "italico": 2}.get(campo, 0)
    boxes = [replace(b, estilo=replace(b.estilo, **{campo: valor,
                                                    "decidido": b.estilo.decidido | decisao}))
             if b.gid in alvo else b for b in pagina.boxes]
    return pagina.aplicar(Diferenca(mudados=alvo), boxes)


def marcar(pagina: Pagina, imagem, area, leitor=None) -> Diferenca:
    """O quadro desenhado vira um glifo (ver `pagina.criar_box`); os que ficaram dentro
    dele saem, e o glifo novo é o sucessor de cada um."""
    entries = pagina.entries()
    por_objeto = {id(b.entry): b for b in pagina.boxes}
    k = eb.criar_box(imagem, entries, area, leitor)
    ficaram = {id(e) for e in entries}
    trocados = [b for b in pagina.boxes if id(b.entry) not in ficaram]
    estilo = _estilo_do_marcado(pagina.boxes, trocados, entries[k])
    [novo] = _novos(pagina, entries, k, k + 1, estilo)
    sairam = [b.gid for b in trocados]
    boxes = [novo if i == k else por_objeto[id(e)] for i, e in enumerate(entries)]
    dif = Diferenca(removidos=set(sairam), novos=[novo],
                    sucessores={g: [novo.gid] for g in sairam})
    return pagina.aplicar(dif, boxes)


def descartar(pagina: Pagina, gid: int) -> Diferenca:
    """Tira o glifo da página (não é caractere): sai sem sucessor."""
    i = pagina.indice_de(gid)
    dif = Diferenca(removidos={gid}, sucessores={gid: []})
    return pagina.aplicar(dif, pagina.boxes[:i] + pagina.boxes[i + 1:])


def corrigir(pagina: Pagina, gid: int, char: str) -> Diferenca:
    """Aceita o caractere do glifo sem ensinar (ver `pagina.confirmar`)."""
    entries = [copia(pagina.boxes[pagina.indice_de(gid)].entry)]
    pg.confirmar(entries, 0, char)
    return trocar(pagina, gid, entries[0])


def ajustar(pagina: Pagina, imagem, gid: int, leitor=None, **bordas) -> Diferenca:
    """Move as bordas do glifo (ver `pagina.ajustar`): o mesmo glifo, com o gid dele."""
    i = pagina.indice_de(gid)
    entries = pagina.entries()
    eb.ajustar(imagem, entries, i, leitor, **bordas)
    boxes = list(pagina.boxes)
    boxes[i] = replace(boxes[i], entry=entries[i],
                       amostra=procedencia.amostra_de(entries[i]) or None)
    return pagina.aplicar(Diferenca(mudados={gid}), boxes)


def trocar(pagina: Pagina, gid: int, entry: BoxEntry) -> Diferenca:
    """O glifo `gid` com o `BoxEntry` novo (uma correção feita numa cópia), sem a amostra:
    a leitura agora é do usuário."""
    i = pagina.indice_de(gid)
    boxes = list(pagina.boxes)
    boxes[i] = replace(boxes[i], entry=entry, amostra=None)
    return pagina.aplicar(Diferenca(mudados={gid}), boxes)


def trocar_varios(pagina: Pagina, trocas: Sequence[Tuple[int, str, str]], fonte: str) -> Diferenca:
    """Outro caractere em cada glifo de `(gid, o lido, o novo)`, de uma vez, com a `fonte` de quem
    corrigiu. A confiança fica, e nada é revisado nem ensinado. `ValueError`, sem mudar nada, se um
    glifo saiu da página ou já não é o lido."""
    boxes = list(pagina.boxes)
    onde = {b.gid: i for i, b in enumerate(boxes)}
    for gid, lido, novo in trocas:
        i = onde.get(gid)
        if i is None or boxes[i].entry.char != lido:
            raise ValueError(f"O glifo {gid} já não é {lido!r}.")
        boxes[i] = replace(boxes[i], entry=replace(boxes[i].entry, char=novo, source=fonte), amostra=None)
    return pagina.aplicar(Diferenca(mudados={gid for gid, _, _ in trocas}), boxes)


def copia(entry: BoxEntry) -> BoxEntry:
    """Um `BoxEntry` igual e separado, para ler ou corrigir sem mudar o da página."""
    return replace(entry)


def copias_para_ler(boxes: Sequence[Box], deve_copiar) -> List[BoxEntry]:
    """A lista de `BoxEntry` para uma leitura fora da thread da interface: copiados os que
    `deve_copiar(entry)` diz que a leitura pode mudar, e os outros, os da página (a leitura
    só os consulta, como a altura de referência)."""
    return [copia(b.entry) if deve_copiar(b.entry) else b.entry for b in boxes]


def aplicar_leituras(pagina: Pagina, antes: Sequence[Box], lidos: Sequence[BoxEntry]
                     ) -> Diferenca:
    """Põe na página o que uma leitura feita fora da thread da interface mudou.

    `antes` é a tupla dos `Box` quando a leitura começou, e `lidos`, a lista que ela leu
    (`copias_para_ler`), na mesma ordem. Vale só para o glifo que continua na página **e
    não mudou desde então** (o mesmo objeto `Box`): uma edição feita enquanto a leitura
    rodava vence a leitura.
    """
    onde = {b.gid: i for i, b in enumerate(pagina.boxes)}
    boxes = list(pagina.boxes)
    mudados = set()
    for velho, lido in zip(antes, lidos):
        if lido is velho.entry:
            continue
        i = onde.get(velho.gid)
        if i is None or boxes[i] is not velho or lido.as_state() == velho.entry.as_state():
            continue
        boxes[i] = _com_a_leitura(velho, lido)
        mudados.add(velho.gid)
    if not mudados:
        return Diferenca()
    return pagina.aplicar(Diferenca(mudados=mudados), boxes)


def _com_a_leitura(velho: Box, lido: BoxEntry) -> Box:
    """O glifo com o `BoxEntry` lido e a amostra que a leitura registrou (sem registro, a
    de antes; "" é lido, mas não por um padrão do livro)."""
    registrada = procedencia.amostra_de(lido)
    amostra = velho.amostra if registrada is None else (registrada or None)
    return replace(velho, entry=lido, amostra=amostra)


# ----------------------------------------------------------------------
# As decisões (§4.2): não mexem nos boxes
# ----------------------------------------------------------------------

def _decidir(pagina: Pagina, decisoes: Decisoes, mudados=()) -> Diferenca:
    pagina.decisoes = decisoes
    return Diferenca(mudados=set(mudados))


def quebrar(pagina: Pagina, gid: int) -> Diferenca:
    """Palavra nova antes do glifo (o espaço que a leitura não viu)."""
    _vivo(pagina, gid)
    d = pagina.decisoes
    # Uma junção que termina neste glifo é desfeita: as duas não valem juntas.
    juncoes = frozenset(j for j in d.juncoes if j[1] != gid)
    return _decidir(pagina, replace(d, quebras=d.quebras | {gid}, juncoes=juncoes), [gid])


def juntar_palavras(pagina: Pagina, ultimo: int, primeiro: int) -> Diferenca:
    """A palavra que termina em `ultimo` e a que começa em `primeiro`, numa só (o espaço
    que a leitura viu e não existe)."""
    _vivo(pagina, ultimo)
    _vivo(pagina, primeiro)
    if ultimo == primeiro:
        raise ValueError("Uma palavra não se junta com ela mesma.")
    d = pagina.decisoes
    return _decidir(pagina, replace(d, juncoes=d.juncoes | {(ultimo, primeiro)},
                                    quebras=d.quebras - {primeiro}), [ultimo, primeiro])


def paragrafo(pagina: Pagina, gid: int) -> Diferenca:
    _vivo(pagina, gid)
    d = pagina.decisoes
    return _decidir(pagina, replace(d, paragrafo_antes=d.paragrafo_antes | {gid}), [gid])


def virtual(pagina: Pagina, char: str, depois_de: Optional[int], *,
            palavra_nova: bool = False, antes_de: Optional[int] = None) -> Tuple[Diferenca, int]:
    """O caractere que falta, logo depois do glifo `depois_de`, ou logo antes do glifo
    `antes_de` (um box ou outro virtual, cada um), ou no começo (com os dois `None`). Ganha
    um gid da página, como os boxes, mas não tem caixa. Devolve o gid dele."""
    if not char:
        raise ValueError("O glifo virtual precisa de um caractere.")
    _vivo_ou_virtual(pagina, depois_de)
    _vivo_ou_virtual(pagina, antes_de)
    gid = pagina.alocar()
    d = pagina.decisoes
    novo = GlifoVirtual(gid, char, depois_de, palavra_nova, antes_de=antes_de)
    return _decidir(pagina, replace(d, virtuais=d.virtuais + (novo,))), gid


def trocar_virtual(pagina: Pagina, gid: int, char: str) -> Diferenca:
    """Outro caractere no glifo virtual."""
    if not char:
        raise ValueError("O glifo virtual precisa de um caractere.")
    d = pagina.decisoes
    if gid not in {v.gid for v in d.virtuais}:
        raise ValueError(f"O glifo {gid} não é virtual.")
    return _decidir(pagina, replace(d, virtuais=tuple(
        replace(v, char=char) if v.gid == gid else v for v in d.virtuais)))


def apagar_virtual(pagina: Pagina, gid: int) -> Diferenca:
    """Tira o glifo virtual; os ancorados nele (depois ou antes) passam ao lugar dele, e à vez
    dele na ordem das decisões: dois na mesma âncora, o mais novo fica junto dela, e o que
    mudou de âncora não salta para a frente de quem já estava lá."""
    d = pagina.decisoes
    saiu = next((v for v in d.virtuais if v.gid == gid), None)
    if saiu is None:
        raise ValueError(f"O glifo {gid} não é virtual.")
    virtuais: List[GlifoVirtual] = []
    for v in d.virtuais:
        if v.gid == gid:
            virtuais += [_no_lugar_do_que_sai(o, saiu) for o in d.virtuais if _ancorado_no(o, saiu)]
        elif not _ancorado_no(v, saiu):
            virtuais.append(v)
    return _decidir(pagina, replace(d, virtuais=tuple(virtuais)))


def _ancorado_no(v: GlifoVirtual, saiu: GlifoVirtual) -> bool:
    """O virtual ancorado no que sai: depois dele, ou antes dele e sem outra âncora."""
    return v.depois_de == saiu.gid or (v.antes_de == saiu.gid and v.depois_de is None)


def _no_lugar_do_que_sai(v: GlifoVirtual, saiu: GlifoVirtual) -> GlifoVirtual:
    """O virtual ancorado no que sai no lugar dele, com a palavra nova dele."""
    return replace(v, depois_de=saiu.depois_de, antes_de=saiu.antes_de,
                   palavra_nova=v.palavra_nova or saiu.palavra_nova)


def ancorar(pagina: Pagina, ancoras) -> Diferenca:
    """Os virtuais em lugares novos: `ancoras` é gid -> (depois_de, antes_de, palavra_nova),
    cada âncora um box ou outro virtual (ou `None`)."""
    d = pagina.decisoes
    gids = {v.gid for v in d.virtuais}
    for gid, (depois_de, antes_de, _nova) in ancoras.items():
        if gid not in gids:
            raise ValueError(f"O glifo {gid} não é virtual.")
        _vivo_ou_virtual(pagina, depois_de)
        _vivo_ou_virtual(pagina, antes_de)
    virtuais = tuple(replace(v, depois_de=ancoras[v.gid][0], antes_de=ancoras[v.gid][1],
                             palavra_nova=bool(ancoras[v.gid][2])) if v.gid in ancoras else v
                     for v in d.virtuais)
    return _decidir(pagina, replace(d, virtuais=virtuais))


def revisar(pagina: Pagina, gids) -> Diferenca:
    """Os glifos vistos e aceitos (§6.3: confirmar é revisar): saem da fila, sem trocar a
    fonte da leitura."""
    alvos = set(gids)
    boxes = [replace(b, revisado=True) if b.gid in alvos and not b.revisado else b
             for b in pagina.boxes]
    mudados = {a.gid for a, b in zip(pagina.boxes, boxes) if a is not b}
    if not mudados:
        return Diferenca()
    return pagina.aplicar(Diferenca(mudados=mudados), boxes)


def _vivo_ou_virtual(pagina: Pagina, gid: Optional[int]) -> None:
    if gid is not None and gid not in {v.gid for v in pagina.decisoes.virtuais}:
        _vivo(pagina, gid)


def _vivo(pagina: Pagina, gid: int) -> None:
    if gid not in pagina.vivos:
        raise ValueError(f"O glifo {gid} não está na página.")
