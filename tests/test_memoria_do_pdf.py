"""O idioma e a recusa da camada são perguntados ao PDF uma vez, enquanto ele é o mesmo arquivo."""

from __future__ import annotations

import os
from types import SimpleNamespace

import fitz
import pytest

from abbychess import exportar as ex
from abbychess import memoria_do_pdf as mp
from abbychess.projeto import ProjetoDeLivro
from tests.ajudantes import _pdf_digital


def _tocar(caminho):
    """O arquivo com outra data, como o de um PDF trocado."""
    estado = caminho.stat()
    os.utime(caminho, ns=(estado.st_atime_ns, estado.st_mtime_ns + 10**9))


def test_o_idioma_e_perguntado_uma_vez_por_arquivo(tmp_path):
    pdf, feitas = tmp_path / "a.pdf", []
    pdf.write_bytes(b"x")

    def perguntar():
        feitas.append(1)
        return None                             # "não sei" também é resposta
    assert mp.idioma(pdf, perguntar) is None and mp.idioma(pdf, perguntar) is None
    assert len(feitas) == 1
    _tocar(pdf)
    mp.idioma(pdf, perguntar)
    assert len(feitas) == 2


def test_o_arquivo_que_nao_existe_nao_e_lembrado(tmp_path):
    feitas = []
    for _ in range(2):
        mp.idioma(tmp_path / "nada.pdf", lambda: feitas.append(1))
    assert len(feitas) == 2
    assert not mp.todas_recusadas(tmp_path / "nada.pdf", [0])


def test_so_a_recusa_da_regua_e_lembrada(tmp_path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"x")
    mp.lembrar_as_recusadas(pdf, [
        SimpleNamespace(numero=0, aceita=False, motivo="sem camada de texto"),
        SimpleNamespace(numero=1, aceita=True, motivo=""),
        SimpleNamespace(numero=2, aceita=False, motivo="a régua da camada falhou: x")])
    assert mp.todas_recusadas(pdf, [0])
    assert not mp.todas_recusadas(pdf, [1]) and not mp.todas_recusadas(pdf, [2])
    assert not mp.todas_recusadas(pdf, [0, 1])
    _tocar(pdf)
    assert not mp.todas_recusadas(pdf, [0])


def test_a_memoria_nao_cresce_sem_fim(tmp_path):
    for n in range(mp.ARQUIVOS + 3):
        pdf = tmp_path / f"{n}.pdf"
        pdf.write_bytes(b"x")
        mp.idioma(pdf, lambda: "pt")
    assert len(mp._idiomas) <= mp.ARQUIVOS


@pytest.fixture
def leituras(monkeypatch):
    """As páginas de cada vez que o core leu a camada."""
    from core import pdf_nativo

    original, feitas = pdf_nativo.extrair, []

    def extrair(caminho, paginas, **k):
        feitas.append(list(paginas))
        return original(caminho, paginas, **k)
    monkeypatch.setattr(pdf_nativo, "extrair", extrair)
    return feitas


def test_a_pagina_sem_camada_e_avaliada_uma_vez(tmp_path, leituras):
    pdf = tmp_path / "sem.pdf"
    with fitz.open() as doc:
        doc.new_page()
        doc.save(pdf)
    projeto = ProjetoDeLivro.criar(tmp_path / "x", "Livro", pdf)
    try:
        assert ex.paginas_da_camada(projeto, [0]) == {} == ex.paginas_da_camada(projeto, [0])
        assert leituras == [[0]]
    finally:
        projeto.fechar()


def test_a_pagina_da_camada_continua_sendo_lida(tmp_path, leituras):
    projeto = ProjetoDeLivro.criar(tmp_path / "x", "Livro", _pdf_digital(tmp_path / "d.pdf"))
    try:
        for _ in range(2):
            assert set(ex.paginas_da_camada(projeto, [0])) == {0}
        assert leituras == [[0], [0]]
    finally:
        projeto.fechar()
