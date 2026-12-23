"""Argumentos e envelope público da CLI."""
import argparse
import json
import logging
import sys

from abbychess.cli import status
from abbychess.cli.erros import ArgumentosInvalidos, FALHA_INTERNA, codigo_do_erro, mensagem_do_erro

_log = logging.getLogger("abbychess.cli")


class Analisador(argparse.ArgumentParser):
    def error(self, message):
        raise ArgumentosInvalidos(message)


def _modo(sub):
    escolha = sub.add_mutually_exclusive_group(required=True)
    escolha.add_argument("--previa", action="store_true")
    escolha.add_argument("--aplicar", action="store_true")


def _paginacao(sub, limite=100):
    sub.add_argument("--limite", type=int, default=limite)
    sub.add_argument("--cursor", type=int, default=0)


def _selecao(sub):
    selecao = sub.add_mutually_exclusive_group(required=True)
    selecao.add_argument("--pagina", type=int)
    selecao.add_argument("--pid", type=int)


def _acoes(comandos, nome):
    return comandos.add_parser(nome).add_subparsers(dest="acao", required=True)


def _lexico_e_padroes(comandos):
    lexico = _acoes(comandos, "lexico")
    _paginacao(lexico.add_parser("listar"))
    for acao in ("adicionar", "remover"):
        sub = lexico.add_parser(acao)
        sub.add_argument("palavra")
        sub.add_argument("--revisao", required=True)
        _modo(sub)
    padroes = _acoes(comandos, "padroes")
    _paginacao(padroes.add_parser("listar"))
    ensinar = padroes.add_parser("ensinar")
    ensinar.add_argument("--pid", type=int, required=True)
    ensinar.add_argument("--gid", required=True)
    ensinar.add_argument("--caractere", required=True)
    ensinar.add_argument("--revisao", required=True)
    _modo(ensinar)
    remover = padroes.add_parser("remover")
    remover.add_argument("--caminho", required=True)
    remover.add_argument("--sha256", required=True)
    _modo(remover)


def _receitas_e_transacoes(comandos):
    receitas = _acoes(comandos, "receita")
    receita = receitas.add_parser("executar")
    receita.add_argument("--arquivo", required=True)
    _modo(receita)
    receitas.add_parser("status").add_argument("--receita-id", required=True)
    transacoes = _acoes(comandos, "transacao")
    transacao = transacoes.add_parser("aplicar")
    transacao.add_argument("--arquivo", required=True)
    _modo(transacao)
    restauracao = transacoes.add_parser("restaurar")
    restauracao.add_argument("--operacao-id", required=True)
    restauracao.add_argument("--id-restauracao", required=True)
    restauracao.add_argument("--aplicar", action="store_true", required=True)


def _exportar_e_ocr(comandos):
    exportar = comandos.add_parser("exportar")
    exportar.add_argument("--origem", choices=("ocr", "editorial"), required=True)
    exportar.add_argument("--formato", choices=("txt", "pgn", "pdf", "docx", "epub", "html"), required=True)
    exportar.add_argument("--saida", required=True)
    exportar.add_argument("--sobrescrever", action="store_true")
    ocr = comandos.add_parser("ocr")
    ocr.add_argument("--de", type=int, required=True)
    ocr.add_argument("--ate", type=int)
    ocr.add_argument("--timeout", type=float, default=300)
    _modo(ocr)
    for nome in ("versao", "capacidades", "diagnostico"):
        comandos.add_parser(nome)


def _projeto(comandos):
    projeto = _acoes(comandos, "projeto")
    projeto.add_parser("info")
    projeto.add_parser("validar")
    projeto.add_parser("migrar").add_argument("--aplicar", action="store_true", required=True)
    identificar = projeto.add_parser("identificar", help="fixar identidade persistente em projeto antigo")
    identificar.add_argument("--aplicar", action="store_true", required=True)
    _paginacao(projeto.add_parser("paginas"))


def _estrutura_da_pagina(pagina, acao):
    sub = pagina.add_parser(acao)
    sub.add_argument("--pid", type=int, required=True)
    sub.add_argument("--revisao", required=True)
    sub.add_argument("--operacao-id", required=True)
    if acao in ("area-definir", "area-criar"):
        sub.add_argument("--arquivo", required=True)
    else:
        sub.add_argument("--id", required=True)
    if acao in ("diagrama-fen", "diagrama-criar"):
        sub.add_argument("--fen", required=True)
    if acao == "diagrama-criar":
        sub.add_argument("--caixa", nargs=4, type=int, required=True)
    _modo(sub)


def _pagina(comandos):
    pagina = _acoes(comandos, "pagina")
    for acao in ("mostrar", "imagem", "regioes", "glifos", "diagramas"):
        sub = pagina.add_parser(acao)
        _selecao(sub)
        if acao in ("regioes", "glifos", "diagramas"):
            _paginacao(sub)
        if acao == "imagem":
            sub.add_argument("--saida", required=True)
            sub.add_argument("--recorte", nargs=4, type=int, metavar=("X0", "Y0", "X1", "Y1"))
    for acao in ("area-definir", "area-criar", "area-apagar", "diagrama-fen", "diagrama-criar", "diagrama-apagar"):
        _estrutura_da_pagina(pagina, acao)


def _livro(comandos):
    livro = _acoes(comandos, "livro")
    for acao in ("resumo", "sequencia", "pendencias", "apagadas"):
        sub = livro.add_parser(acao)
        if acao != "resumo":
            _paginacao(sub)
    for acao in ("mover", "apagar", "restaurar"):
        sub = livro.add_parser(acao)
        sub.add_argument("--pid", type=int, action="append", required=True)
        if acao == "mover":
            sub.add_argument("--depois-pid", type=int)
        sub.add_argument("--revisao", required=True)
        _modo(sub)


def _proposta(acoes, nome, **ajuda):
    proposta = acoes.add_parser(nome, **ajuda)
    proposta.add_argument("--arquivo", required=True)
    proposta.add_argument("--revisao")
    proposta.add_argument("--chave-idempotencia")
    _modo(proposta)


def _texto(comandos):
    texto = _acoes(comandos, "texto")
    mostrar = texto.add_parser("mostrar")
    _selecao(mostrar)
    _paginacao(mostrar, limite=10000)
    buscar = texto.add_parser("buscar")
    _selecao(buscar)
    buscar.add_argument("termo")
    _paginacao(buscar)
    contexto = texto.add_parser("contexto")
    _selecao(contexto)
    contexto.add_argument("--inicio", type=int, required=True)
    contexto.add_argument("--fim", type=int, required=True)
    contexto.add_argument("--revisao", required=True)
    contexto.add_argument("--margem", type=int, default=80)
    _proposta(texto, "aplicar", help="validar proposta e produzir prévia")


def _historico(comandos):
    historico = _acoes(comandos, "historico")
    _paginacao(historico.add_parser("listar"))
    historico.add_parser("recuperar")
    restaurar = historico.add_parser("restaurar")
    restaurar.add_argument("--operacao-id", required=True)
    restaurar.add_argument("--id-restauracao", required=True)
    restaurar.add_argument("--revisao", required=True)
    restaurar.add_argument("--aplicar", action="store_true", required=True)


def _ia(comandos):
    ia = _acoes(comandos, "ia")
    for nome in ("contexto", "revisar"):
        sub = ia.add_parser(nome)
        _selecao(sub)
        sub.add_argument("--inicio", type=int)
        sub.add_argument("--limite", type=int, default=4000)
        sub.add_argument("--regiao")
        if nome == "contexto":
            sub.add_argument("--imagem", action="store_true")
            sub.add_argument("--saida-imagem")
        else:
            sub.add_argument("--modelo", required=True)
            sub.add_argument("--endereco", default="http://127.0.0.1:11434")
            sub.add_argument("--timeout", type=float, default=120)
            sub.add_argument("--manter-segundos", type=int)
            sub.add_argument("--permitir-remoto", action="store_true")
    _proposta(ia, "aplicar")
    mcp = ia.add_parser("mcp")
    mcp.add_argument("--raiz-permitida", action="append", required=True)
    mcp.add_argument("--permitir-escrita", action="store_true")


def parser():
    p = Analisador(prog="abbychess-cli")
    p.add_argument("--projeto")
    p.add_argument("--json", action="store_true")
    comandos = p.add_subparsers(dest="comando", required=True)
    for montar in (_lexico_e_padroes, _receitas_e_transacoes, _exportar_e_ocr, _projeto, _pagina,
                   _livro, _texto, _historico, _ia):
        montar(comandos)
    return p


_STATUS = {"versao": lambda a: status.versao(), "capacidades": lambda a: status.capacidades(),
           "diagnostico": lambda a: status.diagnostico(a.projeto)}


def _resultado(a):
    """(código, dados, erro) do comando; um resultado incompleto também tem código e erro."""
    if a.comando in _STATUS:
        return 0, _STATUS[a.comando](a), None
    # Os comandos de projeto carregam o domínio (numpy e o core); versao e capacidades não.
    from abbychess.cli import comandos

    dados = comandos.executar(a)
    codigo, erro = comandos.resultado_parcial(a, dados)
    return codigo, dados, erro


def _mcp(a):
    """O servidor MCP usa stdout para o protocolo: os erros vão a stderr, sem envelope."""
    if not a.projeto or a.json:
        print("MCP exige --projeto e não aceita --json.", file=sys.stderr)
        return 2
    try:
        from abbychess.ia import mcp
        mcp.executar(a.projeto, a.raiz_permitida, a.permitir_escrita)
    except ImportError:
        print("Dependência MCP ausente; instale abbychesscraft[mcp].", file=sys.stderr)
        return 6
    except (ValueError, OSError):
        print("Não foi possível iniciar o MCP: confira projeto, fontes e raízes permitidas.", file=sys.stderr)
        return 5
    except KeyboardInterrupt:
        return 8
    except Exception:
        _log.exception("Falha interna no servidor MCP.")
        return FALHA_INTERNA
    return 0


def _imprimir(argumentos, codigo, dados, erro):
    envelope = {"versao_contrato": "1.0", "ok": codigo == 0, "dados": dados,
                "avisos": dados.get("avisos", []) if isinstance(dados, dict) else [],
                "erro": None if erro is None else {"codigo": codigo, "mensagem": erro},
                "revisao": dados.get("revisao") if isinstance(dados, dict) else None,
                "operacao_id": dados.get("operacao_id") if isinstance(dados, dict) else None}
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(envelope if "--json" in argumentos else (dados if not erro else envelope["erro"]),
                     ensure_ascii=False, indent=2))


def _encerrar(argumentos, codigo, dados, erro):
    modo_mcp = any(argumentos[i:i + 2] == ["ia", "mcp"] for i in range(len(argumentos) - 1))
    if modo_mcp and codigo:
        print("Não foi possível iniciar o MCP: confira os argumentos.", file=sys.stderr)
        return codigo
    _imprimir(argumentos, codigo, dados, erro)
    return codigo


def main(argv=None):
    argumentos = list(sys.argv[1:] if argv is None else argv)
    codigo, dados, erro = 0, None, None
    try:
        a = parser().parse_args(argumentos)
        if a.comando == "ia" and a.acao == "mcp":
            return _mcp(a)
        codigo, dados, erro = _resultado(a)
    except KeyboardInterrupt:
        codigo, erro = 8, "Operação interrompida; confira se há recuperação pendente"
    except Exception as exc:
        codigo, erro = codigo_do_erro(exc), mensagem_do_erro(exc)
        if codigo == FALHA_INTERNA:
            _log.error("Falha interna da CLI", exc_info=True)
    return _encerrar(argumentos, codigo, dados, erro)
