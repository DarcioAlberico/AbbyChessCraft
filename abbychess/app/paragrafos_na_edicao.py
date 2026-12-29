"""O comando "Reconhecer parágrafos e tirar as quebras" do Modo de Edição de Texto: lê as
páginas do livro no executor, fora da tela, e aplica à edição num passo só do desfazer. A regra
está em `abbychess.paragrafos` e `abbychess.paragrafos_da_edicao`."""

from __future__ import annotations

from typing import Dict, List, Optional

from PySide6.QtWidgets import QMessageBox

from abbychess import exportar
from abbychess import paragrafos_da_edicao as pde
from abbychess.app import pagina_editorial as pe


def reconhecer_paragrafos(principal, janela, pagina: Optional[int]) -> None:
    """Na `pagina` do editorial, ou no livro todo (`None`)."""
    ws, projeto = janela.workspace, janela.projeto
    paginas = list(range(ws.documento.paginas)) if pagina is None else [pagina]
    pids = _pids(ws, paginas)
    if projeto is None or not pids:
        _aplicar(ws, pagina, {})            # nada a reler: só as quebras saem
        return
    fonte = principal.fonte
    opcoes = exportar.Opcoes(manter_margens=True, manter_quebras=True, paginas_separadas=True)

    def preparar():
        def trabalho(progresso):
            try:
                lidas = exportar.paginas_do_projeto(projeto, fonte, pids, progresso=progresso,
                                                    opcoes=opcoes)
            except exportar.NadaParaExportar:   # nenhuma delas foi lida: só as quebras saem
                lidas = []
            return {p.numero: p for p in lidas}

        def chegou(lidas):
            # A janela pode ter fechado (ou sido trocada) enquanto as páginas eram lidas.
            if getattr(principal, "_janela_edicao_texto", None) is janela:
                _aplicar(ws, pagina, lidas)
        return trabalho, chegou

    ws.estado.setText("Reconhecendo os parágrafos…")
    principal.pagina.tarefa("Reconhecendo os parágrafos", preparar,
                            falhou=lambda mensagem: _falhou(principal, janela, mensagem))


def _falhou(principal, janela, mensagem: str) -> None:
    if getattr(principal, "_janela_edicao_texto", None) is janela:
        janela.workspace.estado.setText("Os parágrafos não foram reconhecidos")
        QMessageBox.warning(janela, "Reconhecer parágrafos", mensagem)


def _pids(ws, paginas: List[int]) -> List[int]:
    """As páginas do livro de onde vieram as do editorial, menos as que ele já não tem."""
    pids = (ws.pid_da_pagina(n) for n in paginas)
    return sorted({pid for pid in pids if pid is not None})


def _aplicar(ws, pagina: Optional[int], lidas: Dict[int, object]) -> None:
    """Sobre a edição de agora: o que se digitou enquanto as páginas eram lidas fica."""
    documento = ws.documento
    # De trás para a frente: a página que cresce não desloca as que faltam.
    paginas = range(documento.paginas) if pagina is None else [min(pagina, documento.paginas - 1)]
    trocas, conta = [], pde.Contagem()
    for n in reversed(paginas):
        ini, fim = pe.faixa_da_pagina(documento, n)
        novos, da_pagina = pde.reconhecer(documento.elements[ini:fim],
                                          lidas.get(ws.pid_da_pagina(n)))
        if da_pagina:
            trocas.append((ini, fim, novos))
            conta.somar(da_pagina)
    if not trocas:
        ws.estado.setText(conta.frase())
        return

    def mudar():
        for ini, fim, novos in trocas:
            documento.elements[ini:fim] = novos
        if pagina is None:
            pde.em_texto_corrido(documento)
    ws.mudar_modelo(conta.frase(), mudar)
