"""Corrige os lances quebrados do livro (plano dos lances, etapa 5). Sem Qt.

A regra é a de `correcao_de_lances`. Aqui se leem as páginas numa thread (`percurso_do_livro`), se procura
a posição com as vizinhas e se pergunta à rede só dos glifos em jogo. Aplicar é uma transação só do
desfazer, pela `ControladorDaSubstituicao`: um Ctrl+Z devolve o livro inteiro.
"""

from __future__ import annotations

from typing import Dict, Iterator, List, Optional, Sequence, Tuple

from abbychess import correcao_de_lances as cl
from abbychess import evidencia as ev
from abbychess import substituir as sb
from abbychess import sugestao_de_lances as sg
from abbychess.modelo import VERIFICADA
from abbychess.percurso_do_livro import PaginasLidas, PercursoDoLivro
from abbychess.rede_no_livro import RedeNoLivro, rede_da_pagina


class LancesQuebrados:
    """As correções do livro, página por página."""

    def __init__(self, projeto, letras: str, rede: RedeNoLivro):
        self._letras, self._rede = letras, rede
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
        vistas = self._rede.vistas(pagina.indice, {g: caixas[g] for g in glifos})
        achadas = (cl.corrigir(caso, sans, impressao, chars, vistas, decididos) for caso, sans in casos)
        return [c for c in achadas if c is not None]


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
            quebrados = LancesQuebrados(p.projeto, p.projeto.dados.chave_das_pecas, rede_da_pagina(p))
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
