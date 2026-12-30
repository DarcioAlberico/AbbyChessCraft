"""KL-1 (SPEC-ocr-comite): o leitor de linha. A decodificação CTC em `numpy`, o pacote das linhas
reais (só o livro permitido), o gerador sintético (sem os livros do teste e da Seleção) e o
treinador da CRNN num conjunto pequeno, na CPU.
"""

from __future__ import annotations

import itertools
import random
import sys
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "ferramentas" / "comite"))

import linhas as ln  # noqa: E402
import sintetico_de_linhas as sl  # noqa: E402

from abbychess.comite import ctc  # noqa: E402


# ----------------------------------------------------------------------
# A decodificação
# ----------------------------------------------------------------------

def _colapsar(caminho):
    saida, anterior = [], 0
    for c in caminho:
        if c and c != anterior:
            saida.append(c)
        anterior = c
    return tuple(saida)


def _exata(logp):
    """log p(texto) somando todos os caminhos (só para T e classes pequenos)."""
    total = {}
    for caminho in itertools.product(range(logp.shape[1]), repeat=logp.shape[0]):
        valor = sum(logp[t, c] for t, c in enumerate(caminho))
        chave = _colapsar(caminho)
        total[chave] = np.logaddexp(total.get(chave, -np.inf), valor)
    return total


def _logp(t, c, semente):
    x = np.random.default_rng(semente).normal(size=(t, c)) * 2
    return x - np.log(np.exp(x).sum(1, keepdims=True))


@pytest.mark.parametrize("semente", [0, 1, 2])
def test_o_feixe_largo_da_a_probabilidade_exata(semente):
    logp = _logp(5, 3, semente)
    exata = _exata(logp)
    for texto, valor in ctc.feixe(logp, "ab", largura=200, n=5, poda=-1e9):
        chave = tuple("ab".index(ch) + 1 for ch in texto)
        assert valor == pytest.approx(exata[chave], abs=1e-9)
    melhor = max(exata.items(), key=lambda kv: kv[1])[0]
    assert ctc.feixe(logp, "ab", largura=200, poda=-1e9)[0][0] == "".join("ab"[c - 1] for c in melhor)


def test_a_repeticao_so_sai_com_branco_no_meio():
    um = np.full((4, 3), -20.0)
    um[[0, 1, 2, 3], [1, 1, 1, 1]] = 0.0
    assert ctc.gulosa(um, "ab")[0] == "a"
    dois = np.full((3, 3), -20.0)
    dois[[0, 1, 2], [1, 0, 1]] = 0.0
    assert ctc.gulosa(dois, "ab")[0] == "aa"
    assert ctc.feixe(dois, "ab")[0][0] == "aa"


def test_a_gulosa_da_a_confianca_por_caractere():
    logp = np.log(np.array([[0.1, 0.9, 0.0001], [0.1, 0.7, 0.2], [0.9, 0.05, 0.05], [0.2, 0.1, 0.7]]) + 1e-12)
    texto, confiancas = ctc.gulosa(logp, "xy")
    assert texto == "xy" and confiancas == pytest.approx([0.8, 0.7], abs=1e-6)


# ----------------------------------------------------------------------
# As linhas reais
# ----------------------------------------------------------------------

def test_so_o_livro_permitido_entra_e_a_validacao_e_por_pagina():
    registros = [{"nome": f"images/pagina_{p:04d}_linha_00001.png", "texto": "x", "pagina": p}
                 for p in (5, 6, 9, 11, 19, 20, 23, 121, 606, 610)]
    escolhidos = ln.escolher(registros)
    assert [r["pagina"] for r in escolhidos] == [11, 121, 606, 610]
    assert [r["parte"] for r in escolhidos] == ["validacao", "treino", "validacao", "treino"]
    assert ln.pagina_do_nome("images/pagina_0606_linha_00012.png") == 606


def test_a_normalizacao_mantem_a_proporcao_e_o_teto():
    assert ln.normalizar_imagem(np.zeros((96, 400), np.uint8)).shape == (48, 200)
    assert ln.normalizar_imagem(np.zeros((20, 4000), np.uint8)).shape == (48, ln.LARGURA_MAXIMA)
    assert ln.normalizar_imagem(np.zeros((24, 4, 3), np.uint8)).shape == (48, 16)


def test_o_conjunto_vai_e_volta_do_disco(tmp_path):
    imagens = [np.full((48, w), w % 256, np.uint8) for w in (20, 35, 16)]
    registros = [{"texto": t, "parte": "treino"} for t in ("a", "bc", "d")]
    ln.gravar_conjunto(tmp_path, imagens, registros, {"alfabeto": "abcd"})
    lido = ln.ler_conjunto(tmp_path)
    assert lido["alfabeto"] == "abcd" and [r["texto"] for r in lido["linhas"]] == ["a", "bc", "d"]
    for i, img in enumerate(imagens):
        assert np.array_equal(ln.imagem_do_conjunto(lido, i), img)


def test_o_alfabeto_expande_as_ligaduras_e_soma_o_que_sobra():
    assert ln.alfabeto({"0": "a", "1": "fi"}, ["a†"]) == " afi†\ue000"     # e o marcador (§8.1)


# ----------------------------------------------------------------------
# O sintético
# ----------------------------------------------------------------------

@pytest.mark.parametrize("nome, proibido", [
    ("Yusupov_Artur_Complete.pdf", True), ("📚Nunn J. Secrets of Minor Piece Endings.pdf", True),
    ("Jacob Aagaard - Attacking Manual I.pdf", True), ("📚Aagaard J. Excelling at chess calculation.pdf", True),
    ("A Matter of Endgame Technique – Jacob Aagaard.pdf", False), ("Simple Chess - Stean, M_.pdf", False),
    ("Razuvaev Y. Akiba Rubinstein.pdf", True), ("Xadrez Vitorioso - Finais - Yasser Seirawan.pdf", True)])
def test_os_livros_do_teste_e_da_selecao_nao_dao_prosa(nome, proibido):
    assert sl.pdf_proibido(nome) is proibido


def test_os_lances_sao_legais_e_com_figurinas():
    pytest.importorskip("chess")
    gerador = random.Random(0)
    lances = sl.partida(gerador, 30)
    assert len(lances) == 30
    assert not any(ch in "".join(lances) for ch in "KQRBN")
    assert sl.lance_em_texto("O-O") == "0-0" and sl.lance_em_texto("Nf3") == "♘f3"
    for _ in range(50):
        texto = sl.linha_de_lances(gerador)
        assert texto and texto[0].isdigit()


def test_a_linha_desenhada_tem_a_altura_do_pacote():
    pytest.importorskip("chess")
    gerador = random.Random(3)
    for texto in ("12.♘f3 ♗e7 13.0-0", "White is slightly better ±", "8"):
        imagem, _caixas = sl.desenhar(texto, gerador)
        assert imagem.shape[0] == ln.ALTURA and imagem.dtype == np.uint8 and imagem.shape[1] >= 16
        assert imagem.min() < 128 < imagem.max()


def test_a_linha_desenhada_traz_a_caixa_de_cada_glifo_de_xadrez():
    """A caixa sai do desenho, passa pelo giro e pela escala, e cobre a tinta do glifo: apagada a
    caixa, a linha de "♔" sozinha fica sem tinta."""
    for semente in range(12):
        imagem, caixas = sl.desenhar("♔", random.Random(semente))
        assert [c[0] for c in caixas] == [0]
        _k, x0, y0, x1, y1 = caixas[0]
        assert 0 <= x0 < x1 <= imagem.shape[1] and 0 <= y0 < y1 <= ln.ALTURA
        papel = np.percentile(imagem, 90)
        apagada = imagem.copy()
        apagada[max(0, y0 - 1):y1 + 1, max(0, x0 - 1):x1 + 1] = papel
        miolo = apagada[8:40]       # as pontas das linhas vizinhas ficam em cima e embaixo
        assert (miolo < papel - 90).sum() <= 3, semente
    _imagem, caixas = sl.desenhar("12.♘f3 ♗e7 ± 13.0-0", random.Random(5))
    assert [c[0] for c in caixas] == [3, 7, 11]


def test_a_fonte_principal_cede_as_figurinas_a_de_simbolos():
    times = str(sl.FONTES / "times.ttf")
    if not Path(times).exists():
        pytest.skip("sem a Times do Windows")
    trechos = sl.pedacos("12.♘f3", times)
    assert trechos[0] == ("12.", times) and trechos[1][0] == "♘" and trechos[1][1] != times


# ----------------------------------------------------------------------
# O treinador
# ----------------------------------------------------------------------

def test_a_crnn_aprende_um_conjunto_pequeno(tmp_path):
    torch = pytest.importorskip("torch")
    import treinar_linhas as tl  # noqa: PLC0415

    gerador = np.random.default_rng(0)
    alfabeto = "ab"
    imagens, registros = [], []
    for i in range(80):
        texto = "".join(gerador.choice(list(alfabeto), size=int(gerador.integers(1, 4))))
        img = np.full((48, 16 * len(texto) + 8), 255, np.uint8)
        for k, ch in enumerate(texto):
            if ch == "a":
                img[12:36, 4 + 16 * k:12 + 16 * k] = 0
            else:
                img[20:28, 2 + 16 * k:14 + 16 * k] = 0
        imagens.append(img)
        registros.append({"texto": texto, "parte": "validacao" if i % 5 == 0 else "treino"})
    ln.gravar_conjunto(tmp_path / "reais", imagens, registros, {"alfabeto": alfabeto})
    reais = ln.ler_conjunto(tmp_path / "reais")
    # Uma thread: com a CPU ocupada (a suíte em paralelo), as do torch esperam umas pelas outras,
    # e o treino de 20 s passava do prazo do teste.
    antes = torch.get_num_threads()
    torch.set_num_threads(1)
    try:
        resumo = tl.treinar(reais, [], tmp_path / "saida", "cpu", epocas=16, lote=8,
                            repetir_reais=3, larguras=(8, 16, 32), aviso=lambda _m: None)
    finally:
        torch.set_num_threads(antes)
    assert resumo["melhor"]["cer"] < 0.5
    assert (tmp_path / "saida" / "melhor.pt").is_file()
    assert tl.cer(["ab", "a"], ["ab", "b"]) == pytest.approx(1 / 3)


# ----------------------------------------------------------------------
# A medida contra o Tesseract
# ----------------------------------------------------------------------

def test_a_medida_separa_as_linhas_com_figurina_e_as_classes():
    import medir_linhas as ml  # noqa: PLC0415

    verdades = ["the rook goes to e4", "12.♘f3 ♗e7"]
    lidos = ["the rock goes to e4", "12.f3 e7"]
    medida = ml.medir(lidos, verdades)
    assert medida["cer_sem_figurina"] == pytest.approx(1 / 19, abs=1e-5)
    assert medida["cer"] == pytest.approx(3 / 29, abs=1e-5)
    assert medida["linhas_sem_figurina"] == 1 and medida["linha_exata"] == 0
    assert medida["token_errado"]["prosa"]["erros"] == 1
    assert ml.wilson(0, 0) == [None, None] and ml.wilson(5, 100)[0] < 0.05 < ml.wilson(5, 100)[1]


def test_a_crnn_do_core_sem_batchnorm_continua_disponivel():
    pytest.importorskip("torch")
    import treinar_linhas as tl  # noqa: PLC0415

    com = tl.Crnn(5, (4, 8, 8))
    sem = tl.Crnn(5, (4, 8, 8), normalizada=False)
    assert any(type(m).__name__ == "BatchNorm2d" for m in com.modules())
    assert not any(type(m).__name__ == "BatchNorm2d" for m in sem.modules())
