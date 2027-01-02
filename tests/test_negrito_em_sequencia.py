"""O negrito decidido na ordem de leitura, o que pesa nele, e o número em itálico (§9.2); e a régua
da rotina (`ferramentas/gabarito_de_efeitos.py`)."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest
from core.box_model import BoxEntry
from PIL import Image, ImageDraw

from abbychess import efeitos as ef
from abbychess import regua_do_negrito as rn

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ferramentas"))

REDONDO, MEIO, GROSSO = 0.104, 0.118, 0.14           # o normal do livro é 1,04 × 0,10
LIVRO = {c: [1000, 0.10, 0.104] for c in "abcdefghx0123456789♘thergam!?()"}


def _negritos(palavras, italicos=None, fonte="manual"):
    """O negrito de cada palavra de `[(texto, medida), ...]`, com a régua do livro. A medida
    pode ser uma lista, uma por glifo."""
    boxes, medidas, indices = [], [], []
    for texto, medida in palavras:
        da_palavra = medida if isinstance(medida, list) else [medida] * len(texto)
        indices.append(list(range(len(boxes), len(boxes) + len(texto))))
        for char, m in zip(texto, da_palavra):
            x = 12 * len(boxes)
            boxes.append(BoxEntry(char, x, 0, x + 10, 20, 1.0, fonte))
            medidas.append(m)
    regua = rn.regua_da_pagina([b.char for b in boxes], medidas)
    saida = ef.decidir_negritos(boxes, indices, medidas, regua, LIVRO, italicos or ())
    return [saida[palavra[0]] for palavra in indices]


def test_a_figurina_nao_dilui_o_lance_em_negrito():
    """O desenho da figurina é o mesmo nos dois pesos: o "f6" diz o do lance."""
    # A mediana com a figurina dentro (0,112) ficaria no peso redondo.
    assert _negritos([("♘f6", [REDONDO, 0.112, GROSSO]), ("the", REDONDO)]) == [True, False]
    assert _negritos([("♘f6", [GROSSO, REDONDO, REDONDO]), ("the", REDONDO)]) == [False, False]


def test_o_algarismo_sozinho_acompanha_a_linha():
    linha = [("c4", GROSSO), ("2", GROSSO), ("g3", GROSSO), ("7", MEIO), ("d4", GROSSO)]
    assert _negritos(linha) == [True] * 5


def test_o_glifo_sozinho_nao_muda_a_linha():
    linha = [("the", REDONDO), ("a", GROSSO), ("game", REDONDO)]
    assert _negritos(linha) == [False] * 3
    # Nem muitos seguidos: as coordenadas do diagrama, numa fonte mais grossa.
    fila = [("the", REDONDO)] + [(c, GROSSO) for c in "abc"] + [("game", REDONDO)]
    assert _negritos(fila) == [False] * 5


def test_a_palavra_no_meio_do_caminho_segue_as_vizinhas():
    assert _negritos([("c4", GROSSO), ("g3", MEIO), ("d4", GROSSO)]) == [True] * 3
    assert _negritos([("the", REDONDO), ("g3", MEIO), ("game", REDONDO)]) == [False] * 3


def test_a_palavra_grossa_entre_redondas_continua_em_negrito():
    assert _negritos([("the", REDONDO), ("game", GROSSO), ("here", REDONDO)]) == [
        False, True, False]


def test_o_redondo_no_meio_do_negrito_continua_redondo():
    assert _negritos([("c4", GROSSO), ("the", REDONDO), ("d4", GROSSO)]) == [True, False, True]


def test_a_leitura_sem_confianca_da_rede_nao_diz_o_peso():
    """A espessura se compara com a do mesmo caractere: com o caractere errado, não vale."""
    def decidir(fonte, confianca):
        boxes = [BoxEntry(c, 12 * i, 0, 12 * i + 10, 20, confianca, fonte)
                 for i, c in enumerate("dfthe")]
        medidas = [GROSSO, GROSSO, REDONDO, REDONDO, REDONDO]
        for b in boxes[2:]:
            b.confidence = 1.0
        return ef.decidir_negritos(boxes, [[0, 1], [2, 3, 4]], medidas,
                                   rn.regua_da_pagina("dfthe", medidas), LIVRO)[0]

    assert decidir("neural", 0.3) is False and decidir("neural", 0.99) is True
    # A confiança do padrão do livro é outra escala: 0,3 é leitura boa.
    assert decidir("livro", 0.3) is True


def test_as_coordenadas_do_diagrama_ficam_fora_da_sequencia():
    assert ef.palavras_do_negrito([[[0], [1], [2]], [[3, 4], [5]], [[6]]]) == [[3, 4], [5]]


def test_sem_voto_nenhum_nao_ha_medida():
    assert ef._negritos_em_sequencia([None, None]) == [None, None]
    assert ef._negritos_em_sequencia([]) == []


def test_o_italico_se_mede_contra_o_normal_dele():
    """O itálico é mais fino que o redondo: o negrito itálico mede como redondo."""
    fino, medio = 0.094, 0.110
    palavras = [("the", fino), ("game", fino), ("here", REDONDO), ("(38)", medio)]
    italicos = [True] * 7 + [False] * 4 + [True] * 4
    assert _negritos(palavras, italicos) == [False, False, False, True]
    assert _negritos(palavras) == [False] * 4


def _prosa(n: int, vezes: float) -> list:
    return [("the", REDONDO * vezes)] * n


def test_a_tinta_da_pagina_acerta_o_normal():
    """Na página mais carregada, a palavra a 1,16 do normal do livro é a prosa dela."""
    def no_meio(n, vezes):
        return _negritos(_prosa(n, vezes) + [("game", REDONDO * 1.16)] + _prosa(n, vezes))[n]

    assert no_meio(12, 1.06) is False
    assert no_meio(12, 1.0) is True
    assert no_meio(5, 1.06) is True                      # prosa de menos não diz a tinta


def test_a_pagina_toda_em_negrito_nao_vira_o_normal():
    assert _negritos(_prosa(30, 1.25)) == [True] * 30


def test_as_italicas_e_os_lances_nao_dizem_a_tinta():
    linha = _prosa(12, 1.0) + [("game", REDONDO * 1.16)] + _prosa(12, 1.0)
    lances = [("cxd4", GROSSO)] * 40
    assert _negritos(linha + lances)[12] is True
    finas = [("the", REDONDO * 0.9)] * 40
    italicos = [False] * (12 * 3 + 4 + 12 * 3) + [True] * 120
    assert _negritos([("game" if t == "game" else t, REDONDO * 1.1 if t == "game" else m)
                      for t, m in linha] + finas, italicos)[12] is False


def test_o_normal_do_italico_tem_piso_teto_e_minimo():
    assert ef._normal_do_italico([0.5, 0.5], 1.0) == ef.PISO_DO_ITALICO
    assert ef._normal_do_italico([1.3, 1.3], 1.0) == 1.0
    assert ef._normal_do_italico([0.92], 1.0) == 1.0
    assert ef._normal_do_italico([0.92, 0.94], 1.0) == pytest.approx(0.93)


def test_o_voto_tem_teto_e_a_prosa_italica_pende_a_metade():
    assert ef._voto_do_negrito(9.0, 1.0, 5) == ef.TETO_DO_VOTO
    assert ef._voto_do_negrito(1.15, 1.0, 5) == pytest.approx(2.0)
    assert ef._voto_do_negrito(1.15, 1.0, 5, prosa_italica=True) == pytest.approx(1.0)
    assert ef._voto_do_negrito(1.07, 1.0, 5, prosa_italica=True) == pytest.approx(-2.0)
    assert ef._voto_do_negrito(1.07, 1.0, 1) == pytest.approx(-1.0)
    assert ef._voto_do_negrito(1.15, 0.0, 5) is None


def test_o_que_diz_o_peso():
    def diz(char, fonte="manual", confianca=1.0):
        return ef._diz_o_peso(BoxEntry(char, 0, 0, 10, 20, confianca, fonte))

    assert all(diz(c) for c in "a7!?+#()")
    assert not any(diz(c) for c in ("♘", ".", "-", ",", "", "c3"))
    assert not diz("a", "learner", 0.3) and not diz("a", "neural", 0.3)


# ----------------------------------------------------------------------
# As ligações em `medir_efeitos`
# ----------------------------------------------------------------------

def _medidos_na_pagina(monkeypatch, linhas, italicos=None):
    """O negrito de cada palavra de `linhas` (`[[(texto, medida), ...], ...]`) por
    `medir_efeitos`, com a espessura dada e, se vier, o itálico de cada palavra."""
    boxes, medidas, primeiros, inclinados = [], [], [], []
    for n, linha in enumerate(linhas):
        x = 10
        for texto, medida in linha:
            primeiros.append(len(boxes))
            for char in texto:
                boxes.append(BoxEntry(char, x, 10 + 60 * n, x + 18, 40 + 60 * n, 1.0, "manual"))
                medidas.append(medida)
                inclinados.append(bool(italicos and italicos[len(primeiros) - 1]))
                x += 20
            x += 24
    monkeypatch.setattr(ef, "espessuras_da_pagina", lambda *_: medidas)
    monkeypatch.setattr(ef, "_italicos", lambda *_: inclinados)
    imagem = Image.new("L", (1200, 60 * len(linhas) + 40), 255)
    saida = ef.medir_efeitos(imagem, boxes, LIVRO).negritos
    return [saida[i] for i in primeiros]


def test_medir_efeitos_deixa_as_coordenadas_do_diagrama_de_fora(monkeypatch):
    linhas = [[("the", REDONDO), ("game", REDONDO)], [(c, GROSSO) for c in "abcdefgh"],
              [("there", REDONDO), ("game", REDONDO)]]
    assert _medidos_na_pagina(monkeypatch, linhas) == [False] * 2 + [None] * 8 + [False] * 2


def test_medir_efeitos_passa_o_italico_ao_negrito(monkeypatch):
    linhas = [[("the", 0.094), ("game", 0.094), ("here", REDONDO), ("38", 0.110)]]
    assert _medidos_na_pagina(monkeypatch, linhas, [True, True, False, True])[-1] is True
    assert _medidos_na_pagina(monkeypatch, linhas)[-1] is False


# ----------------------------------------------------------------------
# O número em itálico
# ----------------------------------------------------------------------

def _pagina(textos, graus: float):
    """Uma página com hastes em pé ("1") ou inclinadas, um box por algarismo."""
    imagem = Image.new("L", (900, 90 * len(textos) + 60), 255)
    pincel, boxes = ImageDraw.Draw(imagem), []
    for linha, texto in enumerate(textos):
        for i, char in enumerate(texto):
            x, y = 60 + 22 * i, 40 + 90 * linha
            desvio = 40 * np.tan(np.radians(graus))
            pincel.line((x, y + 40, x + desvio, y), fill=0, width=6)
            boxes.append(BoxEntry(char, x - 4, y, int(x + desvio) + 5, y + 41, 1.0, "manual"))
    return np.asarray(imagem), boxes


@pytest.mark.parametrize("graus, esperado", [(14.0, True), (0.0, False)])
def test_o_numero_se_decide_pela_inclinacao(graus, esperado):
    pagina, boxes = _pagina(["131"], graus)
    assert ef._numero_italico(pagina, boxes, 0.0, 14.0) is esperado


def test_medir_efeitos_decide_o_numero():
    for graus, esperado in ((14.0, True), (0.0, False)):
        pagina, boxes = _pagina(["131", "1213"], graus)
        assert ef.medir_efeitos(Image.fromarray(pagina), boxes).italicos == [esperado] * 7


def test_o_lance_com_sinal_nao_e_numero():
    pagina, boxes = _pagina(["1=1"], 14.0)
    assert ef._numeros_sozinhos(pagina, boxes, [[0, 1, 2]], 0.0, 14.0) == {}


def test_o_girado_e_o_negativo_nao_medem_o_numero():
    pagina, boxes = _pagina(["131"], 14.0)
    for b in boxes:
        b.angulo = 90
    assert ef._numero_italico(pagina, boxes, 0.0, 14.0) is None


def test_os_parenteses_tambem_medem_o_numero():
    pagina, boxes = _pagina(["(1)"], 14.0)
    assert ef._numero_italico(pagina, boxes, 0.0, 14.0) is True


def test_o_sete_nao_vota_no_italico():
    """A haste do 7 pende também no redondo."""
    pagina, boxes = _pagina(["77"], 14.0)
    assert ef._numero_italico(pagina, boxes, 0.0, 14.0) is None


def test_um_algarismo_inclinado_sozinho_segue_as_vizinhas():
    pagina, boxes = _pagina(["1"], 14.0)
    assert ef._numero_italico(pagina, boxes, 0.0, 14.0) is None


# ----------------------------------------------------------------------
# A régua da rotina
# ----------------------------------------------------------------------

def test_o_gab_diz_linha_palavra_e_efeito():
    import gabarito_de_efeitos as ge

    assert ge.ler_gab("L0: N 0-2\n\nL7: NI 0; I 2,4; ? 5\n") == {
        (0, 0): "N", (0, 1): "N", (0, 2): "N", (7, 0): "NI", (7, 2): "I", (7, 4): "I",
        (7, 5): "?"}
    with pytest.raises(ValueError):
        ge.ler_gab("L0: B 1")


def test_a_comparacao_acusa_o_que_piorou():
    import gabarito_de_efeitos as ge

    def conta(achados, falsos):
        return {"com": 10, "achados": achados, "falsos": falsos, "sem": 90}

    antes = {"suba/validacao": {"negrito": conta(8, 1)}, "ulf/ruim": {"negrito": conta(5, 0)}}
    assert ge.pioras(antes, {"suba/validacao": {"negrito": conta(9, 1)},
                             "ulf/ruim": {"negrito": conta(5, 0)}}) == []
    queixas = ge.pioras(antes, {"suba/validacao": {"negrito": conta(7, 2)}})
    assert len(queixas) == 3 and queixas[-1].startswith("SUMIU ulf/ruim")
