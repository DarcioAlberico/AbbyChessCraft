"""Consultas paginadas do livro e da estrutura OCR, sem interface gráfica."""
from collections import Counter
from pathlib import Path

from abbychess.operacoes.consulta import revisao_pagina
from abbychess.operacoes.projetos import resolver_pagina


def fatia(itens, limite, cursor):
    trecho = itens[cursor:cursor + limite]
    seguinte = cursor + len(trecho)
    return {"itens": trecho, "total": len(itens),
            "proximo_cursor": seguinte if seguinte < len(itens) else None}


def estrutura(projeto, numero, pid, tipo, limite, cursor):
    indice, pid, pagina = resolver_pagina(projeto, numero, pid)
    revisao = revisao_pagina(projeto, indice, pid, pagina)
    itens = []
    if pagina is not None:
        if tipo == "regioes":
            itens = [zona.como_dict() for zona in pagina.zonas]
        elif tipo == "diagramas":
            itens = [diagrama.para_json() for diagrama in pagina.diagramas]
        elif tipo == "glifos":
            itens = [{"gid": str(b.gid), "estado": list(b.entry.as_state()),
                      "amostra": b.amostra, "estilo": b.estilo.para_json(),
                      "revisado": b.revisado, "virtual": False} for b in pagina.boxes]
            itens += [{"gid": str(v.gid), "texto": v.char, "virtual": True,
                       "depois_de": None if v.depois_de is None else str(v.depois_de),
                       "antes_de": None if v.antes_de is None else str(v.antes_de)}
                      for v in pagina.decisoes.virtuais]
    return {"pagina": indice + 1, "pid": pid, "revisao": revisao,
            **fatia(itens, limite, cursor)}


def livro(projeto, tipo, limite, cursor):
    from abbychess.operacoes.livro import revisao_sequencia
    if tipo == "apagadas":
        itens = [entrada.para_json() for entrada in projeto.sequencia.apagadas]
        return {"revisao": revisao_sequencia(projeto), **fatia(itens, limite, cursor)}
    resumo = projeto.resumo.do_livro()
    if tipo == "resumo":
        estados = Counter(r.get("estado", "desconhecido") for r in resumo.values())
        estados["nao_gravada"] += len(projeto.sequencia) - len(resumo)
        return {"total_paginas": len(projeto.sequencia), "estados": dict(estados),
                "fonte_conteudo": "ocr", "fonte_contagens": "cache livro.json ou reconstrução em memória"}
    itens = []
    for indice, entrada in enumerate(projeto.sequencia.entradas):
        r = resumo.get(indice)
        if tipo == "pendencias" and not r:
            continue
        if tipo == "pendencias" and not (r.get("pendentes", 0) or
                                         r.get("diagramas_por_conferir", 0) or
                                         r.get("lances_por_conferir", 0)):
            continue
        itens.append({"pagina": indice + 1, "pid": entrada.pid,
                      "origem": entrada.para_json(), "resumo": r})
    return {"revisao": revisao_sequencia(projeto), "fonte_conteudo": "ocr", "fonte_contagens": "cache livro.json ou reconstrução em memória",
            **fatia(itens, limite, cursor)}


def imagem_da_pagina(projeto, indice):
    from abbychess.pagina import FonteDePaginas
    fonte = FonteDePaginas(projeto.origem.caminho, pasta=projeto.pasta,
                           endireitar=projeto.dados.endireitar, somente_leitura=True,
                           sequencia=lambda: projeto.sequencia, por_pid=projeto.ordem.gravada)
    entrada = projeto.sequencia.entrada_em(indice)
    largura, altura = fonte.tamanho_da_fonte(entrada)
    if largura * altura > 80_000_000:
        raise ValueError("A imagem da fonte excede o limite de 80 milhões de pixels")
    return fonte.pagina_da_entrada(entrada)


def imagem(projeto, numero, pid, saida, recorte=None):
    indice, pid, pagina = resolver_pagina(projeto, numero, pid)
    revisao = revisao_pagina(projeto, indice, pid, pagina)
    destino = Path(saida).resolve()
    if destino == projeto.pasta or projeto.pasta in destino.parents:
        raise ValueError("O destino deve estar fora da pasta do projeto")
    if destino.suffix.lower() != ".png":
        raise ValueError("O destino da imagem deve ter extensão .png")
    imagem_pagina = imagem_da_pagina(projeto, indice)
    if recorte is not None:
        x0, y0, x1, y1 = recorte
        if not (0 <= x0 < x1 <= imagem_pagina.width and 0 <= y0 < y1 <= imagem_pagina.height):
            raise ValueError("Recorte fora dos limites da imagem")
        imagem_pagina = imagem_pagina.crop((x0, y0, x1, y1))
    with destino.open("xb") as arquivo:
        try:
            imagem_pagina.save(arquivo, format="PNG")
        except BaseException:
            arquivo.close()
            destino.unlink(missing_ok=True)
            raise
    return {"pagina": indice + 1, "pid": pid, "revisao": revisao,
            "caminho": str(destino), "largura": imagem_pagina.width,
            "altura": imagem_pagina.height, "recorte": recorte}
