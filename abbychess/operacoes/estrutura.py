"""Operações de uma página para áreas e posições de diagramas.

O módulo carrega o core editorial (a leitura do FEN): a CLI só o importa nestes comandos."""
from dataclasses import replace

import chess
from core.editorial_legacy import leitura_de_fen

from abbychess import arrumacao
from abbychess.diagramas import LADO_DO_USUARIO, DiagramaLido
from abbychess.gravacao import ConflitoDeTrava
from abbychess.operacoes import revisoes
from abbychess.operacoes.navegacao import imagem_da_pagina
from abbychess.operacoes.projetos import resolver_pagina, revisao_pagina
from abbychess.pagina_em_json import pagina_para_json
from abbychess.zonas import Zona

_CAMPOS_DA_AREA = {"id", "tipo", "funcao", "caixa", "ordem", "automatica", "snip", "diagrama_id"}


def _id_do_pedido(dados, mensagem):
    if not isinstance(dados, dict) or not isinstance(dados.get("id"), str) or not dados["id"]:
        raise ValueError(mensagem)


def _caixa_valida(caixa):
    """[x0, y0, x1, y1] de inteiros, com x0 < x1 e y0 < y1, a partir de zero."""
    return (isinstance(caixa, list) and len(caixa) == 4 and all(type(x) is int for x in caixa)
            and 0 <= caixa[0] < caixa[2] and 0 <= caixa[1] < caixa[3])


def _cabe(caixa, imagem):
    return caixa[2] <= imagem.width and caixa[3] <= imagem.height


def _apagar_area(pagina, dados, indices):
    if len(indices) != 1 or set(dados) != {"id"}:
        raise ValueError("Área não encontrada ou ID duplicado")
    pagina.zonas = [z for z in pagina.zonas if z.id != dados["id"]]


def _conferir_area(projeto, indice, dados, tipo, indices):
    if not _caixa_valida(dados.get("caixa")):
        raise ValueError("Caixa da área inválida")
    if (tipo == "area-definir" and len(indices) != 1) or (tipo == "area-criar" and indices):
        raise ValueError("O ID da área já existe ou não foi encontrado")
    if not _cabe(dados["caixa"], imagem_da_pagina(projeto, indice)):
        raise ValueError("Área fora dos limites da página")
    if set(dados) - _CAMPOS_DA_AREA:
        raise ValueError("A área contém campos desconhecidos")


def _gravar_area(pagina, dados, indices):
    anterior = pagina.zonas[indices[0]].como_dict() if indices else {}
    zona = Zona.de_dict({**anterior, **dados})
    pagina.zonas = list(pagina.zonas)
    if indices:
        pagina.zonas[indices[0]] = zona
    else:
        pagina.zonas.append(zona)


def _area(projeto, indice, pagina, dados, tipo):
    _id_do_pedido(dados, "A área deve ter um ID")
    indices = [i for i, z in enumerate(pagina.zonas) if z.id == dados["id"]]
    if tipo == "area-apagar":
        _apagar_area(pagina, dados, indices)
        return
    _conferir_area(projeto, indice, dados, tipo, indices)
    _gravar_area(pagina, dados, indices)


def _apagar_diagrama(pagina, dados, indices):
    if len(indices) != 1 or set(dados) != {"id"}:
        raise ValueError("Diagrama não encontrado ou ID duplicado")
    if any(z.diagrama_id == dados["id"] for z in pagina.zonas):
        raise ValueError("Remova primeiro os vínculos das áreas com o diagrama")
    caixa = pagina.diagramas[indices[0]].caixa
    pagina.diagramas = [d for d in pagina.diagramas if d.id != dados["id"]]
    pagina.tabuleiros = [t for t in pagina.tabuleiros if tuple(t) != tuple(caixa)]


def _tabuleiro(dados, tipo):
    """A posição do FEN pedido, se o diagrama consegue representá-la."""
    esperado = {"id", "fen", "caixa"} if tipo == "diagrama-criar" else {"id", "fen"}
    if set(dados) != esperado:
        raise ValueError("Informe o ID do diagrama e um FEN completo")
    try:
        board = chess.Board(dados["fen"])
    except (TypeError, ValueError) as erro:
        raise ValueError("FEN inválido") from erro
    if not board.is_valid() or board.ep_square is not None or board.halfmove_clock != 0:
        raise ValueError("Posição inválida ou estado FEN não representável pelo diagrama")
    return board


def _diagrama_novo(projeto, indice, pagina, dados, indices):
    caixa = dados["caixa"]
    imagem = imagem_da_pagina(projeto, indice)
    if (indices or not _caixa_valida(caixa) or not _cabe(caixa, imagem)
            or tuple(caixa) in {tuple(t) for t in pagina.tabuleiros}):
        raise ValueError("ID ou caixa do diagrama inválido ou duplicado")
    return DiagramaLido(tuple(caixa), id=dados["id"])


def _diagrama_alvo(projeto, indice, pagina, dados, tipo, indices):
    """O diagrama que recebe a posição: o novo, na caixa pedida, ou o existente com o ID."""
    if tipo == "diagrama-criar":
        return _diagrama_novo(projeto, indice, pagina, dados, indices)
    if len(indices) != 1:
        raise ValueError("Diagrama não encontrado ou ID duplicado")
    return pagina.diagramas[indices[0]]


def _gravar_diagrama(pagina, antigo, board, dados, indices):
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


def _fen(projeto, indice, pagina, dados, tipo):
    _id_do_pedido(dados, "Informe o ID do diagrama")
    indices = [i for i, d in enumerate(pagina.diagramas) if d.id == dados["id"]]
    if tipo == "diagrama-apagar":
        _apagar_diagrama(pagina, dados, indices)
        return
    board = _tabuleiro(dados, tipo)
    antigo = _diagrama_alvo(projeto, indice, pagina, dados, tipo, indices)
    _gravar_diagrama(pagina, antigo, board, dados, indices)


_OPERACOES = {**{tipo: _area for tipo in ("area-definir", "area-criar", "area-apagar")},
              **{tipo: _fen for tipo in ("diagrama-fen", "diagrama-criar", "diagrama-apagar")}}


def alterar(projeto, pid, revisao, operacao_id, tipo, dados, aplicar):
    if revisoes.ha_pendente(projeto.pasta):
        raise ConflitoDeTrava("Há operação pendente; use historico recuperar")
    pedido = {"pid": pid, "revisao": revisao, "operacao_id": operacao_id,
              "tipo": tipo, "dados": dados}
    assinatura = revisoes.hash_de(revisoes.json_canonico(pedido))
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
    if tipo not in _OPERACOES:
        raise ValueError("Operação desconhecida")
    copia = pagina.instantaneo()
    _OPERACOES[tipo](projeto, indice, copia, dados, tipo)
    arrumacao.arrumar(copia, projeto.dados.chave_das_pecas)
    nova = revisao_pagina(projeto, indice, pid, copia)
    resultado = {"pagina": indice + 1, "pid": pid, "operacao_id": operacao_id,
                 "revisao_anterior": atual, "revisao": nova if aplicar else atual,
                 "revisao_resultante": nova, "gravado": aplicar}
    if not aplicar:
        return resultado
    arquivo = revisoes.arquivo_pagina(projeto, pid)
    antes = arquivo.read_bytes()
    depois = revisoes.json_canonico(pagina_para_json(copia, projeto.ordem.pagina_da_fonte(copia)))
    resultado["snapshot"] = f"{revisoes.PASTA}/{revisoes.chave_de(operacao_id)}/antes.json"
    revisoes.preparar(projeto, operacao_id, assinatura, pid, antes, depois, resultado, tipo)
    return revisoes.recuperar(projeto)["resultado"]
