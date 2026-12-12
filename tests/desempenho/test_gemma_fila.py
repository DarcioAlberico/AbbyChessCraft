"""CA-G2.3 [desempenho]: com a fila do Gemma depois do lote rodando (o Ollama falso, 6 s por
recorte), o atraso de um `QTimer` de 16 ms na janela fica p99 ≤ 50 ms (como a CA-11.1).

A fila roda na thread dela, com o executor de verdade (`app.trabalho.Executor`) levando o
progresso e o fim à interface; as páginas têm o tamanho de uma página do livro a 300 dpi, para
o recorte e o PNG pesarem como no uso."""

from __future__ import annotations

import time

import numpy as np
import pytest

from tests.desempenho.conftest import p95, percentil, portao

pytestmark = [pytest.mark.desempenho, pytest.mark.timeout(300)]

#: Quanto tempo o relógio mede: a abertura da página, o primeiro recorte e o começo do segundo.
DURACAO_S = 14.0


def test_atraso_com_a_fila_do_gemma_rodando(tmp_path, medidas):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from abbychess import carga
    from abbychess.app.trabalho import Executor
    from tests.ajudantes_do_gemma import Falso, linha, livro, verificador

    app = QApplication.instance() or QApplication([])
    p = livro(tmp_path, 3)
    # Páginas do tamanho do livro: 2480 × 3508 (A4 a 300 dpi), 40 linhas de prosa.
    for k in range(3):
        imagem = np.full((3508, 2480), 255, np.uint8)
        boxes = []
        for n in range(40):
            y = 200 + 80 * n
            boxes += linha("the king and the queen of the board " * 2, 150, y, altura=40)
            imagem[y:y + 10, 160 + 5 * k + n:164 + 5 * k + n] = 0
        p.paginas[k] = (imagem, boxes)
    p.indice = 99                               # nenhuma aberta: todas vêm do "disco"
    executor = Executor()
    p.executar = executor
    lidos = []

    def ao_ler(n):
        lidos.append(time.perf_counter())
        time.sleep(6.0)

    v, falso = verificador(p, Falso(ao_ler=ao_ler))
    fila = v.o_gemma.fila
    fila.em_thread = True
    fila.vez = carga.VezDaCarga()
    atrasos, ultimo = [], [time.perf_counter()]

    def tique():
        agora = time.perf_counter()
        atrasos.append((agora - ultimo[0]) * 1000 - 16)
        ultimo[0] = agora

    temporizador = QTimer()
    temporizador.setInterval(16)
    temporizador.timeout.connect(tique)
    temporizador.start()
    inicio = time.perf_counter()
    try:
        v.gemma_depois_do_lote_mudou()
        while time.perf_counter() - inicio < DURACAO_S:
            app.processEvents()
            time.sleep(0.001)
    finally:
        temporizador.stop()
        v.cancelar_gemma()
        fila.em_thread = False
    assert lidos, "a fila não perguntou nada: a medida não vale"
    medidas["atraso_com_a_fila_do_gemma"] = {
        "p99_ms": round(percentil(atrasos, 0.99), 1), "p95_ms": round(p95(atrasos), 1),
        "max_ms": round(max(atrasos), 1), "disparos": len(atrasos), "recortes": len(lidos),
        "duracao_s": DURACAO_S, "alvo_p99_ms": 50,
        "como": "a fila do Gemma depois do lote com o Ollama falso (6 s por recorte), páginas "
                "A4 a 300 dpi com 40 linhas; a abertura da página, os recortes, o PNG e o "
                "alinhamento na thread da fila"}
    portao(percentil(atrasos, 0.99), 50)
