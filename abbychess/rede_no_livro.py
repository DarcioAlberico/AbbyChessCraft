"""O que a rede vê em cada letra de um glifo, em qualquer página do livro, para os comandos que o percorrem
(`correcao_do_livro`, `conferencia_com_motor`). Sem Qt."""

from __future__ import annotations

import logging
from itertools import chain
from typing import Callable, Dict, List

from abbychess import edicao as ed
from abbychess import pagina as pg
from abbychess import servidor_de_leitura as sl
from abbychess import sugestao_de_lances as sg

log = logging.getLogger(__name__)

#: O que a rede vê em cada recorte (`servidor_de_leitura.alternativas_dos_recortes`).
Perguntar = Callable[[list], List[Dict[str, float]]]


class RedeNoLivro:
    """`imagem_de(indice)` é a imagem da página, ou None."""

    def __init__(self, letras: str, imagem_de: Callable[[int], object], perguntar: Perguntar):
        self._letras, self._imagem_de, self._perguntar = letras, imagem_de, perguntar

    def vistas(self, indice: int, caixas) -> Dict[int, sg.Alternativas]:
        """{gid: o que a rede vê em cada letra}, com o glifo colado cortado pela tinta; sem a
        imagem, ou se o corte não dá uma parte por letra, nada."""
        imagem = self._imagem_de(indice) if caixas else None
        if imagem is None:
            return {}
        cortados = ((gid, ed.partes_pela_tinta(imagem, e, len(e.char)), len(e.char))
                    for gid, e in caixas.items())
        partes = {gid: p for gid, p, letras in cortados if len(p) == letras}
        entries = list(chain.from_iterable(partes.values()))
        lidas = iter(self._perguntar(pg.recortes_para_ler(imagem, entries, range(len(entries)))))
        return {gid: [sg.em_letras_inglesas(next(lidas), self._letras) for _ in p]
                for gid, p in partes.items()}


def rede_da_pagina(pagina) -> RedeNoLivro:
    """A do projeto aberto na `pagina` (o controlador): a do servidor ou, sem ele, a daqui."""
    fonte, servidor, leitor = pagina.fonte, pagina.servidor, pagina.leitor

    def imagem_de(indice: int):
        try:
            return fonte.pagina(indice)
        except (OSError, RuntimeError, ValueError) as erro:
            log.warning("sem a imagem da página %d, os lances dela ficam: %s", indice + 1, erro)
            return None

    def perguntar(recortes: list) -> List[Dict[str, float]]:
        if servidor is None:
            return sl.alternativas_dos_recortes(recortes, leitor)
        return servidor.chamar("alternativas_dos_recortes", recortes, timeout=sl.TEMPO_DO_PEDIDO)

    return RedeNoLivro(pagina.projeto.dados.chave_das_pecas, imagem_de, perguntar)
