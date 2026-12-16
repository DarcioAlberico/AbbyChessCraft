"""Transações multipágina e retomada em projetos sintéticos."""
import json
import os
import subprocess
import sys

import pytest
from core.box_model import BoxEntry

from abbychess.operacoes import consulta, projetos, transacao


def cli(*args):
    return subprocess.run([sys.executable, "-m", "abbychess.cli", *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, "PYTHONUTF8": "1"})


@pytest.fixture
def pedido_duas_paginas(projeto_sintetico):
    pasta, _ = projeto_sintetico
    with projetos.abrir_edicao(pasta) as projeto:
        projeto.salvar_pagina(0, [BoxEntry(c, 10+i*15, 10, 22+i*15, 30, .9, "net")
                                   for i, c in enumerate("cavalo")])
    propostas = []
    with projetos.abrir_consulta(pasta) as projeto:
        for indice in range(2):
            dados = consulta.consultar(projeto, indice + 1, None)
            texto = dados["texto"]
            propostas.append({"versao_contrato": "1.0", "operacao_id": f"pag-{indice}",
                              "revisao_base": dados["revisao"],
                              "alteracoes": [{"pid": dados["pid"], "inicio": 0, "fim": 1,
                                              "antes": texto[0], "depois": "X", "contexto": texto}]})
    return pasta, {"versao": 1, "operacao_id": "tx-1", "propostas": propostas}


def textos(pasta):
    with projetos.abrir_consulta(pasta) as projeto:
        return [consulta.consultar(projeto, i + 1, None)["texto"] for i in range(2)]


def test_transacao_previa_aplicacao_idempotencia_e_restauracao(pedido_duas_paginas, tmp_path):
    pasta, pedido = pedido_duas_paginas
    arquivo = tmp_path / "pedido.json"
    arquivo.write_text(json.dumps(pedido), encoding="utf-8")
    antes = textos(pasta)
    base = ("--projeto", pasta, "--json", "transacao", "aplicar", "--arquivo", arquivo)
    r = cli(*base, "--previa")
    assert r.returncode == 0, r.stdout + r.stderr
    assert textos(pasta) == antes
    r = cli(*base, "--aplicar")
    assert r.returncode == 0, r.stdout + r.stderr
    assert all(t.startswith("X") for t in textos(pasta))
    repetida = cli(*base, "--aplicar")
    assert repetida.returncode == 0
    assert json.loads(repetida.stdout)["dados"] == json.loads(r.stdout)["dados"]
    pedido["propostas"][0]["alteracoes"][0]["depois"] = "Y"
    arquivo.write_text(json.dumps(pedido), encoding="utf-8")
    assert cli(*base, "--aplicar").returncode == 4
    r = cli("--projeto", pasta, "--json", "transacao", "restaurar", "--operacao-id", "tx-1",
            "--id-restauracao", "restaurar-1", "--aplicar")
    assert r.returncode == 0, r.stdout + r.stderr
    assert textos(pasta) == antes


def test_queda_no_meio_bloqueia_e_recupera(pedido_duas_paginas, monkeypatch):
    from abbychess import gravacao

    pasta, pedido = pedido_duas_paginas
    original = gravacao.gravar_bytes
    contagem = []
    def interromper(caminho, dados):
        if caminho.parent.name == "paginas":
            contagem.append(caminho)
            if len(contagem) == 2:
                raise OSError("queda simulada")
        return original(caminho, dados)
    with projetos.abrir_edicao(pasta) as projeto:
        monkeypatch.setattr(gravacao, "gravar_bytes", interromper)
        with pytest.raises(OSError, match="queda simulada"):
            transacao.aplicar(projeto, pedido, True)
    monkeypatch.setattr(gravacao, "gravar_bytes", original)
    with pytest.raises(gravacao.ConflitoDeTrava):
        textos(pasta)
    from abbychess.projeto import ProjetoDeLivro, ProjetoInvalido
    with pytest.raises(ProjetoInvalido, match="pendente"):
        ProjetoDeLivro.abrir(pasta)
    r = cli("--projeto", pasta, "--json", "historico", "recuperar")
    assert r.returncode == 0, r.stdout + r.stderr
    assert all(t.startswith("X") for t in textos(pasta))


def test_transacao_recusa_todas_se_uma_pagina_esta_obsoleta(pedido_duas_paginas):
    from abbychess.gravacao import ConflitoDeTrava

    pasta, pedido = pedido_duas_paginas
    antes = textos(pasta)
    pedido["propostas"][1]["revisao_base"] = "sha256:invalida"
    with projetos.abrir_edicao(pasta) as projeto:
        with pytest.raises(ConflitoDeTrava):
            transacao.aplicar(projeto, pedido, True)
    assert textos(pasta) == antes


def test_queda_real_de_processo_e_recuperacao(pedido_duas_paginas, tmp_path):
    pasta, pedido = pedido_duas_paginas
    arquivo = tmp_path / "transacao.json"
    arquivo.write_text(json.dumps(pedido), encoding="utf-8")
    programa = '''
import json, os, sys
from abbychess import gravacao
from abbychess.operacoes import projetos, transacao
original = gravacao.gravar_bytes
contagem = []
def gravar(caminho, dados):
    if caminho.parent.name == "paginas":
        contagem.append(caminho)
        if len(contagem) == 2:
            os._exit(23)
    return original(caminho, dados)
gravacao.gravar_bytes = gravar
with projetos.abrir_edicao(sys.argv[1]) as projeto:
    transacao.aplicar(projeto, json.load(open(sys.argv[2], encoding="utf-8")), True)
'''
    filho = subprocess.run([sys.executable, "-c", programa, str(pasta), str(arquivo)],
                           capture_output=True, env={**os.environ, "PYTHONUTF8": "1"}, timeout=30)
    assert filho.returncode == 23, filho.stderr.decode("utf-8", errors="replace")
    recuperacao = cli("--projeto", pasta, "--json", "historico", "recuperar")
    assert recuperacao.returncode == 0, recuperacao.stdout + recuperacao.stderr
    assert all(t.startswith("X") for t in textos(pasta))


def test_snapshot_corrompido_impede_recuperacao_sem_gravacoes_adicionais(pedido_duas_paginas, monkeypatch):
    from abbychess import gravacao
    from abbychess.operacoes import revisoes

    pasta, pedido = pedido_duas_paginas
    original = gravacao.gravar_bytes
    contagem = []
    def interromper(caminho, dados):
        if caminho.parent.name == "paginas":
            contagem.append(caminho)
            if len(contagem) == 2:
                raise OSError("queda simulada")
        return original(caminho, dados)
    with projetos.abrir_edicao(pasta) as projeto:
        monkeypatch.setattr(gravacao, "gravar_bytes", interromper)
        with pytest.raises(OSError):
            transacao.aplicar(projeto, pedido, True)
    monkeypatch.setattr(gravacao, "gravar_bytes", original)
    arquivos = sorted((pasta / "paginas").glob("p*.json"))
    antes = [p.read_bytes() for p in arquivos]
    operacao = pasta / revisoes.PASTA / revisoes.chave_de(pedido["operacao_id"])
    snapshot = next(operacao.glob("depois-*.json"))
    snapshot.write_text("{}", encoding="utf-8")
    r = cli("--projeto", pasta, "--json", "historico", "recuperar")
    assert r.returncode != 0
    assert [p.read_bytes() for p in arquivos] == antes
    assert (pasta / revisoes.PASTA / revisoes.PENDENTE).exists()


def test_queda_antes_do_ponteiro_repeticao_retoma(pedido_duas_paginas, monkeypatch):
    from abbychess import gravacao

    pasta, pedido = pedido_duas_paginas
    antes = textos(pasta)
    original = gravacao.gravar_json
    def interromper(caminho, dados):
        if caminho.name == "pendente.json":
            raise OSError("falha antes do ponteiro")
        return original(caminho, dados)
    with projetos.abrir_edicao(pasta) as projeto:
        monkeypatch.setattr(gravacao, "gravar_json", interromper)
        with pytest.raises(OSError, match="antes do ponteiro"):
            transacao.aplicar(projeto, pedido, True)
    monkeypatch.setattr(gravacao, "gravar_json", original)
    assert textos(pasta) == antes
    with projetos.abrir_edicao(pasta) as projeto:
        resultado = transacao.aplicar(projeto, pedido, True)
    assert resultado["gravado"] and all(t.startswith("X") for t in textos(pasta))


def test_receita_retomada_idempotente(pedido_duas_paginas, monkeypatch):
    from abbychess.operacoes import edicao, receitas

    pasta, pedido = pedido_duas_paginas
    receita = {"versao": 1, "receita_id": "receita-1", "politica": "parar",
               "etapas": [{"tipo": "texto", "proposta": p} for p in pedido["propostas"]]}
    original = edicao.aplicar
    chamadas = []
    def falhar_segunda(projeto, proposta, origem):
        chamadas.append(proposta["operacao_id"])
        if len(chamadas) == 2:
            raise OSError("falha simulada")
        return original(projeto, proposta, origem)
    with projetos.abrir_edicao(pasta) as projeto:
        monkeypatch.setattr(edicao, "aplicar", falhar_segunda)
        parcial = receitas.executar(projeto, receita, True)
    assert [e["estado"] for e in parcial["etapas"]] == ["concluida", "falhou"]
    monkeypatch.setattr(edicao, "aplicar", original)
    with projetos.abrir_edicao(pasta) as projeto:
        final = receitas.executar(projeto, receita, True)
        repetida = receitas.executar(projeto, receita, True)
    assert final["concluida"] and repetida == final
    assert all(t.startswith("X") for t in textos(pasta))


def test_receita_cli_politica_continuar_informa_resultado_parcial(pedido_duas_paginas, tmp_path):
    pasta, pedido = pedido_duas_paginas
    pedido["propostas"][0]["revisao_base"] = "desatualizada"
    receita = {"versao": 1, "receita_id": "receita-parcial", "politica": "continuar",
               "etapas": [{"tipo": "texto", "proposta": p} for p in pedido["propostas"]]}
    arquivo = tmp_path / "receita.json"
    arquivo.write_text(json.dumps(receita), encoding="utf-8")
    r = cli("--projeto", pasta, "--json", "receita", "executar", "--arquivo", arquivo, "--aplicar")
    assert r.returncode == 7, r.stdout + r.stderr
    resultado = json.loads(r.stdout)
    assert not resultado["ok"]
    assert [e["estado"] for e in resultado["dados"]["etapas"]] == ["falhou", "concluida"]
    r = cli("--projeto", pasta, "--json", "receita", "status", "--receita-id", "receita-parcial")
    assert r.returncode == 0 and json.loads(r.stdout)["dados"]["concluida"] is False


def test_receita_retoma_apos_queda_entre_edicao_e_registro(pedido_duas_paginas, monkeypatch):
    from abbychess import gravacao
    from abbychess.operacoes import receitas

    pasta, pedido = pedido_duas_paginas
    receita = {"versao": 1, "receita_id": "receita-queda", "politica": "parar",
               "etapas": [{"tipo": "texto", "proposta": p} for p in pedido["propostas"]]}
    original = gravacao.gravar_json
    def interromper(caminho, dados):
        if caminho.parent.name == ".cli-receitas" and any(e["estado"] == "concluida" for e in dados["etapas"]):
            raise OSError("queda no registro")
        return original(caminho, dados)
    with projetos.abrir_edicao(pasta) as projeto:
        monkeypatch.setattr(gravacao, "gravar_json", interromper)
        with pytest.raises(OSError, match="queda no registro"):
            receitas.executar(projeto, receita, True)
    monkeypatch.setattr(gravacao, "gravar_json", original)
    with projetos.abrir_edicao(pasta) as projeto:
        resultado = receitas.executar(projeto, receita, True)
    assert resultado["concluida"]
    assert all(t.startswith("X") for t in textos(pasta))


def test_lexico_revisao_e_escopo_do_livro(projeto_sintetico):
    pasta, _ = projeto_sintetico
    base = ("--projeto", pasta, "--json", "lexico")
    lista = json.loads(cli(*base, "listar").stdout)["dados"]
    previa = cli(*base, "adicionar", "Capablanca", "--revisao", lista["revisao"], "--previa")
    assert previa.returncode == 0, previa.stdout + previa.stderr
    assert json.loads(cli(*base, "listar").stdout)["dados"]["total"] == 0
    r = cli(*base, "adicionar", "Capablanca", "--revisao", lista["revisao"], "--aplicar")
    assert r.returncode == 0, r.stdout + r.stderr
    assert cli(*base, "remover", "capablanca", "--revisao", lista["revisao"], "--aplicar").returncode == 4
    nova = json.loads(cli(*base, "listar").stdout)["dados"]
    assert nova["itens"] == ["capablanca"]
    assert cli(*base, "remover", "capablanca", "--revisao", nova["revisao"], "--aplicar").returncode == 0


def test_padroes_ensinar_e_remover(projeto_sintetico):
    pasta, pid = projeto_sintetico
    base = ("--projeto", pasta, "--json")
    dados = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
    gid = next(u["gid"] for u in dados["unidades"] if u["gid"] is not None)
    args = ("padroes", "ensinar", "--pid", pid, "--gid", gid, "--caractere", "p", "--revisao", dados["revisao"])
    r = cli(*base, *args, "--aplicar")
    assert r.returncode == 0, r.stdout + r.stderr
    caminho = json.loads(r.stdout)["dados"]["caminho"]
    lista = json.loads(cli(*base, "padroes", "listar").stdout)["dados"]
    assert lista["total"] == 1 and lista["itens"][0]["caminho"] == caminho
    assert cli(*base, "padroes", "remover", "--caminho", caminho, "--sha256", "invalido", "--aplicar").returncode == 4
    assert cli(*base, "padroes", "remover", "--caminho", caminho, "--sha256", lista["itens"][0]["sha256"], "--aplicar").returncode == 0
    assert json.loads(cli(*base, "padroes", "listar").stdout)["dados"]["total"] == 0


def test_validacao_e_migracao_explicita(tmp_path):
    import shutil
    from tests.ajudantes import FIXTURE

    pasta = tmp_path / "projeto_v1"
    shutil.copytree(FIXTURE, pasta)
    projeto_json = pasta / "projeto.json"
    antes = projeto_json.read_bytes()
    base = ("--projeto", pasta, "--json", "projeto")
    r = cli(*base, "validar")
    assert r.returncode == 0, r.stdout + r.stderr
    assert projeto_json.read_bytes() == antes
    r = cli(*base, "migrar", "--aplicar")
    assert r.returncode == 0, r.stdout + r.stderr
    dados = json.loads(r.stdout)["dados"]
    assert dados["versao_anterior"] == 1 and dados["versao"] >= 2
    assert dados["backups"] and dados["gravado"] is True
    r = cli(*base, "migrar", "--aplicar")
    assert r.returncode == 0, r.stdout + r.stderr
    dados = json.loads(r.stdout)["dados"]
    assert dados["versao_anterior"] == dados["versao"] and dados["gravado"] is False
