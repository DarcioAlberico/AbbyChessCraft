"""KL-1 (SPEC-ocr-comite, §8.1): o marcador no lugar do glifo de xadrez, antes do leitor de linha,
e o alinhamento forçado do CTC, que acha as caixas nas linhas reais."""

from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "ferramentas" / "comite"))

import caixas_de_xadrez as cx  # noqa: E402
import linhas as ln  # noqa: E402

from abbychess.comite import ctc  # noqa: E402
from abbychess.comite import marcador as mc  # noqa: E402


def _linha(largura: int = 120) -> np.ndarray:
    imagem = np.full((48, largura), 240, np.uint8)
    imagem[14:38, 10:30] = 20      # o "glifo"
    imagem[20:38, 40:50] = 20      # a letra ao lado
    return imagem


def test_os_glifos_de_xadrez_sao_figurinas_e_sinais_fora_do_ascii():
    assert all(mc.de_xadrez(c) for c in "♔♚♘±∞□★✝")
    assert not any(mc.de_xadrez(c) for c in "Kab1!?+=-# ")
    assert not any(ord(c) < 128 for c in mc.GLIFOS_DE_XADREZ)
    assert mc.MARCADOR not in mc.GLIFOS_DE_XADREZ and len(mc.MARCADOR) == 1
    assert mc.posicoes_de_xadrez("12.♘f3 ♗e7 ±") == [3, 7, 11]
    assert mc.marcar_texto("12.♘f3 ♗e7", [3]) == "12." + mc.MARCADOR + "f3 ♗e7"


def test_marcar_so_mexe_na_caixa_e_desenha_o_mesmo_marcador():
    imagem = _linha()
    marcada = mc.marcar(imagem, [(10, 14, 30, 38)])
    assert marcada.dtype == np.uint8 and marcada.shape == imagem.shape
    assert (imagem == _linha()).all()                              # não muda a original
    mudou = np.argwhere(marcada != imagem)
    assert mudou[:, 1].min() >= 9 and mudou[:, 1].max() <= 30       # só a caixa (com 1 px de folga)
    assert (marcada[:, 40:50] == imagem[:, 40:50]).all()            # a letra ao lado fica
    # dois blocos na diagonal: tinta em cima à esquerda e embaixo à direita, papel nos outros
    bloco = marcada[16:36, 10:30] < 128
    assert bloco[:10, :10].all() and bloco[10:, 10:].all()
    assert not bloco[:10, 10:].any() and not bloco[10:, :10].any()
    # o desenho não depende do glifo embaixo (o tom da tinta vem da linha)
    outra = imagem.copy()
    outra[14:38, 10:30] = 240
    outra[20:30, 12:28] = 10
    assert ((mc.marcar(outra, [(10, 14, 30, 38)]) < 128) == (marcada < 128)).all()


def test_caixa_estreita_ganha_a_largura_minima_e_fica_na_imagem():
    imagem = _linha()
    marcada = mc.marcar(imagem, [(116, 0, 120, 6)])
    assert (marcada < 128).sum() > 0
    a, b, c, d = mc._desenho((116, 0, 120, 6), 48, 120)
    assert c - a >= 1 and b == 0 and d - b == round(mc.ALTURA_DO_MARCADOR * 48)
    assert mc._desenho((60, 10, 62, 30), 48, 120)[2] - mc._desenho((60, 10, 62, 30), 48, 120)[0] == 10
    assert (mc.marcar(imagem, []) == imagem).all()


def test_escalar_leva_as_caixas_para_a_altura_do_leitor():
    assert mc.escalar([(10, 20, 30, 50)], (96, 400), (48, 200)) == [(5, 10, 15, 25)]
    assert mc.escalar([(1, 1, 3, 3)], (3, 3), (2, 2)) == [(0, 0, 2, 2)]


def _melhor_caminho(logp: np.ndarray, rotulos) -> tuple:
    """Pela força: de todos os caminhos que escrevem `rotulos`, o mais provável."""
    melhor, caminho_dele = -np.inf, None
    for caminho in itertools.product(range(logp.shape[1]), repeat=len(logp)):
        colapsado = [c for k, c in enumerate(caminho) if c and (k == 0 or c != caminho[k - 1])]
        if colapsado == list(rotulos):
            valor = sum(logp[t, c] for t, c in enumerate(caminho))
            if valor > melhor:
                melhor, caminho_dele = valor, caminho
    return melhor, caminho_dele


@pytest.mark.parametrize("rotulos", [(1,), (1, 2), (1, 1), (2, 1, 2)])
def test_o_alinhamento_forcado_e_o_melhor_caminho(rotulos):
    gerador = np.random.default_rng(len(rotulos) * 7 + rotulos[0])
    for _ in range(5):
        logp = np.log(gerador.dirichlet(np.ones(3), size=6))
        _valor, caminho = _melhor_caminho(logp, rotulos)
        esperado, k, anterior = [], -1, 0
        for t, c in enumerate(caminho):
            if c and c != anterior:
                k += 1
                esperado.append([t, t])
            elif c:
                esperado[k][1] = t
            anterior = c
        assert ctc.alinhamento(logp, rotulos) == [tuple(e) for e in esperado]


def test_o_alinhamento_sem_caminho_possivel():
    logp = np.log(np.full((2, 3), 1 / 3))
    with pytest.raises(ValueError):
        ctc.alinhamento(logp, [1, 1])          # "aa" pede ao menos 3 passos
    assert ctc.alinhamento(logp, []) == []


# ----------------------------------------------------------------------
# As caixas nas linhas reais e o treino
# ----------------------------------------------------------------------

def _tres_glifos() -> np.ndarray:
    """`a♔b`: três manchas na faixa do meio, e a ponta de uma linha vizinha em cima do `♔`."""
    imagem = np.full((48, 90), 245, np.uint8)
    imagem[20:36, 5:15] = 10
    imagem[14:36, 35:55] = 10
    imagem[20:36, 75:85] = 10
    imagem[0:6, 38:50] = 10        # a ponta de cima: não toca a faixa do meio
    return imagem


def test_a_caixa_do_glifo_pelas_colunas_do_alinhamento():
    imagem = _tres_glifos()
    assert cx.caixas_da_linha(imagem, [10.0, 44.0, 80.0], "a♔b") == [[1, 35, 14, 55, 36]]
    assert cx.caixas_da_linha(imagem, [10.0, 44.0, 80.0], "abc") == []
    # o glifo de xadrez no fim da linha: até a borda direita
    assert cx.caixas_da_linha(imagem, [10.0, 44.0, 80.0], "ab♔")[0][1:] == [75, 20, 85, 36]


def _encostados(ponte):
    """Um glifo (10 a 30) e uma letra (34 a 50) ligados por uma ponte de `ponte` px de altura."""
    imagem = np.full((48, 80), 255, np.uint8)
    imagem[12:36, 10:30] = 0
    imagem[20:36, 34:50] = 0
    imagem[36 - ponte:36, 30:34] = 0
    return imagem


@pytest.mark.parametrize("colunas", [[20.0, 42.0], [16.0, 42.0], [20.0, 36.0]])
def test_o_glifo_encostado_na_letra_e_separado(colunas):
    (_k, x0, y0, x1, y1), = cx.caixas_da_linha(_encostados(2), colunas, "♗x")
    assert (x0, y0, y1) == (10, 12, 36) and 30 <= x1 <= 34


def test_a_letra_antes_do_glifo_tambem_e_separada():
    (_k, x0, _y0, x1, _y1), = cx.caixas_da_linha(_encostados(2)[:, ::-1].copy(), [38.0, 60.0], "x♗")
    assert x1 == 70 and 46 <= x0 <= 50


def test_nao_corta_a_peca_inteira():
    # a ligação grossa não é encosto: o desenho fica inteiro
    assert len(cx.componentes(_encostados(16), [(20.0, 42.0)])) == 1
    # a coluna do vizinho cai na borda da peça (o CTC adianta o pico): a caixa é a da peça
    imagem = np.full((48, 60), 255, np.uint8)
    imagem[12:36, 20:24] = imagem[12:36, 36:40] = imagem[34:36, 20:40] = 0
    assert cx.caixas_da_linha(imagem, [21.0, 32.0], ".♖") == [[1, 20, 12, 40, 36]]


def test_as_colunas_pelo_alinhamento_forcado():
    logp = np.log(np.full((12, 4), 0.01))
    for t, c in enumerate([1, 1, 0, 0, 2, 2, 0, 0, 0, 3, 3, 0]):
        logp[t, c] = 0.0
    assert cx.centros(logp, "abc", "abc") == [4.0, 20.0, 40.0]
    assert cx.centros(logp, "abz", "abc") is None


def test_o_pacote_traz_as_caixas_se_o_texto_e_o_mesmo(tmp_path):
    registros = [{"nome": "p_1", "texto": "1.♔e4", "parte": "treino"},
                 {"nome": "p_2", "texto": "♖a1", "parte": "treino"}]
    ln.gravar_conjunto(tmp_path, [np.zeros((48, 40), np.uint8)] * 2, registros, {"alfabeto": "x"})
    (tmp_path / "xadrez.json").write_text(json.dumps({
        "p_1": {"texto": "1.♔e4", "caixas": [[2, 1, 2, 3, 4]]},
        "p_2": {"texto": "♖a2", "caixas": [[0, 1, 2, 3, 4]]}}), encoding="utf-8")
    conjunto = ln.ler_conjunto(tmp_path)
    assert conjunto["linhas"][0]["xadrez"] == [[2, 1, 2, 3, 4]]
    assert "xadrez" not in conjunto["linhas"][1]          # a grade mudou o texto: sem caixa
    assert mc.MARCADOR in ln.alfabeto({"0": "a"}, ["b"])


def test_o_treino_marca_os_glifos_sorteados_na_imagem_e_no_texto(tmp_path):
    pytest.importorskip("torch")
    import treinar_linhas as tl  # noqa: PLC0415

    registros = [{"texto": "a♔b", "parte": "treino", "xadrez": [[1, 35, 14, 55, 36]]},
                 {"texto": "ab", "parte": "treino"}]
    ln.gravar_conjunto(tmp_path, [_tres_glifos(), _tres_glifos()], registros, {"alfabeto": "ab♔"})
    conjunto = ln.ler_conjunto(tmp_path)
    alfabeto = "ab♔" + mc.MARCADOR
    todos = tl.Linhas([conjunto], alfabeto, "treino", chance=1.0)
    nenhum = tl.Linhas([conjunto], alfabeto, "treino", chance=0.0)
    imagem, texto = todos.exemplo((0, 0))
    assert texto == "a" + mc.MARCADOR + "b"
    assert (imagem == mc.marcar(_tres_glifos(), [(35, 14, 55, 36)])).all()
    assert nenhum.exemplo((0, 0))[1] == "a♔b" and (nenhum.exemplo((0, 0))[0] == _tres_glifos()).all()
    assert todos.exemplo((0, 1))[1] == "ab"
    *_tensores, textos = tl.montar_lote(todos, [(0, 0), (0, 1)])
    assert textos == ["a" + mc.MARCADOR + "b", "ab"]
    assert _tensores[3].tolist() == [3, 2]
    metade = tl.Linhas([conjunto], alfabeto, "treino", chance=0.5, semente=1)
    vezes = sum(metade.exemplo((0, 0))[1] != "a♔b" for _ in range(400))
    assert 150 < vezes < 250


def test_a_medida_marca_a_verdade_corrigida_pela_ordem_dos_glifos():
    pytest.importorskip("torch")
    import medir_combinacoes as mcb  # noqa: PLC0415
    import cv2  # noqa: PLC0415

    imagem = _tres_glifos()
    original = cv2.imencode(".png", np.repeat(np.repeat(imagem, 2, 0), 2, 1))[1].tobytes()
    registro = {"texto": "a♔b", "xadrez": [[1, 35, 14, 55, 36]]}
    marcada, verdade, png = mcb.marcada(imagem, "aa♔b", registro, original)     # a verdade corrigida
    assert verdade == "aa" + mc.MARCADOR + "b"
    assert (marcada == mc.marcar(imagem, [(35, 14, 55, 36)])).all()
    bruta = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
    assert bruta.shape == (96, 180) and (bruta[28:72, 70:110] != np.repeat(np.repeat(imagem, 2, 0), 2, 1)[28:72, 70:110]).any()
    # a correção trocou o glifo de xadrez: sem marcador
    assert mcb.marcada(imagem, "a♖b", registro, original)[1] == "a♖b"
    assert mcb.fora_do_xadrez("1.♔e4 " + mc.MARCADOR + "f3") == "1.e4 f3"
