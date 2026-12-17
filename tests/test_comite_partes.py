"""KD-2 (SPEC-ocr-comite): os recortes em treino e validação interna, por grupo.

CA-KD2.1: nenhum `sha1` de pixels nem grupo de duplicatas em duas partes. CA-KD2.2: a classe
com recortes bastantes e menos de três na validação é listada como "sem validação".
"""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "ferramentas" / "comite"))

import partes as pt  # noqa: E402


def _reg(caminho, grupo, pixels=None, copia_de=None, duplicata_de=None):
    return {"caminho": caminho, "classe": caminho.split("/")[0], "grupo": grupo,
            "sha1_pixels": pixels or caminho, "copia_de": copia_de, "duplicata_de": duplicata_de}


def _base(grupos=20, por_grupo=10):
    return [_reg(f"{'ab'[i % 2]}/g{g}_{i}", g) for g in range(grupos) for i in range(por_grupo)]


def test_a_validacao_e_de_grupos_inteiros_perto_de_dez_por_cento():
    registros = _base()
    divisao = pt.dividir(registros, semente=3)
    por_grupo = {}
    for r, parte in zip(registros, divisao["partes"]):
        por_grupo.setdefault(r["grupo"], set()).add(parte)
    assert all(len(p) == 1 for p in por_grupo.values())
    assert divisao["resumo"]["fracao_da_validacao"] == 0.10
    assert divisao == pt.dividir(registros, semente=3)
    assert divisao["grupos_da_validacao"] != pt.dividir(registros, semente=4)["grupos_da_validacao"]


def test_o_grupo_grande_demais_e_pulado():
    tamanhos = {0: 50, 1: 5, 2: 5, 3: 40}
    assert 0 not in pt.escolher_validacao(tamanhos, semente=0)
    assert sum(tamanhos[g] for g in pt.escolher_validacao(tamanhos, semente=0)) <= 15


def test_ca_kd2_1_copia_quase_e_pixel_em_conflito_ficam_na_parte_do_primeiro():
    registros = _base()
    validacao = pt.dividir(registros, semente=3)["grupos_da_validacao"]
    g_val, g_tre = validacao[0], next(g for g in range(20) if g not in validacao)
    registros += [
        _reg(f"a/copia_t", g_val, pixels=f"a/g{g_tre}_0", copia_de=f"a/g{g_tre}_0"),
        _reg(f"a/quase_t", g_val, duplicata_de=f"a/g{g_tre}_2"),
        _reg(f"b/conflito_t", g_val, pixels=f"a/g{g_tre}_4"),
    ]
    divisao = pt.dividir(registros, semente=3)
    assert divisao["partes"][-3:] == [pt.TREINO] * 3
    assert divisao["resumo"]["vazamentos"] == {"pixels_em_duas_partes": 0,
                                               "duplicatas_em_duas_partes": 0}


def test_vazamentos_acusa_a_mesma_imagem_em_duas_partes():
    registros = [_reg("a/1", 0, pixels="x"), _reg("b/2", 1, pixels="x"),
                 _reg("a/3", 0), _reg("a/4", 1, duplicata_de="a/3")]
    assert pt.vazamentos(registros, [pt.TREINO, pt.VALIDACAO, pt.TREINO, pt.VALIDACAO]) == {
        "pixels_em_duas_partes": 1, "duplicatas_em_duas_partes": 1}


def test_ca_kd2_2_classe_sem_validacao_e_listada():
    registros = _base(grupos=20, por_grupo=10)
    registros += [_reg(f"rara/{i}", 0) for i in range(25)]
    divisao = pt.dividir(registros, semente=3)
    resumo = divisao["resumo"]
    if 0 in divisao["grupos_da_validacao"]:
        assert "rara" not in resumo["classes_sem_validacao"]
    else:
        assert "rara" in resumo["classes_sem_validacao"] and "rara" in resumo["classes_so_no_treino"]


def test_a_copia_exata_nao_conta_nos_unicos():
    registros = [_reg("a/1", 0), _reg("a/2", 0, pixels="a/1", copia_de="a/1")]
    assert pt.dividir(registros)["resumo"]["unicos"] == 1
