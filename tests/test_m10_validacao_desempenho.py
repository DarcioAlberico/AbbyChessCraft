import json

import pytest

from abbychess import gravacao as gv
from abbychess.modelo_editorial import ElementoEditorial, novo_documento, salvar
from abbychess.validacao_editorial import (
    METAS_DESEMPENHO_MS,
    assinatura_renderizacao,
    comparar_renderizacoes,
    medir_desempenho,
)


def _documento():
    documento = novo_documento("m10")
    documento.inserir(ElementoEditorial("paragraph", propriedades={"text": "texto"}))
    documento.inserir(ElementoEditorial("page_break"))
    documento.inserir(ElementoEditorial("heading", propriedades={"text": "fim", "nivel": 1}))
    return documento


def test_comparacao_de_renderizacao_detecta_estrutura_e_diferenca():
    documento = _documento()
    referencia = [dict(zip(("pagina", "id", "tipo", "estilo", "modo"), item))
                  for item in assinatura_renderizacao(documento)]
    assert comparar_renderizacoes(documento, referencia)["igual"]
    referencia[0]["tipo"] = "heading"
    resultado = comparar_renderizacoes(documento, referencia)
    assert not resultado["igual"] and resultado["diferencas"][0]["indice"] == 0


def test_medicao_registra_quatro_operacoes_e_metas(tmp_path):
    resultado = medir_desempenho(_documento(), tmp_path)
    assert set(resultado["tempos_ms"]) == set(METAS_DESEMPENHO_MS)
    assert set(resultado["passou"]) == set(METAS_DESEMPENHO_MS)
    assert all(valor >= 0 for valor in resultado["tempos_ms"].values())


def test_gravacao_interrompida_preserva_arquivo_anterior(tmp_path, monkeypatch):
    documento = _documento()
    caminho = tmp_path / "edicao.json"
    salvar(documento, caminho, backup=False)
    anterior = caminho.read_bytes()

    def interromper(*_args):
        raise OSError("interrupção simulada")

    monkeypatch.setattr(gv, "_replace", interromper)
    with pytest.raises(OSError):
        salvar(documento, caminho, backup=False)
    assert caminho.read_bytes() == anterior
    json.loads(caminho.read_text(encoding="utf-8"))
