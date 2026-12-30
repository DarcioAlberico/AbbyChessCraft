"""A primeira abertura do modo de edição, e a de uma edição gravada por um importador antigo: o
livro é importado no executor, fora da tela, e a janela da edição abre quando ele chega. No
projeto do Aagaard, com 62 páginas lidas, a importação na tela parava a janela por 30,8 s."""

from __future__ import annotations

from pathlib import Path

from abbychess import exportar
from abbychess import gravacao as gv
from abbychess.importador_editorial import importar_paginas
from abbychess.modelo_editorial import salvar


class PreparoDaEdicao:
    """Uma importação por vez, presa ao projeto de agora (`pagina.geracao`): se outro projeto
    abre antes do fim, o executor descarta o resultado, e o preparo deixa de estar em curso."""

    def __init__(self, pagina):
        self._pagina = pagina
        self._geracao = None

    def em_curso(self) -> bool:
        return self._geracao is not None and self._geracao == self._pagina.geracao

    def comecar(self, project_id: str, caminho: Path, opcoes, linhas: str, *, gravar_recursos,
                mostrar, avisar) -> None:
        """Importa o livro do projeto aberto. Quando chega: grava os recursos e a edição em
        `caminho` e chama `mostrar(documento)`; se falha, `avisar(mensagem)`."""
        projeto, fonte = self._pagina.projeto, self._pagina.fonte
        self._geracao = self._pagina.geracao

        def preparar():
            def trabalho(progresso):
                paginas = exportar.paginas_do_projeto(projeto, fonte, progresso=progresso,
                                                      opcoes=opcoes)
                recursos: dict = {}
                return importar_paginas(project_id, paginas, recursos, linhas), recursos

            def chegou(resultado):
                self._geracao = None
                documento, recursos = resultado
                gravar_recursos(recursos)
                if not gv.protegida(caminho):
                    salvar(documento, caminho)      # sobre a de um importador antigo, com .bak
                mostrar(documento)
            return trabalho, chegou

        def falhou(mensagem: str):
            self._geracao = None
            avisar(mensagem)

        self._pagina.tarefa("Preparando a edição do livro", preparar, falhou=falhou)
