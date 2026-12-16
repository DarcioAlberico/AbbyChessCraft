"""Registro de operações de uma página e recuperação explícita sob trava exclusiva."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from abbychess import gravacao

PASTA = ".cli-historico"
PENDENTE = "pendente.json"


def _hash(dados):
    return hashlib.sha256(dados).hexdigest()


def _json(dados):
    return json.dumps(dados, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _chave(identificador):
    if not isinstance(identificador, str) or not identificador.strip() or len(identificador) > 200:
        raise ValueError("O identificador da operação deve ter de 1 a 200 caracteres")
    return _hash(identificador.encode("utf-8"))


def _pasta(projeto):
    raiz = Path(projeto.pasta).resolve()
    pasta = raiz / PASTA
    if pasta.is_symlink() or pasta.resolve().parent != raiz:
        raise OSError("A pasta de histórico não pode apontar para fora do projeto")
    return pasta


def _operacao(projeto, chave):
    raiz = _pasta(projeto)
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


def _manifesto(pasta):
    try:
        dados = json.loads((pasta / "manifesto.json").read_text(encoding="utf-8"))
    except (ValueError, OSError) as erro:
        raise OSError("Manifesto do histórico ausente ou ilegível") from erro
    if not isinstance(dados, dict):
        raise OSError("Manifesto do histórico inválido")
    return dados


def anterior(projeto, identificador, assinatura):
    pasta = _operacao(projeto, _chave(identificador))
    if not (pasta / "manifesto.json").exists():
        return None
    dados = _manifesto(pasta)
    if dados.get("operacao_id") != identificador or dados.get("assinatura") != assinatura:
        raise gravacao.ConflitoDeTrava("O identificador já foi usado com outro conteúdo")
    if dados.get("estado") == "concluida":
        return dados["resultado"]
    if dados.get("estado") == "preparada":
        if ha_pendente(projeto.pasta):
            raise gravacao.ConflitoDeTrava("Operação preparada: use historico recuperar antes de continuar")
        pid = dados.get("pid")
        if type(pid) is not int or pid < 0:
            raise OSError("Manifesto do histórico inválido")
        arquivo = arquivo_pagina(projeto, pid)
        if _hash(arquivo.read_bytes()) != dados.get("antes_sha256"):
            raise gravacao.ConflitoDeTrava("A página mudou após a preparação; operação recusada")
        gravacao.gravar_json(_pasta(projeto) / PENDENTE,
                             {"versao": 1, "chave": _chave(identificador)})
        return recuperar(projeto)["resultado"]
    raise OSError("Estado desconhecido no histórico")


def preparar(projeto, identificador, assinatura, pid, antes, depois, resultado, origem, modelo_ia=None):
    raiz = _pasta(projeto)
    if (raiz / PENDENTE).is_symlink() or (raiz / (PENDENTE + ".tmp")).is_symlink():
        raise OSError("O registro pendente não pode ser um link")
    if ha_pendente(projeto.pasta):
        raise gravacao.ConflitoDeTrava("Há operação pendente; use historico recuperar")
    chave = _chave(identificador)
    pasta = _operacao(projeto, chave)
    pasta.mkdir(parents=True, exist_ok=True)
    gravacao.gravar_bytes(pasta / "antes.json", antes)
    gravacao.gravar_bytes(pasta / "depois.json", depois)
    manifesto = {"versao": 1, "operacao_id": identificador, "assinatura": assinatura,
                 "estado": "preparada", "pid": pid, "antes_sha256": _hash(antes),
                 "depois_sha256": _hash(depois), "origem": origem,
                 "criado_utc": datetime.now(timezone.utc).isoformat(), "resultado": resultado}
    if modelo_ia is not None:
        manifesto["modelo_ia"] = modelo_ia
    gravacao.gravar_json(pasta / "manifesto.json", manifesto)
    gravacao.gravar_json(raiz / PENDENTE, {"versao": 1, "chave": chave})
    return pasta, manifesto


def recuperar(projeto):
    from abbychess.operacoes.consulta import revisao_pagina

    raiz = _pasta(projeto)
    if (raiz / PENDENTE).is_symlink() or (raiz / (PENDENTE + ".tmp")).is_symlink():
        raise OSError("O registro pendente não pode ser um link")
    try:
        ponteiro = json.loads((raiz / PENDENTE).read_text(encoding="utf-8"))
        chave = ponteiro["chave"]
        if (ponteiro.get("versao") not in (1, 2) or not isinstance(chave, str) or len(chave) != 64
                or any(c not in "0123456789abcdef" for c in chave)):
            raise ValueError("ponteiro inválido")
    except FileNotFoundError:
        return {"recuperada": False}
    except (ValueError, TypeError, KeyError, AttributeError) as erro:
        raise OSError("Registro pendente inválido") from erro
    pasta = _operacao(projeto, chave)
    manifesto = _manifesto(pasta)
    if ponteiro["versao"] == 2:
        from abbychess.operacoes import transacao
        return transacao.recuperar(projeto, pasta, manifesto)
    if _chave(manifesto.get("operacao_id")) != chave or manifesto.get("versao") != 1:
        raise OSError("Identificação do histórico inválida")
    if manifesto.get("estado") not in ("preparada", "concluida"):
        raise OSError("Estado desconhecido no histórico")
    antes = (pasta / "antes.json").read_bytes()
    depois = (pasta / "depois.json").read_bytes()
    if _hash(antes) != manifesto.get("antes_sha256") or _hash(depois) != manifesto.get("depois_sha256"):
        raise OSError("Snapshot do histórico falhou na verificação SHA-256")
    pid = manifesto.get("pid")
    if type(pid) is not int or pid < 0:
        raise OSError("PID inválido no histórico")
    indice = projeto.ordem.posicao_de(pid)
    if indice is None:
        raise OSError("A página do histórico não pertence à sequência atual")
    arquivo = arquivo_pagina(projeto, pid)
    atual = arquivo.read_bytes()
    if _hash(atual) not in (manifesto["antes_sha256"], manifesto["depois_sha256"]):
        raise gravacao.ConflitoDeTrava("A página mudou após a operação interrompida; recuperação recusada")
    pagina = projeto._de_json(json.loads(depois.decode("utf-8")))
    if pagina.pid != pid:
        raise OSError("O snapshot pertence a outra página")
    if revisao_pagina(projeto, indice, pid, pagina) != manifesto.get("resultado", {}).get("revisao"):
        raise gravacao.ConflitoDeTrava("A sequência ou geometria da página mudou; recuperação recusada")
    if atual != depois:
        gravacao.gravar_bytes(arquivo, depois)
    projeto.resumo.atualizar(pid, projeto.resumo.do_modelo(pagina))
    manifesto["estado"] = "concluida"
    gravacao.gravar_json(pasta / "manifesto.json", manifesto)
    gravacao.apagar(raiz / PENDENTE)
    return {"recuperada": True, "operacao_id": manifesto["operacao_id"],
            "revisao": manifesto["resultado"].get("revisao"), "resultado": manifesto["resultado"]}


def listar(projeto, limite, cursor):
    raiz = _pasta(projeto)
    itens = []
    for pasta in raiz.iterdir() if raiz.is_dir() else ():
        if not pasta.is_dir() or not (pasta / "manifesto.json").is_file():
            continue
        pasta = _operacao(projeto, pasta.name)
        dados = _manifesto(pasta)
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


def restaurar(projeto, origem_id, novo_id, revisao):
    from abbychess.operacoes.consulta import revisao_pagina
    from abbychess.operacoes.projetos import resolver_pagina
    from abbychess.pagina_em_json import pagina_para_json

    if ha_pendente(projeto.pasta):
        raise gravacao.ConflitoDeTrava("Há operação pendente; use historico recuperar")
    assinatura = _hash(_json({"origem": origem_id, "operacao_id": novo_id, "revisao": revisao}))
    ja_feita = anterior(projeto, novo_id, assinatura)
    if ja_feita is not None:
        return ja_feita
    pasta_origem = _operacao(projeto, _chave(origem_id))
    manifesto = _manifesto(pasta_origem)
    if manifesto.get("operacao_id") != origem_id or manifesto.get("estado") != "concluida":
        raise ValueError("A operação de origem não está concluída")
    snapshot = (pasta_origem / "antes.json").read_bytes()
    if _hash(snapshot) != manifesto.get("antes_sha256"):
        raise OSError("Snapshot do histórico falhou na verificação SHA-256")
    indice, pid, atual = resolver_pagina(projeto, None, manifesto.get("pid"))
    if atual is None:
        raise ValueError("A página não está gravada")
    revisao_atual = revisao_pagina(projeto, indice, pid, atual)
    if revisao != revisao_atual or revisao_atual != manifesto.get("resultado", {}).get("revisao"):
        raise gravacao.ConflitoDeTrava("A página mudou após a operação; restauração recusada")
    restaurada = projeto._de_json(json.loads(snapshot.decode("utf-8")))
    if restaurada.pid != pid:
        raise OSError("O snapshot pertence a outra página")
    restaurada.proximo_n = max(restaurada.proximo_n, atual.proximo_n)
    nova_revisao = revisao_pagina(projeto, indice, pid, restaurada)
    arquivo = arquivo_pagina(projeto, pid)
    antes = arquivo.read_bytes()
    depois = _json(pagina_para_json(restaurada, projeto.ordem.pagina_da_fonte(restaurada)))
    resultado = {"pagina": indice + 1, "pid": pid, "operacao_id": novo_id,
                 "revisao_anterior": revisao_atual, "revisao": nova_revisao,
                 "restauracao_de": origem_id, "gravado": True,
                 "snapshot": f"{PASTA}/{_chave(novo_id)}/antes.json"}
    preparar(projeto, novo_id, assinatura, pid, antes, depois, resultado, "restauracao")
    return recuperar(projeto)["resultado"]
