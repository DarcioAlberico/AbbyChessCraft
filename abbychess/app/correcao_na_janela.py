"""Ferramentas ▸ Corrigir os lances quebrados: o comando, e a lista do que mudou em Resultados."""

from __future__ import annotations

from abbychess import evidencia as ev
from abbychess.controlador import AVISO_LONGO_MS
from abbychess.correcao_do_livro import CorrecaoDosLances

DICA = ("Conserta os lances que a leitura estragou, quando a posição, os lances seguintes e a imagem\n"
        "concordam. A lista do que mudou fica em Resultados, e um Ctrl+Z desfaz tudo.")


class CorrecaoNaJanela(CorrecaoDosLances):
    def __init__(self, janela):
        super().__init__(janela.pagina, janela.substituicao)
        self._janela = janela
        self.eventos.ligar("lances_corrigidos", self._mostrar)

    def _mostrar(self, correcoes, falhas) -> None:
        j = self._janela
        if not correcoes:
            j.statusBar().showMessage("Nenhum lance quebrado com prova para corrigir"
                                      + (" (veja os Avisos)." if falhas else "."), AVISO_LONGO_MS)
            return
        paginas = len({c.pagina for c in correcoes})
        cabecalho = (f"Lances corrigidos: {len(correcoes)} em {paginas} página(s). "
                     "Enter vai ao lance · Ctrl+Z desfaz todos.")
        itens = [(f"p. {c.pagina + 1}: {c.lido} → {c.certo}", c) for c in correcoes]
        j.resultados.mostrar_itens(
            [(texto, ev.ItemDeLance(c.pagina, c.gids, "corrigido", texto)) for texto, c in itens], cabecalho)
        j.mostrar_resultados()
        j.statusBar().showMessage(cabecalho, AVISO_LONGO_MS)
