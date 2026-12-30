"""Fluxos sem janela da CLI para livro e exportação."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


def cli(*args):
    return subprocess.run([sys.executable, "-m", "abbychess.cli", *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, "PYTHONUTF8": "1"})


@pytest.mark.parametrize("formato", ["txt", "docx", "epub", "pdf"])
def test_exportacao_ocr_nao_sobrescreve(projeto_sintetico, tmp_path, formato):
    pasta, _ = projeto_sintetico
    destino = tmp_path / f"saída com acento.{formato}"
    args = ("--projeto", pasta, "--json", "exportar", "--origem", "ocr",
            "--formato", formato, "--saida", destino)
    r = cli(*args)
    assert r.returncode == 0, r.stdout + r.stderr
    assert destino.stat().st_size > 0
    antes = destino.read_bytes()
    assert cli(*args).returncode != 0
    assert destino.read_bytes() == antes
    assert not list(tmp_path.glob(".abby-export-*"))


def test_a_exportacao_avisa_do_que_ninguem_leu(projeto_sintetico, tmp_path):
    from abbychess.projeto import ProjetoDeLivro

    pasta, _ = projeto_sintetico                # a página lida é a segunda do livro
    projeto = ProjetoDeLivro.abrir(pasta)
    pagina = projeto.carregar_modelo(1)
    pagina.boxes[0].entry.char = ""
    projeto.salvar_modelo(pagina)
    assert projeto.fechar()
    r = cli("--projeto", pasta, "--json", "exportar", "--origem", "ocr", "--formato", "epub",
            "--saida", tmp_path / "livro.epub")
    assert r.returncode == 0, r.stdout + r.stderr
    resposta = json.loads(r.stdout)
    assert resposta["avisos"] == ["1 caractere(s) que ninguém leu ficaram fora do texto, "
                                  "em 1 página(s)"]
    assert resposta["dados"]["relatorio"]["nao_lidos"] == {"1": 1}


@pytest.mark.parametrize("formato", ["html", "docx", "epub", "pdf"])
def test_exportacao_editorial(projeto_sintetico, tmp_path, formato):
    from abbychess.modelo_editorial import ElementoEditorial, novo_documento, salvar

    pasta, _ = projeto_sintetico
    documento = novo_documento("sintetico")
    documento.inserir(ElementoEditorial(id="p1", tipo="paragraph", propriedades={"text": "Texto sintético"}))
    salvar(documento, pasta / "edicao" / "documento-editorial.json")
    destino = tmp_path / f"edição.{formato}"
    r = cli("--projeto", pasta, "--json", "exportar", "--origem", "editorial",
            "--formato", formato, "--saida", destino)
    assert r.returncode == 0, r.stdout + r.stderr
    if formato == "html":
        assert "Texto sintético" in destino.read_text(encoding="utf-8")
    assert destino.stat().st_size > 0
    assert json.loads(r.stdout)["dados"]["validacao"] == []


def test_mover_pagina_com_revisao(projeto_sintetico):
    pasta, pid = projeto_sintetico
    base = ("--projeto", pasta, "--json")
    lista = json.loads(cli(*base, "livro", "sequencia").stdout)["dados"]
    argumentos = ("livro", "mover", "--pid", pid, "--revisao", lista["revisao"])
    previa = cli(*base, *argumentos, "--previa")
    assert previa.returncode == 0, previa.stdout + previa.stderr
    r = cli(*base, *argumentos, "--aplicar")
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads(r.stdout)["dados"]["pids"][0] == pid
    assert cli(*base, *argumentos, "--aplicar").returncode == 4


def test_apagar_e_restaurar_pagina_preserva_pid(projeto_sintetico):
    pasta, pid = projeto_sintetico
    base = ("--projeto", pasta, "--json")
    lista = json.loads(cli(*base, "livro", "sequencia").stdout)["dados"]
    r = cli(*base, "livro", "apagar", "--pid", pid, "--revisao", lista["revisao"], "--aplicar")
    assert r.returncode == 0, r.stdout + r.stderr
    apagadas = json.loads(cli(*base, "livro", "apagadas").stdout)["dados"]
    assert any(item["pid"] == pid for item in apagadas["itens"])
    r = cli(*base, "livro", "restaurar", "--pid", pid, "--revisao", apagadas["revisao"], "--aplicar")
    assert r.returncode == 0, r.stdout + r.stderr
    assert pid in json.loads(r.stdout)["dados"]["pids"]


def test_criar_e_apagar_area(projeto_sintetico, tmp_path):
    pasta, pid = projeto_sintetico
    base = ("--projeto", pasta, "--json")
    pagina = json.loads(cli(*base, "pagina", "mostrar", "--pid", pid).stdout)["dados"]
    arquivo = tmp_path / "area.json"
    arquivo.write_text(json.dumps({"id": "z1", "tipo": "texto", "caixa": [5, 65, 100, 95]}), encoding="utf-8")
    r = cli(*base, "pagina", "area-criar", "--pid", pid, "--revisao", pagina["revisao"],
            "--operacao-id", "criar-area", "--arquivo", arquivo, "--aplicar")
    assert r.returncode == 0, r.stdout + r.stderr
    revisao = json.loads(r.stdout)["dados"]["revisao"]
    r = cli(*base, "pagina", "area-apagar", "--pid", pid, "--revisao", revisao,
            "--operacao-id", "apagar-area", "--id", "z1", "--aplicar")
    assert r.returncode == 0, r.stdout + r.stderr
    regioes = json.loads(cli(*base, "pagina", "regioes", "--pid", pid).stdout)["dados"]["itens"]
    assert [z["id"] for z in regioes] == ["z0"]


def test_criar_e_apagar_diagrama(projeto_sintetico):
    pasta, pid = projeto_sintetico
    base = ("--projeto", pasta, "--json")
    pagina = json.loads(cli(*base, "pagina", "mostrar", "--pid", pid).stdout)["dados"]
    fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    r = cli(*base, "pagina", "diagrama-criar", "--pid", pid, "--revisao", pagina["revisao"],
            "--operacao-id", "criar-diagrama", "--id", "d1", "--fen", fen,
            "--caixa", 130, 80, 220, 170, "--aplicar")
    assert r.returncode == 0, r.stdout + r.stderr
    revisao = json.loads(r.stdout)["dados"]["revisao"]
    r = cli(*base, "pagina", "diagrama-apagar", "--pid", pid, "--revisao", revisao,
            "--operacao-id", "apagar-diagrama", "--id", "d1", "--aplicar")
    assert r.returncode == 0, r.stdout + r.stderr
    diagramas = json.loads(cli(*base, "pagina", "diagramas", "--pid", pid).stdout)["dados"]["itens"]
    assert [d["id"] for d in diagramas] == ["d0"]


def test_area_e_fen_com_revisao(projeto_sintetico, tmp_path):
    pasta, pid = projeto_sintetico
    base = ("--projeto", pasta, "--json")
    pagina = json.loads(cli(*base, "pagina", "mostrar", "--pid", pid).stdout)["dados"]
    area = tmp_path / "area.json"
    area.write_text(json.dumps({"id": "z0", "tipo": "texto", "caixa": [0, 0, 180, 55]}), encoding="utf-8")
    r = cli(*base, "pagina", "area-definir", "--pid", pid, "--revisao", pagina["revisao"],
            "--operacao-id", "area-1", "--arquivo", area, "--aplicar")
    assert r.returncode == 0, r.stdout + r.stderr
    revisao = json.loads(r.stdout)["dados"]["revisao"]
    argumentos = ("pagina", "diagrama-fen", "--pid", pid, "--revisao", revisao,
                  "--operacao-id", "fen-1", "--id", "d0")
    assert cli(*base, *argumentos, "--fen", "invalido", "--aplicar").returncode == 5
    r = cli(*base, *argumentos, "--fen", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "--aplicar")
    assert r.returncode == 0, r.stdout + r.stderr
    diagrama = json.loads(cli(*base, "pagina", "diagramas", "--pid", pid).stdout)["dados"]["itens"][0]
    assert diagrama["fen"].startswith("rnbqkbnr/pppppppp/")


def test_ocr_lote_falso_e_falha_parcial(projeto_sintetico, monkeypatch):
    from abbychess.modelo import Pagina
    from abbychess.operacoes import consulta, ocr, projetos
    from abbychess.pagina_em_json import pagina_para_json

    pasta, _ = projeto_sintetico
    chamadas = []
    def trabalho(caminho, pid, timeout, servidor=None):
        chamadas.append(pid)
        if len(chamadas) == 2:
            raise RuntimeError("servidor sintético indisponível")
        with projetos.abrir_consulta(caminho) as projeto:
            indice, pid, pagina = projetos.resolver_pagina(projeto, None, pid)
            revisao = consulta.revisao_pagina(projeto, indice, pid, pagina)
            if pagina is None:
                entrada = projeto.sequencia.entrada_em(indice)
                pagina = Pagina(pid=pid, indice=indice, geometria=entrada.geometria, tamanho=entrada.tamanho)
            return {"pid": pid, "revisao": revisao, "pagina": pagina_para_json(pagina), "decisoes_caidas": []}
    monkeypatch.setattr(ocr, "_trabalho", trabalho)
    resultado = ocr.executar(pasta, 1, 2, 10, True)
    assert resultado["concluida"] is False
    assert len(resultado["itens"]) == 1 and resultado["itens"][0]["gravado"]
    assert resultado["erro"]["pagina"] == 2


def test_ocr_expirado_encerra_processo(monkeypatch, tmp_path):
    from abbychess.operacoes import ocr

    class Processo:
        returncode = None
        encerrado = False
        def wait(self, timeout=None):
            if timeout is not None:
                raise subprocess.TimeoutExpired("ocr", timeout)
            return -1
        def kill(self):
            self.encerrado = True
    processo = Processo()
    monkeypatch.setattr(ocr.subprocess, "Popen", lambda *a, **kw: processo)
    with pytest.raises(subprocess.TimeoutExpired):
        ocr._trabalho(tmp_path, 0, 1)
    assert processo.encerrado


def test_ocr_processo_falso_devolve_resultado(monkeypatch, tmp_path):
    from abbychess.operacoes import ocr

    class Processo:
        returncode = 0
        def __init__(self, comando, **_kwargs):
            Path(comando[-1]).write_text(json.dumps({"ok": True, "dados": {"pid": 7}}), encoding="utf-8")
        def wait(self, timeout=None):
            return 0
    monkeypatch.setattr(ocr.subprocess, "Popen", Processo)
    assert ocr._trabalho(tmp_path, 7, 1) == {"pid": 7}


def test_ocr_releitura_usa_historico(projeto_sintetico, monkeypatch):
    from abbychess.operacoes import consulta, ocr, projetos
    from abbychess.pagina_em_json import pagina_para_json

    pasta, pid = projeto_sintetico
    with projetos.abrir_consulta(pasta) as projeto:
        indice, pid, pagina = projetos.resolver_pagina(projeto, None, pid)
        revisao = consulta.revisao_pagina(projeto, indice, pid, pagina)
        dados = {"pid": pid, "revisao": revisao, "pagina": pagina_para_json(pagina), "decisoes_caidas": []}
    resultado = ocr._gravar(pasta, dados)
    assert resultado["snapshot"] and resultado["operacao_id"].startswith("ocr-")
    assert (pasta / resultado["snapshot"]).is_file()


def test_exportacao_falha_preserva_destino(projeto_sintetico, tmp_path):
    pasta, _ = projeto_sintetico
    destino = tmp_path / "existente.pgn"
    destino.write_text("original", encoding="utf-8")
    r = cli("--projeto", pasta, "--json", "exportar", "--origem", "ocr",
            "--formato", "pgn", "--saida", destino, "--sobrescrever")
    assert r.returncode != 0
    assert destino.read_text(encoding="utf-8") == "original"
    assert not list(tmp_path.glob(".abby-export-*"))


def test_editorial_recusa_recurso_ausente(projeto_sintetico, tmp_path):
    from abbychess.modelo_editorial import ElementoEditorial, novo_documento, salvar

    pasta, _ = projeto_sintetico
    documento = novo_documento("sintetico")
    documento.inserir(ElementoEditorial("image", propriedades={"resource": "ausente.png"}))
    salvar(documento, pasta / "edicao" / "documento-editorial.json")
    destino = tmp_path / "saida.html"
    r = cli("--projeto", pasta, "--json", "exportar", "--origem", "editorial",
            "--formato", "html", "--saida", destino)
    assert r.returncode != 0
    assert not destino.exists()


@pytest.mark.skipif(os.environ.get("ABBY_TESTAR_OCR_REAL") != "1", reason="OCR real opcional")
def test_ocr_real_sintetico_e_exportacao(tmp_path):
    from PIL import Image, ImageDraw, ImageFont
    from abbychess.projeto import ProjetoDeLivro

    fonte_sistema = Path("C:/Windows/Fonts/arial.ttf")
    if not fonte_sistema.is_file():
        pytest.skip("Fonte sintética indisponível")
    fonte = tmp_path / "fonte.png"
    imagem = Image.new("RGB", (1200, 400), "white")
    ImageDraw.Draw(imagem).text((100, 100), "O cavalo joga e4.",
                                font=ImageFont.truetype(str(fonte_sistema), 54), fill="black")
    imagem.save(fonte)
    projeto = ProjetoDeLivro.criar(tmp_path, "Livro sintetico", fonte)
    pasta = projeto.pasta
    projeto.fechar()
    base = ("--projeto", pasta, "--json")
    resultado = cli(*base, "ocr", "--de", 1, "--timeout", 180, "--aplicar")
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    texto = json.loads(cli(*base, "texto", "mostrar", "--pagina", 1).stdout)["dados"]["texto"]
    assert texto == "O cavalo joga e4."
    destino = tmp_path / "resultado.txt"
    resultado = cli(*base, "exportar", "--origem", "ocr", "--formato", "txt", "--saida", destino)
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "cavalo" in destino.read_text(encoding="utf-8")
