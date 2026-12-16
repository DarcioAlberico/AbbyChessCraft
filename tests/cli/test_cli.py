"""Testes de processo da interface de consulta."""
import json
import os
from pathlib import Path
import subprocess
import sys


def cli(*args):
    env = {**os.environ, "PYTHONUTF8": "1"}
    return subprocess.run([sys.executable, "-m", "abbychess.cli", *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8", env=env)


def test_versao_e_erro():
    resultado = cli("--json", "versao")
    assert resultado.returncode == 0
    assert json.loads(resultado.stdout)["versao_contrato"] == "1.0"
    resultado = cli("--projeto", "não existe", "--json", "projeto", "info")
    assert resultado.returncode == 3
    assert not json.loads(resultado.stdout)["ok"]


def test_consulta_nao_modifica_projeto(tmp_path):
    from PIL import Image
    from abbychess.projeto import ProjetoDeLivro

    pasta = tmp_path / "Livros com acentuação"
    pasta.mkdir()
    fonte = pasta / "fonte.png"
    Image.new("RGB", (10, 10), "white").save(fonte)
    projeto = ProjetoDeLivro.criar(pasta, "Livro sintético", fonte)
    caminho = projeto.pasta
    projeto.fechar()
    antes = {p.relative_to(caminho): p.read_bytes() for p in caminho.rglob("*") if p.is_file()}
    resultado = cli("--projeto", caminho, "--json", "projeto", "paginas")
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    itens = json.loads(resultado.stdout)["dados"]["itens"]
    assert len(itens) == 1
    resultado = cli("--projeto", caminho, "--json", "pagina", "mostrar", "--pid", itens[0]["pid"])
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert json.loads(resultado.stdout)["dados"]["pagina"] == 1
    depois = {p.relative_to(caminho): p.read_bytes() for p in caminho.rglob("*") if p.is_file()}
    assert antes == depois


def test_texto_busca_contexto_e_revisao(tmp_path):
    from PIL import Image
    from core.box_model import BoxEntry
    from abbychess.projeto import ProjetoDeLivro

    fonte = tmp_path / "fonte.png"
    Image.new("RGB", (200, 100), "white").save(fonte)
    projeto = ProjetoDeLivro.criar(tmp_path, "Sintético", fonte)
    caminho = projeto.pasta
    boxes = [BoxEntry(c, 10 + i * 15, 10, 20 + i * 15, 30, 0.9, "net")
             for i, c in enumerate("cavalo")]
    projeto.salvar_pagina(0, boxes)
    projeto.fechar()
    base = ["--projeto", caminho, "--json", "texto"]
    resposta = cli(*base, "mostrar", "--pagina", 1)
    assert resposta.returncode == 0, resposta.stdout + resposta.stderr
    dados = json.loads(resposta.stdout)["dados"]
    assert dados["texto"] == "cavalo"
    assert len(dados["unidades"]) == len(dados["texto"])
    assert isinstance(dados["unidades"][0]["gid"], str)
    revisao = dados["revisao"]
    assert json.loads(cli(*base, "mostrar", "--pagina", 1).stdout)["revisao"] == revisao
    busca = cli(*base, "buscar", "--pagina", 1, "val")
    assert json.loads(busca.stdout)["dados"]["itens"][0]["inicio"] == 2
    contexto = cli(*base, "contexto", "--pagina", 1, "--inicio", 2, "--fim", 5,
                   "--margem", 0, "--revisao", revisao)
    assert json.loads(contexto.stdout)["dados"]["texto"] == "val"
    conflito = cli(*base, "contexto", "--pagina", 1, "--inicio", 2, "--fim", 5,
                   "--revisao", "sha256:antiga")
    assert conflito.returncode == 5


def test_pagina_futura_nao_e_tratada_como_vazia(tmp_path):
    from PIL import Image
    from abbychess.projeto import ProjetoDeLivro

    fonte = tmp_path / "fonte.png"
    Image.new("RGB", (10, 10), "white").save(fonte)
    projeto = ProjetoDeLivro.criar(tmp_path, "Sintético", fonte)
    caminho = projeto.pasta
    pid = projeto.ordem.pid_em(0)
    projeto.fechar()
    (caminho / "paginas" / f"p{pid}.json").write_text(
        json.dumps({"versao": 999, "pid": pid, "indice": 0}), encoding="utf-8")
    resultado = cli("--projeto", caminho, "--json", "texto", "mostrar", "--pagina", 1)
    assert resultado.returncode != 0
    assert not json.loads(resultado.stdout)["ok"]


def test_fixture_sintetica_e_contrato(projeto_sintetico):
    caminho, pid = projeto_sintetico
    antes = {p.relative_to(caminho): p.read_bytes() for p in caminho.rglob("*") if p.is_file()}
    resultado = cli("--projeto", caminho, "--json", "texto", "mostrar", "--pid", pid)
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert resultado.stderr == ""
    envelope = json.loads(resultado.stdout)
    assert set(envelope) == {"versao_contrato", "ok", "dados", "avisos", "erro", "revisao", "operacao_id"}
    assert envelope["versao_contrato"] == "1.0" and envelope["ok"] is True
    assert envelope["erro"] is None and envelope["avisos"] == []
    dados = envelope["dados"]
    assert dados["pagina"] == 2 and dados["pid"] == pid
    assert "pharmacia" in dados["texto"] and "é" in dados["texto"]
    assert "é" in resultado.stdout
    assert any(u["tipo"] == "virtual" for u in dados["unidades"])
    assert envelope["revisao"] == dados["revisao"]
    pagina = cli("--projeto", caminho, "--json", "pagina", "mostrar", "--pagina", 2)
    assert json.loads(pagina.stdout)["dados"]["conteudo"]["diagramas"][0]["id"] == "d0"
    assert antes == {p.relative_to(caminho): p.read_bytes() for p in caminho.rglob("*") if p.is_file()}


def test_erros_de_argumentos_produzem_envelope_json():
    resultado = cli("--json", "pagina", "mostrar", "--pagina", "abc")
    assert resultado.returncode == 2
    assert resultado.stderr == ""
    resposta = json.loads(resultado.stdout)
    assert resposta["ok"] is False and resposta["dados"] is None
    assert resposta["erro"]["codigo"] == 2


def test_esquema_documenta_envelopes_de_sucesso_e_erro():
    esquema = json.loads((Path(__file__).resolve().parents[2] / "docs" /
                          "cli-envelope.schema.json").read_text(encoding="utf-8"))
    respostas = [cli("--json", "versao"), cli("--json", "pagina", "mostrar")]
    for resultado in respostas:
        resposta = json.loads(resultado.stdout)
        assert set(esquema["required"]) <= set(resposta)
        assert resposta["versao_contrato"] == esquema["properties"]["versao_contrato"]["const"]
        assert isinstance(resposta["ok"], bool) and isinstance(resposta["avisos"], list)
        assert (isinstance(resposta["dados"], dict) and resposta["erro"] is None) if resposta["ok"] else (
            resposta["dados"] is None and isinstance(resposta["erro"], dict))


def instantaneo(caminho):
    return {p.relative_to(caminho): (p.stat().st_mtime_ns, p.read_bytes())
            for p in caminho.rglob("*") if p.is_file()}


def test_consultas_em_projeto_v1_nao_migram_nem_limpam(tmp_path):
    import fitz
    from core.box_model import BoxEntry

    pasta = tmp_path / "projeto antigo com acento é"
    (pasta / "paginas").mkdir(parents=True)
    pdf = fitz.open()
    pdf.new_page()
    pdf.save(pasta / "fonte.pdf")
    pdf.close()
    (pasta / "projeto.json").write_text(json.dumps({
        "nome": "Projeto sintético", "fonte": "fonte.pdf", "versao": 1,
        "criado": "2026-01-01T00:00:00+00:00",
    }, ensure_ascii=False), encoding="utf-8")
    caixa = BoxEntry("é", 10, 10, 20, 30, 0.9, "net")
    (pasta / "paginas" / "0001.json").write_text(json.dumps({
        "pagina": 1, "boxes": [list(caixa.as_state())]}, ensure_ascii=False), encoding="utf-8")
    (pasta / "resto.json.tmp").write_text("pendente", encoding="utf-8")
    antes = instantaneo(pasta)
    for comando in (("projeto", "info"), ("projeto", "paginas"),
                    ("pagina", "mostrar", "--pagina", "1")):
        resposta = cli("--projeto", pasta, "--json", *comando)
        assert resposta.returncode == 0, resposta.stdout + resposta.stderr
        assert json.loads(resposta.stdout)["ok"]
        assert instantaneo(pasta) == antes
    assert not (pasta / "backup-v1").exists()


def test_consultas_em_projeto_futuro_nao_gravam(projeto_sintetico):
    pasta, pid = projeto_sintetico
    arquivo = pasta / "projeto.json"
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    dados["versao"] = 999
    arquivo.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    (pasta / "resto.json.tmp").write_text("pendente", encoding="utf-8")
    antes = instantaneo(pasta)
    for comando in (("projeto", "info"), ("projeto", "paginas"),
                    ("pagina", "mostrar", "--pid", str(pid))):
        resposta = cli("--projeto", pasta, "--json", *comando)
        assert resposta.returncode == 0, resposta.stdout + resposta.stderr
        envelope = json.loads(resposta.stdout)
        assert envelope["ok"]
        if comando == ("projeto", "info"):
            assert envelope["dados"]["somente_leitura"]
            assert envelope["dados"]["projeto"]["versao"] == 999
        assert instantaneo(pasta) == antes


def test_paginacao_e_acesso_por_posicao_ou_pid(projeto_sintetico):
    pasta, pid = projeto_sintetico
    base = ["--projeto", pasta, "--json"]
    primeira = json.loads(cli(*base, "projeto", "paginas", "--limite", 1).stdout)["dados"]
    segunda = json.loads(cli(*base, "projeto", "paginas", "--limite", 1,
                             "--cursor", primeira["proximo_cursor"]).stdout)["dados"]
    assert primeira["total"] == 2 and segunda["proximo_cursor"] is None
    assert segunda["itens"][0]["pagina"] == 2 and segunda["itens"][0]["pid"] == pid
    por_pid = json.loads(cli(*base, "pagina", "mostrar", "--pid", pid).stdout)["dados"]
    por_numero = json.loads(cli(*base, "pagina", "mostrar", "--pagina", 2).stdout)["dados"]
    texto = json.loads(cli(*base, "texto", "mostrar", "--pagina", 2).stdout)["dados"]
    assert por_pid["revisao"] == texto["revisao"]
    # gravado_em é gerado na serialização e pode atravessar um segundo.
    por_pid["conteudo"].pop("gravado_em")
    por_numero["conteudo"].pop("gravado_em")
    assert por_pid == por_numero


def test_descoberta_e_diagnostico(projeto_sintetico):
    pasta, _ = projeto_sintetico
    versao = json.loads(cli("--json", "versao").stdout)["dados"]
    assert versao["contrato"] == "1.0" and "core_disponivel" in versao
    capacidades = json.loads(cli("--json", "capacidades").stdout)["dados"]
    assert capacidades["disponibilidade"]["projeto info"]
    assert capacidades["permissoes"]["escrita"] is True
    diagnostico = cli("--projeto", pasta, "--json", "diagnostico")
    assert diagnostico.returncode == 0, diagnostico.stdout + diagnostico.stderr
    assert json.loads(diagnostico.stdout)["dados"]["projeto"]["espaco_livre_bytes"] > 0


def test_help_sem_dependencias_opcionais():
    resultado = subprocess.run([sys.executable, "-S", "-m", "abbychess.cli", "--help"],
                               capture_output=True, text=True, encoding="utf-8")
    assert resultado.returncode == 0
    assert "projeto" in resultado.stdout and "pagina" in resultado.stdout


def test_navegacao_estruturada_e_livro(projeto_sintetico):
    pasta, pid = projeto_sintetico
    base = ["--projeto", pasta, "--json"]
    for acao in ("regioes", "glifos", "diagramas"):
        resultado = cli(*base, "pagina", acao, "--pid", pid, "--limite", 2)
        assert resultado.returncode == 0, resultado.stdout + resultado.stderr
        dados = json.loads(resultado.stdout)["dados"]
        assert dados["pagina"] == 2 and dados["pid"] == pid
        assert dados["revisao"].startswith("sha256:") and len(dados["itens"]) <= 2
    glifos = json.loads(cli(*base, "pagina", "glifos", "--pid", pid,
                            "--cursor", 9).stdout)["dados"]["itens"]
    assert glifos[0]["virtual"] and isinstance(glifos[0]["gid"], str)
    regioes = json.loads(cli(*base, "pagina", "regioes", "--pid", pid).stdout)["dados"]
    assert regioes["itens"][0]["id"] == "z0"
    for acao in ("resumo", "sequencia", "pendencias"):
        resultado = cli(*base, "livro", acao)
        assert resultado.returncode == 0, resultado.stdout + resultado.stderr
        assert json.loads(resultado.stdout)["dados"]["fonte_conteudo"] == "ocr"
    sequencia = json.loads(cli(*base, "livro", "sequencia", "--limite", 1,
                               "--cursor", 1).stdout)["dados"]
    assert sequencia["itens"][0]["pid"] == pid and sequencia["proximo_cursor"] is None


def test_imagem_recorte_e_protecao_de_destino(projeto_sintetico, tmp_path):
    from PIL import Image

    pasta, pid = projeto_sintetico
    antes = instantaneo(pasta)
    saida = tmp_path / "recorte com acento é.png"
    comando = ["--projeto", pasta, "--json", "pagina", "imagem", "--pid", pid,
               "--saida", saida, "--recorte", 10, 20, 50, 70]
    resultado = cli(*comando)
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert Image.open(saida).size == (40, 50)
    assert json.loads(resultado.stdout)["dados"]["pid"] == pid
    original = saida.read_bytes()
    assert cli(*comando).returncode != 0
    assert saida.read_bytes() == original and instantaneo(pasta) == antes
    bloqueado = cli("--projeto", pasta, "--json", "pagina", "imagem", "--pid", pid,
                    "--saida", pasta / "teste.png")
    assert bloqueado.returncode == 5 and not (pasta / "teste.png").exists()


def test_paginacao_de_texto_preserva_offsets(projeto_sintetico):
    pasta, pid = projeto_sintetico
    base = ["--projeto", pasta, "--json", "texto", "mostrar", "--pid", pid]
    completo = json.loads(cli(*base).stdout)["dados"]
    partes = []
    cursor = 0
    while cursor is not None:
        resposta = cli(*base, "--cursor", cursor, "--limite", 2)
        assert resposta.returncode == 0, resposta.stdout + resposta.stderr
        dados = json.loads(resposta.stdout)["dados"]
        assert dados["revisao"] == completo["revisao"]
        assert all(u["inicio"] >= cursor for u in dados["unidades"])
        partes.append(dados["texto"])
        cursor = dados["proximo_cursor"]
    assert "".join(partes) == completo["texto"]


def test_unicode_figurina_repeticao_e_gid_grande(projeto_sintetico):
    from core.box_model import BoxEntry
    from abbychess.modelo import Box, Decisoes
    from abbychess.projeto import ProjetoDeLivro

    pasta, pid = projeto_sintetico
    projeto = ProjetoDeLivro.abrir(pasta)
    try:
        pagina = projeto.carregar_modelo(1)
        base_gid = 2**53 + 100
        caracteres = "e\u0301😀♘e\u0301"
        pagina.boxes = [Box(base_gid + i, BoxEntry(c, 10 + i * 15, 10,
                                                   22 + i * 15, 30, 0.9, "net"))
                        for i, c in enumerate(caracteres)]
        pagina.decisoes = Decisoes()
        projeto.salvar_modelo(pagina)
    finally:
        assert projeto.fechar()
    base = ["--projeto", pasta, "--json", "texto"]
    resultado = cli(*base, "mostrar", "--pid", pid)
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    dados = json.loads(resultado.stdout)["dados"]
    assert "😀" in dados["texto"] and "♘" in dados["texto"] and "\u0301" in dados["texto"]
    assert all(isinstance(u["gid"], str) for u in dados["unidades"] if u["gid"] is not None)
    assert any(int(u["gid"]) > 2**53 for u in dados["unidades"] if u["gid"] is not None)
    assert "".join(u["texto"] for u in dados["unidades"]) == dados["texto"]
    busca = cli(*base, "buscar", "--pid", pid, "e")
    assert json.loads(busca.stdout)["dados"]["total"] == 2


def test_consulta_recusa_projeto_aberto_e_retorna_apos_fechar(projeto_sintetico):
    from abbychess.projeto import ProjetoDeLivro

    pasta, pid = projeto_sintetico
    projeto = ProjetoDeLivro.abrir(pasta)
    try:
        antes = instantaneo(pasta)
        resultado = cli("--projeto", pasta, "--json", "texto", "mostrar", "--pid", pid)
        assert resultado.returncode == 4
        assert json.loads(resultado.stdout)["erro"]["codigo"] == 4
        assert instantaneo(pasta) == antes
    finally:
        assert projeto.fechar()
    assert cli("--projeto", pasta, "--json", "texto", "mostrar", "--pid", pid).returncode == 0


def test_reserva_de_consulta_impede_outra_abertura_para_gravar(projeto_sintetico):
    from abbychess.operacoes.projetos import abrir_consulta

    pasta, _ = projeto_sintetico
    antes = instantaneo(pasta)
    codigo = ("import sys; from abbychess.projeto import ProjetoDeLivro; "
              "p=ProjetoDeLivro.abrir(sys.argv[1]); "
              "print('leitura' if p.somente_leitura else 'gravacao'); p.fechar()")
    with abrir_consulta(pasta):
        resultado = subprocess.run([sys.executable, "-c", codigo, str(pasta)],
                                   capture_output=True, text=True, encoding="utf-8")
        assert resultado.returncode == 0, resultado.stderr
        assert resultado.stdout.strip() == "leitura"
        assert instantaneo(pasta) == antes


def test_revisao_muda_depois_de_alteracao(projeto_sintetico):
    from core.box_model import BoxEntry
    from abbychess.projeto import ProjetoDeLivro

    pasta, pid = projeto_sintetico
    base = ["--projeto", pasta, "--json", "texto", "mostrar", "--pid", pid]
    anterior = json.loads(cli(*base).stdout)["revisao"]
    projeto = ProjetoDeLivro.abrir(pasta)
    try:
        projeto.salvar_pagina(1, [BoxEntry("X", 1, 1, 10, 20, 0.9, "net")])
    finally:
        assert projeto.fechar()
    novo = json.loads(cli(*base).stdout)["revisao"]
    assert anterior != novo


def test_consulta_respeita_trava_de_versao_anterior(projeto_sintetico):
    from abbychess import gravacao

    pasta, pid = projeto_sintetico
    fd = os.open(pasta / gravacao.ARQUIVO_DA_TRAVA, os.O_RDWR)
    try:
        gravacao._travar(fd)
        resultado = cli("--projeto", pasta, "--json", "pagina", "mostrar", "--pid", pid)
        assert resultado.returncode == 4
    finally:
        os.close(fd)


def test_reserva_e_liberada_apos_falha_na_abertura(projeto_sintetico):
    from abbychess import gravacao
    from abbychess.operacoes.projetos import abrir_consulta
    import pytest

    pasta, _ = projeto_sintetico
    arquivo = pasta / "projeto.json"
    original = arquivo.read_bytes()
    arquivo.write_text("{", encoding="utf-8")
    try:
        with pytest.raises(ValueError), abrir_consulta(pasta):
            pass
        assert not gravacao.protegida(pasta)
        reserva = gravacao.tomar_para_consulta(pasta)
        gravacao.soltar_consulta(reserva)
    finally:
        arquivo.write_bytes(original)


def test_interrupcao_ao_travar_legado_libera_reserva(projeto_sintetico, monkeypatch):
    from abbychess import gravacao
    import pytest

    pasta, _ = projeto_sintetico
    travar = gravacao._travar
    chamadas = 0

    def interromper(fd):
        nonlocal chamadas
        chamadas += 1
        if chamadas == 2:
            raise KeyboardInterrupt()
        travar(fd)

    monkeypatch.setattr(gravacao, "_travar", interromper)
    with pytest.raises(KeyboardInterrupt):
        gravacao.tomar_para_consulta(pasta)
    monkeypatch.setattr(gravacao, "_travar", travar)
    reserva = gravacao.tomar_para_consulta(pasta)
    gravacao.soltar_consulta(reserva)


def test_previa_de_proposta_nao_grava_e_recusa_revisao_antiga(projeto_sintetico, tmp_path):
    pasta, pid = projeto_sintetico
    base = ["--projeto", pasta, "--json"]
    consulta = cli(*base, "texto", "mostrar", "--pid", pid)
    dados = json.loads(consulta.stdout)["dados"]
    texto, revisao = dados["texto"], dados["revisao"]
    inicio = texto.index("p")
    proposta = {"versao_contrato": "1.0", "operacao_id": "teste-001",
                "revisao_base": revisao,
                "alteracoes": [{"pid": pid, "inicio": inicio, "fim": inicio + 1,
                                "antes": "p", "depois": "b", "contexto": texto}]}
    arquivo = tmp_path / "proposta.json"
    arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
    antes = instantaneo(pasta)
    resultado = cli(*base, "texto", "aplicar", "--arquivo", arquivo, "--previa")
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    envelope = json.loads(resultado.stdout)
    assert envelope["operacao_id"] == "teste-001"
    assert envelope["dados"]["texto_resultante"] == "b" + texto[1:]
    assert envelope["dados"]["gravado"] is False
    assert instantaneo(pasta) == antes
    proposta["revisao_base"] = "sha256:antiga"
    arquivo.write_text(json.dumps(proposta), encoding="utf-8")
    assert cli(*base, "texto", "aplicar", "--arquivo", arquivo, "--previa").returncode == 4
    assert instantaneo(pasta) == antes


def test_previa_recusa_antes_e_contexto_incorretos(projeto_sintetico, tmp_path):
    pasta, pid = projeto_sintetico
    base = ["--projeto", pasta, "--json"]
    dados = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
    proposta = {"versao_contrato": "1.0", "operacao_id": "teste-002",
                "revisao_base": dados["revisao"],
                "alteracoes": [{"pid": pid, "inicio": 0, "fim": 1, "antes": "X",
                                "depois": "b", "contexto": dados["texto"]}]}
    arquivo = tmp_path / "proposta.json"
    arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
    assert cli(*base, "texto", "aplicar", "--arquivo", arquivo, "--previa").returncode == 5
    proposta["alteracoes"][0].update(antes=dados["texto"][0], contexto="inexistente")
    arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
    assert cli(*base, "texto", "aplicar", "--arquivo", arquivo, "--previa").returncode == 5


def test_previa_recusa_multiplas_paginas_e_intervalos_sobrepostos(projeto_sintetico, tmp_path):
    pasta, pid = projeto_sintetico
    base = ["--projeto", pasta, "--json"]
    dados = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
    item = {"pid": pid, "inicio": 0, "fim": 1, "antes": dados["texto"][0],
            "depois": "b", "contexto": dados["texto"]}
    proposta = {"versao_contrato": "1.0", "operacao_id": "teste-003",
                "revisao_base": dados["revisao"], "alteracoes": [item, dict(item)]}
    arquivo = tmp_path / "proposta.json"
    arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
    assert cli(*base, "texto", "aplicar", "--arquivo", arquivo, "--previa").returncode == 5
    proposta["alteracoes"][1]["pid"] = pid + 1
    arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
    assert cli(*base, "texto", "aplicar", "--arquivo", arquivo, "--previa").returncode == 5


def test_previa_insercao_e_remocao(projeto_sintetico, tmp_path):
    pasta, pid = projeto_sintetico
    base = ["--projeto", pasta, "--json"]
    dados = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
    texto = dados["texto"]
    arquivo = tmp_path / "proposta.json"
    antes = instantaneo(pasta)
    for inicio, fim, substituto in ((1, 1, "z"), (1, 2, "")):
        proposta = {"versao_contrato": "1.0", "operacao_id": "teste",
                    "revisao_base": dados["revisao"],
                    "alteracoes": [{"pid": pid, "inicio": inicio, "fim": fim,
                                    "antes": texto[inicio:fim], "depois": substituto,
                                    "contexto": texto}]}
        arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
        resultado = cli(*base, "texto", "aplicar", "--arquivo", arquivo, "--previa")
        assert resultado.returncode == 0, resultado.stdout + resultado.stderr
        assert json.loads(resultado.stdout)["dados"]["texto_resultante"] == (
            texto[:inicio] + substituto + texto[fim:])
    assert instantaneo(pasta) == antes


def test_aplicar_idempotente_e_restaurar(projeto_sintetico, tmp_path):
    pasta, pid = projeto_sintetico
    base = ["--projeto", pasta, "--json"]
    dados = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
    texto = dados["texto"]
    proposta = {"versao_contrato": "1.0", "operacao_id": "editar-teste",
                "revisao_base": dados["revisao"],
                "alteracoes": [{"pid": pid, "inicio": 0, "fim": 1,
                                "antes": texto[0], "depois": "b", "contexto": texto}]}
    arquivo = tmp_path / "proposta.json"
    arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
    comando = [*base, "texto", "aplicar", "--arquivo", arquivo, "--aplicar"]
    resposta = cli(*comando)
    assert resposta.returncode == 0, resposta.stdout + resposta.stderr
    resultado = json.loads(resposta.stdout)["dados"]
    assert resultado["gravado"] and resultado["revisao"] != dados["revisao"]
    atual = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
    assert atual["texto"] == "b" + texto[1:]
    assert atual["revisao"] == resultado["revisao"]
    glifos = json.loads(cli(*base, "pagina", "glifos", "--pid", pid).stdout)["dados"]["itens"]
    assert all(not g["revisado"] for g in glifos[1:] if not g["virtual"])
    repetida = cli(*comando)
    assert repetida.returncode == 0 and json.loads(repetida.stdout)["dados"] == resultado
    restaurada = cli(*base, "historico", "restaurar", "--operacao-id", "editar-teste",
                      "--id-restauracao", "voltar-teste", "--revisao", atual["revisao"], "--aplicar")
    assert restaurada.returncode == 0, restaurada.stdout + restaurada.stderr
    depois = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
    assert depois["texto"] == texto
    historico = json.loads(cli(*base, "historico", "listar").stdout)["dados"]
    assert historico["total"] == 2


def test_queda_entre_pagina_e_resumo_exige_recuperacao(projeto_sintetico, tmp_path):
    from abbychess.projeto import ProjetoDeLivro

    pasta, pid = projeto_sintetico
    base = ["--projeto", pasta, "--json"]
    dados = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
    texto = dados["texto"]
    proposta = {"versao_contrato": "1.0", "operacao_id": "queda-teste",
                "revisao_base": dados["revisao"],
                "alteracoes": [{"pid": pid, "inicio": 0, "fim": 1,
                                "antes": texto[0], "depois": "b", "contexto": texto}]}
    arquivo = tmp_path / "proposta.json"
    arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
    script = '''
import os, sys
from pathlib import Path
from abbychess import gravacao
from abbychess.operacoes import edicao, projetos
gravar = gravacao.gravar_json
def falhar(caminho, dados):
    if Path(caminho).name == "livro.json":
        os._exit(42)
    return gravar(caminho, dados)
gravacao.gravar_json = falhar
with projetos.abrir_edicao(sys.argv[1]) as projeto:
    edicao.aplicar(projeto, edicao.carregar_proposta(sys.argv[2]))
'''
    caido = subprocess.run([sys.executable, "-c", script, str(pasta), str(arquivo)],
                            capture_output=True, text=True, encoding="utf-8")
    assert caido.returncode == 42, caido.stderr
    assert (pasta / ".cli-historico" / "pendente.json").is_file()
    assert cli(*base, "texto", "mostrar", "--pid", pid).returncode == 4
    projeto = ProjetoDeLivro.abrir(pasta)
    try:
        assert projeto.somente_leitura and "recuperação" in projeto.motivo_so_leitura
    finally:
        projeto.fechar()
    resultado = cli(*base, "historico", "recuperar")
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert json.loads(resultado.stdout)["dados"]["recuperada"]
    assert not (pasta / ".cli-historico" / "pendente.json").exists()
    depois = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
    assert depois["texto"] == "b" + texto[1:]
    projeto = ProjetoDeLivro.abrir(pasta)
    try:
        pagina = projeto.carregar_modelo(1)
        assert projeto.resumo.do_livro()[1] == projeto.resumo.do_modelo(pagina)
    finally:
        projeto.fechar()


def test_edicao_por_gid_e_id_reutilizado(projeto_sintetico, tmp_path):
    pasta, pid = projeto_sintetico
    base = ["--projeto", pasta, "--json"]
    dados = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
    unidade = dados["unidades"][0]
    proposta = {"versao_contrato": "1.0", "operacao_id": "por-gid",
                "revisao_base": dados["revisao"], "alteracoes": [
                    {"pid": pid, "gids": [unidade["gid"]], "antes": unidade["texto"],
                     "depois": "b", "contexto": dados["texto"]}]}
    arquivo = tmp_path / "proposta.json"
    arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
    resultado = cli(*base, "texto", "aplicar", "--arquivo", arquivo, "--aplicar")
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    proposta["alteracoes"][0]["depois"] = "c"
    arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
    conflito = cli(*base, "texto", "aplicar", "--arquivo", arquivo, "--aplicar")
    assert conflito.returncode == 4


def test_restauracao_recusa_mudanca_posterior(projeto_sintetico, tmp_path):
    pasta, pid = projeto_sintetico
    base = ["--projeto", pasta, "--json"]
    arquivo = tmp_path / "proposta.json"
    for identificador, substituto in (("primeira", "b"), ("segunda", "c")):
        dados = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
        texto = dados["texto"]
        proposta = {"versao_contrato": "1.0", "operacao_id": identificador,
                    "revisao_base": dados["revisao"], "alteracoes": [
                        {"pid": pid, "inicio": 0, "fim": 1, "antes": texto[0],
                         "depois": substituto, "contexto": texto}]}
        arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
        resultado = cli(*base, "texto", "aplicar", "--arquivo", arquivo, "--aplicar")
        assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    dados = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
    restaurar = cli(*base, "historico", "restaurar", "--operacao-id", "primeira",
                    "--id-restauracao", "nao-restaurar", "--revisao", dados["revisao"], "--aplicar")
    assert restaurar.returncode == 4
    assert json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]["texto"] == dados["texto"]


def test_recuperacao_recusa_snapshot_corrompido(projeto_sintetico):
    from abbychess.operacoes import projetos, revisoes

    pasta, pid = projeto_sintetico
    arquivo = pasta / "paginas" / f"p{pid}.json"
    original = arquivo.read_bytes()
    with projetos.abrir_edicao(pasta) as projeto:
        diretorio, _ = revisoes.preparar(projeto, "corrupcao-teste", "assinatura", pid,
                                         original, original, {}, "teste")
    (diretorio / "antes.json").write_bytes(b"corrompido")
    resultado = cli("--projeto", pasta, "--json", "historico", "recuperar")
    assert resultado.returncode == 7
    assert arquivo.read_bytes() == original
    assert (pasta / ".cli-historico" / "pendente.json").is_file()


def test_falha_de_disco_antes_da_pagina_mantem_recuperacao(projeto_sintetico, tmp_path):
    pasta, pid = projeto_sintetico
    base = ["--projeto", pasta, "--json"]
    dados = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
    texto = dados["texto"]
    proposta = {"versao_contrato": "1.0", "operacao_id": "disco-teste",
                "revisao_base": dados["revisao"], "alteracoes": [
                    {"pid": pid, "inicio": 0, "fim": 1, "antes": texto[0],
                     "depois": "b", "contexto": texto}]}
    arquivo = tmp_path / "proposta.json"
    arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
    pagina = pasta / "paginas" / f"p{pid}.json"
    original = pagina.read_bytes()
    script = '''
import sys
from pathlib import Path
from abbychess import gravacao
from abbychess.cli.parser import main
gravar = gravacao.gravar_bytes
def falhar(caminho, dados):
    if Path(caminho).parent.name == "paginas":
        raise OSError("disco simulado cheio")
    return gravar(caminho, dados)
gravacao.gravar_bytes = falhar
raise SystemExit(main(sys.argv[1:]))
'''
    falha = subprocess.run([sys.executable, "-c", script, *map(str, base), "texto", "aplicar",
                            "--arquivo", str(arquivo), "--aplicar"], capture_output=True,
                           text=True, encoding="utf-8")
    assert falha.returncode == 7, falha.stdout + falha.stderr
    assert pagina.read_bytes() == original
    assert (pasta / ".cli-historico" / "pendente.json").exists()
    resultado = cli(*base, "historico", "recuperar")
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]["texto"] == "b" + texto[1:]


def test_aplicar_recusa_projeto_aberto_e_versao_futura(projeto_sintetico, tmp_path):
    from abbychess.projeto import ProjetoDeLivro

    pasta, pid = projeto_sintetico
    base = ["--projeto", pasta, "--json"]
    dados = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
    proposta = {"versao_contrato": "1.0", "operacao_id": "trava-teste",
                "revisao_base": dados["revisao"], "alteracoes": [
                    {"pid": pid, "inicio": 0, "fim": 1, "antes": dados["texto"][0],
                     "depois": "b", "contexto": dados["texto"]}]}
    arquivo = tmp_path / "proposta.json"
    arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
    projeto = ProjetoDeLivro.abrir(pasta)
    try:
        antes = instantaneo(pasta)
        resultado = cli(*base, "texto", "aplicar", "--arquivo", arquivo, "--aplicar")
        assert resultado.returncode == 4
        assert instantaneo(pasta) == antes
    finally:
        projeto.fechar()
    projeto_json = pasta / "projeto.json"
    bruto = json.loads(projeto_json.read_text(encoding="utf-8"))
    bruto["versao"] = 999
    projeto_json.write_text(json.dumps(bruto, ensure_ascii=False), encoding="utf-8")
    antes = instantaneo(pasta)
    resultado = cli(*base, "texto", "aplicar", "--arquivo", arquivo, "--aplicar")
    assert resultado.returncode == 4
    assert instantaneo(pasta) == antes


def test_edicao_preserva_estilo_figurina_e_areas(projeto_sintetico, tmp_path):
    from dataclasses import replace
    from abbychess.modelo import Estilo
    from abbychess.projeto import ProjetoDeLivro

    pasta, pid = projeto_sintetico
    projeto = ProjetoDeLivro.abrir(pasta)
    try:
        pagina = projeto.carregar_modelo(1)
        pagina.boxes[0] = replace(pagina.boxes[0],
                                  entry=replace(pagina.boxes[0].entry, char="♘"))
        pagina.boxes[1] = replace(pagina.boxes[1],
                                  entry=replace(pagina.boxes[1].entry, char="f"),
                                  estilo=Estilo(negrito=True))
        pagina.boxes[2] = replace(pagina.boxes[2],
                                  entry=replace(pagina.boxes[2].entry, char="3"))
        pagina.decisoes = replace(pagina.decisoes,
                                  quebras=pagina.decisoes.quebras | {pagina.boxes[3].gid})
        projeto.salvar_modelo(pagina)
    finally:
        projeto.fechar()
    base = ["--projeto", pasta, "--json"]
    dados = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
    texto = dados["texto"]
    assert texto.startswith("♘f3 ")
    antes = json.loads(cli(*base, "pagina", "mostrar", "--pid", pid).stdout)["dados"]["conteudo"]
    item = {"pid": pid, "inicio": 1, "fim": 2, "antes": "f",
            "depois": "g", "contexto": texto}
    proposta = {"versao_contrato": "1.0", "operacao_id": "estilo-teste",
                "revisao_base": dados["revisao"], "alteracoes": [item]}
    arquivo = tmp_path / "proposta.json"
    arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
    resultado = cli(*base, "texto", "aplicar", "--arquivo", arquivo, "--aplicar")
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    depois = json.loads(cli(*base, "pagina", "mostrar", "--pid", pid).stdout)["dados"]["conteudo"]
    assert depois["boxes"][0] == antes["boxes"][0]
    assert depois["boxes"][1][3] == antes["boxes"][1][3]
    assert json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]["texto"].startswith("♘g3 ")
    assert depois["zonas"] == antes["zonas"] and depois["tabuleiros"] == antes["tabuleiros"]


def test_juncao_e_equivalencia_com_sessao_da_interface(projeto_sintetico, tmp_path):
    from abbychess import sessao
    from abbychess.controlador import depois_de_editar
    from abbychess.pagina_em_json import pagina_para_json
    from abbychess.projeto import ProjetoDeLivro

    pasta, pid = projeto_sintetico
    projeto = ProjetoDeLivro.abrir(pasta)
    try:
        pagina = projeto.carregar_modelo(1)
        texto, unidades = sessao.texto_e_unidades(pagina)
        esperado = pagina.instantaneo()
        esperado.boxes = list(esperado.boxes)
        plano = sessao.planejar(unidades[:2], "m")
        assert plano.juntar_boxes
        sessao.aplicar(esperado, plano)
        depois_de_editar(esperado, pagina, projeto.dados.chave_das_pecas)
        esperado_json = pagina_para_json(esperado, projeto.ordem.pagina_da_fonte(esperado))
        esperado_json.pop("gravado_em")
    finally:
        projeto.fechar()
    base = ["--projeto", pasta, "--json"]
    dados = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
    proposta = {"versao_contrato": "1.0", "operacao_id": "juntar-teste",
                "revisao_base": dados["revisao"], "alteracoes": [
                    {"pid": pid, "inicio": 0, "fim": 2, "antes": texto[:2],
                     "depois": "m", "contexto": texto}]}
    arquivo = tmp_path / "proposta.json"
    arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
    resultado = cli(*base, "texto", "aplicar", "--arquivo", arquivo, "--aplicar")
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    projeto = ProjetoDeLivro.abrir(pasta)
    try:
        atual = projeto.carregar_modelo(1)
        atual_json = pagina_para_json(atual, projeto.ordem.pagina_da_fonte(atual))
        atual_json.pop("gravado_em")
        assert atual_json == esperado_json
    finally:
        projeto.fechar()


def test_divisao_por_tinta_e_restauracao(tmp_path):
    from PIL import Image, ImageDraw
    from core.box_model import BoxEntry
    from abbychess.projeto import ProjetoDeLivro

    fonte = tmp_path / "desenho-sintetico.png"
    imagem = Image.new("L", (100, 80), 255)
    desenho = ImageDraw.Draw(imagem)
    desenho.rectangle((10, 10, 14, 35), fill=0)
    desenho.rectangle((22, 10, 26, 35), fill=0)
    imagem.save(fonte)
    projeto = ProjetoDeLivro.criar(tmp_path, "Divisão sintética", fonte)
    try:
        projeto.dados.endireitar = False
        projeto.salvar()
        projeto.salvar_pagina(0, [BoxEntry("rn", 8, 8, 29, 38, 0.9, "net")])
        pasta = projeto.pasta
        pid = projeto.ordem.pid_em(0)
    finally:
        projeto.fechar()
    base = ["--projeto", pasta, "--json"]
    dados = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
    assert dados["texto"] == "rn"
    proposta = {"versao_contrato": "1.0", "operacao_id": "dividir-teste",
                "revisao_base": dados["revisao"], "alteracoes": [
                    {"pid": pid, "inicio": 0, "fim": 2, "antes": "rn",
                     "depois": "r n", "contexto": "rn"}]}
    arquivo = tmp_path / "proposta.json"
    arquivo.write_text(json.dumps(proposta), encoding="utf-8")
    resultado = cli(*base, "texto", "aplicar", "--arquivo", arquivo, "--aplicar")
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    depois = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
    assert depois["texto"] == "r n"
    glifos = json.loads(cli(*base, "pagina", "glifos", "--pid", pid).stdout)["dados"]
    assert glifos["total"] == 2
    contador = json.loads(cli(*base, "pagina", "mostrar", "--pid", pid).stdout)["dados"]["conteudo"]["proximo_n"]
    restaurar = cli(*base, "historico", "restaurar", "--operacao-id", "dividir-teste",
                    "--id-restauracao", "voltar-divisao", "--revisao", depois["revisao"], "--aplicar")
    assert restaurar.returncode == 0, restaurar.stdout + restaurar.stderr
    recuperada = json.loads(cli(*base, "pagina", "mostrar", "--pid", pid).stdout)["dados"]["conteudo"]
    assert recuperada["proximo_n"] >= contador
    assert json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]["texto"] == "rn"


def test_queda_antes_do_ponteiro_retoma_mesma_operacao(projeto_sintetico, tmp_path):
    pasta, pid = projeto_sintetico
    base = ["--projeto", pasta, "--json"]
    dados = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
    texto = dados["texto"]
    proposta = {"versao_contrato": "1.0", "operacao_id": "orfa-teste",
                "revisao_base": dados["revisao"], "alteracoes": [
                    {"pid": pid, "inicio": 0, "fim": 1, "antes": texto[0],
                     "depois": "b", "contexto": texto}]}
    arquivo = tmp_path / "proposta.json"
    arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
    pagina = pasta / "paginas" / f"p{pid}.json"
    original = pagina.read_bytes()
    script = '''
import os, sys
from pathlib import Path
from abbychess import gravacao
from abbychess.cli.parser import main
gravar = gravacao.gravar_json
def falhar(caminho, dados):
    if Path(caminho).name == "pendente.json":
        os._exit(42)
    return gravar(caminho, dados)
gravacao.gravar_json = falhar
raise SystemExit(main(sys.argv[1:]))
'''
    comando = [*base, "texto", "aplicar", "--arquivo", arquivo, "--aplicar"]
    caido = subprocess.run([sys.executable, "-c", script, *map(str, comando)],
                            capture_output=True, text=True, encoding="utf-8")
    assert caido.returncode == 42 and pagina.read_bytes() == original
    assert not (pasta / ".cli-historico" / "pendente.json").exists()
    repetida = cli(*comando)
    assert repetida.returncode == 0, repetida.stdout + repetida.stderr
    assert json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]["texto"] == "b" + texto[1:]


def test_cancelamento_preserva_diario_para_recuperacao(projeto_sintetico, tmp_path):
    pasta, pid = projeto_sintetico
    base = ["--projeto", pasta, "--json"]
    dados = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
    texto = dados["texto"]
    proposta = {"versao_contrato": "1.0", "operacao_id": "cancelar-teste",
                "revisao_base": dados["revisao"], "alteracoes": [
                    {"pid": pid, "inicio": 0, "fim": 1, "antes": texto[0],
                     "depois": "b", "contexto": texto}]}
    arquivo = tmp_path / "proposta.json"
    arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
    script = '''
import sys
from pathlib import Path
from abbychess import gravacao
from abbychess.cli.parser import main
gravar = gravacao.gravar_bytes
def interromper(caminho, dados):
    if Path(caminho).parent.name == "paginas":
        raise KeyboardInterrupt()
    return gravar(caminho, dados)
gravacao.gravar_bytes = interromper
raise SystemExit(main(sys.argv[1:]))
'''
    interrompido = subprocess.run([sys.executable, "-c", script, *map(str, base), "texto", "aplicar",
                                  "--arquivo", str(arquivo), "--aplicar"], capture_output=True,
                                 text=True, encoding="utf-8")
    assert interrompido.returncode == 8, interrompido.stdout + interrompido.stderr
    assert (pasta / ".cli-historico" / "pendente.json").exists()
    recuperado = cli(*base, "historico", "recuperar")
    assert recuperado.returncode == 0, recuperado.stdout + recuperado.stderr


def test_aplicar_insercao_remocao_e_revisao_obsoleta(projeto_sintetico, tmp_path):
    pasta, pid = projeto_sintetico
    base = ["--projeto", pasta, "--json"]
    arquivo = tmp_path / "alteracao.json"
    texto_original = None
    primeira = None
    for identificador, inicio, fim, substituto in (("inserir", 1, 1, "z"), ("remover", 1, 2, "")):
        dados = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
        texto = dados["texto"]
        texto_original = texto if texto_original is None else texto_original
        proposta = {"versao_contrato": "1.0", "operacao_id": identificador,
                    "revisao_base": dados["revisao"], "alteracoes": [
                        {"pid": pid, "inicio": inicio, "fim": fim, "antes": texto[inicio:fim],
                         "depois": substituto, "contexto": texto}]}
        arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
        resultado = cli(*base, "texto", "aplicar", "--arquivo", arquivo, "--aplicar")
        assert resultado.returncode == 0, resultado.stdout + resultado.stderr
        if primeira is None:
            primeira = proposta
        atual = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
        assert atual["texto"] == texto[:inicio] + substituto + texto[fim:]
    assert atual["texto"] == texto_original
    primeira["operacao_id"] = "revisao-obsoleta"
    arquivo.write_text(json.dumps(primeira, ensure_ascii=False), encoding="utf-8")
    antes = instantaneo(pasta)
    obsoleta = cli(*base, "texto", "aplicar", "--arquivo", arquivo, "--aplicar")
    assert obsoleta.returncode == 4
    assert instantaneo(pasta) == antes


def test_restauracao_recusa_snapshot_corrompido(projeto_sintetico, tmp_path):
    import hashlib

    pasta, pid = projeto_sintetico
    base = ["--projeto", pasta, "--json"]
    dados = json.loads(cli(*base, "texto", "mostrar", "--pid", pid).stdout)["dados"]
    proposta = {"versao_contrato": "1.0", "operacao_id": "snapshot-teste",
                "revisao_base": dados["revisao"], "alteracoes": [
                    {"pid": pid, "inicio": 0, "fim": 1, "antes": dados["texto"][0],
                     "depois": "b", "contexto": dados["texto"]}]}
    arquivo = tmp_path / "alteracao.json"
    arquivo.write_text(json.dumps(proposta, ensure_ascii=False), encoding="utf-8")
    resposta = cli(*base, "texto", "aplicar", "--arquivo", arquivo, "--aplicar")
    assert resposta.returncode == 0, resposta.stdout + resposta.stderr
    revisao = json.loads(resposta.stdout)["revisao"]
    chave = hashlib.sha256(b"snapshot-teste").hexdigest()
    snapshot = pasta / ".cli-historico" / chave / "antes.json"
    snapshot.write_bytes(b"corrompido")
    pagina = pasta / "paginas" / f"p{pid}.json"
    antes = pagina.read_bytes()
    resultado = cli(*base, "historico", "restaurar", "--operacao-id", "snapshot-teste",
                    "--id-restauracao", "restaurar-corrompido", "--revisao", revisao, "--aplicar")
    assert resultado.returncode == 7
    assert pagina.read_bytes() == antes
