"""Operações de uma página para áreas e posições de diagramas."""
from dataclasses import replace
import json

from abbychess import arrumacao
from abbychess.gravacao import ConflitoDeTrava
from abbychess.operacoes import revisoes
from abbychess.operacoes.consulta import revisao_pagina
from abbychess.operacoes.projetos import resolver_pagina
from abbychess.pagina_em_json import pagina_para_json


def alterar(projeto, pid, revisao, operacao_id, tipo, dados, aplicar):
    if revisoes.ha_pendente(projeto.pasta):
        raise ConflitoDeTrava("Há operação pendente; use historico recuperar")
    pedido = {"pid": pid, "revisao": revisao, "operacao_id": operacao_id,
              "tipo": tipo, "dados": dados}
    assinatura = revisoes._hash(revisoes._json(pedido))
    if aplicar:
        anterior = revisoes.anterior(projeto, operacao_id, assinatura)
        if anterior is not None:
            return anterior
    indice, pid, pagina = resolver_pagina(projeto, None, pid)
    if pagina is None:
        raise ValueError("A página deve possuir conteúdo gravado")
    atual = revisao_pagina(projeto, indice, pid, pagina)
    if revisao != atual:
        raise ConflitoDeTrava("A página mudou; consulte novamente")
    copia = pagina.instantaneo()
    if tipo in ("area-definir", "area-criar", "area-apagar"):
        _area(projeto, indice, copia, dados, tipo)
    elif tipo in ("diagrama-fen", "diagrama-criar", "diagrama-apagar"):
        _fen(projeto, indice, copia, dados, tipo)
    else:
        raise ValueError("Operação desconhecida")
    arrumacao.arrumar(copia, projeto.dados.chave_das_pecas)
    nova = revisao_pagina(projeto, indice, pid, copia)
    resultado = {"pagina": indice + 1, "pid": pid, "operacao_id": operacao_id,
                 "revisao_anterior": atual, "revisao": nova if aplicar else atual,
                 "revisao_resultante": nova, "gravado": aplicar}
    if not aplicar:
        return resultado
    arquivo = revisoes.arquivo_pagina(projeto, pid)
    antes = arquivo.read_bytes()
    depois = revisoes._json(pagina_para_json(copia, projeto.ordem.pagina_da_fonte(copia)))
    resultado["snapshot"] = f"{revisoes.PASTA}/{revisoes._chave(operacao_id)}/antes.json"
    revisoes.preparar(projeto, operacao_id, assinatura, pid, antes, depois, resultado, tipo)
    return revisoes.recuperar(projeto)["resultado"]


def _area(projeto, indice, pagina, dados, tipo):
    from abbychess.zonas import Zona
    from abbychess.operacoes.navegacao import imagem_da_pagina

    if not isinstance(dados, dict) or not isinstance(dados.get("id"), str) or not dados["id"]:
        raise ValueError("A área deve ter um ID")
    indices = [i for i, z in enumerate(pagina.zonas) if z.id == dados["id"]]
    if tipo == "area-apagar":
        if len(indices) != 1 or set(dados) != {"id"}:
            raise ValueError("Área não encontrada ou ID duplicado")
        pagina.zonas = [z for z in pagina.zonas if z.id != dados["id"]]
        return
    caixa = dados.get("caixa")
    if (not isinstance(caixa, list) or len(caixa) != 4 or
            any(type(x) is not int for x in caixa) or
            not (0 <= caixa[0] < caixa[2] and 0 <= caixa[1] < caixa[3])):
        raise ValueError("Caixa da área inválida")
    if (tipo == "area-definir" and len(indices) != 1) or (tipo == "area-criar" and indices):
        raise ValueError("O ID da área já existe ou não foi encontrado")
    imagem = imagem_da_pagina(projeto, indice)
    if caixa[2] > imagem.width or caixa[3] > imagem.height:
        raise ValueError("Área fora dos limites da página")
    conhecidos = {"id", "tipo", "funcao", "caixa", "ordem", "automatica", "snip", "diagrama_id"}
    if set(dados) - conhecidos:
        raise ValueError("A área contém campos desconhecidos")
    anterior = pagina.zonas[indices[0]].como_dict() if indices else {}
    zona = Zona.de_dict({**anterior, **dados})
    pagina.zonas = list(pagina.zonas)
    if indices:
        pagina.zonas[indices[0]] = zona
    else:
        pagina.zonas.append(zona)


def _fen(projeto, indice, pagina, dados, tipo):
    import chess
    from core.editorial_legacy import leitura_de_fen
    from abbychess.diagramas import DiagramaLido, LADO_DO_USUARIO
    from abbychess.operacoes.navegacao import imagem_da_pagina

    if not isinstance(dados, dict) or not isinstance(dados.get("id"), str) or not dados["id"]:
        raise ValueError("Informe o ID do diagrama")
    indices = [i for i, d in enumerate(pagina.diagramas) if d.id == dados["id"]]
    if tipo == "diagrama-apagar":
        if len(indices) != 1 or set(dados) != {"id"}:
            raise ValueError("Diagrama não encontrado ou ID duplicado")
        if any(z.diagrama_id == dados["id"] for z in pagina.zonas):
            raise ValueError("Remova primeiro os vínculos das áreas com o diagrama")
        caixa = pagina.diagramas[indices[0]].caixa
        pagina.diagramas = [d for d in pagina.diagramas if d.id != dados["id"]]
        pagina.tabuleiros = [t for t in pagina.tabuleiros if tuple(t) != tuple(caixa)]
        return
    esperado = {"id", "fen", "caixa"} if tipo == "diagrama-criar" else {"id", "fen"}
    if set(dados) != esperado:
        raise ValueError("Informe o ID do diagrama e um FEN completo")
    try:
        board = chess.Board(dados["fen"])
    except (TypeError, ValueError) as erro:
        raise ValueError("FEN inválido") from erro
    if not board.is_valid() or board.ep_square is not None or board.halfmove_clock != 0:
        raise ValueError("Posição inválida ou estado FEN não representável pelo diagrama")
    if tipo == "diagrama-criar":
        caixa = dados["caixa"]
        imagem = imagem_da_pagina(projeto, indice)
        if (indices or not isinstance(caixa, list) or len(caixa) != 4 or
                any(type(v) is not int for v in caixa) or
                not (0 <= caixa[0] < caixa[2] <= imagem.width and 0 <= caixa[1] < caixa[3] <= imagem.height) or
                tuple(caixa) in [tuple(t) for t in pagina.tabuleiros]):
            raise ValueError("ID ou caixa do diagrama inválido ou duplicado")
        antigo = DiagramaLido(tuple(caixa), id=dados["id"])
    else:
        if len(indices) != 1:
            raise ValueError("Diagrama não encontrado ou ID duplicado")
        antigo = pagina.diagramas[indices[0]]
    leitura = leitura_de_fen(board.fen(), antigo.caixa, orientacao=antigo.orientacao)
    pagina.diagramas = list(pagina.diagramas)
    novo = replace(antigo, casas=leitura.casas,
        lado="w" if board.turn else "b", lado_origem=LADO_DO_USUARIO,
        roque=board.castling_xfen().replace("-", ""), roque_informado=True,
        numero=board.fullmove_number, conferido=True)
    if indices:
        pagina.diagramas[indices[0]] = novo
    else:
        pagina.diagramas.append(novo)
        pagina.tabuleiros = list(pagina.tabuleiros) + [tuple(dados["caixa"])]
