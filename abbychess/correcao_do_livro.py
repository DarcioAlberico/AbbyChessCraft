"""Corrige os lances quebrados do livro (plano dos lances, etapa 5). Sem Qt.

A regra é a de `correcao_de_lances`. Aqui se leem as páginas numa thread (`percurso_do_livro`), se procura
a posição com as vizinhas e se pergunta à rede só dos glifos em jogo. Aplicar é uma transação só do
desfazer, pela `ControladorDaSubstituicao`: um Ctrl+Z devolve o livro inteiro.
"""

from __future__ import annotations

import logging
from itertools import chain
from typing import Callable, Dict, Iterator, List, Optional, Sequence, Tuple

from abbychess import correcao_de_lances as cl
from abbychess import edicao as ed
from abbychess import evidencia as ev
from abbychess import pagina as pg
from abbychess import servidor_de_leitura as sl
from abbychess import substituir as sb
from abbychess import sugestao_de_lances as sg
from abbychess.modelo import VERIFICADA
from abbychess.percurso_do_livro import PaginasLidas, PercursoDoLivro

log = logging.getLogger(__name__)

#: O que a rede vê em cada recorte (`servidor_de_leitura.alternativas_dos_recortes`).
Perguntar = Callable[[list], List[Dict[str, float]]]


class LancesQuebrados:
    """As correções do livro, página por página. `imagem_de(indice)` é a imagem da página, ou None."""

    def __init__(self, projeto, letras: str, imagem_de: Callable[[int], object], perguntar: Perguntar):
        self._letras = letras
        self._imagem_de, self._perguntar = imagem_de, perguntar
        self._lidas = PaginasLidas(projeto, letras)

    def da_pagina(self, indice: int) -> Tuple[Optional[sb.Previa], List[cl.Correcao]]:
        """A página como foi lida e o que se corrige nela. A verificada por alguém não muda."""
        self._lidas.seguir(indice)
        lida = self._lidas.pagina(indice)
        if (lida is None or lida.pagina.estado == VERIFICADA
                or not any(p.quebrado for p in lida.passos)):
            return None, []
        passos = self._lidas.com_as_vizinhas(indice)
        casos = [(c, sans) for c in sg.da_pagina(indice, passos) if (sans := cl.candidatos(c))]
        if not casos:
            return None, []
        previa = sb.Previa(indice, "", [], lida=lida.pagina, carimbo=lida.carimbo)
        return previa, self._corrigidos(lida.pagina, casos, sg.Impressao.dos_passos(passos, self._letras))

    def _corrigidos(self, pagina, casos, impressao: sg.Impressao) -> List[cl.Correcao]:
        caixas = {b.gid: b.entry for b in pagina.boxes}
        chars = {gid: e.char for gid, e in caixas.items()}
        decididos = ev.conferidos(pagina)
        glifos = {g: c for caso, _ in casos for g, c in cl.glifos_do_lance(caso, chars)}
        vistas = self._vistas(pagina.indice, {g: caixas[g] for g in glifos})
        achadas = (cl.corrigir(caso, sans, impressao, chars, vistas, decididos) for caso, sans in casos)
        return [c for c in achadas if c is not None]

    def _vistas(self, indice: int, caixas) -> Dict[int, sg.Alternativas]:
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


class CorrecaoDosLances(PercursoDoLivro):
    """O comando: procura com as edições livres, aplica pela fila, e avisa em
    `lances_corrigidos(correcoes, falhas)`. A página que mudou no caminho fica como está."""

    NOME = "Corrigir os lances"
    ANDAMENTO = "Procurando lances a corrigir"
    JA_RODANDO = "Os lances a corrigir já estão sendo procurados."

    def __init__(self, pagina, substituicao):
        super().__init__(pagina)
        self.substituicao = substituicao

    def corrigir(self) -> None:
        p = self.pagina
        if p.projeto is not None and p.projeto.somente_leitura:
            self.dizer("O projeto está aberto só para leitura: nenhum lance foi corrigido.")
        elif self.pode_comecar():
            quebrados = LancesQuebrados(p.projeto, p.projeto.dados.chave_das_pecas,
                                        self._imagem_de(p.fonte), self._perguntar(p.servidor, p.leitor))
            geracao = p.geracao
            self.comecar(lambda paginas: self._procurar(quebrados, paginas, geracao),
                         lambda achado: self._aplicar(*achado))

    @staticmethod
    def _procurar(quebrados: LancesQuebrados, paginas: Iterator[int], geracao: int) -> tuple:
        previas, correcoes = {}, []
        for indice in paginas:
            previa, achadas = quebrados.da_pagina(indice)
            if achadas:
                previa.geracao, previas[indice] = geracao, previa
                correcoes += achadas
        return previas, correcoes

    @staticmethod
    def _imagem_de(fonte) -> Callable[[int], object]:
        def imagem(indice: int):
            try:
                return fonte.pagina(indice)
            except (OSError, RuntimeError, ValueError) as erro:
                log.warning("sem a imagem da página %d, os lances dela ficam: %s", indice + 1, erro)
                return None
        return imagem

    @staticmethod
    def _perguntar(servidor, leitor) -> Perguntar:
        if servidor is None:
            return lambda recortes: sl.alternativas_dos_recortes(recortes, leitor)
        return lambda recortes: servidor.chamar("alternativas_dos_recortes", recortes,
                                                timeout=sl.TEMPO_DO_PEDIDO)

    def _aplicar(self, previas, correcoes: Sequence[cl.Correcao]) -> None:
        if not correcoes:
            self.eventos.emitir("lances_corrigidos", [], {})
            return
        aceitos: Dict[int, List[sb.Caso]] = {}
        for c in correcoes:
            aceitos.setdefault(c.pagina, []).append(sb.Caso(
                c.pagina, 0, 0, c.lido, c.certo, sb.NOTACAO, 0, c.gids, trocas=c.trocas))
        self.substituicao.aplicar(
            aceitos, f"Corrigir {len(correcoes)} lance(s)", previas,
            ao_terminar=lambda falhas: self.eventos.emitir(
                "lances_corrigidos", [c for c in correcoes if c.pagina not in falhas], falhas))
