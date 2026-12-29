"""KD-3 (SPEC-ocr-comite): a grade de conferência dos rótulos."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "ferramentas" / "comite"))

import grade  # noqa: E402

PASTAS = {"a": "lower_a", "b": "lower_b", "c": "lower_c", "1": "digit_1"}


def _itens(n=4):
    return [{"caminho": f"lower_a/{i}.png", "classe": "lower_a", "caractere": "a", "tipo": "x",
             "topo": [["lower_b", "b", 0.6], ["lower_a", "a", 0.3], ["digit_1", "1", 0.1]]}
            for i in range(n)]


class _Relogio:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        self.t += 1.5
        return self.t


def test_as_decisoes_vao_ao_arquivo_e_a_sessao_retoma(tmp_path):
    destino = tmp_path / "decisoes.jsonl"
    s = grade.Sessao(_itens(), destino, PASTAS, relogio=_Relogio())
    s.decidir("confirmar")
    s.escolher_do_topo(0)          # é a 1.ª: lower_b
    s.escolher_do_topo(1)          # é a própria pasta: vira confirmar
    linhas = [json.loads(x) for x in destino.read_text(encoding="utf-8").splitlines()]
    assert [d["decisao"] for d in linhas] == ["confirmar", "trocar", "confirmar"]
    assert linhas[1]["classe"] == "lower_b" and "classe" not in linhas[0]
    assert all(d["segundos"] == 1.5 and d["classe_da_pasta"] == "lower_a" for d in linhas)
    assert not any("tipo" in d or "topo" in d for d in linhas)
    de_novo = grade.Sessao(_itens(), destino, PASTAS)
    assert de_novo.atual == 3 and len(de_novo.decisoes) == 3


def test_voltar_apaga_a_decisao_anterior(tmp_path):
    s = grade.Sessao(_itens(), tmp_path / "d.jsonl", PASTAS)
    s.decidir("descartar")
    s.decidir("confirmar")
    s.voltar()
    assert s.atual == 1 and list(s.decisoes) == ["lower_a/0.png"]
    s.voltar()
    s.voltar()
    assert s.atual == 0 and not s.decisoes


def test_digitar_troca_pelo_caractere_ou_recusa(tmp_path):
    s = grade.Sessao(_itens(), tmp_path / "d.jsonl", PASTAS)
    assert not s.trocar_por_caractere("§")
    assert s.atual == 0
    assert s.trocar_por_caractere("c")
    assert s.decisoes["lower_a/0.png"]["classe"] == "lower_c"
    assert s.trocar_por_caractere("digit_1")
    assert s.decisoes["lower_a/1.png"]["classe"] == "digit_1"


def test_a_sessao_termina(tmp_path):
    s = grade.Sessao(_itens(2), tmp_path / "d.jsonl", PASTAS)
    s.decidir("confirmar")
    s.decidir("confirmar")
    assert s.terminou and s.item is None
    s.decidir("confirmar")          # depois do fim, nada
    assert len(s.decisoes) == 2
    with pytest.raises(ValueError):
        grade.Sessao(_itens(1), tmp_path / "e.jsonl", PASTAS).decidir("apagar")


def test_a_janela_responde_as_teclas(qtbot, tmp_path):
    from PySide6.QtCore import Qt

    origem = tmp_path / "training_data"
    for i in range(4):
        (origem / "lower_a").mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(origem / "lower_a" / f"{i}.png"), np.full((30, 20), 200, np.uint8))
    s = grade.Sessao(_itens(), tmp_path / "d.jsonl", PASTAS)
    janela = grade.criar_janela(s, origem)
    qtbot.addWidget(janela)
    assert "A pasta diz:  a" in janela.pasta.text() and "1: b" in janela.opcoes.text()
    assert janela.imagem.pixmap() is not None and not janela.imagem.pixmap().isNull()
    qtbot.keyClick(janela, Qt.Key.Key_Return)
    qtbot.keyClick(janela, Qt.Key.Key_1)
    qtbot.keyClick(janela, Qt.Key.Key_D)
    assert [d["decisao"] for d in s.decisoes.values()] == ["confirmar", "trocar", "descartar"]
    qtbot.keyClick(janela, Qt.Key.Key_Backspace)
    assert len(s.decisoes) == 2 and "2 de 4" in janela.progresso.text()
