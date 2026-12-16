"""Projeto inteiramente sintético, criado em diretório temporário para cada teste."""
from dataclasses import replace

import fitz
import pytest
from core.box_model import BoxEntry

from abbychess.diagramas import DiagramaLido
from abbychess.modelo import GlifoVirtual
from abbychess.projeto import ProjetoDeLivro
from abbychess.zonas import Zona


@pytest.fixture
def projeto_sintetico(tmp_path):
    pasta = tmp_path / "Livros sintéticos com acento"
    pasta.mkdir()
    fonte = pasta / "fonte inventada.pdf"
    documento = fitz.open()
    for _ in range(2):
        documento.new_page(width=300, height=400)
    documento.save(fonte)
    documento.close()

    projeto = ProjetoDeLivro.criar(pasta, "Livro inventado", fonte)
    try:
        caixas = [BoxEntry(c, 10 + i * 15, 10, 22 + i * 15, 30, 0.9, "net")
                  for i, c in enumerate("pharmacia")]
        projeto.salvar_pagina(0, caixas)
        pagina = projeto.carregar_modelo(0)
        virtual = GlifoVirtual(pagina.alocar(), "é", pagina.boxes[-1].gid)
        pagina.decisoes = replace(pagina.decisoes, virtuais=(virtual,))
        pagina.tabuleiros = [(20, 80, 120, 180)]
        pagina.diagramas = [DiagramaLido((20, 80, 120, 180), id="d0")]
        pagina.zonas = [Zona("texto", 0, 0, 200, 60, id="z0")]
        projeto.salvar_modelo(pagina)
        pid_original = pagina.pid
        sequencia = projeto.sequencia
        projeto.ordem.gravar(sequencia.mover([pid_original], 1))
        caminho = projeto.pasta
    finally:
        assert projeto.fechar()
    return caminho, pid_original
