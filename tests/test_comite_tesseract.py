"""KL-2: o Tesseract como segundo leitor de linha (`abbychess/comite/tesseract.py`).

Os testes não chamam o Tesseract de verdade: o executável é um `.cmd` falso, por `ABBY_TESSERACT`
(como a L-2 manda), que devolve um hOCR escrito aqui.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from abbychess.comite import marcador as mc  # noqa: E402
from abbychess.comite import tesseract as ts  # noqa: E402


def escolha(identificador: str, confianca: float, texto: str) -> str:
    return f"<span class='ocrx_cinfo' id='choice_{identificador}' title='x_confs {confianca}'>{texto}</span>"


def grupo(numero: int, *alternativas) -> str:
    corpo = "".join(escolha(f"{numero}_{k}", c, t) for k, (t, c) in enumerate(alternativas))
    return f"<span class='ocrx_cinfo' id='lstm_choices_{numero}'>{corpo}</span>"


HOCR = ("<html><body><div class='ocr_page'><span class='ocr_line' id='line_1_1'>"
        "<span class='ocrx_word' id='word_1_1' title='bbox 0 0 10 10'>Cd5"
        + grupo(1, ("C", 97.0), ("G", 20.0))
        + grupo(2, ("d", 60.0), ("a", 30.0), ("c", 0))
        + grupo(3, ("5", 95.0), ("S", 10.0))
        + "</span><span class='ocrx_word' id='word_1_2' title='bbox 20 0 30 10'> ok"
        + grupo(4, (" ", 90.0)) + grupo(5, ("o", 90.0), ("0", 40.0)) + grupo(6, ("k", 99.0))
        + "</span><span class='ocrx_word' id='word_1_3' title='bbox 40 0 50 10'>x"
        + grupo(7, ("x", 80.0)) + "</span></span></div></body></html>")


def ambiente(tmp_path: Path, **valores) -> dict:
    base = {"PATH": str(tmp_path / "vazio"), "ProgramFiles": str(tmp_path / "pf"),
            "ProgramFiles(x86)": str(tmp_path / "pf86")}
    return {**base, **valores}


def executavel(pasta: Path) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    caminho = pasta / "tesseract.exe"
    caminho.write_bytes(b"")
    return caminho


def test_localizar_na_ordem_da_l2(tmp_path):
    proprio = executavel(tmp_path / "proprio")
    no_path = executavel(tmp_path / "bin")
    no_pf = executavel(tmp_path / "pf" / "Tesseract-OCR")
    no_pf86 = executavel(tmp_path / "pf86" / "Tesseract-OCR")
    assert ts.localizar(ambiente(tmp_path, ABBY_TESSERACT=str(proprio), PATH=str(tmp_path / "bin"))) == proprio
    if os.name == "nt":
        assert ts.localizar(ambiente(tmp_path, PATH=str(tmp_path / "bin"))) == no_path
    assert ts.localizar(ambiente(tmp_path)) == no_pf
    no_pf.unlink()
    assert ts.localizar(ambiente(tmp_path)) == no_pf86
    no_pf86.unlink()
    assert ts.localizar(ambiente(tmp_path, ABBY_TESSERACT=str(tmp_path / "nao_existe.exe"))) is None


def test_as_posicoes_do_hocr_com_o_espaco_entre_as_palavras():
    posicoes = ts.posicoes_do_hocr(HOCR)
    leitura = ts.Leitura(posicoes)
    assert leitura.texto == "Cd5 ok x"      # o espaço antes de "x" não veio e foi posto
    assert posicoes[1] == {"d": 0.6, "a": 0.3, "c": 0.0}


def test_pontuar_pelas_alternativas():
    leitura = ts.Leitura(ts.posicoes_do_hocr(HOCR))
    escores = leitura.pontuar("Cd5 ok x", 0, 3, ["Cd5", "Ca5", "Cc5", "Ccl5", "C5"])
    assert np.argmax(escores) == 0
    assert escores[0] == pytest.approx(np.log(0.97) + np.log(0.6) + np.log(0.95))
    assert escores[1] == pytest.approx(np.log(0.97) + np.log(0.3) + np.log(0.95))
    assert escores[2] == pytest.approx(np.log(0.97) + np.log(ts.PISO) + np.log(0.95))
    # `cl` no lugar de `d`: um caractere casa com o piso e o outro fica sem posição
    assert escores[3] == pytest.approx(np.log(0.97) + 2 * np.log(ts.PISO) + np.log(0.95))
    assert escores[4] == pytest.approx(np.log(0.97) + np.log(ts.PISO) + np.log(0.95))


def test_o_trecho_do_token_quando_a_pagina_difere_do_que_ele_leu():
    leitura = ts.Leitura(ts.posicoes_do_hocr(HOCR))
    pagina = "Cd5 0k x"                     # a página leu "0k"; o trecho é o "ok" dele
    trecho = leitura.trecho(pagina, 4, 6)
    assert leitura.texto[trecho.start:trecho.stop] == "ok"
    escores = leitura.pontuar(pagina, 4, 6, ["0k", "ok"])
    assert np.argmax(escores) == 1


def test_texto_vazio_fica_sem_escore():
    leitura = ts.Leitura(ts.posicoes_do_hocr(HOCR))
    assert np.isneginf(leitura.pontuar("Cd5 ok x", 0, 3, [""])).all()


@pytest.fixture
def falso(tmp_path):
    """Um Tesseract falso: devolve o hOCR; com `falhar`, sai com erro."""
    if os.name != "nt":
        pytest.skip("o executável falso é um .cmd")

    def fazer(falhar: bool = False) -> Path:
        (tmp_path / "saida.hocr").write_text(HOCR, encoding="utf-8")
        cmd = tmp_path / ("falha.cmd" if falhar else "tesseract.cmd")
        cmd.write_text("@exit /b 1\r\n" if falhar else '@type "%~dp0saida.hocr"\r\n', encoding="ascii")
        return cmd
    return fazer


def test_ler_linha_pelo_executavel_falso(falso):
    leitura = ts.ler_linha(falso(), b"png")
    assert leitura is not None and leitura.texto == "Cd5 ok x"


def test_motor_que_falha_deixa_a_linha_sem_leitura(falso, tmp_path):
    assert ts.ler_linha(falso(falhar=True), b"png") is None
    assert ts.ler_linha(tmp_path / "nao_existe.exe", b"png") is None


def test_sem_o_tesseract_avisa_uma_vez_e_segue(tmp_path):
    """CA-KL2.1: sem o motor, `ler` devolve None e Avisos diz uma vez."""
    avisos = []
    leitor = ts.SegundoLeitor(lambda titulo, texto: avisos.append((titulo, texto)), ambiente(tmp_path))
    assert leitor.ler(b"png") is None
    assert leitor.ler(b"png") is None
    assert len(avisos) == 1 and avisos[0][0] == ts.TITULO_DO_AVISO and "CRNN" in avisos[0][1]


def test_com_o_tesseract_le_e_nao_avisa(falso, tmp_path):
    avisos = []
    leitor = ts.SegundoLeitor(lambda *a: avisos.append(a), ambiente(tmp_path, ABBY_TESSERACT=str(falso())))
    assert leitor.ler(b"png").texto == "Cd5 ok x"
    assert avisos == []


def test_o_marcador_casa_com_qualquer_posicao():
    """O Tesseract não aprendeu o marcador (§8.1): no lugar do `C` lido, ele vale 0, e as
    combinações seguem ordenadas pelo resto."""
    leitura = ts.Leitura(ts.posicoes_do_hocr(HOCR))
    pagina = mc.MARCADOR + "d5 ok x"
    escores = leitura.pontuar(pagina, 0, 3, [mc.MARCADOR + "d5", mc.MARCADOR + "a5"])
    assert escores[0] == pytest.approx(np.log(0.6) + np.log(0.95))
    assert escores[1] == pytest.approx(np.log(0.3) + np.log(0.95))
