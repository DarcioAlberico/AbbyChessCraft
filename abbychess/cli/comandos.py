"""Execução dos comandos da CLI que usam um projeto: limites e tabela de despacho.

Os módulos que custam centenas de milissegundos para importar (o motor de OCR, a exportação,
as posições de diagrama e as transações, que carregam o core editorial) só entram no comando
que os usa."""
import json

from abbychess.cli.erros import ArgumentosInvalidos
from abbychess.ia import contexto, ollama
from abbychess.operacoes import (catalogo, consulta, edicao, identidade, livro, navegacao,
                                 projetos, receitas, revisoes)

#: Listagens que aceitam até 10.000 itens; as outras param em 1.000.
_LISTAGENS_LONGAS = {("texto", "mostrar"), ("ia", "contexto"), ("ia", "revisar")}
_LIMITE_DO_PEDIDO = 10_000_000


def _chave(a):
    return a.comando, getattr(a, "acao", None)


def _validar_paginacao(a):
    if not hasattr(a, "limite"):
        return
    if not (1 <= a.limite <= 10000 and getattr(a, "cursor", 0) >= 0):
        raise ArgumentosInvalidos("--limite deve estar entre 1 e 10000 e --cursor deve ser não negativo")
    if _chave(a) not in _LISTAGENS_LONGAS and a.limite > 1000:
        raise ArgumentosInvalidos("--limite deve estar entre 1 e 1000 para esta listagem")


def _validar_opcoes(a):
    chave = _chave(a)
    if chave == ("texto", "contexto") and not 0 <= a.margem <= 1000:
        raise ArgumentosInvalidos("--margem deve estar entre 0 e 1000")
    if chave == ("ia", "contexto") and a.imagem != bool(a.saida_imagem):
        raise ArgumentosInvalidos("Use --imagem e --saida-imagem juntos")


def _consultar(funcao):
    def rota(a):
        with projetos.abrir_consulta(a.projeto) as projeto:
            return funcao(projeto, a)
    return rota


def _editar(funcao):
    def rota(a):
        with projetos.abrir_edicao(a.projeto) as projeto:
            return funcao(projeto, a)
    return rota


def _conforme_o_modo(funcao):
    """Prévia lê sem trava exclusiva; --aplicar abre para edição."""
    def rota(a):
        return (_editar if a.aplicar else _consultar)(funcao)(a)
    return rota


def _proposta(a):
    proposta = edicao.carregar_proposta(a.arquivo)
    if a.revisao is not None and a.revisao != proposta["revisao_base"]:
        raise ArgumentosInvalidos("--revisao diverge da revisão da proposta")
    if a.chave_idempotencia is not None and a.chave_idempotencia != proposta["operacao_id"]:
        raise ArgumentosInvalidos("--chave-idempotencia diverge de operacao_id")
    return proposta


def _aplicar_proposta(origem):
    def rota(a):
        if not a.aplicar:
            with projetos.abrir_consulta(a.projeto) as projeto:
                return edicao.previa(projeto, _proposta(a))
        proposta = _proposta(a)
        with projetos.abrir_edicao(a.projeto) as projeto:
            return edicao.aplicar(projeto, proposta, origem)
    return rota


def _texto(projeto, a):
    dados = consulta.consultar(projeto, a.pagina, a.pid)
    if a.acao == "buscar":
        return consulta.buscar(dados, a.termo, a.limite, a.cursor)
    if a.acao == "contexto":
        return consulta.contexto(dados, a.inicio, a.fim, a.revisao, a.margem)
    return consulta.fatiar_texto(dados, a.limite, a.cursor)


def _dados_da_estrutura(a):
    if a.acao in ("area-definir", "area-criar"):
        with open(a.arquivo, encoding="utf-8-sig") as arquivo:
            return json.load(arquivo)
    dados = {"id": a.id}
    if a.acao in ("diagrama-fen", "diagrama-criar"):
        dados["fen"] = a.fen
    if a.acao == "diagrama-criar":
        dados["caixa"] = a.caixa
    return dados


def _estrutura(a):
    from abbychess.operacoes import estrutura

    dados = _dados_da_estrutura(a)
    return _conforme_o_modo(lambda p, a: estrutura.alterar(
        p, a.pid, a.revisao, a.operacao_id, a.acao, dados, a.aplicar))(a)


def _pedido_em_arquivo(rotulo, executar):
    """Lê o pedido JSON antes de abrir o projeto e o executa no modo escolhido."""
    def rota(a):
        pedido = edicao.ler_json_estrito(a.arquivo, _LIMITE_DO_PEDIDO, rotulo)
        return _conforme_o_modo(lambda p, a: executar(p, pedido, a.aplicar))(a)
    return rota


def _transacao():
    from abbychess.operacoes import transacao
    return transacao


def _aplicar_transacao(projeto, pedido, aplicar):
    return _transacao().aplicar(projeto, pedido, aplicar)


def _restaurar_transacao(projeto, a):
    return _transacao().restaurar(projeto, a.operacao_id, a.id_restauracao)


def _ocr(a):
    from abbychess.operacoes import ocr
    inicio = getattr(a, "de")
    return ocr.executar(a.projeto, inicio, a.ate if a.ate is not None else inicio,
                        a.timeout, a.aplicar)


def _exportar(projeto, a):
    from abbychess.operacoes import exportacao
    return exportacao.exportar(projeto, a.saida, a.origem, a.formato, a.sobrescrever)


def _revisar(a):
    return ollama.revisar(a.projeto, a.pagina, a.pid, a.inicio, a.limite, a.endereco, a.modelo,
                          a.timeout, a.permitir_remoto, a.regiao, a.manter_segundos)


def _listagem(funcao):
    return _consultar(lambda p, a: funcao(p, a.limite, a.cursor))


_ESTRUTURA = ("area-definir", "area-criar", "area-apagar", "diagrama-fen", "diagrama-criar",
              "diagrama-apagar")

ROTAS = {
    ("projeto", "info"): _consultar(lambda p, a: projetos.info(p)),
    ("projeto", "validar"): _consultar(lambda p, a: projetos.validar(p)),
    ("projeto", "paginas"): _listagem(projetos.paginas),
    ("projeto", "migrar"): lambda a: projetos.migrar(a.projeto),
    ("projeto", "identificar"): _editar(lambda p, a: identidade.fixar(p)),
    ("pagina", "mostrar"): _consultar(lambda p, a: projetos.pagina(p, a.pagina, a.pid)),
    ("pagina", "imagem"): _consultar(lambda p, a: navegacao.imagem(p, a.pagina, a.pid, a.saida, a.recorte)),
    **{("pagina", acao): _consultar(lambda p, a: navegacao.estrutura(
        p, a.pagina, a.pid, a.acao, a.limite, a.cursor)) for acao in ("regioes", "glifos", "diagramas")},
    **{("pagina", acao): _estrutura for acao in _ESTRUTURA},
    **{("livro", acao): _consultar(lambda p, a: navegacao.livro(
        p, a.acao, getattr(a, "limite", 100), getattr(a, "cursor", 0)))
       for acao in ("resumo", "sequencia", "pendencias", "apagadas")},
    **{("livro", acao): _conforme_o_modo(lambda p, a: livro.alterar(
        p, a.acao, a.pid, getattr(a, "depois_pid", None), a.revisao, a.aplicar))
       for acao in ("mover", "apagar", "restaurar")},
    **{("texto", acao): _consultar(_texto) for acao in ("mostrar", "buscar", "contexto")},
    ("texto", "aplicar"): _aplicar_proposta("cli"),
    ("historico", "listar"): _listagem(revisoes.listar),
    ("historico", "recuperar"): _editar(lambda p, a: revisoes.recuperar(p)),
    ("historico", "restaurar"): _editar(lambda p, a: revisoes.restaurar(
        p, a.operacao_id, a.id_restauracao, a.revisao)),
    ("ia", "contexto"): _consultar(lambda p, a: contexto.montar(
        p, a.pagina, a.pid, a.inicio, a.limite, a.saida_imagem, a.regiao)),
    ("ia", "revisar"): _revisar,
    ("ia", "aplicar"): _aplicar_proposta("agente"),
    ("exportar", None): _consultar(_exportar),
    ("ocr", None): _ocr,
    ("lexico", "listar"): _listagem(catalogo.listar_lexico),
    **{("lexico", acao): _conforme_o_modo(lambda p, a: catalogo.editar_lexico(
        p, a.acao, a.palavra, a.revisao, a.aplicar)) for acao in ("adicionar", "remover")},
    ("padroes", "listar"): _listagem(catalogo.listar_padroes),
    ("padroes", "ensinar"): _conforme_o_modo(lambda p, a: catalogo.ensinar(
        p, a.pid, a.gid, a.caractere, a.revisao, a.aplicar)),
    ("padroes", "remover"): _conforme_o_modo(lambda p, a: catalogo.remover_padrao(
        p, a.caminho, a.sha256, a.aplicar)),
    ("receita", "executar"): _pedido_em_arquivo("A receita", receitas.executar),
    ("receita", "status"): _consultar(lambda p, a: receitas.status(p, a.receita_id)),
    ("transacao", "aplicar"): _pedido_em_arquivo("A transação", _aplicar_transacao),
    ("transacao", "restaurar"): _editar(_restaurar_transacao),
}


def executar(a):
    if not a.projeto:
        raise ArgumentosInvalidos("Informe --projeto antes do comando")
    _validar_paginacao(a)
    _validar_opcoes(a)
    return ROTAS[_chave(a)](a)


def resultado_parcial(a, dados):
    """(código, erro) do resultado que voltou sem exceção mas não está completo."""
    chave = _chave(a)
    if chave == ("ocr", None) and not dados["concluida"]:
        return 6, "OCR interrompido; confira o resultado por página"
    if chave == ("receita", "executar") and a.aplicar and not dados["concluida"]:
        return 7, "Receita parcial; confira o estado de cada etapa"
    if chave == ("projeto", "validar") and not dados["valido"]:
        return 5, "O projeto contém páginas inválidas"
    return 0, None
