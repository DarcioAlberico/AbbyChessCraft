"""O que demora com a edição de texto aberta, no executor, fora da tela: recriar o livro todo a
partir do OCR e exportar em DOCX, EPUB, HTML e PDF. Na tela, a janela parava até o fim, o tempo
de ler cada página do livro."""

from __future__ import annotations

import pickle
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtWidgets import QMessageBox

from abbychess import exportador_editorial as ee
from abbychess import exportar
from abbychess.app.extras_editorial import AreaForaDaTela, Impressao
from abbychess.importador_editorial import importar_paginas


def _gravar_pdf(documento, caminho: str, *, titulo: str, recursos: dict) -> None:
    """O PDF do motor da impressão, igual à vista em folhas (Dec-ED9). O `QTextDocument` pode
    ser composto fora da tela, desde que nasça e morra na mesma thread."""
    Impressao(AreaForaDaTela(documento, recursos)).gravar_pdf(caminho)


_EXPORTADORES = {"docx": ee.exportar_docx, "epub": ee.exportar_epub, "html": ee.gravar_html,
                 "pdf": _gravar_pdf}


def recriar_o_livro(principal, janela, project_id: str, linhas: str, opcoes, *,
                    guardar: Callable[[], bool], gravar_recursos: Callable[[dict], None],
                    chegou: Callable[[], None]) -> None:
    """Lê o livro todo e troca o documento da `janela` por ele, num passo do desfazer.

    Dá para continuar editando enquanto ele é lido: na chegada, `guardar()` grava a cópia do
    que há na tela (falso: não recria), e só então o documento é trocado. `chegou()` é
    chamado depois da troca. Pedir de novo durante a leitura não lê duas vezes."""
    ws = janela.workspace
    if getattr(janela, "recriando", False):
        ws.estado.setText("O livro já está sendo recriado…")
        return
    projeto, fonte = janela.projeto, principal.fonte

    def preparar():
        def trabalho(progresso):
            paginas = exportar.paginas_do_projeto(projeto, fonte, progresso=progresso,
                                                  opcoes=opcoes)
            recursos: dict = {}
            return importar_paginas(project_id, paginas, recursos, linhas), recursos

        def pronto(resultado):
            janela.recriando = False
            if not _aberta(principal, janela):
                return
            if not guardar():
                ws.estado.setText("O livro não foi recriado")
                return
            documento, recursos = resultado
            gravar_recursos(recursos)
            ws.substituir_documento(documento)
            chegou()
        return trabalho, pronto

    def progrediu(feito: int, total: int) -> None:
        if _aberta(principal, janela):
            ws.estado.setText(f"Recriando o livro a partir do OCR: {feito} de {total} páginas")

    def falhou(mensagem: str) -> None:
        janela.recriando = False
        if _aberta(principal, janela):
            ws.estado.setText("O livro não foi recriado")
            QMessageBox.warning(janela, "Recriar a partir do OCR", mensagem)

    janela.recriando = True
    ws.estado.setText("Recriando o livro a partir do OCR…")
    principal.pagina.tarefa("Recriando a edição do livro", preparar, falhou=falhou,
                            progresso=progrediu)


def exportar_a_edicao(principal, janela, formato: str, caminho: str, titulo: str,
                      pasta_de_recursos: Optional[Path], so_na_memoria: dict) -> None:
    """Exporta o documento como está agora; o que se digitar depois não entra no arquivo."""
    # A foto do documento: o pickle leva 5 ms onde o `clonar` leva 120, e é ele que a tela espera.
    foto = pickle.dumps(janela.workspace.documento)
    na_memoria = {**janela.workspace.recursos_novos, **so_na_memoria}

    def preparar():
        def trabalho(_progresso):
            documento = pickle.loads(foto)
            recursos = {}
            if pasta_de_recursos is not None:
                recursos = ee.carregar_recursos(pasta_de_recursos, documento)
            recursos.update(na_memoria)
            _EXPORTADORES[formato](documento, caminho, titulo=titulo, recursos=recursos)

        def pronto(_resultado):
            _dizer(principal, janela, f"Exportado: {caminho}")
        return trabalho, pronto

    def falhou(mensagem: str) -> None:
        aberta = _aberta(principal, janela)
        _dizer(principal, janela, f"Não foi exportado: {caminho}")
        QMessageBox.warning(janela if aberta else principal, "Exportar",
                            f"Não foi possível exportar: {mensagem}")

    janela.workspace.estado.setText(f"Exportando: {caminho}…")
    principal.pagina.tarefa(f"Exportando a edição em {formato.upper()}", preparar, falhou=falhou)


def _aberta(principal, janela) -> bool:
    """A janela pode ter fechado (ou sido trocada) enquanto a tarefa rodava."""
    return getattr(principal, "_janela_edicao_texto", None) is janela


def _dizer(principal, janela, frase: str) -> None:
    if _aberta(principal, janela):
        janela.workspace.estado.setText(frase)
    else:
        principal.statusBar().showMessage(frase, 15000)
