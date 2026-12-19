r"""KL-1 (SPEC-ocr-comite): os recortes reais colados nas linhas sintéticas."""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas" / "comite"))

import glifos_colados as gc  # noqa: E402
import sintetico_de_linhas as sl  # noqa: E402

pytestmark = pytest.mark.skipif(not (sl.FONTES / "times.ttf").exists(), reason="sem as fontes do Windows")


def mancha(altura=30, largura=26, valor=255):
    return np.full((altura, largura), valor, np.uint8)


def banco(grupos=(3,), valor=255):
    return gc.Banco({c: {g: [mancha(valor=valor)] * 6 for g in grupos} for c in gc.PECAS})


def test_a_mascara_e_justa_e_vai_do_papel_a_tinta():
    recorte = np.full((40, 40), 230, np.uint8)
    recorte[5:35, 8:30] = 40
    mascara = gc.mascara_de_tinta(recorte)
    assert mascara.shape == (30, 22)
    assert mascara.min() == 255
    assert gc.mascara_de_tinta(np.full((40, 40), 200, np.uint8)) is None
    pequeno = np.full((40, 40), 230, np.uint8)
    pequeno[5:12, 5:30] = 40
    pequeno[5:12, 5:13] = 230
    assert gc.mascara_de_tinta(pequeno[4:13, 12:20]) is None


def test_o_corte_errado_sai_pela_proporcao():
    boas = gc.proporcionais({1: [mancha()] * 5 + [mancha(20, 34)], 2: [mancha(20, 34)]})
    assert list(boas) == [1]
    assert len(boas[1]) == 5


def test_o_estilo_precisa_de_pecas_bastantes():
    glifos = {c: {1: [mancha()] * 5, 2: [mancha()] * 4} for c in gc.PECAS}
    assert gc.Banco(glifos).estilos == [1]


def test_o_glifo_que_falta_no_estilo_vem_de_outro_e_o_que_nao_ha_fica_na_fonte():
    b = gc.Banco({"♔": {1: [mancha()]}, "♕": {2: [mancha(valor=200)]}})
    assert b.sortear("♕", 1, random.Random(0))[0, 0] == 200
    assert b.sortear("★", 1, random.Random(0)) is None


def pacote_falso(pasta):
    pacote, origem = pasta / "pacote", pasta / "origem"
    pacote.mkdir()
    (origem / "k").mkdir(parents=True)
    recorte = np.full((30, 26), 255, np.uint8)
    recorte[1:29, 1:25] = 0
    caminhos = [f"k/{i}.png" for i in range(5)]
    for c in caminhos:
        cv2.imwrite(str(origem / c), recorte)
    (pacote / "caminhos.txt").write_text("\n".join(caminhos), encoding="utf-8")
    (pacote / "pacote.json").write_text(json.dumps({"idx_to_char": {"0": "♔", "1": "a"}}), encoding="utf-8")
    np.save(pacote / "rotulos.npy", np.array([0, 0, 0, 0, 1]))
    np.save(pacote / "parte.npy", np.array([0, 0, 1, 0, 0]))
    np.save(pacote / "grupo.npy", np.array([7, 7, 8, 7, 7]))
    np.save(pacote / "esticado.npy", np.array([False, False, False, True, False]))
    return pacote, origem


def test_o_banco_so_leva_a_parte_pedida_sem_esticados_nem_recusados(tmp_path):
    pacote, origem = pacote_falso(tmp_path)
    treino = gc.montar(pacote, origem, "♔", parte=0)
    assert {c: {g: len(v) for g, v in por.items()} for c, por in treino.glifos.items()} == {"♔": {7: 2}}
    assert list(gc.montar(pacote, origem, "♔", parte=1).glifos["♔"]) == [8]
    assert len(gc.montar(pacote, origem, "♔", parte=0, fora={"k/0.png"}).glifos["♔"][7]) == 1


def test_os_recusados_sao_os_suspeitos_nao_confirmados(tmp_path):
    def gravar(nome, itens):
        (tmp_path / nome).write_text("\n".join(json.dumps(i) for i in itens), encoding="utf-8")

    gravar("suspeitos.jsonl", [{"caminho": "a"}, {"caminho": "b"}])
    gravar("decisoes.jsonl", [{"caminho": "a", "decisao": "confirmar"}, {"caminho": "c", "decisao": "trocar"},
                              {"caminho": "d", "decisao": "descartar"}, {"caminho": "e", "decisao": "confirmar"}])
    assert gc.recusados(tmp_path) == {"b", "c", "d"}
    assert gc.recusados(tmp_path / "nao_ha") == set()


def test_a_colagem_nao_muda_o_texto_e_sem_ela_a_imagem_e_a_mesma():
    sem, registros = sl.gerar(25, ["It is a good plan for White."], 5)
    nunca, r_nunca = sl.gerar(25, ["It is a good plan for White."], 5,
                              colagem=sl.Colagem(banco(), random.Random(0), 0.0))
    com, r_com = sl.gerar(25, ["It is a good plan for White."], 5,
                          colagem=sl.Colagem(banco(), random.Random(0), 1.0))
    assert all(np.array_equal(a, b) for a, b in zip(sem, nunca))
    assert r_nunca == registros
    assert [r["texto"] for r in r_com] == [r["texto"] for r in registros]
    mudou = [a.shape != b.shape or not np.array_equal(a, b) for a, b in zip(sem, com)]
    assert mudou == [any(c in r["texto"] for c in gc.PECAS) for r in registros]


def test_a_caixa_do_glifo_colado_cobre_a_tinta_dele():
    for semente in range(12):
        imagem, caixas = sl.desenhar("12.♘f3 ♗e7", random.Random(semente),
                                     sl.Colagem(banco(), random.Random(semente), 1.0))
        assert [c[0] for c in caixas] == [3, 7]
        papel = np.percentile(imagem, 90)
        for _k, x0, y0, x1, y1 in caixas:
            miolo = imagem[y0 + 3:y1 - 3, x0 + 3:x1 - 3]
            assert 0.55 < (x1 - x0) / (y1 - y0) < 1.25
            assert np.median(miolo) < papel - 60


def test_a_linha_usa_um_estilo_so():
    b = gc.Banco({c: {1: [mancha(30, 20)] * 6, 2: [mancha(20, 24)] * 6} for c in gc.PECAS})
    b.glifos = {c: {1: [mancha(30, 20)] * 6, 2: [mancha(20, 24)] * 6} for c in gc.PECAS}
    for semente in range(8):
        trechos = sl.dispor([("♔♕♖♗♘", str(sl.FONTES / "seguisym.ttf"))], 30, 20.0,
                            sl.Colagem(b, random.Random(semente), 1.0))
        assert len({g.mascara.shape[1] > g.mascara.shape[0] for _t, _c, g in trechos}) == 1


def test_a_medida_alinha_a_peca_e_separa_o_resto():
    pytest.importorskip("torch")
    import medir_estilos as me

    assert me.alinhar("12.♕f3", "12.♘f3") == ["1", "2", ".", "♕", "f", "3"]
    assert me.alinhar("12.f3", "12.♘f3")[3] == ""
    numeros, erros, letras = me.resumir(["1.♕f3 ♗e7", "♔g1e5"], ["1.♘f3 ♗e7", "♔g1 e5"])
    assert (numeros["pecas"], numeros["pecas_certas"]) == (3, 2)
    assert erros.tolist() == [0, 1]
    assert letras.tolist() == [7, 5]
    assert numeros["cer_fora_sem_espacos"] == 0.0
    assert me.ic95_da_diferenca(erros, erros, letras) == [0.0, 0.0]
