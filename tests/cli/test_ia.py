"""Integração local da CLI de IA com fontes sintéticas e Ollama simulado."""
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


def cli(*args):
    return subprocess.run([sys.executable, "-m", "abbychess.cli", *map(str, args)],
                          env={**os.environ, "PYTHONUTF8": "1"}, capture_output=True,
                          text=True, encoding="utf-8")


@pytest.fixture
def ollama_falso():
    estado = {"pedidos": [], "resposta": "valida"}

    class Servidor(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def responder(self, dados):
            corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            try:
                self.wfile.write(corpo)
            except OSError:
                pass

        def do_GET(self):
            estado["pedidos"].append(self.path)
            modelo = {"name": "teste:latest", "digest": "sha256:" + "a" * 64}
            if estado.get("remoto"):
                modelo["remote_model"] = "teste:cloud"
            self.responder({"models": [modelo]})

        def do_POST(self):
            estado["pedidos"].append(self.path)
            pedido = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path == "/api/show":
                detalhes = {"capabilities": [] if estado.get("sem_geracao") else ["completion"]}
                if estado.get("show_remoto"):
                    detalhes["remote_host"] = "https://exemplo.invalid"
                self.responder(detalhes)
                return
            estado["pedido"] = pedido
            if estado.get("bloqueio"):
                estado["bloqueio"].wait(timeout=5)
            texto = json.loads(pedido["prompt"])
            inicio = texto["inicio"]
            alteracoes = [{"inicio": inicio, "fim": inicio + 1, "antes": texto["texto"][0], "depois": "b"}]
            if estado["resposta"] == "inventada":
                alteracoes[0]["antes"] = "inexistente"
            if estado["resposta"] == "fora":
                alteracoes[0]["inicio"] = texto["fim"] + 1
            if estado["resposta"] == "vazia":
                alteracoes = []
            if estado["resposta"] == "incompleta":
                self.responder({"done": False, "response": "{}"})
                return
            if estado["resposta"] == "malformada":
                self.responder({"done": True, "response": "{não é JSON"})
                return
            if estado["resposta"] == "truncada":
                self.responder({"done": True, "done_reason": "length", "response": "{}"})
                return
            if estado.get("ao_gerar"):
                estado["ao_gerar"]()
            self.responder({"done": True, "model": "teste:latest",
                            "response": json.dumps({"alteracoes": alteracoes}, ensure_ascii=False)})

    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Servidor)
    thread = threading.Thread(target=servidor.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{servidor.server_port}", estado
    finally:
        servidor.shutdown()
        servidor.server_close()
        thread.join()


def test_contexto_e_aplicacao_por_agente(projeto_sintetico, tmp_path):
    pasta, pid = projeto_sintetico
    base = ["--projeto", pasta, "--json"]
    contexto = cli(*base, "ia", "contexto", "--pid", pid, "--limite", 4)
    assert contexto.returncode == 0, contexto.stdout + contexto.stderr
    dados = json.loads(contexto.stdout)["dados"]
    assert dados["pid"] == pid and dados["pagina"] == 2 and dados["texto"] == "phar"
    assert dados["projeto_id_tipo"] == "persistente" and dados["projeto_id"].startswith("urn:uuid:")
    assert dados["licenca"] == "não informada" and dados["proximo_cursor"] == 4
    imagem = tmp_path / "contexto.png"
    com_imagem = cli(*base, "ia", "contexto", "--pid", pid, "--imagem", "--saida-imagem", imagem)
    assert com_imagem.returncode == 0 and imagem.is_file()
    assert json.loads(com_imagem.stdout)["dados"]["imagem"]["caminho"] == str(imagem)
    recorte = tmp_path / "regiao.png"
    por_regiao = cli(*base, "ia", "contexto", "--pid", pid, "--regiao", "z0",
                     "--imagem", "--saida-imagem", recorte)
    assert por_regiao.returncode == 0, por_regiao.stdout + por_regiao.stderr
    regiao = json.loads(por_regiao.stdout)["dados"]
    assert regiao["regiao"]["id"] == "z0" and regiao["texto"].startswith("pharmacia")
    assert regiao["imagem"]["largura"] == 200 and regiao["imagem"]["altura"] == 60
    assert cli(*base, "ia", "contexto", "--pid", pid, "--regiao", "inexistente").returncode == 5
    completo = json.loads(cli(*base, "ia", "contexto", "--pid", pid).stdout)["dados"]
    texto = completo["texto"]
    proposta = {"versao_contrato": "1.0", "operacao_id": "agente-teste",
                "revisao_base": completo["revisao"], "alteracoes": [
                    {"pid": pid, "inicio": 0, "fim": 1, "antes": texto[0],
                     "depois": "b", "contexto": texto}]}
    arquivo = tmp_path / "agente.json"
    arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
    for modo in ("--previa", "--aplicar"):
        resultado = cli(*base, "ia", "aplicar", "--arquivo", arquivo, modo)
        assert resultado.returncode == 0, resultado.stdout + resultado.stderr
        assert json.loads(resultado.stdout)["dados"]["gravado"] is (modo == "--aplicar")
    itens = json.loads(cli(*base, "historico", "listar").stdout)["dados"]["itens"]
    assert itens[0]["origem"] == "agente"


def test_ollama_estruturado_e_respostas_invalidas(projeto_sintetico, ollama_falso):
    pasta, pid = projeto_sintetico
    endereco, estado = ollama_falso
    base = ["--projeto", pasta, "--json", "ia", "revisar", "--pid", pid,
            "--modelo", "teste:latest", "--endereco", endereco]
    resultado = cli(*base)
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    dados = json.loads(resultado.stdout)["dados"]
    assert dados["proposta"]["alteracoes"][0]["pid"] == pid
    assert dados["proposta"]["projeto_id"].startswith("urn:uuid:")
    assert dados["modelo"]["digest"] == "sha256:" + "a" * 64
    assert estado["pedidos"] == ["/api/tags", "/api/show", "/api/generate"]
    assert dados["modelo"]["capacidades"] == ["completion"]
    assert "não confiável" in estado["pedido"]["system"]
    assert estado["pedido"]["stream"] is False
    retencao = cli(*base, "--manter-segundos", "0")
    assert retencao.returncode == 0, retencao.stdout + retencao.stderr
    assert estado["pedido"]["keep_alive"] == 0
    assert cli(*base, "--manter-segundos", "-1").returncode == 5
    parcial = cli(*base, "--inicio", "3", "--limite", "4")
    assert parcial.returncode == 0, parcial.stdout + parcial.stderr
    assert json.loads(parcial.stdout)["dados"]["proposta"]["alteracoes"][0]["inicio"] == 3
    regional = cli(*base, "--regiao", "z0")
    assert regional.returncode == 0, regional.stdout + regional.stderr
    ausente = cli("--projeto", pasta, "--json", "ia", "revisar", "--pid", pid,
                  "--modelo", "não-instalado", "--endereco", endereco)
    assert ausente.returncode == 6 and estado["pedidos"][-1] == "/api/tags"
    for modo in ("inventada", "fora", "incompleta", "malformada", "truncada"):
        estado["resposta"] = modo
        resultado = cli(*base)
        assert resultado.returncode == 5, resultado.stdout + resultado.stderr
    estado["resposta"] = "vazia"
    assert json.loads(cli(*base).stdout)["dados"]["proposta"] is None
    estado["bloqueio"] = threading.Event()
    try:
        assert cli(*base, "--timeout", "0.1").returncode == 6
    finally:
        estado["bloqueio"].set()


def test_ollama_impede_remoto_sem_autorizacao(projeto_sintetico):
    pasta, pid = projeto_sintetico
    resultado = cli("--projeto", pasta, "--json", "ia", "revisar", "--pid", pid,
                    "--modelo", "teste", "--endereco", "https://example.com")
    assert resultado.returncode == 5
    assert "permitir-remoto" in resultado.stdout


def test_ollama_local_recusa_modelo_remoto_sem_enviar_texto(projeto_sintetico, ollama_falso):
    pasta, pid = projeto_sintetico
    endereco, estado = ollama_falso
    estado["remoto"] = True
    resultado = cli("--projeto", pasta, "--json", "ia", "revisar", "--pid", pid,
                    "--modelo", "teste:latest", "--endereco", endereco)
    assert resultado.returncode == 5
    assert estado["pedidos"] == ["/api/tags"]
    autorizado = cli("--projeto", pasta, "--json", "ia", "revisar", "--pid", pid,
                     "--modelo", "teste:latest", "--endereco", endereco, "--permitir-remoto")
    assert autorizado.returncode == 0, autorizado.stdout + autorizado.stderr
    assert json.loads(autorizado.stdout)["dados"]["modelo"]["modelo_remoto"]
    assert estado["pedidos"][-1] == "/api/generate"


def test_ollama_recusa_modelo_sem_geracao_antes_de_enviar_texto(projeto_sintetico, ollama_falso):
    pasta, pid = projeto_sintetico
    endereco, estado = ollama_falso
    estado["sem_geracao"] = True
    resultado = cli("--projeto", pasta, "--json", "ia", "revisar", "--pid", pid,
                    "--modelo", "teste:latest", "--endereco", endereco)
    assert resultado.returncode == 6
    assert estado["pedidos"] == ["/api/tags", "/api/show"]


def test_ollama_recusa_remoto_revelado_por_show(projeto_sintetico, ollama_falso):
    pasta, pid = projeto_sintetico
    endereco, estado = ollama_falso
    estado["show_remoto"] = True
    resultado = cli("--projeto", pasta, "--json", "ia", "revisar", "--pid", pid,
                    "--modelo", "teste:latest", "--endereco", endereco)
    assert resultado.returncode == 5
    assert estado["pedidos"] == ["/api/tags", "/api/show"]


def test_modelo_e_parametros_sao_registrados_no_historico(projeto_sintetico, ollama_falso, tmp_path):
    pasta, pid = projeto_sintetico
    endereco, _ = ollama_falso
    base = ["--projeto", pasta, "--json"]
    resposta = cli(*base, "ia", "revisar", "--pid", pid, "--modelo", "teste:latest", "--endereco", endereco)
    assert resposta.returncode == 0, resposta.stdout + resposta.stderr
    proposta = json.loads(resposta.stdout)["dados"]["proposta"]
    arquivo = tmp_path / "sugestao.json"
    arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8-sig")
    aplicada = cli(*base, "ia", "aplicar", "--arquivo", arquivo, "--aplicar")
    assert aplicada.returncode == 0, aplicada.stdout + aplicada.stderr
    itens = json.loads(cli(*base, "historico", "listar").stdout)["dados"]["itens"]
    assert itens[0]["modelo_ia"]["nome"] == "teste:latest"
    assert itens[0]["modelo_ia"]["digest"] == "sha256:" + "a" * 64
    assert itens[0]["modelo_ia"]["parametros"]["temperature"] == 0


def test_ollama_recusa_pagina_alterada_durante_geracao(projeto_sintetico, ollama_falso):
    from dataclasses import replace
    from abbychess.projeto import ProjetoDeLivro

    pasta, pid = projeto_sintetico
    endereco, estado = ollama_falso

    def modificar():
        projeto = ProjetoDeLivro.abrir(pasta)
        try:
            pagina = projeto.carregar_modelo(1)
            pagina.boxes[0] = replace(pagina.boxes[0],
                                      entry=replace(pagina.boxes[0].entry, char="z"))
            projeto.salvar_modelo(pagina)
        finally:
            projeto.fechar()

    estado["ao_gerar"] = modificar
    resultado = cli("--projeto", pasta, "--json", "ia", "revisar", "--pid", pid,
                    "--modelo", "teste:latest", "--endereco", endereco)
    assert resultado.returncode == 4
    assert not json.loads(resultado.stdout)["ok"]


def test_cancelamento_ollama_nao_grava(projeto_sintetico):
    pasta, pid = projeto_sintetico
    antes = {p.relative_to(pasta): p.read_bytes() for p in pasta.rglob("*") if p.is_file()}
    script = '''
import sys
from abbychess.ia import ollama
from abbychess.cli.parser import main
def interromper(*args, **kwargs):
    raise KeyboardInterrupt()
ollama._pedir = interromper
raise SystemExit(main(sys.argv[1:]))
'''
    resultado = subprocess.run([sys.executable, "-c", script, "--projeto", str(pasta), "--json",
                                "ia", "revisar", "--pid", str(pid), "--modelo", "teste"],
                               env={**os.environ, "PYTHONUTF8": "1"}, capture_output=True,
                               text=True, encoding="utf-8")
    assert resultado.returncode == 8
    assert antes == {p.relative_to(pasta): p.read_bytes() for p in pasta.rglob("*") if p.is_file()}


def test_mcp_stdio_descoberta_previa_aplicacao_e_encerramento(projeto_sintetico):
    pytest.importorskip("mcp")
    import asyncio
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    pasta, pid = projeto_sintetico
    parametros = StdioServerParameters(
        command=sys.executable,
        args=["-m", "abbychess.cli", "--projeto", str(pasta), "ia", "mcp",
              "--raiz-permitida", str(pasta.parent), "--permitir-escrita"],
        env={**os.environ, "PYTHONUTF8": "1"})

    async def exercitar():
        async with stdio_client(parametros) as (leitura, escrita):
            async with ClientSession(leitura, escrita) as sessao:
                await sessao.initialize()
                ferramentas = {t.name for t in (await sessao.list_tools()).tools}
                assert {"capacidades", "paginas", "contexto_pagina", "previa", "aplicar"} <= ferramentas
                retorno = await sessao.call_tool("contexto_pagina", {"pid": pid})
                assert not retorno.isError
                dados = retorno.structuredContent
                regional = await sessao.call_tool("contexto_pagina", {"pid": pid, "regiao": "z0"})
                assert not regional.isError and regional.structuredContent["regiao"]["id"] == "z0"
                texto = dados["texto"]
                proposta = {"versao_contrato": "1.0", "operacao_id": "mcp-teste",
                            "revisao_base": dados["revisao"], "alteracoes": [
                                {"pid": pid, "inicio": 0, "fim": 1, "antes": texto[0],
                                 "depois": "b", "contexto": texto}]}
                previa = await sessao.call_tool("previa", {"proposta": proposta})
                assert not previa.isError and not previa.structuredContent["gravado"]
                inventada = {**proposta, "alteracoes": [{**proposta["alteracoes"][0], "pid": pid + 10000}]}
                invalida = await sessao.call_tool("previa", {"proposta": inventada})
                assert invalida.isError
                from abbychess.projeto import ProjetoDeLivro
                aberto = ProjetoDeLivro.abrir(pasta)
                try:
                    bloqueada = await sessao.call_tool("contexto_pagina", {"pid": pid})
                    assert bloqueada.isError and "feche" in str(bloqueada.content).lower()
                finally:
                    aberto.fechar()
                recusada = await sessao.call_tool("aplicar", {"proposta": proposta})
                assert recusada.isError
                aplicada = await sessao.call_tool("aplicar", {"proposta": proposta, "confirmar": True})
                assert not aplicada.isError and aplicada.structuredContent["gravado"]
    asyncio.run(exercitar())
    historico = json.loads(cli("--projeto", pasta, "--json", "historico", "listar").stdout)["dados"]
    assert historico["itens"][0]["origem"] == "mcp"


def test_mcp_restringe_raizes_e_escrita(projeto_sintetico, tmp_path):
    pytest.importorskip("mcp")
    from abbychess.ia.mcp import criar_servidor

    pasta, _ = projeto_sintetico
    outra = tmp_path / "outra"
    outra.mkdir()
    with pytest.raises(ValueError):
        criar_servidor(pasta, [outra])
    with pytest.raises(ValueError):
        criar_servidor(pasta, [pasta])  # fonte externa fica fora da raiz
    servidor = criar_servidor(pasta, [pasta.parent])
    import asyncio
    ferramentas = asyncio.run(servidor.list_tools())
    assert "aplicar" not in {f.name for f in ferramentas}


def test_mcp_sem_sdk_encerra_sem_contaminar_stdout(projeto_sintetico):
    pasta, _ = projeto_sintetico
    resultado = subprocess.run([sys.executable, "-S", "-m", "abbychess.cli", "--projeto", str(pasta),
                                "ia", "mcp", "--raiz-permitida", str(pasta.parent)],
                               env={**os.environ, "PYTHONUTF8": "1"}, capture_output=True,
                               text=True, encoding="utf-8")
    assert resultado.returncode == 6
    assert resultado.stdout == "" and "MCP" in resultado.stderr


def test_erros_de_inicializacao_mcp_vao_apenas_para_stderr(projeto_sintetico):
    pasta, _ = projeto_sintetico
    argumentos = ["--projeto", pasta, "ia", "mcp"]
    sem_raiz = cli(*argumentos)
    assert sem_raiz.returncode == 2 and sem_raiz.stdout == "" and sem_raiz.stderr
    invalido = cli("--projeto", pasta, "--json", "ia", "mcp", "--raiz-permitida", pasta.parent)
    assert invalido.returncode == 2 and invalido.stdout == "" and invalido.stderr


def test_identidade_legada_sem_escrita_e_fixacao_explicita(projeto_sintetico, tmp_path):
    import shutil

    pasta, pid = projeto_sintetico
    arquivo = pasta / "projeto.json"
    projeto = json.loads(arquivo.read_text(encoding="utf-8"))
    projeto.pop("projeto_id")
    arquivo.write_text(json.dumps(projeto, ensure_ascii=False), encoding="utf-8")
    antes = {p.relative_to(pasta): p.read_bytes() for p in pasta.rglob("*") if p.is_file()}
    base = ["--projeto", pasta, "--json"]
    contexto = json.loads(cli(*base, "ia", "contexto", "--pid", pid).stdout)["dados"]
    assert contexto["projeto_id_tipo"] == "local" and contexto["projeto_id"].startswith("local:sha256:")
    assert antes == {p.relative_to(pasta): p.read_bytes() for p in pasta.rglob("*") if p.is_file()}
    fixado = cli(*base, "projeto", "identificar", "--aplicar")
    assert fixado.returncode == 0, fixado.stdout + fixado.stderr
    dados = json.loads(fixado.stdout)["dados"]
    assert dados["tipo"] == "persistente" and dados["projeto_id"].startswith("urn:uuid:")
    conteudo = arquivo.read_bytes()
    assert json.loads(cli(*base, "projeto", "identificar", "--aplicar").stdout)["dados"] == dados
    assert arquivo.read_bytes() == conteudo
    copia = tmp_path / "copia do projeto"
    shutil.copytree(pasta, copia)
    info = json.loads(cli("--projeto", copia, "--json", "projeto", "info").stdout)["dados"]
    assert info["projeto_id"] == dados["projeto_id"]


def test_agente_recusa_proposta_de_outro_projeto(projeto_sintetico, tmp_path):
    from PIL import Image
    from abbychess.projeto import ProjetoDeLivro

    pasta, pid = projeto_sintetico
    base = ["--projeto", pasta, "--json"]
    dados = json.loads(cli(*base, "ia", "contexto", "--pid", pid).stdout)["dados"]
    fonte = tmp_path / "outra-fonte.png"
    Image.new("RGB", (10, 10), "white").save(fonte)
    outro = ProjetoDeLivro.criar(tmp_path, "Outro projeto sintético", fonte)
    caminho_outro = outro.pasta
    outro.fechar()
    proposta = {"versao_contrato": "1.0", "operacao_id": "projeto-errado",
                "projeto_id": dados["projeto_id"], "revisao_base": dados["revisao"],
                "alteracoes": [{"pid": pid, "inicio": 0, "fim": 1, "antes": "p",
                                "depois": "b", "contexto": dados["texto"]}]}
    arquivo = tmp_path / "proposta.json"
    arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
    resultado = cli("--projeto", caminho_outro, "--json", "ia", "aplicar", "--arquivo", arquivo, "--previa")
    assert resultado.returncode == 4
    assert "outro projeto" in resultado.stdout
