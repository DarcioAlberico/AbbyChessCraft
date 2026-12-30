"""Verificação de entrega (§8 do plano): fonte ausente, Ollama fora do ar, OCR sem pesos e disco
cheio. Cada caso falha com o código do contrato e sem tocar no projeto."""
import argparse
import errno
import json
import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from abbychess.cli.erros import codigo_do_erro
from abbychess.operacoes import projetos


def cli(*args):
    return subprocess.run([sys.executable, "-m", "abbychess.cli", *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, "PYTHONUTF8": "1"})


def instantaneo(caminho):
    return {p.relative_to(caminho): (p.stat().st_mtime_ns, p.read_bytes())
            for p in caminho.rglob("*") if p.is_file()}


def _fonte(pasta):
    fonte = Path(json.loads((pasta / "projeto.json").read_text(encoding="utf-8"))["fonte"])
    return fonte if fonte.is_absolute() else pasta / fonte


def _porta_fechada():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_fonte_ausente_consulta_o_texto_e_recusa_o_que_precisa_da_imagem(projeto_sintetico, tmp_path):
    pasta, _ = projeto_sintetico
    _fonte(pasta).unlink()
    antes = instantaneo(pasta)

    texto = cli("--projeto", pasta, "--json", "texto", "mostrar", "--pagina", "2")
    assert texto.returncode == 0, texto.stderr
    assert json.loads(texto.stdout)["dados"]["texto"]
    validar = json.loads(cli("--projeto", pasta, "--json", "projeto", "validar").stdout)["dados"]
    assert validar["fonte_ausente"] is True

    imagem = tmp_path / "pagina.png"
    r = cli("--projeto", pasta, "--json", "pagina", "imagem", "--pagina", "1", "--saida", imagem)
    assert r.returncode == 3, r.stdout
    assert "Arquivo não encontrado" in json.loads(r.stdout)["erro"]["mensagem"]
    saida = tmp_path / "livro.txt"
    r = cli("--projeto", pasta, "--json", "exportar", "--origem", "ocr", "--formato", "txt", "--saida", saida)
    assert r.returncode == 3, r.stdout
    assert not imagem.exists() and not saida.exists()
    assert not list(tmp_path.glob(".abby-export-*"))
    assert instantaneo(pasta) == antes


def test_ollama_fora_do_ar_devolve_dependencia_ausente_sem_gravar(projeto_sintetico):
    pasta, _ = projeto_sintetico
    antes = instantaneo(pasta)
    r = cli("--projeto", pasta, "--json", "ia", "revisar", "--pagina", "2", "--modelo", "qualquer",
            "--endereco", f"http://127.0.0.1:{_porta_fechada()}", "--timeout", "5")
    assert r.returncode == 6, r.stdout
    envelope = json.loads(r.stdout)
    assert envelope["ok"] is False and "Ollama" in envelope["erro"]["mensagem"]
    assert instantaneo(pasta) == antes


def test_ocr_sem_pesos_falha_no_processo_isolado(projeto_sintetico, monkeypatch, tmp_path):
    from abbychess.leitor import LeitorDoLivro
    from abbychess.operacoes import ocr_worker

    class SemModelos:
        rede = None
        base = None
        total_de_padroes = 0

    pasta, pid = projeto_sintetico
    monkeypatch.setattr(LeitorDoLivro, "com_modelos_globais", classmethod(lambda cls, *a, **k: SemModelos()))
    saida = tmp_path / "resultado.json"
    monkeypatch.setattr(sys, "argv", ["ocr_worker", str(pasta), str(pid), str(saida)])
    antes = instantaneo(pasta)
    ocr_worker.main()
    resultado = json.loads(saida.read_text(encoding="utf-8"))
    assert resultado == {"ok": False, "erro": "RuntimeError: Nenhum modelo ou padrão OCR está disponível"}
    assert instantaneo(pasta) == antes


def test_ocr_sem_pesos_interrompe_o_lote_com_resultado_parcial(projeto_sintetico, monkeypatch):
    from abbychess.cli import comandos
    from abbychess.operacoes import ocr

    def sem_pesos(caminho, pid, timeout, servidor=None):
        raise RuntimeError("RuntimeError: Nenhum modelo ou padrão OCR está disponível")

    pasta, _ = projeto_sintetico
    monkeypatch.setattr(ocr, "_trabalho", sem_pesos)
    resultado = ocr.executar(pasta, 1, 2, 10, True)
    assert resultado["concluida"] is False and resultado["itens"] == []
    assert "Nenhum modelo" in resultado["erro"]["mensagem"]
    pedido = argparse.Namespace(comando="ocr")
    assert comandos.resultado_parcial(pedido, resultado)[0] == 6


@pytest.mark.parametrize("sobrescrever", [False, True])
def test_disco_cheio_na_exportacao_preserva_o_destino(projeto_sintetico, monkeypatch, tmp_path, sobrescrever):
    from abbychess.operacoes import exportacao

    def enche_o_disco(projeto, temporario, formato):
        temporario.write_bytes(b"metade")
        raise OSError(errno.ENOSPC, "No space left on device")

    pasta, _ = projeto_sintetico
    destino = tmp_path / "livro.txt"
    if sobrescrever:
        destino.write_text("original", encoding="utf-8")
    monkeypatch.setattr(exportacao, "_exportar_ocr", enche_o_disco)
    with projetos.abrir_consulta(pasta) as projeto, pytest.raises(OSError) as erro:
        exportacao.exportar(projeto, destino, "ocr", "txt", sobrescrever)
    assert codigo_do_erro(erro.value) == 7
    assert (destino.read_text(encoding="utf-8") == "original") if sobrescrever else not destino.exists()
    assert not list(tmp_path.glob(".abby-export-*"))


# Uns 25 s, quase tudo no `pip wheel`: fora da suíte rápida (`pytest -m processo`).
@pytest.mark.processo
@pytest.mark.timeout(180)
def test_instalacao_limpa_responde_sem_dependencias(tmp_path):
    """A wheel instalada sozinha numa pasta, rodada com `python -S` (sem site-packages: nem core,
    nem NumPy, nem Qt): o que não precisa do domínio responde, e o resto diz o que falta."""
    raiz = Path(__file__).resolve().parents[2]
    subprocess.run([sys.executable, "-m", "pip", "wheel", str(raiz), "--no-deps", "--no-build-isolation",
                    "-q", "-w", str(tmp_path / "roda")], check=True, capture_output=True)
    [roda] = (tmp_path / "roda").glob("abbychesscraft-*.whl")
    alvo = tmp_path / "instalado"
    subprocess.run([sys.executable, "-m", "pip", "install", "--no-deps", "--no-index", "-q",
                    "--target", str(alvo), str(roda)], check=True, capture_output=True)

    def limpa(*args):
        codigo = (f"import sys; sys.path.insert(0, {str(alvo)!r}); "
                  f"from abbychess.cli.parser import main; sys.exit(main({list(map(str, args))!r}))")
        return subprocess.run([sys.executable, "-S", "-c", codigo], cwd=tmp_path, capture_output=True,
                              text=True, encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1"})

    assert limpa("--help").returncode == 0
    for comando in ("versao", "capacidades", "diagnostico"):
        r = limpa("--json", comando)
        assert r.returncode == 0, r.stderr
    dados = json.loads(limpa("--json", "capacidades").stdout)["dados"]
    assert not any(dados["disponibilidade"].values())
    assert json.loads(limpa("--json", "diagnostico").stdout)["dados"]["core_disponivel"] is False
    r = limpa("--projeto", tmp_path, "--json", "projeto", "info")
    assert r.returncode == 6
    assert json.loads(r.stdout)["erro"]["mensagem"].startswith("Dependência ausente: ")
