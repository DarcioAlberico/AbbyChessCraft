"""A régua do Gemma (`ferramentas/medir_gemma.py`, CA-G0.2 e CA-G0.3), sem Ollama e sem livro."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest
from core import lexico
from core.box_model import BoxEntry

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ferramentas"))
import medir_gemma as mg  # noqa: E402

from abbychess import gemma  # noqa: E402


def _linha(texto: str, x: int, y: int) -> list:
    boxes = []
    for c in texto:
        if c != " ":
            boxes.append(BoxEntry(c, x, y, x + 10, y + 20, 0.99, "neural"))
        x += 11
    return boxes


def _opiniao(lido, sugestao, recorte=0):
    return mg.Opiniao(lido, sugestao, "gemma", (0,), recorte)


class _Falso:
    modelo = "falso"
    versao = "v1"

    def __init__(self, *leituras):
        self.leituras = list(leituras)

    def ler(self, png: bytes, caracteres: int = 400) -> str:
        return self.leituras.pop(0)


def test_a_opiniao_sem_julgamento_nunca_conta_como_certa():
    opinioes = [_opiniao("am", "and"), _opiniao("am", "and"), _opiniao("o", "os")]
    julgadas, sobras = mg.julgar(opinioes, [
        {"lido": "am", "gemma": "and", "veredito": "certa"},
        {"lido": "ele", "gemma": "elo", "veredito": "errada"}])
    # O julgamento vale para uma opinião só: a segunda igual fica a conferir.
    assert [v for _, v in julgadas] == ["certa", mg.A_CONFERIR, mg.A_CONFERIR]
    assert sobras == [{"lido": "ele", "gemma": "elo", "veredito": "errada"}]
    assert mg.contar(julgadas) == {"opinioes": 3, "certa": 1, "meio": 0, "errada": 0,
                                   mg.A_CONFERIR: 2}


def test_veredito_desconhecido_para_a_regua():
    with pytest.raises(ValueError):
        mg.julgar([], [{"lido": "a", "gemma": "b", "veredito": "talvez"}])


def test_o_filtro_entra_pela_validacao_com_a_dec_g2_b():
    """CA-G3.2: a regra entra se, na validação, tira ≥ 30 % das erradas e perde ≤ 1 % das
    certas da régua; o ajuste não decide."""
    julgadas = ([(150, _opiniao("Veremos", "Vemos"), "errada")] * 3
                + [(150, _opiniao("Joam", "Jogam"), "certa")]
                + [(22, _opiniao("volver", "ver"), "errada")])
    base = {"validacao": {"certa": 100, "errada": 10}}
    efeito = mg.efeito_do_filtro(julgadas, [22], [150], base)
    letras, silaba = efeito["regras"]["letras"], efeito["regras"]["silaba"]
    assert letras["validacao"]["errada"] == 3 and letras["ajuste"]["errada"] == 1
    assert letras["entra"]                                   # 3 de 10, nenhuma certa
    assert silaba["validacao"]["certa"] == 1 and not silaba["entra"]   # 1 > 1 % de 100
    assert efeito["discordancias"]["validacao"]["errada"] == 3
    assert not mg.entra({"errada": 2, "certa": 0}, {"errada": 10, "certa": 100})


def test_as_faixas_e_a_soma_dos_blocos():
    assert mg.faixas("22-24, 150,160-161") == [22, 23, 24, 150, 160, 161]
    assert mg.somar([{"certa": 2, "opinioes": 3}, {"certa": 1, "errada": 1}]) == {
        "certa": 3, "opinioes": 3, "errada": 1}


def test_as_certas_fora_das_marcas_sao_as_que_o_filtro_perderia():
    julgadas = [(_opiniao("a", "b", 0), "certa"), (_opiniao("c", "d", 1), "certa"),
                (_opiniao("e", "f", 2), "errada")]
    assert mg.certas_fora_das_marcas(julgadas, frozenset({0})) == 1


def test_as_opinioes_vem_da_leitura_guardada_sem_o_ollama(monkeypatch):
    lex = lexico.Lexico(palavras={"distance", "between", "the", "kings", "and", "am"})
    boxes = _linha("distancebetween the kings am", 40, 100)
    imagem = np.full((300, 600), 255, np.uint8)
    guardadas: dict = {}
    gemma.ler_a_pagina(imagem, boxes, _Falso("distance between the kings and"), guardadas)

    def _sem_ollama(*_a, **_k):
        raise AssertionError("a régua não chama o Ollama")
    monkeypatch.setattr(gemma, "ClienteDoOllama", _sem_ollama)

    da = mg.opinioes_da_pagina(imagem, boxes, lex, guardadas, modelo="falso")
    assert [(o.lido, o.gemma, o.motivo, o.recorte) for o in da.opinioes] == [
        ("distancebetween", "distance between", "fora-do-dicionario", 0),
        ("am", "and", "gemma", 0)]
    assert (da.recortes, da.sem_leitura, da.com_marca) == (1, 0, frozenset({0}))

    # Sem a leitura guardada (ou de outro modelo) não há opinião, e o recorte conta.
    da = mg.opinioes_da_pagina(imagem, boxes, lex, guardadas, modelo="outro")
    assert (da.opinioes, da.sem_leitura) == ([], 1)


def test_os_julgamentos_saem_do_arquivo_por_pagina(tmp_path):
    assert mg.carregar_julgamentos(tmp_path / "nada.json") == {}
    arquivo = tmp_path / "j.json"
    arquivo.write_text('{"versao": 1, "paginas": {"22": [{"lido": "a", "gemma": "b", '
                       '"veredito": "certa"}]}}', encoding="utf-8")
    assert mg.carregar_julgamentos(arquivo) == {
        22: [{"lido": "a", "gemma": "b", "veredito": "certa"}]}
