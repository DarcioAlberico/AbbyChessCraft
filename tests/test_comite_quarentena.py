"""KD-3 (SPEC-ocr-comite): a medida da grade (CA-KD3.1), o derruba e a quarentena."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "ferramentas" / "comite"))

import quarentena as q  # noqa: E402


def test_wilson_bate_com_a_conta_conhecida():
    baixo, alto = q.wilson(10, 100)
    assert baixo == pytest.approx(0.0552, abs=1e-4) and alto == pytest.approx(0.1744, abs=1e-4)
    assert q.wilson(0, 0) == (None, None)
    assert q.wilson(0, 200)[0] == 0.0


def _caso(errados_susp: int, errados_sem: int, n_susp=300, n_sem=200):
    amostra, decisoes = [], {}
    for tipo, n, errados in (("suspeito", n_susp, errados_susp), ("sem_suspeita", n_sem, errados_sem)):
        for i in range(n):
            caminho = f"lower_a/{tipo}{i}.png"
            amostra.append({"caminho": caminho, "tipo": tipo, "classe": "lower_a",
                            "origem": "coleta" if i % 2 else "uuid"})
            if i < errados:
                decisoes[caminho] = ({"caminho": caminho, "decisao": "trocar", "classe": "lower_o"}
                                     if i % 3 else {"caminho": caminho, "decisao": "descartar"})
            else:
                decisoes[caminho] = {"caminho": caminho, "decisao": "confirmar"}
    return amostra, decisoes


def test_ca_kd3_1_a_medida_por_tipo_origem_e_classe():
    amostra, decisoes = _caso(60, 2)
    m = q.medir(amostra, decisoes)
    assert m["suspeito"]["total"]["conferidos"] == 300 and m["suspeito"]["total"]["errados"] == 60
    assert m["suspeito"]["total"]["fracao"] == 0.2
    assert set(m["suspeito"]["por_origem"]) == {"coleta", "uuid"}
    assert m["sem_suspeita"]["por_classe"]["lower_a"]["errados"] == 2
    lo, hi = m["suspeito"]["total"]["ic95"]
    assert lo < 0.2 < hi


def test_o_derruba_tira_a_grade_so_quando_os_dois_limites_passam():
    amostra, decisoes = _caso(20, 1)              # 6,7 % e 0,5 %
    regra = q.derruba(q.medir(amostra, decisoes))
    assert regra["derrubada"] is True
    assert q.linhas_da_quarentena(decisoes.values(), True) == []
    amostra, decisoes = _caso(20, 2)              # 6,7 % e 1,0 %: o segundo não passa
    assert q.derruba(q.medir(amostra, decisoes))["derrubada"] is False
    amostra, decisoes = _caso(30, 0)              # 10 %: o primeiro não passa
    assert q.derruba(q.medir(amostra, decisoes))["derrubada"] is False


def test_sem_conferencia_nao_ha_regra():
    amostra, _decisoes = _caso(0, 0)
    assert q.derruba(q.medir(amostra, {}))["derrubada"] is None


def test_a_quarentena_so_tem_ids_e_decisoes_e_o_empacotar_a_le(tmp_path):
    import empacotar as emp

    amostra, decisoes = _caso(60, 2)
    linhas = q.linhas_da_quarentena(decisoes.values(), False)
    assert len(linhas) == 62
    assert all(set(x) <= {"caminho", "decisao", "classe"} for x in linhas)
    assert all(x["decisao"] in ("trocar", "descartar") for x in linhas)
    destino = tmp_path / "quarentena.jsonl"
    import json
    destino.write_text("".join(json.dumps(x) + "\n" for x in linhas), encoding="utf-8")
    lida = emp.ler_quarentena(destino)
    assert len(lida) == 62 and lida["lower_a/suspeito1.png"]["classe"] == "lower_o"
