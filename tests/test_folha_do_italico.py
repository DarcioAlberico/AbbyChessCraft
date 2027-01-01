"""A folha de conferência do itálico em escaneado (I0 do `plans/plano-italico.md`)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "ferramentas"))
import folha_do_italico as fo  # noqa: E402

sys.path.pop(0)


def _linha(lido, certo="", livro="A"):
    return {"livro": livro, "pagina": 0, "tipo": "marcada", "lido": lido, "certo": certo}


def test_as_contas_separam_o_erro_de_leitura_da_linha_perdida_e_da_falsa():
    contas = fo.contas([_linha("the king", "the ring"), _linha("", "rook"), _linha("pawn", ""),
                        _linha("", ""), _linha("a b", "ab", livro="B")])
    todos = contas["todos"]
    assert (todos["linhas"], todos["com_italico"], todos["perdidas"], todos["falsas"]) == \
        (5, 3, 1, 1)
    assert todos["letras"] == 9 and todos["cer"] == pytest.approx(1 / 9, abs=1e-4)
    assert contas["B"]["cer"] == 0.0            # o espaço não é letra


def test_a_folha_leva_as_linhas_e_escapa_o_texto(tmp_path, monkeypatch):
    monkeypatch.setattr(fo, "PASTA", tmp_path)
    linhas = [{**_linha('</script>"x"'), "imagem": "AAAA"}]
    (tmp_path / "A.json").write_text(json.dumps(linhas), encoding="utf-8")
    assert fo.montar(None) == 0
    folha = (tmp_path / "folha.html").read_text(encoding="utf-8")
    assert folha.count("</script>") == 1 and "&lt;/script&gt;&quot;x&quot;" in folha
