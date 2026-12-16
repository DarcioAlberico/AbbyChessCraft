"""Alterações explícitas na sequência de páginas."""
import hashlib
import json

from abbychess.gravacao import ConflitoDeTrava
from abbychess.operacoes import revisoes


def revisao_sequencia(projeto):
    dados = projeto.sequencia.para_json()
    return "sha256:" + hashlib.sha256(json.dumps(
        dados, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def alterar(projeto, acao, pids, depois, revisao, aplicar):
    if revisoes.ha_pendente(projeto.pasta):
        raise ConflitoDeTrava("Há operação pendente; use historico recuperar")
    anterior = revisao_sequencia(projeto)
    if revisao != anterior:
        raise ConflitoDeTrava("A sequência mudou; consulte o livro novamente")
    if not pids or len(set(pids)) != len(pids):
        raise ValueError("Informe PIDs distintos para mover")
    if acao == "mover":
        referencia = -1 if depois is None else projeto.ordem.posicao_de(depois)
        if referencia is None:
            raise ValueError("PID de referência não existe")
        nova = projeto.sequencia.mover(pids, referencia)
    elif acao == "apagar":
        nova = projeto.sequencia.apagar(pids)
    elif acao == "restaurar":
        nova = projeto.sequencia.restaurar(pids)
    else:
        raise ValueError("Operação de sequência desconhecida")
    resultado = {"revisao_anterior": anterior, "pids": [e.pid for e in nova.entradas], "gravado": aplicar}
    if aplicar:
        projeto.ordem.gravar(nova)
        resultado["revisao"] = revisao_sequencia(projeto)
    else:
        resultado["revisao"] = anterior
    return resultado
