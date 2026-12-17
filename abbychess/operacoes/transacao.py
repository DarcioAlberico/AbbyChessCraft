"""Transações de páginas gravadas, com diário recuperável sob trava exclusiva."""
from datetime import datetime, timezone
import json

from abbychess import gravacao
from abbychess.gravacao import ConflitoDeTrava
from abbychess.operacoes import edicao, revisoes
from abbychess.operacoes.projetos import revisao_pagina
from abbychess.pagina_em_json import pagina_para_json


def _arquivo(pasta, tipo, pid):
    if type(pid) is not int or pid < 0 or tipo not in ("antes", "depois"):
        raise OSError("Identificação de snapshot inválida")
    arquivo = pasta / f"{tipo}-{pid}.json"
    if arquivo.is_symlink() or arquivo.with_name(arquivo.name + ".tmp").is_symlink():
        raise OSError("Snapshot não pode ser link")
    return arquivo


def _assinatura(pedido):
    return revisoes.hash_de(revisoes.json_canonico(pedido))


def _existente(projeto, identificador, assinatura):
    pasta = revisoes.pasta_da_operacao(projeto, revisoes.chave_de(identificador))
    if not (pasta / "manifesto.json").exists():
        return None
    m = revisoes.ler_manifesto(pasta)
    if m.get("versao") != 2 or m.get("operacao_id") != identificador or m.get("assinatura") != assinatura:
        raise ConflitoDeTrava("O identificador já foi usado com outro conteúdo")
    if m.get("estado") == "concluida":
        return m["resultado"]
    if m.get("estado") != "preparada":
        raise OSError("Estado da transação inválido")
    if revisoes.ha_pendente(projeto.pasta):
        raise ConflitoDeTrava("Há operação pendente; use historico recuperar")
    _validar(projeto, pasta, m, somente_antes=True)
    gravacao.gravar_json(revisoes.pasta_historico(projeto) / revisoes.PENDENTE,
                         {"versao": 2, "chave": revisoes.chave_de(identificador)})
    return recuperar(projeto, pasta, m)["resultado"]


def _validar_pedido(pedido):
    if not isinstance(pedido, dict) or set(pedido) != {"versao", "operacao_id", "propostas"} or pedido["versao"] != 1:
        raise ValueError("A transação deve conter versão 1, operacao_id e propostas")
    revisoes.chave_de(pedido["operacao_id"])
    propostas = pedido["propostas"]
    if not isinstance(propostas, list) or not 2 <= len(propostas) <= 100:
        raise ValueError("Informe entre 2 e 100 propostas de páginas distintas")
    return pedido["operacao_id"], propostas


def _pid_da_proposta(projeto, proposta):
    edicao.validar_proposta(proposta)
    primeira = proposta["alteracoes"][0]
    if not isinstance(primeira, dict) or type(primeira.get("pid")) is not int:
        raise ValueError("A proposta deve identificar a página por PID")
    pid = primeira["pid"]
    arquivo = revisoes.arquivo_pagina(projeto, pid)
    if projeto.ordem.posicao_de(pid) is None or not arquivo.is_file():
        raise ValueError("Todas as páginas devem pertencer ao livro e estar gravadas")
    return pid, arquivo


def _bytes_da_pagina(projeto, arquivo, pid):
    """Os bytes gravados da página, se ela é legível e é mesmo a do PID."""
    try:
        bruto = arquivo.read_bytes()
        lida = projeto.pagina_do_json(json.loads(bruto.decode("utf-8")))
        if lida.pid != pid:
            raise ValueError("PID incompatível")
    except (ValueError, UnicodeError, KeyError, TypeError, AttributeError) as erro:
        raise OSError("Página inválida; nenhuma alteração foi aplicada") from erro
    return bruto


def _item(projeto, proposta, vistos):
    """(pid, antes, depois, revisão anterior, revisão resultante) de uma proposta."""
    pid, arquivo = _pid_da_proposta(projeto, proposta)
    antes = _bytes_da_pagina(projeto, arquivo, pid)
    previa, pagina, copia = edicao.preparar(projeto, proposta)
    if pagina.pid in vistos:
        raise ValueError("Cada página deve aparecer uma vez na transação")
    vistos.add(pagina.pid)
    depois = revisoes.json_canonico(pagina_para_json(copia, projeto.ordem.pagina_da_fonte(copia)))
    return (pagina.pid, antes, depois, previa["revisao"],
            revisao_pagina(projeto, pagina.indice, pagina.pid, copia))


def aplicar(projeto, pedido, aplicar):
    identificador, propostas = _validar_pedido(pedido)
    assinatura = _assinatura(pedido)
    if revisoes.ha_pendente(projeto.pasta):
        raise ConflitoDeTrava("Há operação pendente; use historico recuperar")
    if aplicar:
        anterior = _existente(projeto, identificador, assinatura)
        if anterior is not None:
            return anterior
    vistos = set()
    itens = [_item(projeto, proposta, vistos) for proposta in propostas]
    if not aplicar:
        return {"operacao_id": identificador, "gravado": False,
                "paginas": [{"pid": p, "revisao_anterior": a, "revisao_resultante": b}
                            for p, _, _, a, b in itens]}
    return _preparar(projeto, identificador, assinatura, itens, "transacao")


def _preparar(projeto, identificador, assinatura, itens, origem):
    raiz = revisoes.pasta_historico(projeto)
    pasta = revisoes.pasta_da_operacao(projeto, revisoes.chave_de(identificador))
    for caminho in (raiz / revisoes.PENDENTE, raiz / (revisoes.PENDENTE + ".tmp")):
        if caminho.is_symlink():
            raise OSError("Registro pendente não pode ser link")
    pasta.mkdir(parents=True, exist_ok=True)
    paginas = []
    for pid, antes, depois, rev_antes, rev_depois in itens:
        gravacao.gravar_bytes(_arquivo(pasta, "antes", pid), antes)
        gravacao.gravar_bytes(_arquivo(pasta, "depois", pid), depois)
        paginas.append({"pid": pid, "antes_sha256": revisoes.hash_de(antes),
                        "depois_sha256": revisoes.hash_de(depois), "revisao_anterior": rev_antes,
                        "revisao": rev_depois})
    resultado = {"operacao_id": identificador, "gravado": True, "paginas": paginas}
    manifesto = {"versao": 2, "operacao_id": identificador, "assinatura": assinatura,
                 "estado": "preparada", "origem": origem, "paginas": paginas,
                 "criado_utc": datetime.now(timezone.utc).isoformat(), "resultado": resultado}
    gravacao.gravar_json(pasta / "manifesto.json", manifesto)
    gravacao.gravar_json(raiz / revisoes.PENDENTE, {"versao": 2, "chave": revisoes.chave_de(identificador)})
    return recuperar(projeto, pasta, manifesto)["resultado"]


def _snapshots_do_item(pasta, item, vistos):
    """(pid, antes, depois) de uma página do manifesto, conferidos pelo SHA-256."""
    if not isinstance(item, dict):
        raise OSError("Página inválida no manifesto")
    pid = item.get("pid")
    if type(pid) is not int or pid < 0 or pid in vistos:
        raise OSError("PID inválido ou duplicado no manifesto")
    vistos.add(pid)
    antes, depois = (_arquivo(pasta, t, pid).read_bytes() for t in ("antes", "depois"))
    if revisoes.hash_de(antes) != item.get("antes_sha256") or revisoes.hash_de(depois) != item.get("depois_sha256"):
        raise OSError("Snapshot multipágina falhou na verificação SHA-256")
    return pid, depois


def _pagina_do_item(projeto, item, pid, depois, somente_antes):
    """(arquivo, bytes atuais, página do snapshot de depois) se a página aceita o diário."""
    indice = projeto.ordem.posicao_de(pid)
    if indice is None:
        raise ConflitoDeTrava("A página deixou de pertencer à sequência")
    arquivo = revisoes.arquivo_pagina(projeto, pid)
    atual = arquivo.read_bytes()
    permitidos = [item["antes_sha256"]] if somente_antes else [item["antes_sha256"], item["depois_sha256"]]
    if revisoes.hash_de(atual) not in permitidos:
        raise ConflitoDeTrava("Uma página mudou após a preparação; recuperação recusada")
    pagina = projeto.pagina_do_json(json.loads(depois.decode("utf-8")))
    if pagina.pid != pid or revisao_pagina(projeto, indice, pid, pagina) != item.get("revisao"):
        raise ConflitoDeTrava("Identidade ou geometria da página mudou; recuperação recusada")
    return arquivo, atual, pagina


def _validar(projeto, pasta, manifesto, somente_antes=False):
    paginas = manifesto.get("paginas")
    if not isinstance(paginas, list) or not 2 <= len(paginas) <= 100:
        raise OSError("Manifesto multipágina inválido")
    vistos, validados = set(), []
    for item in paginas:
        pid, depois = _snapshots_do_item(pasta, item, vistos)
        arquivo, atual, pagina = _pagina_do_item(projeto, item, pid, depois, somente_antes)
        validados.append((pid, arquivo, atual, depois, pagina))
    return validados


def recuperar(projeto, pasta, manifesto):
    if (manifesto.get("versao") != 2 or manifesto.get("estado") not in ("preparada", "concluida")
            or pasta.name != revisoes.chave_de(manifesto.get("operacao_id"))):
        raise OSError("Manifesto multipágina inválido")
    itens = _validar(projeto, pasta, manifesto)
    for pid, arquivo, atual, depois, pagina in itens:
        if atual != depois:
            gravacao.gravar_bytes(arquivo, depois)
        projeto.resumo.atualizar(pid, projeto.resumo.do_modelo(pagina))
    manifesto["estado"] = "concluida"
    gravacao.gravar_json(pasta / "manifesto.json", manifesto)
    gravacao.apagar(revisoes.pasta_historico(projeto) / revisoes.PENDENTE)
    return {"recuperada": True, "operacao_id": manifesto["operacao_id"], "resultado": manifesto["resultado"]}


def restaurar(projeto, origem, identificador):
    if revisoes.ha_pendente(projeto.pasta):
        raise ConflitoDeTrava("Há operação pendente; use historico recuperar")
    pedido = {"restaurar": origem, "operacao_id": identificador}
    assinatura = _assinatura(pedido)
    anterior = _existente(projeto, identificador, assinatura)
    if anterior is not None:
        return anterior
    pasta = revisoes.pasta_da_operacao(projeto, revisoes.chave_de(origem))
    manifesto = revisoes.ler_manifesto(pasta)
    if manifesto.get("versao") != 2 or manifesto.get("operacao_id") != origem or manifesto.get("estado") != "concluida":
        raise ValueError("Transação de origem não está concluída")
    # A restauração só parte do estado exato concluído, preservando o contador de gids.
    validados = _validar(projeto, pasta, manifesto)
    itens = []
    for (pid, arquivo, atual, depois, pagina), meta in zip(validados, manifesto["paginas"]):
        if atual != depois:
            raise ConflitoDeTrava("Uma página mudou após a transação")
        indice = projeto.ordem.posicao_de(pid)
        corrente = pagina
        restaurada = projeto.pagina_do_json(json.loads(_arquivo(pasta, "antes", pid).read_text(encoding="utf-8")))
        if restaurada.pid != pid:
            raise OSError("Snapshot pertence a outra página")
        restaurada.proximo_n = max(restaurada.proximo_n, corrente.proximo_n)
        bruto = revisoes.json_canonico(pagina_para_json(restaurada, projeto.ordem.pagina_da_fonte(restaurada)))
        itens.append((pid, atual, bruto, meta["revisao"], revisao_pagina(projeto, indice, pid, restaurada)))
    return _preparar(projeto, identificador, assinatura, itens, "restauracao-multipagina")
