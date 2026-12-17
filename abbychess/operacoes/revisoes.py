"""Registro de operações de uma página e recuperação explícita sob trava exclusiva."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from abbychess import gravacao
from abbychess.operacoes.projetos import resolver_pagina, revisao_pagina
from abbychess.pagina_em_json import pagina_para_json

PASTA = ".cli-historico"
PENDENTE = "pendente.json"


def hash_de(dados):
    return hashlib.sha256(dados).hexdigest()


def json_canonico(dados):
    return json.dumps(dados, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def chave_de(identificador):
    if not isinstance(identificador, str) or not identificador.strip() or len(identificador) > 200:
        raise ValueError("O identificador da operação deve ter de 1 a 200 caracteres")
    return hash_de(identificador.encode("utf-8"))


def pasta_historico(projeto):
    raiz = Path(projeto.pasta).resolve()
    pasta = raiz / PASTA
    if pasta.is_symlink() or pasta.resolve().parent != raiz:
        raise OSError("A pasta de histórico não pode apontar para fora do projeto")
    return pasta


def pasta_da_operacao(projeto, chave):
    raiz = pasta_historico(projeto)
    pasta = raiz / chave
    if pasta.is_symlink() or pasta.resolve().parent != raiz.resolve():
        raise OSError("A pasta da operação não pode ser um link")
    for nome in ("antes.json", "depois.json", "manifesto.json"):
        for arquivo in (pasta / nome, pasta / (nome + ".tmp")):
            if arquivo.is_symlink():
                raise OSError("O histórico não pode conter links nos arquivos de operação")
    return pasta


def arquivo_pagina(projeto, pid):
    if type(pid) is not int or pid < 0:
        raise ValueError("PID inválido")
    raiz = Path(projeto.pasta).resolve()
    paginas = raiz / "paginas"
    if paginas.is_symlink() or paginas.resolve().parent != raiz:
        raise OSError("A pasta de páginas não pode ser um link")
    arquivo = paginas / f"p{pid}.json"
    if arquivo.is_symlink() or (paginas / f"p{pid}.json.tmp").is_symlink():
        raise OSError("A página e seu temporário não podem ser links")
    return arquivo


def ha_pendente(pasta):
    return gravacao.ha_diario_cli_pendente(pasta)


def ler_manifesto(pasta):
    try:
        dados = json.loads((pasta / "manifesto.json").read_text(encoding="utf-8"))
    except (ValueError, OSError) as erro:
        raise OSError("Manifesto do histórico ausente ou ilegível") from erro
    if not isinstance(dados, dict):
        raise OSError("Manifesto do histórico inválido")
    return dados


def _retomar_preparada(projeto, identificador, dados):
    """A operação preparada sem ponteiro (a queda veio antes dele): só retoma se a página
    ainda está como antes."""
    if ha_pendente(projeto.pasta):
        raise gravacao.ConflitoDeTrava("Operação preparada: use historico recuperar antes de continuar")
    pid = dados.get("pid")
    if type(pid) is not int or pid < 0:
        raise OSError("Manifesto do histórico inválido")
    arquivo = arquivo_pagina(projeto, pid)
    if hash_de(arquivo.read_bytes()) != dados.get("antes_sha256"):
        raise gravacao.ConflitoDeTrava("A página mudou após a preparação; operação recusada")
    gravacao.gravar_json(pasta_historico(projeto) / PENDENTE,
                         {"versao": 1, "chave": chave_de(identificador)})
    return recuperar(projeto)["resultado"]


def anterior(projeto, identificador, assinatura):
    pasta = pasta_da_operacao(projeto, chave_de(identificador))
    if not (pasta / "manifesto.json").exists():
        return None
    dados = ler_manifesto(pasta)
    if dados.get("operacao_id") != identificador or dados.get("assinatura") != assinatura:
        raise gravacao.ConflitoDeTrava("O identificador já foi usado com outro conteúdo")
    if dados.get("estado") == "concluida":
        return dados["resultado"]
    if dados.get("estado") == "preparada":
        return _retomar_preparada(projeto, identificador, dados)
    raise OSError("Estado desconhecido no histórico")


def preparar(projeto, identificador, assinatura, pid, antes, depois, resultado, origem, modelo_ia=None):
    raiz = pasta_historico(projeto)
    if (raiz / PENDENTE).is_symlink() or (raiz / (PENDENTE + ".tmp")).is_symlink():
        raise OSError("O registro pendente não pode ser um link")
    if ha_pendente(projeto.pasta):
        raise gravacao.ConflitoDeTrava("Há operação pendente; use historico recuperar")
    chave = chave_de(identificador)
    pasta = pasta_da_operacao(projeto, chave)
    pasta.mkdir(parents=True, exist_ok=True)
    gravacao.gravar_bytes(pasta / "antes.json", antes)
    gravacao.gravar_bytes(pasta / "depois.json", depois)
    manifesto = {"versao": 1, "operacao_id": identificador, "assinatura": assinatura,
                 "estado": "preparada", "pid": pid, "antes_sha256": hash_de(antes),
                 "depois_sha256": hash_de(depois), "origem": origem,
                 "criado_utc": datetime.now(timezone.utc).isoformat(), "resultado": resultado}
    if modelo_ia is not None:
        manifesto["modelo_ia"] = modelo_ia
    gravacao.gravar_json(pasta / "manifesto.json", manifesto)
    gravacao.gravar_json(raiz / PENDENTE, {"versao": 1, "chave": chave})
    return pasta, manifesto


def _recusar_ponteiro_link(raiz):
    if (raiz / PENDENTE).is_symlink() or (raiz / (PENDENTE + ".tmp")).is_symlink():
        raise OSError("O registro pendente não pode ser um link")


def _chave_hexadecimal(chave):
    return isinstance(chave, str) and len(chave) == 64 and all(c in "0123456789abcdef" for c in chave)


def _ler_ponteiro(raiz):
    """O ponteiro pendente, ou None se não há operação a recuperar."""
    try:
        ponteiro = json.loads((raiz / PENDENTE).read_text(encoding="utf-8"))
        if ponteiro.get("versao") not in (1, 2) or not _chave_hexadecimal(ponteiro["chave"]):
            raise ValueError("ponteiro inválido")
    except FileNotFoundError:
        return None
    except (ValueError, TypeError, KeyError, AttributeError) as erro:
        raise OSError("Registro pendente inválido") from erro
    return ponteiro


def _snapshots(pasta, manifesto, chave):
    """(antes, depois) da operação de uma página, conferidos pelo manifesto."""
    if chave_de(manifesto.get("operacao_id")) != chave or manifesto.get("versao") != 1:
        raise OSError("Identificação do histórico inválida")
    if manifesto.get("estado") not in ("preparada", "concluida"):
        raise OSError("Estado desconhecido no histórico")
    antes = (pasta / "antes.json").read_bytes()
    depois = (pasta / "depois.json").read_bytes()
    if hash_de(antes) != manifesto.get("antes_sha256") or hash_de(depois) != manifesto.get("depois_sha256"):
        raise OSError("Snapshot do histórico falhou na verificação SHA-256")
    return antes, depois


def _pagina_a_recuperar(projeto, manifesto, depois):
    """(arquivo, bytes atuais, página do snapshot) se a página ainda aceita o snapshot."""
    pid = manifesto.get("pid")
    if type(pid) is not int or pid < 0:
        raise OSError("PID inválido no histórico")
    indice = projeto.ordem.posicao_de(pid)
    if indice is None:
        raise OSError("A página do histórico não pertence à sequência atual")
    arquivo = arquivo_pagina(projeto, pid)
    atual = arquivo.read_bytes()
    if hash_de(atual) not in (manifesto["antes_sha256"], manifesto["depois_sha256"]):
        raise gravacao.ConflitoDeTrava("A página mudou após a operação interrompida; recuperação recusada")
    pagina = projeto.pagina_do_json(json.loads(depois.decode("utf-8")))
    if pagina.pid != pid:
        raise OSError("O snapshot pertence a outra página")
    if revisao_pagina(projeto, indice, pid, pagina) != manifesto.get("resultado", {}).get("revisao"):
        raise gravacao.ConflitoDeTrava("A sequência ou geometria da página mudou; recuperação recusada")
    return arquivo, atual, pagina


def recuperar(projeto):
    raiz = pasta_historico(projeto)
    _recusar_ponteiro_link(raiz)
    ponteiro = _ler_ponteiro(raiz)
    if ponteiro is None:
        return {"recuperada": False}
    chave = ponteiro["chave"]
    pasta = pasta_da_operacao(projeto, chave)
    manifesto = ler_manifesto(pasta)
    if ponteiro["versao"] == 2:
        # transacao usa este módulo; o diário multipágina só é lido quando há um pendente.
        from abbychess.operacoes import transacao
        return transacao.recuperar(projeto, pasta, manifesto)
    _, depois = _snapshots(pasta, manifesto, chave)
    arquivo, atual, pagina = _pagina_a_recuperar(projeto, manifesto, depois)
    if atual != depois:
        gravacao.gravar_bytes(arquivo, depois)
    projeto.resumo.atualizar(pagina.pid, projeto.resumo.do_modelo(pagina))
    manifesto["estado"] = "concluida"
    gravacao.gravar_json(pasta / "manifesto.json", manifesto)
    gravacao.apagar(raiz / PENDENTE)
    return {"recuperada": True, "operacao_id": manifesto["operacao_id"],
            "revisao": manifesto["resultado"].get("revisao"), "resultado": manifesto["resultado"]}


def listar(projeto, limite, cursor):
    raiz = pasta_historico(projeto)
    itens = []
    for pasta in raiz.iterdir() if raiz.is_dir() else ():
        if not pasta.is_dir() or not (pasta / "manifesto.json").is_file():
            continue
        pasta = pasta_da_operacao(projeto, pasta.name)
        dados = ler_manifesto(pasta)
        item = {k: dados.get(k) for k in ("operacao_id", "estado", "pid", "origem", "criado_utc",
                                          "antes_sha256", "depois_sha256")}
        item["snapshot"] = f"{PASTA}/{pasta.name}/antes.json"
        item["revisao"] = (dados.get("resultado") or {}).get("revisao")
        item["modelo_ia"] = dados.get("modelo_ia")
        if dados.get("versao") == 2:
            item["paginas"] = dados.get("paginas")
            item["snapshot"] = f"{PASTA}/{pasta.name}/"
        itens.append(item)
    itens.sort(key=lambda d: (d.get("criado_utc") or "", d.get("operacao_id") or ""))
    fatia = itens[cursor:cursor + limite]
    proximo = cursor + len(fatia)
    return {"itens": fatia, "total": len(itens),
            "proximo_cursor": proximo if proximo < len(itens) else None}


def _origem_concluida(projeto, origem_id):
    """(manifesto, snapshot de antes) da operação concluída que a restauração desfaz."""
    pasta_origem = pasta_da_operacao(projeto, chave_de(origem_id))
    manifesto = ler_manifesto(pasta_origem)
    if manifesto.get("operacao_id") != origem_id or manifesto.get("estado") != "concluida":
        raise ValueError("A operação de origem não está concluída")
    snapshot = (pasta_origem / "antes.json").read_bytes()
    if hash_de(snapshot) != manifesto.get("antes_sha256"):
        raise OSError("Snapshot do histórico falhou na verificação SHA-256")
    return manifesto, snapshot


def restaurar(projeto, origem_id, novo_id, revisao):
    if ha_pendente(projeto.pasta):
        raise gravacao.ConflitoDeTrava("Há operação pendente; use historico recuperar")
    assinatura = hash_de(json_canonico({"origem": origem_id, "operacao_id": novo_id, "revisao": revisao}))
    ja_feita = anterior(projeto, novo_id, assinatura)
    if ja_feita is not None:
        return ja_feita
    manifesto, snapshot = _origem_concluida(projeto, origem_id)
    indice, pid, atual = resolver_pagina(projeto, None, manifesto.get("pid"))
    if atual is None:
        raise ValueError("A página não está gravada")
    revisao_atual = revisao_pagina(projeto, indice, pid, atual)
    if revisao != revisao_atual or revisao_atual != manifesto.get("resultado", {}).get("revisao"):
        raise gravacao.ConflitoDeTrava("A página mudou após a operação; restauração recusada")
    restaurada = projeto.pagina_do_json(json.loads(snapshot.decode("utf-8")))
    if restaurada.pid != pid:
        raise OSError("O snapshot pertence a outra página")
    restaurada.proximo_n = max(restaurada.proximo_n, atual.proximo_n)
    nova_revisao = revisao_pagina(projeto, indice, pid, restaurada)
    arquivo = arquivo_pagina(projeto, pid)
    antes = arquivo.read_bytes()
    depois = json_canonico(pagina_para_json(restaurada, projeto.ordem.pagina_da_fonte(restaurada)))
    resultado = {"pagina": indice + 1, "pid": pid, "operacao_id": novo_id,
                 "revisao_anterior": revisao_atual, "revisao": nova_revisao,
                 "restauracao_de": origem_id, "gravado": True,
                 "snapshot": f"{PASTA}/{chave_de(novo_id)}/antes.json"}
    preparar(projeto, novo_id, assinatura, pid, antes, depois, resultado, "restauracao")
    return recuperar(projeto)["resultado"]
