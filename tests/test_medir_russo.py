"""A régua do russo (R0 do `plans/plano-russo.md`), sem livro nem modelo."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "ferramentas"))
import medir_russo as mr  # noqa: E402

sys.path.pop(0)


def test_a_linha_igual_e_perfeita_com_outros_tracos_e_a_figurina_preta():
    conta = mr.conferir_linha("17.♗c1 – «ход»…", "17.♝c1 - «ход»...")
    assert conta["erros"] == conta["espacos"] == 0
    assert conta["figurinas"] == conta["figurinas_certas"] == conta["perfeitas"] == 1


def test_a_letra_gemea_e_erro_e_conta_a_parte():
    conta = mr.conferir_linha("ход c5", "ход с5")          # o "с" lido é o cirílico
    assert (conta["erros"], conta["gemeas"]) == (1, 1)
    assert mr.conferir_linha("ход", "хад")["gemeas"] == 0


def test_o_espaco_perdido_e_o_a_mais():
    assert mr.conferir_linha("на ход белых", "наход бел ых")["espacos"] == 2
    # A letra trocada antes do vão não o tira do lugar.
    assert mr.conferir_linha("на ход", "нa ход")["espacos"] == 0


def test_a_figurina_perdida_nao_entra_no_erro_das_letras():
    conta = mr.conferir_linha("♘:e5", ":e5")
    assert (conta["erros"], conta["figurinas"], conta["figurinas_certas"]) == (0, 1, 0)
    assert not conta["perfeitas"]


def test_o_sinal_casa_com_o_que_o_programa_le():
    for lido in ("22.ed+-)", "22.ed□)", "22.ed)"):
        assert mr.conferir_linha(f"22.ed{mr.SINAL})", lido)["erros"] == 0


def test_o_resumo_soma_as_linhas():
    r = mr.resumo([mr.conferir_linha("ход", "ход"), mr.conferir_linha("ход", "хд")])
    assert (r["linhas"], r["letras"], r["cer"], r["perfeitas"]) == (2, 6, round(1 / 6, 4), 0.5)


def test_as_linhas_do_escaneado_saem_por_coluna_sem_o_diagrama():
    tons = np.full((600, 400), 255, np.uint8)
    for x in (20, 220):
        for y in (20, 60, 100):
            tons[y:y + 20, x:x + 160] = 0
    tons[200:360, 20:180] = 0                              # o diagrama
    caixas = mr.linhas_do_escaneado(tons)
    assert len(caixas) == 6
    assert (20, 20, 180, 40) in caixas and (220, 100, 380, 120) in caixas


def test_a_folha_leva_as_linhas_e_escapa_o_texto():
    pagina = mr.montar_folha([{"livro": "K", "pagina": 4, "caixa": [0, 0, 1, 1],
                               "lido": '«ход» "<b>', "imagem": "AAAA"}])
    assert "Folha do russo: 1 linhas" in pagina and "igual ao impresso" in pagina
    assert "&quot;&lt;b&gt;" in pagina and "itálico" not in pagina and "@" not in pagina.split("<script>")[0]
