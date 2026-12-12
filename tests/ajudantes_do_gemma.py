"""Os ajudantes dos testes do Gemma depois do lote (G-2): as páginas sintéticas, o Ollama
falso que conta os pedidos e o controlador de página de mentira. Fora dos `test_*`: a regra
da suíte não deixa um teste importar outro, e o de desempenho (CA-G2.3) usa os mesmos."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
from core.box_model import BoxEntry

from abbychess import carga, gemma
from abbychess.controlador import Eventos, ExecutorSincrono
from abbychess.controladores import ControladorDeVerificacao
from abbychess.modelo import RECONHECIDA


def linha(texto: str, x: int, y: int, altura: int = 20) -> list:
    boxes = []
    for c in texto:
        if c != " ":
            boxes.append(BoxEntry(c, x, y, x + 10, y + altura, 0.99, "neural"))
        x += 11
    return boxes


def pagina_sintetica(k: int, linhas: int = 1):
    """`linhas` recortes (linhas longe uma da outra; com mais de uma, uma palavra só em cada,
    para o Documento não as ler como colunas); a marca preta muda com a página, e a imagem de
    cada página é outra."""
    boxes, imagem = [], np.full((200 * linhas + 100, 600), 255, np.uint8)
    for n in range(linhas):
        y = 50 + 200 * n
        boxes += linha("the king and" if linhas == 1 else "kingdom", 40, y)
        imagem[y:y + 5, 50 + 7 * k + 3 * n:52 + 7 * k + 3 * n] = 0      # dentro do recorte
    return imagem, boxes


class Falso:
    """O Ollama de mentira: conta os pedidos, na ordem."""

    def __init__(self, ao_ler=None, leitura="the king and"):
        self.modelo, self.versao = gemma.MODELO, gemma.VERSAO_DO_PEDIDO
        self.ao_ler, self.leitura = ao_ler, leitura
        self.pedidos = []

    def conferir(self):
        self.pedidos.append("conferir")
        return "sha256:a"

    def ler(self, png, caracteres=400):
        self.pedidos.append("ler")
        if self.ao_ler is not None:
            self.ao_ler(self.pedidos.count("ler"))
        return self.leitura

    def descarregar(self):
        self.pedidos.append("descarregar")


class Modelo:
    def __init__(self, boxes, gids):
        self._boxes = boxes
        self.boxes = [SimpleNamespace(gid=g) for g in gids]

    def entries(self):
        return list(self._boxes)


def livro(tmp_path, n: int = 3, *, ligada: bool = True, estados=None, linhas: int = 1):
    """O controlador de página de mentira, com `n` páginas lidas (pid = 100 + índice)."""
    paginas = [pagina_sintetica(k, linhas) for k in range(n)]
    estados = dict(estados or {})
    resumo = SimpleNamespace(
        do_livro=lambda: {i: {"estado": estados.get(i, RECONHECIDA)} for i in range(n)},
        estado_da_pagina=lambda i: estados.get(i, RECONHECIDA))
    ordem = SimpleNamespace(pid_em=lambda i: 100 + i if 0 <= i < n else None,
                            posicao_de=lambda pid: pid - 100 if 0 <= pid - 100 < n else None)
    lidos = []

    def carregar_modelo(i):
        lidos.append(i)
        return Modelo(paginas[i][1], [1000 * (i + 1) + k for k in range(len(paginas[i][1]))])

    projeto = SimpleNamespace(
        pasta=tmp_path, somente_leitura=False, fonte=tmp_path / "livro.pdf", ordem=ordem,
        resumo=resumo, carregar_modelo=carregar_modelo,
        dados=SimpleNamespace(idioma="en", ortografia_antiga=False, gemma_depois_do_lote=ligada))
    avisos = []
    imagem, boxes = paginas[0]
    p = SimpleNamespace(
        eventos=Eventos(), executar=ExecutorSincrono(), projeto=projeto, matriz=imagem,
        boxes=boxes, gids=[1000 + k for k in range(len(boxes))], indice=0, geracao=1,
        modelo=None, fonte=None, lote_rodando=False,
        cache=SimpleNamespace(pagina=lambda i: (None, paginas[i][0])),
        _avisar=lambda texto, ms=0: avisos.append(texto))
    p.avisos, p.lidos, p.estados, p.paginas = avisos, lidos, estados, paginas
    return p


def verificador(p, falso=None, ram=lambda: 64_000.0):
    v = ControladorDeVerificacao(p)
    v.o_gemma.em_thread = False
    fila = v.o_gemma.fila
    fila.em_thread = False
    fila.vez = carga.VezDaCarga()
    falso = falso or Falso()
    fila.da_pergunta = {"cliente": lambda: falso, "ram_livre": ram, "volta_do_vigia": 0.01,
                        "volta_da_pausa": 0.01}
    return v, falso
