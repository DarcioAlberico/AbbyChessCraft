"""A palavra itálica lida pela linha e encaixada nos boxes (I2 a I4 do `plans/plano-italico.md`).

O leitor de linha é falso: dá as letras e os lugares que o teste diz, e a página é desenhada com
barras de tinta. O modelo de verdade só entra em `test_o_modelo_de_verdade`, se instalado."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from abbychess import efeitos as ef
from abbychess import italico_pela_linha as il
from abbychess import leitor_de_linha as ll
from abbychess import pagina as pg
from abbychess import procedencia
from abbychess import servidor_de_leitura as sl
from abbychess.leitor import FONTE_LINHA, FONTE_LIVRO, FONTE_MANUAL, LeitorDoLivro
from abbychess.letra_pela_palavra import dicionario_do_texto
from core.box_model import BoxEntry

LARGURA, PASSO = 20, 24          # do box, e de um box ao outro na mesma palavra


def _modelo_da_maquina():
    """O modelo instalado na máquina: o `conftest` isola a pasta de dados da suíte."""
    pasta = Path(os.environ.get("LOCALAPPDATA", "")) / "AbbyChessCraft" / "modelos"
    leitor = ll.carregar(pasta / ll.NOME_DO_MODELO)
    if leitor is None:
        pytest.skip(f"falta {ll.falta(pasta / ll.NOME_DO_MODELO)}")
    return leitor


def _linha(*palavras, y=100):
    """Os boxes de uma linha: cada palavra é uma lista de leituras ("" é o não lido)."""
    boxes, x = [], 100
    for palavra in palavras:
        for char in palavra:
            boxes.append(BoxEntry(char, x, y, x + LARGURA, y + 30, 0.9, "neural"))
            x += PASSO
        x += 20
    return boxes


def _imagem(boxes):
    imagem = Image.new("L", (1200, 400), 255)
    desenho = ImageDraw.Draw(imagem)
    for b in boxes:
        desenho.rectangle((b.x1 + 2, b.y1, b.x2 - 3, b.y2 - 1), fill=0)
    return imagem


def _letras(texto, xs, confianca=1.0):
    """As letras de `texto` nos centros `xs`; os espaços ficam entre as vizinhas."""
    saida, xs = [], iter(xs)
    ultimo = 0.0
    for char in texto:
        ultimo = ultimo + 1 if char == " " else next(xs)
        saida.append(ll.Letra(char, confianca, ultimo))
    return saida


def _encaixar(boxes, texto, xs=None, *, italicos=None, conhece=lambda _p: True, fora=(),
              confianca=1.0):
    """Encaixa `texto` (os centros são os dos boxes, se não vierem) e devolve o resultado."""
    imagem = _imagem(boxes)
    xs = [(b.x1 + b.x2) / 2 for b in boxes] if xs is None else xs
    italicos = [True] * len(boxes) if italicos is None else italicos
    negritos = list(range(len(boxes)))
    # A tira começa em x1 - margem: o leitor falso devolve o lugar na tira.
    comeco = min(b.x1 for b in boxes) - round(il.MARGEM * LARGURA)

    def ler(_tira):
        return [ll.Letra(letra.char, letra.confianca, letra.x - comeco, letra.outros)
                for letra in _letras(texto, xs, confianca)]

    resultado = il.encaixar(imagem, boxes, italicos, [negritos], ler, lambda _l: conhece, fora)
    assert len(italicos) == len(negritos) == len(boxes)
    return resultado


def _texto(boxes):
    return "".join(b.char or "□" for b in boxes)


# ------------------------------------------------------------------ um para um

def test_a_palavra_mal_lida_leva_o_texto_da_linha():
    boxes = _linha(["/", "", "f", "7"])
    resultado = _encaixar(boxes, "peão")
    assert _texto(boxes) == "peão"
    assert {b.source for b in boxes} == {FONTE_LINHA}
    assert (resultado.trocadas, resultado.duvidosas) == (1, 0)


def test_a_palavra_reta_o_lance_e_o_numero_ficam():
    boxes = _linha(["o", "u"], ["N", "f", "3"], ["1", "9"], ["d", "", "f"])
    antes = [b.as_state() for b in boxes]
    _encaixar(boxes, "ou Nf3 19 das", italicos=[None] * 2 + [True] * 8)
    assert [b.as_state() for b in boxes[:7]] == antes[:7]
    assert _texto(boxes[7:]) == "das"


def test_o_que_a_linha_le_como_lance_ou_algarismo_nao_entra():
    boxes = _linha(["", "f"], ["", ""])
    antes = [b.as_state() for b in boxes]
    _encaixar(boxes, "e4 19")
    assert [b.as_state() for b in boxes] == antes


@pytest.mark.parametrize("fonte", [FONTE_MANUAL, "nativa"])
def test_a_palavra_com_box_do_usuario_ou_do_pdf_fica(fonte):
    boxes = _linha(["a", "x"], ["", ""])
    boxes[1].source = fonte
    _encaixar(boxes, "as os")
    assert _texto(boxes) == "axos"


def test_a_palavra_com_box_mantido_fica():
    boxes = _linha(["a", "x"])
    _encaixar(boxes, "as", fora={id(boxes[0])})
    assert _texto(boxes) == "ax"


def test_a_aspa_que_o_programa_leu_curva_fica_curva():
    boxes = _linha(["“", "a", "s", "”"])
    _encaixar(boxes, '"os"')
    assert _texto(boxes) == "“os”"


# ------------------------------------------------------------------ cortar e juntar

def test_o_box_com_duas_letras_e_cortado_entre_elas():
    boxes = _linha(["d", "", "s"])
    boxes[1].x2 += PASSO                                  # duas letras num box só
    for b in boxes[2:]:
        b.x1, b.x2 = b.x1 + PASSO, b.x2 + PASSO
    imagem = _imagem(boxes)
    ImageDraw.Draw(imagem).rectangle((146, 100, 147, 130), fill=255)
    italicos = [True] * 3
    centros = [110, 134, 158, 182]
    il.encaixar(imagem, boxes, italicos, [],
                lambda _t: [ll.Letra(c, 1.0, x - 90) for c, x in zip("doas", centros)],
                lambda _l: lambda _p: True)
    assert _texto(boxes) == "doas" and len(italicos) == 4
    assert boxes[1].x2 <= boxes[2].x1 + 1 and boxes[1].x2 - boxes[1].x1 > 5


def test_a_ligadura_fica_num_box_so():
    boxes = _linha(["", "m"])
    boxes[0].x2 = boxes[0].x1 + 22
    _encaixar(boxes, "fim", [105, 118, 134])
    assert [b.char for b in boxes] == ["fi", "m"]


def test_a_letra_partida_em_dois_boxes_vira_um():
    boxes = _linha(["a", "", "", "s"])
    boxes[2].x1, boxes[2].x2 = boxes[1].x2 + 1, boxes[1].x2 + 11   # os dois pedaços do "m"
    boxes[3].x1, boxes[3].x2 = boxes[2].x2 + 4, boxes[2].x2 + 24
    fim = boxes[2].x2
    _encaixar(boxes, "ams", [110, 139, boxes[3].x1 + 10])
    assert _texto(boxes) == "ams"
    assert (boxes[1].x1, boxes[1].x2) == (124, fim)


def test_a_ponta_solta_do_f_vai_com_ele():
    """A ponta do "f", no alto, começa depois da letra seguinte: pela inclinação, é do "f"."""
    boxes = _linha(["", ""])
    ponta = BoxEntry(".", 125, 94, 131, 99, 0.9, "neural")
    boxes.append(ponta)
    _encaixar(boxes, "fa", [112, 136])
    assert _texto(boxes) == "fa" and boxes[0].y1 == 94


@pytest.mark.parametrize("vizinho", [0, 2])
def test_a_letra_sem_box_sai_do_vao_ao_lado(vizinho):
    """A segmentação perdeu o segundo box: a tinta dele está lá, entre os dois vizinhos."""
    boxes = _linha(["", "", ""])
    imagem = _imagem(boxes)
    perdido = boxes.pop(1)
    # a letra fica mais perto de um dos vizinhos, e é ele que a busca
    centros = [110, 134 + (vizinho - 1) * 3, 158]
    il.encaixar(imagem, boxes, [True, True], [],
                lambda _t: _letras("aim", [c - 90 for c in centros]), lambda _l: lambda _p: True)
    assert _texto(boxes) == "aim"
    assert perdido.x1 - 4 <= boxes[1].x1 and boxes[1].x2 <= perdido.x2 + 4
    assert boxes[1].x2 - boxes[1].x1 > 10


def test_a_palavra_com_sobra_fica_e_a_vizinha_muda():
    boxes = _linha(["", "", "", "", ""], ["", ""])
    _encaixar(boxes, "ab os", [110, 134, *((b.x1 + b.x2) / 2 for b in boxes[5:])])
    assert _texto(boxes) == "□□□□□os"


def test_a_ordem_das_outras_listas_acompanha_os_boxes():
    boxes = _linha(["x"], ["", ""])
    italicos, negritos = [None, True, True], [True, False, None]
    centros = [110, 154, 178]
    il.encaixar(_imagem(boxes), boxes, italicos, [negritos],
                lambda _t: _letras("x os", [c - 90 for c in centros]), lambda _l: lambda _p: True)
    assert _texto(boxes) == "xos"
    assert (italicos, negritos) == ([None, True, True], [True, False, None])


# ------------------------------------------------------------------ os espaços

def test_o_espaco_que_so_a_linha_viu_vira_marca():
    boxes = _linha(["d", "e", "o", "s"])
    resultado = _encaixar(boxes, "de os")
    assert [id(b) for b in resultado.espacos] == [id(boxes[2])]


def test_a_linha_sem_o_espaco_nao_prende_a_palavra_ao_lance():
    boxes = _linha(["", ""], ["f", "4"])
    _encaixar(boxes, "def4", italicos=[True, True, None, None])
    assert _texto(boxes) == "def4" and boxes[2].source == "neural"


# ------------------------------------------------------------------ a revisão (I4)

def test_a_palavra_desconhecida_muda_com_uma_letra_na_revisao():
    boxes = _linha(["", "", "", ""])
    resultado = _encaixar(boxes, "Suba", conhece=lambda _p: False)
    assert _texto(boxes) == "Suba" and resultado.duvidosas == 1
    assert [b.confidence for b in boxes].count(il.CONFIANCA_DUVIDOSA) == 1


def test_a_letra_de_pouca_confianca_vai_para_a_revisao():
    boxes = _linha(["", ""])
    _encaixar(boxes, "os", confianca=0.5)
    assert all(b.confidence == il.CONFIANCA_DUVIDOSA for b in boxes)


def test_sem_dicionario_do_idioma_so_a_confianca_decide():
    certa, incerta = _linha(["", ""]), _linha(["", ""])
    _encaixar(certa, "su", conhece=lambda _p: None)
    _encaixar(incerta, "su", conhece=lambda _p: None, confianca=0.8)
    assert all(b.confidence == 1.0 for b in certa)
    assert all(b.confidence == il.CONFIANCA_DUVIDOSA for b in incerta)


def test_o_padrao_ensinado_que_discorda_cede_e_a_letra_vai_para_a_revisao():
    boxes = _linha(["o", "e"])
    for b in boxes:
        b.source = FONTE_LIVRO
    _encaixar(boxes, "os")
    assert _texto(boxes) == "os"
    assert [(b.source, b.confidence) for b in boxes] == [
        (FONTE_LIVRO, 0.9), (FONTE_LINHA, il.CONFIANCA_DUVIDOSA)]


def test_a_letra_que_o_livro_confirma_continua_dele_com_a_amostra():
    """Mesmo sendo a mais fraca de uma palavra desconhecida: a marca vai para outra letra."""
    boxes = _linha(["S", ""])
    boxes[0].source = FONTE_LIVRO
    do_livro = boxes[0]
    procedencia.registrar(do_livro, "amostra.png")
    _encaixar(boxes, "Su", conhece=lambda _p: False)
    assert boxes[0] is do_livro and procedencia.amostra_de(boxes[0]) == "amostra.png"
    assert (boxes[0].source, boxes[0].confidence) == (FONTE_LIVRO, 0.9)
    assert boxes[1].confidence == il.CONFIANCA_DUVIDOSA


@pytest.mark.parametrize("lido, da_linha", [("exd", "end"), ("ezd", "exd")])
def test_a_captura_de_peao_sem_a_fileira_fica(lido, da_linha):
    boxes = _linha(list(lido))
    _encaixar(boxes, da_linha)
    assert _texto(boxes) == lido


def test_a_gemea_que_faz_a_palavra_conhecida_troca_e_o_nome_proprio_fica():
    def pedaco(texto, **outros):
        return [ll.Letra(c, 1.0, k, tuple(outros.get(c, ""))) for k, c in enumerate(texto)]

    def corrigido(p, *palavras):
        return "".join(x.char for x in il._pelo_dicionario(p, lambda t: t in palavras))

    assert corrigido(pedaco("conbecida", b="h"), "conhecida") == "conhecida"
    assert corrigido(pedaco("proibe", i="í"), "proíbe") == "proíbe"
    assert corrigido(pedaco("Nimzovitsch", v="w"), "Nimzowitsch") == "Nimzovitsch"


# ------------------------------------------------------------------ o leitor de linha

def test_o_ctc_junta_os_repetidos_e_da_o_lugar():
    passos = np.full((6, 4), 0.01)
    for t, k in enumerate((1, 1, 0, 1, 2, 0)):
        passos[t, k] = 0.9 if t else 0.6
    letras = ll.decodificar(passos, ["", "a", "b", " "], 10)
    assert [x.char for x in letras] == ["a", "a", "b"]
    assert [x.x for x in letras] == [5.0, 30.0, 40.0]
    assert letras[0].confianca == 0.9


def test_a_tira_curta_e_preenchida_e_a_longa_tem_teto():
    entrada, largura = ll.preparar(np.full((24, 50), 255, np.uint8))
    assert entrada.shape == (1, 3, 48, 320) and largura == 100
    assert entrada[0, 0, 0, 0] == 1.0 and entrada[0, 0, 0, 200] == 0.0
    assert ll.preparar(np.zeros((10, 5000), np.uint8))[0].shape[3] == ll.LARGURA_MAXIMA


def test_sem_o_modelo_nao_ha_leitor_e_a_falta_e_dita(tmp_path):
    assert ll.carregar(tmp_path) is None
    assert "onnxruntime" in ll.falta(tmp_path) or "inference.onnx" in ll.falta(tmp_path)


def test_o_modelo_estragado_nao_derruba_a_leitura(tmp_path):
    pytest.importorskip("onnxruntime")
    (tmp_path / ll.ARQUIVO_DO_MODELO).write_bytes(b"nada")
    (tmp_path / ll.ARQUIVO_DO_ALFABETO).write_text("PostProcess: {character_dict: [a]}")
    assert ll.falta(tmp_path) == "" and ll.carregar(tmp_path) is None


def test_o_modelo_de_verdade():
    leitor = _modelo_da_maquina()
    imagem = Image.new("L", (900, 80), 255)
    ImageDraw.Draw(imagem).text((20, 12), "the long diagonal", fill=0,
                                font=ImageFont.truetype("timesi.ttf", 46))
    letras = leitor.ler(np.asarray(imagem))
    assert "".join(x.char for x in letras) == "the long diagonal"
    assert [x.x for x in letras] == sorted(x.x for x in letras)


# ------------------------------------------------------------------ no programa

def test_o_dicionario_sai_das_linhas_ou_da_pagina():
    ingles = ["the king and the rook of the player with the bishop that was in this game"]
    conhece = dicionario_do_texto(ingles)
    assert conhece("rook") is True and conhece("xqzw") is False
    assert dicionario_do_texto(["xx"])("rook") is None


def test_a_releitura_e_a_propagacao_nao_mexem_na_letra_da_linha(tmp_path):
    leitor = LeitorDoLivro(tmp_path / "padroes")
    boxes = _linha(["a", "a"])
    imagem = _imagem(boxes)
    leitor.ensinar(pg.recorte(imagem, boxes[0]), "x")
    boxes[0].source, boxes[0].confidence = FONTE_LINHA, 0.3
    pg.ler_boxes(imagem, boxes, leitor)
    assert _texto(boxes) == "ax"
    pg.propagar_padroes(imagem, boxes, leitor, pendentes=[True, True])
    assert boxes[0].char == "a" and boxes[0].source == FONTE_LINHA


def test_a_leitura_da_pagina_passa_pela_linha(tmp_path, monkeypatch):
    """`ler_pagina` com um leitor de linha: a palavra muda, e as listas ficam do tamanho certo.
    Sem ele, a página sai como antes."""
    fonte = ImageFont.truetype("timesi.ttf", 60)
    imagem = Image.new("L", (1200, 1600), 255)
    for k in range(3):
        ImageDraw.Draw(imagem).text((100, 200 + 120 * k), "uma linha simples", fill=0, font=fonte)
    leitor = LeitorDoLivro(tmp_path / "padroes")
    sem = sl.ler_pagina(imagem, [], [], leitor)
    assert not any(b.source == FONTE_LINHA for b in sem.boxes)

    leitor.linha = _modelo_da_maquina()
    com = sl.ler_pagina(imagem, [], [], leitor)
    assert _texto(sorted(com.boxes, key=lambda b: (round(b.y2 / 120), b.x1))).count("simples") == 3
    assert len(com.italicos) == len(com.negritos) == len(com.amostras) == len(com.boxes)


def test_a_falha_do_modelo_nao_derruba_a_pagina(caplog):
    class Quebrado:
        def ler(self, _tira):
            raise MemoryError("acabou")

    boxes = _linha(["", ""])
    leitor = SimpleNamespace(linha=Quebrado())
    medidos = SimpleNamespace(italicos=[True, True], negritos=[None, None])
    with caplog.at_level("WARNING"):
        encaixe = sl._ler_o_italico(_imagem(boxes), boxes, medidos, leitor, [])
    assert encaixe.trocadas == 0 and _texto(boxes) == "□□" and "falhou" in caplog.text


def test_a_falta_do_modelo_vai_a_avisos():
    from abbychess.app.dialogos import _faltas_dos_pesos

    com_tudo = {"rede": True, "base": 1, "falta_da_linha": ""}
    assert _faltas_dos_pesos(com_tudo) == []
    [aviso] = _faltas_dos_pesos({**com_tudo, "falta_da_linha": "o pacote onnxruntime"})
    assert "onnxruntime" in aviso and "instalar_modelos.py" in aviso


def test_as_palavras_da_medida_sao_as_do_texto():
    """O fim de uma linha não se cola ao começo da outra (o "8...exd5?A" do Aagaard)."""
    boxes = _linha(["a", "b"]) + _linha(["c", "d"], y=160)
    assert ef._palavras_com_os_nao_lidos(boxes) == [[0, 1], [2, 3]]


def test_a_palavra_de_diagonais_segue_as_vizinhas():
    assert ef._de_diagonais([BoxEntry(c, 0, 0, 1, 1) for c in "way"])
    assert not ef._de_diagonais([BoxEntry(c, 0, 0, 1, 1) for c in "was"])
    assert not ef._de_diagonais([BoxEntry(c, 0, 0, 1, 1) for c in "wavy"])
