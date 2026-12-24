"""O que os lances dizem dos diagramas da página aberta, para o editor Diagrama (plano dos lances,
etapa 4) e, com o Stockfish escolhido, o que diz o mate anunciado (etapa 6). Sem Qt. A conta
(`diagrama_pelos_lances`, `mate_anunciado`) roda numa thread (`conta_da_pagina`)."""

from __future__ import annotations

import logging
from typing import Callable, Dict, List, Mapping, Sequence, Tuple

from abbychess import diagrama_pelos_lances as dp
from abbychess import diagramas as dg
from abbychess import lances as lc
from abbychess import mate_anunciado as ma
from abbychess import motor_de_xadrez as mx
from abbychess import passos_de_lances as pl
from abbychess import servidor_de_leitura as sl
from abbychess import texto as tx
from abbychess.busca_de_lances import Busca
from abbychess.conta_da_pagina import ContaDaPagina, passos_com_as_vizinhas

log = logging.getLogger(__name__)

Caixa = Tuple[int, int, int, int]
#: O que a rede vê em cada casa, na ordem da imagem, por diagrama.
Vistas = Mapping[Caixa, dp.Alternativas]


def calcular(projeto, indice: int, pagina, chave: str, vistas: Vistas) -> Dict[Caixa, dp.Juizo]:
    """O juízo de cada diagrama lido da página, pela caixa dele."""
    documento = tx.montar(pagina)
    passos = passos_com_as_vizinhas(projeto, indice, pagina, chave, documento)
    estados = Busca().por_passo(passos)
    textos = lc.textos_depois(documento)
    lugar = {p.diagrama: k for k, p in enumerate(passos)
             if p.tipo == pl.DIAGRAMA and p.pagina == indice}
    juizos = {}
    for d in dg.com_ids(pagina.diagramas):
        if d.lido and d.id in lugar:
            juizos[tuple(d.caixa)] = dp.julgar(
                d.fen, dp.Posicoes(passos, estados, lugar[d.id]),
                lc.primeira_linha(textos.get(d.id, ""), chave),
                _da_posicao(d, vistas.get(tuple(d.caixa), ())),
                conferido=d.conferido, orientacao_confirmada=d.orientacao_confirmada)
    return _com_o_mate(juizos, pagina, documento, vistas) if mx.caminho() else juizos


def _com_o_mate(juizos: Dict[Caixa, dp.Juizo], pagina, documento, vistas: Vistas) -> Dict[Caixa, dp.Juizo]:
    """Os juízos com o do mate anunciado; sem o motor, que é ajuda, ficam os dos lances."""
    anuncios = ma.da_pagina(pagina, documento)
    saida = dict(juizos)
    try:
        with mx.Motor(mx.caminho()) as motor:
            for d in pagina.diagramas:
                caixa = tuple(d.caixa)
                if caixa in juizos and caixa in anuncios and not d.conferido:
                    saida[caixa] = ma.julgar(
                        juizos[caixa], d.fen, anuncios[caixa], motor, _da_posicao(d, vistas.get(caixa, ())))
    except mx.MotorFalhou as erro:
        log.warning("sem o mate anunciado da página %d: %s", pagina.indice + 1, erro)
    return saida


def _da_posicao(diagrama, vista: Sequence[Mapping[str, float]]) -> List[Mapping[str, float]]:
    """O que a rede vê, da ordem da imagem à das casas; na que alguém corrigiu, nada."""
    casas = list(vista)
    if diagrama.orientacao == "preta":
        casas.reverse()
    return [{} if c.corrigida else v for c, v in zip(diagrama.casas, casas)]


class JuizosNaPagina(ContaDaPagina):
    EVENTO = "juizos_mudaram"
    VAZIO: Dict[Caixa, dp.Juizo] = {}
    NOME = "o juízo dos diagramas"

    def antes(self, pagina, pronto: Callable[[Vistas], None]) -> None:
        """A rede é perguntada só dos diagramas em que a leitura hesitou."""
        p = self._p
        caixas = [tuple(d.caixa) for d in pagina.diagramas
                  if d.lido and not d.conferido and dp.ha_duvida(d)]
        if not caixas or p.imagem is None:
            pronto({})
            return
        imagem = p.imagem
        self.perguntar("alternativas_das_casas", (imagem, caixas),
                       lambda: sl.alternativas_das_casas(imagem, caixas),
                       lambda vistas: pronto(dict(zip(caixas, vistas))))

    def calcular(self, projeto, indice, pagina, letras, dados):
        return calcular(projeto, indice, pagina, letras, dados)
