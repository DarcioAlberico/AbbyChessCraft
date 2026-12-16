"""Transações de páginas gravadas, com diário recuperável sob trava exclusiva."""
from datetime import datetime, timezone
import json

from abbychess import gravacao
from abbychess.gravacao import ConflitoDeTrava
from abbychess.operacoes import edicao, revisoes
from abbychess.operacoes.consulta import revisao_pagina
from abbychess.pagina_em_json import pagina_para_json


def _arquivo(pasta, tipo, pid):
    if type(pid) is not int or pid < 0 or tipo not in ("antes", "depois"):
        raise OSError("Identificação de snapshot inválida")
    arquivo = pasta / f"{tipo}-{pid}.json"
    if arquivo.is_symlink() or arquivo.with_name(arquivo.name + ".tmp").is_symlink():
        raise OSError("Snapshot não pode ser link")
    return arquivo


def _assinatura(pedido):
    return revisoes._hash(revisoes._json(pedido))


def _existente(projeto, identificador, assinatura):
    pasta = revisoes._operacao(projeto, revisoes._chave(identificador))
    if not (pasta / "manifesto.json").exists():
        return None
    m = revisoes._manifesto(pasta)
    if m.get("versao") != 2 or m.get("operacao_id") != identificador or m.get("assinatura") != assinatura:
        raise ConflitoDeTrava("O identificador já foi usado com outro conteúdo")
    if m.get("estado") == "concluida":
        return m["resultado"]
    if m.get("estado") != "preparada":
        raise OSError("Estado da transação inválido")
    if revisoes.ha_pendente(projeto.pasta):
        raise ConflitoDeTrava("Há operação pendente; use historico recuperar")
    _validar(projeto, pasta, m, somente_antes=True)
    gravacao.gravar_json(revisoes._pasta(projeto) / revisoes.PENDENTE,
                         {"versao": 2, "chave": revisoes._chave(identificador)})
    return recuperar(projeto, pasta, m)["resultado"]


def aplicar(projeto, pedido, aplicar):
    if not isinstance(pedido, dict) or set(pedido) != {"versao", "operacao_id", "propostas"} or pedido["versao"] != 1:
        raise ValueError("A transação deve conter versão 1, operacao_id e propostas")
    identificador = pedido["operacao_id"]
    revisoes._chave(identificador)
    propostas = pedido["propostas"]
    if not isinstance(propostas, list) or not 2 <= len(propostas) <= 100:
        raise ValueError("Informe entre 2 e 100 propostas de páginas distintas")
    assinatura = _assinatura(pedido)
    if revisoes.ha_pendente(projeto.pasta):
        raise ConflitoDeTrava("Há operação pendente; use historico recuperar")
    if aplicar:
        anterior = _existente(projeto, identificador, assinatura)
        if anterior is not None:
            return anterior
    itens, vistos = [], set()
    for proposta in propostas:
        edicao.validar_proposta(proposta)
        primeira = proposta["alteracoes"][0]
        if not isinstance(primeira, dict) or type(primeira.get("pid")) is not int:
            raise ValueError("A proposta deve identificar a página por PID")
        pid = primeira["pid"]
        arquivo = revisoes.arquivo_pagina(projeto, pid)
        if projeto.ordem.posicao_de(pid) is None or not arquivo.is_file():
            raise ValueError("Todas as páginas devem pertencer ao livro e estar gravadas")
        try:
            bruto_atual = arquivo.read_bytes()
            lida = projeto._de_json(json.loads(bruto_atual.decode("utf-8")))
            if lida.pid != pid:
                raise ValueError("PID incompatível")
        except (ValueError, UnicodeError, KeyError, TypeError, AttributeError) as erro:
            raise OSError("Página inválida; nenhuma alteração foi aplicada") from erro
        previa, pagina, copia = edicao.preparar(projeto, proposta)
        if pagina.pid in vistos:
            raise ValueError("Cada página deve aparecer uma vez na transação")
        vistos.add(pagina.pid)
        antes = bruto_atual
        depois = revisoes._json(pagina_para_json(copia, projeto.ordem.pagina_da_fonte(copia)))
        itens.append((pagina.pid, antes, depois, previa["revisao"],
                      revisao_pagina(projeto, pagina.indice, pagina.pid, copia)))
    if not aplicar:
        return {"operacao_id": identificador, "gravado": False,
                "paginas": [{"pid": p, "revisao_anterior": a, "revisao_resultante": b}
                            for p, _, _, a, b in itens]}
    return _preparar(projeto, identificador, assinatura, itens, "transacao")


def _preparar(projeto, identificador, assinatura, itens, origem):
    raiz = revisoes._pasta(projeto)
    pasta = revisoes._operacao(projeto, revisoes._chave(identificador))
    for caminho in (raiz / revisoes.PENDENTE, raiz / (revisoes.PENDENTE + ".tmp")):
        if caminho.is_symlink():
            raise OSError("Registro pendente não pode ser link")
    pasta.mkdir(parents=True, exist_ok=True)
    paginas = []
    for pid, antes, depois, rev_antes, rev_depois in itens:
        gravacao.gravar_bytes(_arquivo(pasta, "antes", pid), antes)
        gravacao.gravar_bytes(_arquivo(pasta, "depois", pid), depois)
        paginas.append({"pid": pid, "antes_sha256": revisoes._hash(antes),
                        "depois_sha256": revisoes._hash(depois), "revisao_anterior": rev_antes,
                        "revisao": rev_depois})
    resultado = {"operacao_id": identificador, "gravado": True, "paginas": paginas}
    manifesto = {"versao": 2, "operacao_id": identificador, "assinatura": assinatura,
                 "estado": "preparada", "origem": origem, "paginas": paginas,
                 "criado_utc": datetime.now(timezone.utc).isoformat(), "resultado": resultado}
    gravacao.gravar_json(pasta / "manifesto.json", manifesto)
    gravacao.gravar_json(raiz / revisoes.PENDENTE, {"versao": 2, "chave": revisoes._chave(identificador)})
    return recuperar(projeto, pasta, manifesto)["resultado"]


def _validar(projeto, pasta, manifesto, somente_antes=False):
    paginas = manifesto.get("paginas")
    if not isinstance(paginas, list) or not 2 <= len(paginas) <= 100:
        raise OSError("Manifesto multipágina inválido")
    vistos, validados = set(), []
    for item in paginas:
        if not isinstance(item, dict):
            raise OSError("Página inválida no manifesto")
        pid = item.get("pid")
        if type(pid) is not int or pid < 0 or pid in vistos:
            raise OSError("PID inválido ou duplicado no manifesto")
        vistos.add(pid)
        antes, depois = (_arquivo(pasta, t, pid).read_bytes() for t in ("antes", "depois"))
        if revisoes._hash(antes) != item.get("antes_sha256") or revisoes._hash(depois) != item.get("depois_sha256"):
            raise OSError("Snapshot multipágina falhou na verificação SHA-256")
        indice = projeto.ordem.posicao_de(pid)
        if indice is None:
            raise ConflitoDeTrava("A página deixou de pertencer à sequência")
        arquivo = revisoes.arquivo_pagina(projeto, pid)
        atual = arquivo.read_bytes()
        permitidos = [item["antes_sha256"]] if somente_antes else [item["antes_sha256"], item["depois_sha256"]]
        if revisoes._hash(atual) not in permitidos:
            raise ConflitoDeTrava("Uma página mudou após a preparação; recuperação recusada")
        pagina = projeto._de_json(json.loads(depois.decode("utf-8")))
        if pagina.pid != pid or revisao_pagina(projeto, indice, pid, pagina) != item.get("revisao"):
            raise ConflitoDeTrava("Identidade ou geometria da página mudou; recuperação recusada")
        validados.append((pid, arquivo, atual, depois, pagina))
    return validados


def recuperar(projeto, pasta, manifesto):
    if (manifesto.get("versao") != 2 or manifesto.get("estado") not in ("preparada", "concluida")
            or pasta.name != revisoes._chave(manifesto.get("operacao_id"))):
        raise OSError("Manifesto multipágina inválido")
    itens = _validar(projeto, pasta, manifesto)
    for pid, arquivo, atual, depois, pagina in itens:
        if atual != depois:
            gravacao.gravar_bytes(arquivo, depois)
        projeto.resumo.atualizar(pid, projeto.resumo.do_modelo(pagina))
    manifesto["estado"] = "concluida"
    gravacao.gravar_json(pasta / "manifesto.json", manifesto)
    gravacao.apagar(revisoes._pasta(projeto) / revisoes.PENDENTE)
    return {"recuperada": True, "operacao_id": manifesto["operacao_id"], "resultado": manifesto["resultado"]}


def restaurar(projeto, origem, identificador):
    if revisoes.ha_pendente(projeto.pasta):
        raise ConflitoDeTrava("Há operação pendente; use historico recuperar")
    pedido = {"restaurar": origem, "operacao_id": identificador}
    assinatura = _assinatura(pedido)
    anterior = _existente(projeto, identificador, assinatura)
    if anterior is not None:
        return anterior
    pasta = revisoes._operacao(projeto, revisoes._chave(origem))
    manifesto = revisoes._manifesto(pasta)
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
        restaurada = projeto._de_json(json.loads(_arquivo(pasta, "antes", pid).read_text(encoding="utf-8")))
        if restaurada.pid != pid:
            raise OSError("Snapshot pertence a outra página")
        restaurada.proximo_n = max(restaurada.proximo_n, corrente.proximo_n)
        bruto = revisoes._json(pagina_para_json(restaurada, projeto.ordem.pagina_da_fonte(restaurada)))
        itens.append((pid, atual, bruto, meta["revisao"], revisao_pagina(projeto, indice, pid, restaurada)))
    return _preparar(projeto, identificador, assinatura, itens, "restauracao-multipagina")
