"""KL-1 (SPEC-ocr-comite): a grade de conferência do texto das linhas e a leitura fora da dobra."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "ferramentas" / "comite"))

import grade_de_linhas as gl  # noqa: E402
import linhas as ln  # noqa: E402


def _registros():
    return [{"nome": "images/pagina_0600_linha_00001.png", "pagina": 600, "parte": "treino", "texto": "with the  rwo"},
            {"nome": "images/pagina_0010_linha_00002.png", "pagina": 10, "parte": "treino", "texto": "a b c"},
            {"nome": "images/pagina_0601_linha_00003.png", "pagina": 601, "parte": "treino", "texto": "fo r them"}]


def _leituras():
    return {"images/pagina_0600_linha_00001.png": {"leitura": "with the two", "confianca_minima": 0.4},
            "images/pagina_0010_linha_00002.png": {"leitura": "a b c", "confianca_minima": 0.9},
            "images/pagina_0601_linha_00003.png": {"leitura": "for them", "confianca_minima": 0.8}}


class _Relogio:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        self.t += 2.0
        return self.t


def test_as_que_discordam_vem_primeiro_por_pagina():
    fila = gl.montar_fila(_registros(), _leituras())
    assert [i["pagina"] for i in fila] == [600, 601, 10]
    assert [i["discorda"] for i in fila] == [True, True, False]
    assert fila[0]["verdade"] == "with the rwo"


def test_sem_leitura_a_linha_nao_discorda():
    fila = gl.montar_fila(_registros(), {})
    assert not any(i["discorda"] for i in fila) and fila[0]["leitura"] is None


def test_a_sessao_grava_certa_corrigida_e_descarte_e_continua(tmp_path):
    destino = tmp_path / "grade" / "decisoes.jsonl"
    s = gl.SessaoDeLinhas(gl.montar_fila(_registros(), _leituras()), destino, relogio=_Relogio())
    s.gravar_texto("with the  two")
    s.gravar_texto("fo r them")
    s.descartar()
    assert s.terminou
    decisoes = {d["nome"]: d for d in map(json.loads, destino.read_text(encoding="utf-8").splitlines())}
    primeira = decisoes["images/pagina_0600_linha_00001.png"]
    assert primeira["decisao"] == "corrigida" and primeira["texto"] == "with the two" and primeira["igual_a_leitura"]
    assert primeira["gabarito"] == "with the rwo" and primeira["segundos"] == 2.0
    assert decisoes["images/pagina_0601_linha_00003.png"]["decisao"] == "certa"
    assert decisoes["images/pagina_0010_linha_00002.png"]["decisao"] == "descartar"
    de_novo = gl.SessaoDeLinhas(gl.montar_fila(_registros(), _leituras()), destino)
    assert de_novo.terminou and len(de_novo.decisoes) == 3


def test_voltar_apaga_a_ultima_decisao(tmp_path):
    s = gl.SessaoDeLinhas(gl.montar_fila(_registros(), _leituras()), tmp_path / "d.jsonl")
    s.gravar_texto("with the two")
    s.voltar()
    assert s.atual == 0 and not s.decisoes
    s.voltar()
    assert s.atual == 0


def test_texto_vazio_nao_grava(tmp_path):
    s = gl.SessaoDeLinhas(gl.montar_fila(_registros(), _leituras()), tmp_path / "d.jsonl")
    with pytest.raises(ValueError):
        s.gravar_texto("   ")
    assert not s.decisoes


def test_as_diferencas_ficam_marcadas():
    marcado = gl.marcar_diferencas("fo r them", "for them")
    assert "c00000" in marcado and "‸" in marcado
    assert "␣" in gl.marcar_diferencas("for them", "fo r them")
    assert gl.marcar_diferencas("a < b", "a < b") == "a &lt; b"


def test_o_pacote_aplica_as_decisoes():
    registros = [{"nome": n, "texto": "x", "pagina": 600} for n in ("a", "b", "c", "d")]
    decisoes = {"a": {"decisao": "corrigida", "texto": "y"}, "b": {"decisao": "certa"},
                "c": {"decisao": "descartar"}}
    saida = ln.aplicar_decisoes(registros, decisoes)
    assert [(r["nome"], r["texto"], r.get("conferida")) for r in saida] == [
        ("a", "y", "corrigida"), ("b", "x", "certa"), ("d", "x", None)]


def test_as_dobras_separam_paginas_e_equilibram():
    pytest.importorskip("torch")
    import ler_fora_da_dobra as lf  # noqa: PLC0415

    registros = ([{"pagina": 600, "parte": "treino"}] * 5 + [{"pagina": 601, "parte": "treino"}] * 4
                 + [{"pagina": 602, "parte": "treino"}] * 2 + [{"pagina": 11, "parte": "validacao"}] * 9)
    a, b = lf.dobras(registros)
    assert a | b == {600, 601, 602} and not a & b
    assert sorted([a, b], key=len) == [{600}, {601, 602}] or sorted([a, b], key=len) == [{601}, {600, 602}]
    conjunto = lf.sem_a_dobra({"linhas": [dict(r, nome=str(i)) for i, r in enumerate(registros)]}, {600})
    assert sum(r["parte"] == "dobra" for r in conjunto["linhas"]) == 5
    assert sum(r["parte"] == "validacao" for r in conjunto["linhas"]) == 9
