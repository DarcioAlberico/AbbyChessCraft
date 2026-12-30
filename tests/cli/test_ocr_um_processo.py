"""O OCR do lote num processo só: os modelos carregam uma vez, e o timeout segue por página.

O processo de reconhecimento falso daqui é um script mínimo, sem o motor: ele responde pelo
protocolo do `ocr_worker --servir` e diz o pid do processo que o atendeu."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import textwrap

import pytest

from abbychess.operacoes import ocr, ocr_worker

FALSO = textwrap.dedent('''
    import json, os, sys, time
    caminho = sys.argv[sys.argv.index("--servir") + 1]
    print("aviso de biblioteca qualquer", flush=True)
    for linha in sys.stdin:
        pedido = json.loads(linha)
        pid = pedido["pid"]
        if pid == 99:
            time.sleep(30)
        if pid == 98:
            sys.exit(3)
        dados = {"pid": pid, "processo": os.getpid(), "caminho": caminho}
        with open(pedido["saida"], "w", encoding="utf-8") as f:
            json.dump({"ok": pid != 97, "dados": dados, "erro": "RuntimeError: página ruim"}, f)
        print("abby-ocr-pronto " + pedido["saida"], flush=True)
''')


@pytest.fixture
def servidor(tmp_path):
    script = tmp_path / "falso.py"
    script.write_text(FALSO, encoding="utf-8")
    s = ocr._Servidor(tmp_path / "Livro com acento é", comando=[sys.executable, str(script)])
    yield s
    s.fechar()


def test_as_paginas_do_lote_sao_lidas_pelo_mesmo_processo(servidor, tmp_path):
    a = ocr._trabalho(tmp_path, 1, 10, servidor)
    b = ocr._trabalho(tmp_path, 2, 10, servidor)
    assert (a["pid"], b["pid"]) == (1, 2)
    # O pid do Popen pode ser o do lançador do venv no Windows: vale ser o mesmo nas duas.
    assert a["processo"] == b["processo"]
    assert a["caminho"].endswith("Livro com acento é")


def test_a_falha_da_pagina_volta_e_o_processo_continua(servidor, tmp_path):
    with pytest.raises(RuntimeError, match="página ruim"):
        ocr._trabalho(tmp_path, 97, 10, servidor)
    assert ocr._trabalho(tmp_path, 3, 10, servidor)["pid"] == 3


def test_a_pagina_que_passa_do_timeout_encerra_o_processo(servidor, tmp_path):
    with pytest.raises(subprocess.TimeoutExpired):
        ocr._trabalho(tmp_path, 99, 1, servidor)
    assert servidor.processo.poll() is not None


def test_o_processo_que_cai_vira_erro_da_pagina(servidor, tmp_path):
    with pytest.raises(RuntimeError, match="terminou sem resultado"):
        ocr._trabalho(tmp_path, 98, 10, servidor)


def test_o_lote_abre_um_processo_so_e_o_fecha(monkeypatch, projeto_sintetico):
    abertos = []

    class Servidor:
        def __init__(self, caminho):
            abertos.append(self)
            self.fechado = False

        def fechar(self):
            self.fechado = True

    def trabalho(caminho, pid, timeout, servidor=None):
        assert servidor is abertos[0]
        raise RuntimeError("parou")

    pasta, _ = projeto_sintetico
    monkeypatch.setattr(ocr, "_Servidor", Servidor)
    monkeypatch.setattr(ocr, "_trabalho", trabalho)
    resultado = ocr.executar(pasta, 1, 2, 10, False)
    assert resultado["erro"]["mensagem"] == "parou"
    assert len(abertos) == 1 and abertos[0].fechado


def test_o_worker_carrega_o_leitor_uma_vez_por_lote(monkeypatch, projeto_sintetico, tmp_path):
    from abbychess import servidor_de_leitura

    pasta, pid = projeto_sintetico
    cargas = []

    def leitor(projeto):
        cargas.append(projeto.pasta)
        return object(), 0

    def ler_pagina(*_a, **_k):
        raise RuntimeError("leitura falsa")

    monkeypatch.setattr(ocr_worker, "_leitor", leitor)
    monkeypatch.setattr(servidor_de_leitura, "ler_pagina", ler_pagina)
    pedidos = "".join(json.dumps({"pid": pid, "saida": str(tmp_path / f"r{k}.json")}) + "\n"
                      for k in range(2))
    saida = io.StringIO()
    ocr_worker.servir(pasta, io.StringIO(pedidos), saida)
    assert len(cargas) == 1
    for k in range(2):
        resultado = json.loads((tmp_path / f"r{k}.json").read_text(encoding="utf-8"))
        assert resultado == {"ok": False, "erro": "RuntimeError: leitura falsa"}
    assert saida.getvalue().splitlines() == [ocr_worker.PRONTO + str(tmp_path / f"r{k}.json")
                                             for k in range(2)]


def test_o_pronto_do_pai_e_o_do_worker():
    assert ocr._PRONTO == ocr_worker.PRONTO
