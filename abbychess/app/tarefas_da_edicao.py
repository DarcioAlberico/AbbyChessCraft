"""O que demora com a edição de texto aberta, no executor, fora da tela: recriar o livro todo ou
uma página a partir do OCR, conferir se a leitura da página mudou e exportar em DOCX, EPUB, HTML
e PDF. Na tela, a janela parava até o fim, o tempo de ler cada página do livro."""

from __future__ import annotations

import pickle
from functools import partial
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QMessageBox

from abbychess import exportador_editorial as ee
from abbychess import exportar
from abbychess.app import pagina_editorial as pe
from abbychess.app.extras_editorial import AreaForaDaTela, Impressao
from abbychess.imagens_da_edicao import completar, fontes_escolhidas
from abbychess.importador_editorial import (dados_da_pagina, elementos_da_pagina,
                                            importar_paginas)
from abbychess.pagina_mudada import revisao_da_leitura
from abbychess.pedido import idioma_do_arquivo, idioma_do_livro


def _gravar_pdf(documento, caminho: str, *, titulo: str, recursos: dict, idioma: str) -> None:
    """O PDF do motor da impressão, igual à vista em folhas (Dec-ED9). O `QTextDocument` pode
    ser composto fora da tela, desde que nasça e morra na mesma thread."""
    Impressao(AreaForaDaTela(documento, recursos)).gravar_pdf(caminho, titulo=titulo,
                                                               idioma=idioma)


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
    if _ja_recriando(janela):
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

    falhou = partial(_nao_recriou, principal, janela, "O livro não foi recriado")
    janela.recriando = True
    ws.estado.setText("Recriando o livro a partir do OCR…")
    principal.pagina.tarefa("Recriando a edição do livro", preparar, falhou=falhou,
                            progresso=progrediu)


def recriar_a_pagina(principal, janela, project_id: str, pagina: int, pid: int, *,
                     ler: Callable[[], object], guardar: Callable[[], bool],
                     gravar_recursos: Callable[[dict], None]) -> None:
    """Lê a página `pid` do livro com `ler()` e troca por ela a `pagina` da edição, num passo do
    desfazer. Como no livro todo, dá para continuar editando enquanto ela é lida, e `guardar()`
    grava a cópia do que há na tela antes da troca."""
    ws = janela.workspace
    if _ja_recriando(janela):
        return
    ids = [e.id for e in pe.elementos_da_pagina(ws.documento, pagina)]

    def preparar():
        def trabalho(_progresso):
            extraida = ler()
            recursos: dict = {}
            elementos = elementos_da_pagina(project_id, extraida, recursos)
            return (elementos, recursos, revisao_da_leitura(extraida),
                    dados_da_pagina(extraida))

        def pronto(resultado):
            janela.recriando = False
            if not _aberta(principal, janela):
                return
            elementos, recursos, revisao, dados = resultado
            agora = _onde_esta(ws, ids, pid) if ids else pagina
            if agora is None or not guardar():
                ws.estado.setText(f"A página {pagina + 1} não foi recriada")
                return
            gravar_recursos(recursos)
            ws.aviso_de_origem.ja_lida(pid, revisao)
            ws.substituir_pagina(agora, elementos, revisao=revisao, dados=dados)
        return trabalho, pronto

    janela.recriando = True
    ws.estado.setText(f"Recriando a página {pagina + 1} a partir do OCR…")
    principal.pagina.tarefa(
        "Recriando a página da edição", preparar,
        falhou=partial(_nao_recriou, principal, janela, f"A página {pagina + 1} não foi recriada"))


def _onde_esta(ws, ids: list, pid: int) -> Optional[int]:
    """A página da edição onde está o primeiro dos elementos `ids` que ainda existe: uma quebra
    posta ou tirada no meio da leitura muda a numeração. None se a página saiu da edição, ou se
    já não é a `pid` do livro: trocar outra no lugar dela perderia o que se escreveu lá."""
    vivos = {e.id for e in ws.documento.elements}
    eid = next((i for i in ids if i in vivos), None)
    if eid is None:
        return None
    pagina = pe.pagina_do_elemento(ws.documento, eid)
    return pagina if ws.pid_da_pagina(pagina) == pid else None


def _ja_recriando(janela) -> bool:
    if not getattr(janela, "recriando", False):
        return False
    janela.workspace.estado.setText("Já há uma recriação a partir do OCR em curso…")
    return True


def _nao_recriou(principal, janela, frase: str, mensagem: str) -> None:
    janela.recriando = False
    if _aberta(principal, janela):
        janela.workspace.estado.setText(frase)
        QMessageBox.warning(janela, "Recriar a partir do OCR", mensagem)


def conferir_a_leitura(principal, janela, ler: Callable[..., Optional[str]], pid: int,
                       gravada: str, linhas: str, chegou: Callable[[Optional[str]], None]) -> None:
    """`chegou(ler(pid, gravada, linhas))`, com a leitura fora da tela; `chegou(None)` se ela
    falha (sem o que comparar, não há aviso). Com a edição já fechada, nada."""
    def responder(revisao: Optional[str]) -> None:
        if _aberta(principal, janela):
            chegou(revisao)

    def preparar():
        if not _aberta(principal, janela):
            return None
        return (lambda _progresso: ler(pid, gravada, linhas)), responder

    principal.pagina.tarefa("Conferindo a leitura da página", preparar,
                            falhou=lambda _mensagem: responder(None))


def exportar_a_edicao(principal, janela, formato: str, caminho: str, titulo: str,
                      pasta_de_recursos: Optional[Path], so_na_memoria: dict) -> None:
    """Exporta o documento como está agora; o que se digitar depois não entra no arquivo."""
    # A foto do documento: o pickle leva 5 ms onde o `clonar` leva 120, e é ele que a tela espera.
    foto = pickle.dumps(janela.workspace.documento)
    na_memoria = {**janela.workspace.recursos_novos, **so_na_memoria}
    projeto = janela.projeto

    def preparar():
        def trabalho(_progresso):
            documento = pickle.loads(foto)
            recursos = {}
            if pasta_de_recursos is not None:
                recursos = ee.carregar_recursos(pasta_de_recursos, documento)
            recursos.update(na_memoria)
            documento, recursos, faltas = completar(documento, recursos)
            _EXPORTADORES[formato](documento, caminho, titulo=titulo, recursos=recursos,
                                   idioma=idioma_do_arquivo(idioma_do_livro(projeto)))
            return faltas, fontes_escolhidas(documento)

        def pronto(resultado):
            _contar_a_exportacao(principal, janela, caminho, *resultado)
        return trabalho, pronto

    def falhou(mensagem: str) -> None:
        aberta = _aberta(principal, janela)
        _dizer(principal, janela, f"Não foi exportado: {caminho}")
        QMessageBox.warning(janela if aberta else principal, "Exportar",
                            f"Não foi possível exportar: {mensagem}")

    janela.workspace.estado.setText(f"Exportando: {caminho}…")
    principal.pagina.tarefa(f"Exportando a edição em {formato.upper()}", preparar, falhou=falhou)


def _contar_a_exportacao(principal, janela, caminho: str, faltas, fontes) -> None:
    """Diz que o arquivo saiu e, se faltou alguma coisa nele, o quê: ao abri-lo não se vê."""
    avisos = faltas.avisos()
    trocadas = [nome for nome in fontes if not QFontDatabase.hasFamily(nome)]
    if trocadas:
        avisos.append("este computador não tem a(s) fonte(s) "
                      + ", ".join(trocadas) + ": o texto aparece com outra")
    _dizer(principal, janela, "; ".join([f"Exportado: {caminho}"] + avisos))
    if faltas.perdas() or trocadas:
        QMessageBox.warning(janela if _aberta(principal, janela) else principal, "Exportar",
                            "O arquivo foi exportado, mas confira:\n\n• " + "\n• ".join(avisos))


def _aberta(principal, janela) -> bool:
    """A janela pode ter fechado (ou sido trocada) enquanto a tarefa rodava."""
    return getattr(principal, "_janela_edicao_texto", None) is janela


def _dizer(principal, janela, frase: str) -> None:
    if _aberta(principal, janela):
        janela.workspace.estado.setText(frase)
    else:
        principal.statusBar().showMessage(frase, 15000)
