"""Alterações explícitas na sequência de páginas."""
import hashlib
import json

from abbychess.gravacao import ConflitoDeTrava
from abbychess.operacoes import revisoes


def revisao_sequencia(projeto):
    dados = projeto.sequencia.para_json()
    return "sha256:" + hashlib.sha256(json.dumps(
        dados, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def _mover(projeto, pids, depois):
    referencia = -1 if depois is None else projeto.ordem.posicao_de(depois)
    if referencia is None:
        raise ValueError("PID de referência não existe")
    return projeto.sequencia.mover(pids, referencia)


_OPERACOES = {"mover": _mover,
              "apagar": lambda projeto, pids, depois: projeto.sequencia.apagar(pids),
              "restaurar": lambda projeto, pids, depois: projeto.sequencia.restaurar(pids)}


def alterar(projeto, acao, pids, depois, revisao, aplicar):
    if revisoes.ha_pendente(projeto.pasta):
        raise ConflitoDeTrava("Há operação pendente; use historico recuperar")
    anterior = revisao_sequencia(projeto)
    if revisao != anterior:
        raise ConflitoDeTrava("A sequência mudou; consulte o livro novamente")
    if not pids or len(set(pids)) != len(pids):
        raise ValueError("Informe PIDs distintos para mover")
    if acao not in _OPERACOES:
        raise ValueError("Operação de sequência desconhecida")
    nova = _OPERACOES[acao](projeto, pids, depois)
    resultado = {"revisao_anterior": anterior, "pids": [e.pid for e in nova.entradas], "gravado": aplicar}
    if aplicar:
        projeto.ordem.gravar(nova)
    resultado["revisao"] = revisao_sequencia(projeto) if aplicar else anterior
    return resultado
