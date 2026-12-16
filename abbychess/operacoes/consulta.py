"""Consulta textual da página usando o mesmo texto da sessão de edição."""
import hashlib
import json

from abbychess.operacoes.projetos import resolver_pagina


def revisao_pagina(projeto, indice, pid, modelo):
    from abbychess.pagina_em_json import pagina_para_json

    entrada = projeto.sequencia.entrada_em(indice).para_json()
    pagina = None if modelo is None else pagina_para_json(modelo)
    if pagina is not None:
        pagina.pop("gravado_em", None)
    estado = {"pid": pid, "entrada": entrada, "pagina": pagina}
    canonico = json.dumps(estado, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(canonico).hexdigest()


def consultar(projeto, numero, pid):
    from abbychess.sessao import texto_e_unidades
    from abbychess.operacoes.identidade import identificar

    indice, pid, modelo = resolver_pagina(projeto, numero, pid)
    revisao = revisao_pagina(projeto, indice, pid, modelo)
    texto, unidades = ("", []) if modelo is None else texto_e_unidades(modelo)
    identidade = identificar(projeto)
    return {"projeto_id": identidade["projeto_id"], "projeto_id_tipo": identidade["tipo"],
            "pagina": indice + 1, "pid": pid, "revisao": revisao, "texto": texto,
            "unidades": [{"inicio": i, "fim": i + 1, "texto": u.texto,
                          "gid": None if u.gid is None else str(u.gid), "tipo": u.tipo}
                         for i, u in enumerate(unidades)]}


def buscar(dados, termo, limite, cursor):
    if not termo:
        raise ValueError("O termo de busca não pode estar vazio")
    texto = dados["texto"]
    encontrados = []
    total = 0
    inicio = 0
    while True:
        inicio = texto.find(termo, inicio)
        if inicio < 0:
            break
        if cursor <= total < cursor + limite:
            encontrados.append({"inicio": inicio, "fim": inicio + len(termo),
                                 "trecho": texto[max(0, inicio - 40):inicio + len(termo) + 40]})
        total += 1
        inicio += 1
    proximo = cursor + len(encontrados)
    return {"projeto_id": dados["projeto_id"], "projeto_id_tipo": dados["projeto_id_tipo"],
            "pagina": dados["pagina"], "pid": dados["pid"], "revisao": dados["revisao"],
            "itens": encontrados, "total": total,
            "proximo_cursor": proximo if proximo < total else None}


def fatiar_texto(dados, limite, cursor):
    total = len(dados["texto"])
    if cursor > total:
        raise ValueError("Cursor fora do texto")
    fim = min(total, cursor + limite)
    return {**dados, "texto": dados["texto"][cursor:fim],
            "unidades": dados["unidades"][cursor:fim], "inicio": cursor, "fim": fim,
            "total": total, "proximo_cursor": fim if fim < total else None}


def contexto(dados, inicio, fim, revisao, margem):
    if revisao != dados["revisao"]:
        raise ValueError("Revisão obsoleta ou incompatível com a página")
    texto = dados["texto"]
    if inicio < 0 or fim < inicio or fim > len(texto):
        raise ValueError("Intervalo fora do texto")
    if fim - inicio > 10000:
        raise ValueError("O intervalo de contexto excede 10000 pontos de código")
    a, b = max(0, inicio - margem), min(len(texto), fim + margem)
    return {"projeto_id": dados["projeto_id"], "projeto_id_tipo": dados["projeto_id_tipo"],
            "pagina": dados["pagina"], "pid": dados["pid"], "revisao": revisao,
            "inicio": a, "fim": b, "texto": texto[a:b], "unidades": dados["unidades"][a:b]}
