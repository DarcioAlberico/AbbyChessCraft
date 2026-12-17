"""KT-2 (SPEC-ocr-comite): a trava de carga e o vigia.

CA-KT2.3: o vigia recusa começar com a trava tomada ou com um órfão a 100 %, e para o treino
quando a RAM, o commit ou a VRAM caem do limite; a mensagem diz o motivo.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "ferramentas" / "comite"))

import trava as tv  # noqa: E402

GB = tv.GB
FOLGA = {"ram": 20 * GB, "commit": 30 * GB, "vram": 7 * GB, "disco": 100 * GB}


def test_a_trava_e_de_um_so_e_solta_no_fim(tmp_path):
    arquivo = tmp_path / "carga.lock"
    with tv.tomar("treino", arquivo) as dono:
        assert json.loads(arquivo.read_text(encoding="utf-8"))["tipo"] == "treino"
        assert dono["pid"] > 0
    assert not arquivo.exists()


def test_ca_kt2_3_a_trava_de_outro_pid_vivo_recusa_e_diz_de_quem(tmp_path):
    arquivo = tmp_path / "carga.lock"
    outro = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        arquivo.write_text(json.dumps({"pid": outro.pid, "tipo": "pytest", "inicio": "agora"}),
                           encoding="utf-8")
        with pytest.raises(tv.TravaTomada, match=rf"pytest \(pid {outro.pid}"):
            with tv.tomar("treino", arquivo):
                pass
        assert json.loads(arquivo.read_text(encoding="utf-8"))["pid"] == outro.pid
    finally:
        outro.kill()
        outro.wait()


def test_a_trava_de_pid_morto_e_tomada(tmp_path):
    arquivo = tmp_path / "carga.lock"
    morto = subprocess.Popen([sys.executable, "-c", "pass"])
    morto.wait()
    arquivo.write_text(json.dumps({"pid": morto.pid, "tipo": "treino"}), encoding="utf-8")
    with tv.tomar("treino", arquivo) as dono:
        assert json.loads(arquivo.read_text(encoding="utf-8"))["pid"] == dono["pid"]


def _processo(pid, nome, linha, cpu=0.0, memoria=50 * 2**20):
    p = SimpleNamespace(pid=pid, info={"pid": pid, "name": nome, "cmdline": linha.split(),
                                       "memory_info": SimpleNamespace(rss=memoria)})
    p.cpu_percent = lambda _i=None: cpu
    return p


def test_ca_kt2_3_a_carga_pela_linha_de_comando_e_o_orfao_a_100(monkeypatch):
    raiz = str(tv.RAIZ)
    processos = [_processo(11, "python.exe", "python -m pytest -n 4"),
                 _processo(12, "ollama.exe", "ollama runner --model x", memoria=4 * GB),
                 _processo(16, "ollama.exe", "ollama serve"),
                 _processo(17, "LM Studio.exe", "LM Studio.exe --run-as-service"),
                 _processo(13, "python.exe", f"python {raiz}\\x.py", cpu=100.0),
                 _processo(14, "python.exe", f"python {raiz}\\quieto.py", cpu=3.0),
                 _processo(15, "notepad.exe", "notepad")]
    achados = tv.cargas_concorrentes(janela=0, processos=lambda _c: processos)
    assert [a.split(":")[0] for a in achados] == ["pid 11", "pid 12", "pid 13"]
    assert "100 % de CPU" in achados[-1] and "modelo carregado (4.0 GB)" in achados[1]


def test_ca_kt2_3_cada_motivo_para_nao_comecar():
    assert tv.motivos_para_nao_comecar(FOLGA, 5.0, []) == []
    motivos = tv.motivos_para_nao_comecar(
        {"ram": 2 * GB, "commit": 1 * GB, "vram": 1 * GB, "disco": 9 * GB}, 80.0,
        ["pid 7: pytest"])
    texto = "\n".join(motivos)
    for trecho in ("pid 7", "RAM disponível 2.0 GB", "commit livre 1.0 GB", "disco livre 9.0 GB",
                   "VRAM livre 1.0 GB", "CPU total a 80 %"):
        assert trecho in texto
    assert "sem GPU" in tv.motivos_para_nao_comecar({**FOLGA, "vram": None}, 0.0, [])[0]
    assert tv.motivos_para_nao_comecar({**FOLGA, "vram": None}, 0.0, [], com_gpu=False) == []


def test_ca_kt2_3_o_vigia_para_e_diz_o_motivo():
    medidas = [dict(FOLGA), dict(FOLGA), {**FOLGA, "commit": 0.5 * GB}]
    vigia = tv.Vigia(lambda: medidas.pop(0) if len(medidas) > 1 else medidas[0], intervalo=0.01)
    vigia.start()
    assert vigia.parar.wait(5)
    assert "commit livre caiu a 0.50 GB" in vigia.motivo


def test_o_vigia_com_folga_nao_para_e_encerra():
    medidas = threading.Semaphore(0)

    def medir():
        medidas.release()
        return dict(FOLGA)

    vigia = tv.Vigia(medir, intervalo=0.01)
    vigia.start()
    for _ in range(3):
        assert medidas.acquire(timeout=5)
    vigia.encerrar()
    vigia.join(2)
    assert not vigia.parar.is_set() and vigia.motivo is None and not vigia.is_alive()


def test_as_medidas_da_maquina_sao_numeros(tmp_path):
    medidas = tv.medir(tmp_path)
    assert medidas["ram"] > 0 and medidas["commit"] > 0 and medidas["disco"] > 0
