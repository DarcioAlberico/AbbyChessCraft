"""Ferramentas ▸ Conferir mates e avaliações, e Procurar lances suspeitos: os comandos, a lista em
Resultados, e a escolha do Stockfish, que o programa não traz. O caminho dele fica no aplicativo
(`QSettings`), e não no livro."""

from __future__ import annotations

from PySide6.QtWidgets import QFileDialog

from abbychess import evidencia as ev
from abbychess import motor_de_xadrez as mx
from abbychess.conferencia_com_motor import ConferenciaComMotor
from abbychess.controlador import AVISO_LONGO_MS

#: Onde o executável fica no `QSettings`.
CHAVE_DO_MOTOR = "stockfish"
DICA = ("O Stockfish confere o \"mate em 3\" dos diagramas e os sinais como ± e +–, e lista em\n"
        "Resultados o que ele desmente. Nada é trocado.")
DICA_DOS_SUSPEITOS = ("O Stockfish procura o lance que se joga mas perde muito, sem que a resposta do livro\n"
                      "aproveite: costuma ser uma letra mal lida. Lista em Resultados, com o lance provável.\n"
                      "Nada é trocado. Num livro grande leva uns dez minutos, em segundo plano.")


def procurar_o_motor(parent, atual: str = "") -> str:
    """O executável do Stockfish escolhido pela pessoa; vazio se ela desistiu."""
    caminho, _ = QFileDialog.getOpenFileName(parent, "Onde está o Stockfish", atual,
                                             "Programa (*.exe);;Todos (*)")
    return caminho


def motor_escolhido(config) -> str:
    return str(config.value(CHAVE_DO_MOTOR, "") or "")


def lembrar_o_motor(config, caminho: str) -> None:
    config.setValue(CHAVE_DO_MOTOR, caminho)
    mx.escolher(caminho)


class ConferenciaNaJanela(ConferenciaComMotor):
    def __init__(self, janela):
        super().__init__(janela.pagina)
        self._janela = janela
        mx.escolher(motor_escolhido(janela.config))
        self.eventos.ligar("livro_conferido", self._mostrar)

    def percorrer(self, conferencia) -> None:
        """Sem o motor, pergunta por ele antes; desistir não faz nada."""
        if self.pagina.projeto is not None and not mx.caminho():
            caminho = procurar_o_motor(self._janela)
            if not caminho:
                return
            lembrar_o_motor(self._janela.config, caminho)
        super().percorrer(conferencia)

    def _mostrar(self, discordancias) -> None:
        j = self._janela
        if not discordancias:
            j.statusBar().showMessage(f"O Stockfish não desmentiu nenhum {self.procura} do livro.",
                                      AVISO_LONGO_MS)
            return
        cabecalho = f"O Stockfish discorda em {len(discordancias)} lugar(es). Enter vai até ele."
        itens = [(f"p. {d.pagina + 1}: {d.texto}", d) for d in discordancias]
        j.resultados.mostrar_itens(
            [(texto, ev.ItemDeLance(d.pagina, d.gids, "conferir", texto)) for texto, d in itens], cabecalho)
        j.mostrar_resultados()
        j.statusBar().showMessage(cabecalho, AVISO_LONGO_MS)
