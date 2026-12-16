"""Argumentos e envelope público da CLI."""
import argparse
import json
import sys

from abbychess.cli import status
from abbychess.gravacao import ConflitoDeTrava
from abbychess.ia.ollama import Indisponivel


class ArgumentosInvalidos(Exception):
    pass


class Analisador(argparse.ArgumentParser):
    def error(self, message):
        raise ArgumentosInvalidos(message)


def parser():
    p = Analisador(prog="abbychess-cli")
    p.add_argument("--projeto")
    p.add_argument("--json", action="store_true")
    comandos = p.add_subparsers(dest="comando", required=True)
    lexico = comandos.add_parser("lexico").add_subparsers(dest="acao", required=True)
    listar_lexico = lexico.add_parser("listar")
    listar_lexico.add_argument("--limite", type=int, default=100)
    listar_lexico.add_argument("--cursor", type=int, default=0)
    for acao in ("adicionar", "remover"):
        sub = lexico.add_parser(acao)
        sub.add_argument("palavra")
        sub.add_argument("--revisao", required=True)
        modo = sub.add_mutually_exclusive_group(required=True)
        modo.add_argument("--previa", action="store_true")
        modo.add_argument("--aplicar", action="store_true")
    padroes = comandos.add_parser("padroes").add_subparsers(dest="acao", required=True)
    listar_padroes = padroes.add_parser("listar")
    listar_padroes.add_argument("--limite", type=int, default=100)
    listar_padroes.add_argument("--cursor", type=int, default=0)
    ensinar = padroes.add_parser("ensinar")
    ensinar.add_argument("--pid", type=int, required=True)
    ensinar.add_argument("--gid", required=True)
    ensinar.add_argument("--caractere", required=True)
    ensinar.add_argument("--revisao", required=True)
    modo = ensinar.add_mutually_exclusive_group(required=True)
    modo.add_argument("--previa", action="store_true")
    modo.add_argument("--aplicar", action="store_true")
    remover = padroes.add_parser("remover")
    remover.add_argument("--caminho", required=True)
    remover.add_argument("--sha256", required=True)
    modo = remover.add_mutually_exclusive_group(required=True)
    modo.add_argument("--previa", action="store_true")
    modo.add_argument("--aplicar", action="store_true")
    receitas = comandos.add_parser("receita").add_subparsers(dest="acao", required=True)
    receita = receitas.add_parser("executar")
    receita.add_argument("--arquivo", required=True)
    modo_receita = receita.add_mutually_exclusive_group(required=True)
    modo_receita.add_argument("--previa", action="store_true")
    modo_receita.add_argument("--aplicar", action="store_true")
    receita_status = receitas.add_parser("status")
    receita_status.add_argument("--receita-id", required=True)
    transacoes = comandos.add_parser("transacao").add_subparsers(dest="acao", required=True)
    transacao = transacoes.add_parser("aplicar")
    transacao.add_argument("--arquivo", required=True)
    modo_transacao = transacao.add_mutually_exclusive_group(required=True)
    modo_transacao.add_argument("--previa", action="store_true")
    modo_transacao.add_argument("--aplicar", action="store_true")
    restauracao = transacoes.add_parser("restaurar")
    restauracao.add_argument("--operacao-id", required=True)
    restauracao.add_argument("--id-restauracao", required=True)
    restauracao.add_argument("--aplicar", action="store_true", required=True)
    exportar = comandos.add_parser("exportar")
    exportar.add_argument("--origem", choices=("ocr", "editorial"), required=True)
    exportar.add_argument("--formato", choices=("txt", "pgn", "pdf", "docx", "epub", "html"), required=True)
    exportar.add_argument("--saida", required=True)
    exportar.add_argument("--sobrescrever", action="store_true")
    ocr = comandos.add_parser("ocr")
    ocr.add_argument("--de", type=int, required=True)
    ocr.add_argument("--ate", type=int)
    ocr.add_argument("--timeout", type=float, default=300)
    modo_ocr = ocr.add_mutually_exclusive_group(required=True)
    modo_ocr.add_argument("--previa", action="store_true")
    modo_ocr.add_argument("--aplicar", action="store_true")
    for nome in ("versao", "capacidades", "diagnostico"):
        comandos.add_parser(nome)
    projeto = comandos.add_parser("projeto").add_subparsers(dest="acao", required=True)
    projeto.add_parser("info")
    projeto.add_parser("validar")
    migrar = projeto.add_parser("migrar")
    migrar.add_argument("--aplicar", action="store_true", required=True)
    identificar = projeto.add_parser("identificar", help="fixar identidade persistente em projeto antigo")
    identificar.add_argument("--aplicar", action="store_true", required=True)
    paginas = projeto.add_parser("paginas")
    paginas.add_argument("--limite", type=int, default=100)
    paginas.add_argument("--cursor", type=int, default=0)
    pagina = comandos.add_parser("pagina").add_subparsers(dest="acao", required=True)
    for acao in ("mostrar", "imagem", "regioes", "glifos", "diagramas"):
        sub = pagina.add_parser(acao)
        selecao = sub.add_mutually_exclusive_group(required=True)
        selecao.add_argument("--pagina", type=int)
        selecao.add_argument("--pid", type=int)
        if acao in ("regioes", "glifos", "diagramas"):
            sub.add_argument("--limite", type=int, default=100)
            sub.add_argument("--cursor", type=int, default=0)
        if acao == "imagem":
            sub.add_argument("--saida", required=True)
            sub.add_argument("--recorte", nargs=4, type=int, metavar=("X0", "Y0", "X1", "Y1"))
    for acao in ("area-definir", "area-criar", "area-apagar", "diagrama-fen", "diagrama-criar", "diagrama-apagar"):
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
        escolha = sub.add_mutually_exclusive_group(required=True)
        escolha.add_argument("--previa", action="store_true")
        escolha.add_argument("--aplicar", action="store_true")
    livro = comandos.add_parser("livro").add_subparsers(dest="acao", required=True)
    for acao in ("resumo", "sequencia", "pendencias", "apagadas"):
        sub = livro.add_parser(acao)
        if acao != "resumo":
            sub.add_argument("--limite", type=int, default=100)
            sub.add_argument("--cursor", type=int, default=0)
    for acao in ("mover", "apagar", "restaurar"):
        sub = livro.add_parser(acao)
        sub.add_argument("--pid", type=int, action="append", required=True)
        if acao == "mover":
            sub.add_argument("--depois-pid", type=int)
        sub.add_argument("--revisao", required=True)
        modo = sub.add_mutually_exclusive_group(required=True)
        modo.add_argument("--previa", action="store_true")
        modo.add_argument("--aplicar", action="store_true")
    texto = comandos.add_parser("texto").add_subparsers(dest="acao", required=True)
    for acao in ("mostrar", "buscar", "contexto"):
        sub = texto.add_parser(acao)
        selecao = sub.add_mutually_exclusive_group(required=True)
        selecao.add_argument("--pagina", type=int)
        selecao.add_argument("--pid", type=int)
        if acao == "mostrar":
            sub.add_argument("--limite", type=int, default=10000)
            sub.add_argument("--cursor", type=int, default=0)
        if acao == "buscar":
            sub.add_argument("termo")
            sub.add_argument("--limite", type=int, default=100)
            sub.add_argument("--cursor", type=int, default=0)
        if acao == "contexto":
            sub.add_argument("--inicio", type=int, required=True)
            sub.add_argument("--fim", type=int, required=True)
            sub.add_argument("--revisao", required=True)
            sub.add_argument("--margem", type=int, default=80)
    proposta = texto.add_parser("aplicar", help="validar proposta e produzir prévia")
    proposta.add_argument("--arquivo", required=True)
    proposta.add_argument("--revisao")
    proposta.add_argument("--chave-idempotencia")
    modo = proposta.add_mutually_exclusive_group(required=True)
    modo.add_argument("--previa", action="store_true")
    modo.add_argument("--aplicar", action="store_true")
    historico = comandos.add_parser("historico").add_subparsers(dest="acao", required=True)
    listar = historico.add_parser("listar")
    listar.add_argument("--limite", type=int, default=100)
    listar.add_argument("--cursor", type=int, default=0)
    historico.add_parser("recuperar")
    restaurar = historico.add_parser("restaurar")
    restaurar.add_argument("--operacao-id", required=True)
    restaurar.add_argument("--id-restauracao", required=True)
    restaurar.add_argument("--revisao", required=True)
    restaurar.add_argument("--aplicar", action="store_true", required=True)
    ia = comandos.add_parser("ia").add_subparsers(dest="acao", required=True)
    for nome in ("contexto", "revisar"):
        sub = ia.add_parser(nome)
        selecao = sub.add_mutually_exclusive_group(required=True)
        selecao.add_argument("--pagina", type=int)
        selecao.add_argument("--pid", type=int)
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
    aplicar_ia = ia.add_parser("aplicar")
    aplicar_ia.add_argument("--arquivo", required=True)
    aplicar_ia.add_argument("--revisao")
    aplicar_ia.add_argument("--chave-idempotencia")
    escolha = aplicar_ia.add_mutually_exclusive_group(required=True)
    escolha.add_argument("--previa", action="store_true")
    escolha.add_argument("--aplicar", action="store_true")
    mcp = ia.add_parser("mcp")
    mcp.add_argument("--raiz-permitida", action="append", required=True)
    mcp.add_argument("--permitir-escrita", action="store_true")
    return p


def _proposta(a):
    from abbychess.operacoes import edicao

    proposta = edicao.carregar_proposta(a.arquivo)
    if a.revisao is not None and a.revisao != proposta["revisao_base"]:
        raise ArgumentosInvalidos("--revisao diverge da revisão da proposta")
    if a.chave_idempotencia is not None and a.chave_idempotencia != proposta["operacao_id"]:
        raise ArgumentosInvalidos("--chave-idempotencia diverge de operacao_id")
    return proposta


def executar(a):
    if a.comando == "versao":
        return status.versao()
    if a.comando == "capacidades":
        return status.capacidades()
    if a.comando == "diagnostico":
        return status.diagnostico(a.projeto)
    if not a.projeto:
        raise ArgumentosInvalidos("Informe --projeto antes do comando")
    if hasattr(a, "limite") and not (1 <= a.limite <= 10000 and getattr(a, "cursor", 0) >= 0):
        raise ArgumentosInvalidos("--limite deve estar entre 1 e 10000 e --cursor deve ser não negativo")
    if (hasattr(a, "limite") and not (a.comando == "texto" and a.acao == "mostrar")
            and not (a.comando == "ia" and a.acao in ("contexto", "revisar")) and a.limite > 1000):
        raise ArgumentosInvalidos("--limite deve estar entre 1 e 1000 para esta listagem")
    if a.comando == "projeto" and a.acao == "paginas" and not (1 <= a.limite <= 1000 and a.cursor >= 0):
        raise ArgumentosInvalidos("--limite deve estar entre 1 e 1000 e --cursor deve ser não negativo")
    if a.comando == "texto" and a.acao == "buscar" and not (1 <= a.limite <= 1000 and a.cursor >= 0):
        raise ArgumentosInvalidos("--limite deve estar entre 1 e 1000 e --cursor deve ser não negativo")
    if a.comando == "texto" and a.acao == "contexto" and not 0 <= a.margem <= 1000:
        raise ArgumentosInvalidos("--margem deve estar entre 0 e 1000")
    if a.comando == "ia" and a.acao == "contexto" and a.imagem != bool(a.saida_imagem):
        raise ArgumentosInvalidos("Use --imagem e --saida-imagem juntos")
    from abbychess.operacoes import projetos
    if a.comando == "projeto" and a.acao == "migrar":
        return projetos.migrar(a.projeto)
    if a.comando in ("lexico", "padroes"):
        from abbychess.operacoes import catalogo
        gravar = a.acao != "listar" and a.aplicar
        abrir = projetos.abrir_edicao if gravar else projetos.abrir_consulta
        with abrir(a.projeto) as projeto:
            if a.comando == "lexico":
                if a.acao == "listar":
                    return catalogo.listar_lexico(projeto, a.limite, a.cursor)
                return catalogo.editar_lexico(projeto, a.acao, a.palavra, a.revisao, a.aplicar)
            if a.acao == "listar":
                return catalogo.listar_padroes(projeto, a.limite, a.cursor)
            if a.acao == "ensinar":
                return catalogo.ensinar(projeto, a.pid, a.gid, a.caractere, a.revisao, a.aplicar)
            return catalogo.remover_padrao(projeto, a.caminho, a.sha256, a.aplicar)
    if a.comando == "receita":
        from abbychess.operacoes import edicao, receitas
        if a.acao == "status":
            with projetos.abrir_consulta(a.projeto) as projeto:
                return receitas.status(projeto, a.receita_id)
        from pathlib import Path
        arquivo = Path(a.arquivo)
        if arquivo.stat().st_size > 10_000_000:
            raise ValueError("A receita excede o limite de 10 MB")
        pedido = json.loads(arquivo.read_text(encoding="utf-8-sig"),
                            object_pairs_hook=edicao._objeto_sem_duplicatas,
                            parse_constant=edicao._constante_invalida)
        abrir = projetos.abrir_edicao if a.aplicar else projetos.abrir_consulta
        with abrir(a.projeto) as projeto:
            return receitas.executar(projeto, pedido, a.aplicar)
    if a.comando == "transacao":
        from abbychess.operacoes import edicao, transacao
        if a.acao == "restaurar":
            with projetos.abrir_edicao(a.projeto) as projeto:
                return transacao.restaurar(projeto, a.operacao_id, a.id_restauracao)
        from pathlib import Path
        arquivo = Path(a.arquivo)
        if arquivo.stat().st_size > 10_000_000:
            raise ValueError("A transação excede o limite de 10 MB")
        pedido = json.loads(arquivo.read_text(encoding="utf-8-sig"),
                            object_pairs_hook=edicao._objeto_sem_duplicatas,
                            parse_constant=edicao._constante_invalida)
        abrir = projetos.abrir_edicao if a.aplicar else projetos.abrir_consulta
        with abrir(a.projeto) as projeto:
            return transacao.aplicar(projeto, pedido, a.aplicar)
    if a.comando == "ocr":
        from abbychess.operacoes import ocr
        inicio = getattr(a, "de")
        return ocr.executar(a.projeto, inicio, a.ate if a.ate is not None else inicio,
                            a.timeout, a.aplicar)
    if a.comando == "pagina" and a.acao in ("area-definir", "area-criar", "area-apagar",
                                              "diagrama-fen", "diagrama-criar", "diagrama-apagar"):
        from abbychess.operacoes import estrutura
        if a.acao in ("area-definir", "area-criar"):
            with open(a.arquivo, encoding="utf-8-sig") as arquivo:
                dados = json.load(arquivo)
        else:
            dados = {"id": a.id}
            if a.acao in ("diagrama-fen", "diagrama-criar"):
                dados["fen"] = a.fen
            if a.acao == "diagrama-criar":
                dados["caixa"] = a.caixa
        abrir = projetos.abrir_edicao if a.aplicar else projetos.abrir_consulta
        with abrir(a.projeto) as projeto:
            return estrutura.alterar(projeto, a.pid, a.revisao, a.operacao_id, a.acao, dados, a.aplicar)
    if a.comando == "livro" and a.acao in ("mover", "apagar", "restaurar"):
        from abbychess.operacoes import livro
        abrir = projetos.abrir_edicao if a.aplicar else projetos.abrir_consulta
        with abrir(a.projeto) as projeto:
            return livro.alterar(projeto, a.acao, a.pid, getattr(a, "depois_pid", None), a.revisao, a.aplicar)
    if a.comando == "projeto" and a.acao == "identificar":
        from abbychess.operacoes.identidade import fixar
        with projetos.abrir_edicao(a.projeto) as projeto:
            return fixar(projeto)
    if a.comando == "ia" and a.acao == "revisar":
        from abbychess.ia import ollama
        return ollama.revisar(a.projeto, a.pagina, a.pid, a.inicio, a.limite,
                              a.endereco, a.modelo, a.timeout, a.permitir_remoto, a.regiao,
                              a.manter_segundos)
    if a.comando == "historico" and a.acao in ("recuperar", "restaurar"):
        from abbychess.operacoes import revisoes
        with projetos.abrir_edicao(a.projeto) as projeto:
            if a.acao == "recuperar":
                return revisoes.recuperar(projeto)
            return revisoes.restaurar(projeto, a.operacao_id, a.id_restauracao, a.revisao)
    if a.comando in ("texto", "ia") and a.acao == "aplicar" and a.aplicar:
        from abbychess.operacoes import edicao
        proposta = _proposta(a)
        with projetos.abrir_edicao(a.projeto) as projeto:
            return edicao.aplicar(projeto, proposta, "agente" if a.comando == "ia" else "cli")
    with projetos.abrir_consulta(a.projeto) as projeto:
        if a.comando == "exportar":
            from abbychess.operacoes import exportacao
            return exportacao.exportar(projeto, a.saida, a.origem, a.formato, a.sobrescrever)
        if a.comando == "ia":
            if a.acao == "aplicar":
                from abbychess.operacoes import edicao
                return edicao.previa(projeto, _proposta(a))
            from abbychess.ia import contexto
            return contexto.montar(projeto, a.pagina, a.pid, a.inicio, a.limite,
                                   a.saida_imagem, a.regiao)
        if a.comando == "historico":
            from abbychess.operacoes import revisoes
            return revisoes.listar(projeto, a.limite, a.cursor)
        if a.comando == "texto":
            if a.acao == "aplicar":
                from abbychess.operacoes import edicao
                return edicao.previa(projeto, _proposta(a))
            from abbychess.operacoes import consulta
            dados = consulta.consultar(projeto, a.pagina, a.pid)
            if a.acao == "buscar":
                return consulta.buscar(dados, a.termo, a.limite, a.cursor)
            if a.acao == "contexto":
                return consulta.contexto(dados, a.inicio, a.fim, a.revisao, a.margem)
            return consulta.fatiar_texto(dados, a.limite, a.cursor)
        if a.comando == "pagina":
            if a.acao == "mostrar":
                return projetos.pagina(projeto, a.pagina, a.pid)
            from abbychess.operacoes import navegacao
            if a.acao == "imagem":
                return navegacao.imagem(projeto, a.pagina, a.pid, a.saida, a.recorte)
            return navegacao.estrutura(projeto, a.pagina, a.pid, a.acao, a.limite, a.cursor)
        if a.comando == "livro":
            from abbychess.operacoes import navegacao
            return navegacao.livro(projeto, a.acao, getattr(a, "limite", 100),
                                  getattr(a, "cursor", 0))
        if a.acao == "info":
            return projetos.info(projeto)
        if a.acao == "validar":
            return projetos.validar(projeto)
        return projetos.paginas(projeto, a.limite, a.cursor)


def main(argv=None):
    argumentos = list(sys.argv[1:] if argv is None else argv)
    modo_mcp = any(argumentos[i:i + 2] == ["ia", "mcp"] for i in range(len(argumentos) - 1))
    codigo, dados, erro = 0, None, None
    try:
        a = parser().parse_args(argumentos)
        if a.comando == "ia" and a.acao == "mcp":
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
                print("Falha interna no servidor MCP.", file=sys.stderr)
                return 9
            return 0
        dados = executar(a)
        if a.comando == "ocr" and not dados["concluida"]:
            codigo, erro = 6, "OCR interrompido; confira o resultado por página"
        if a.comando == "receita" and a.acao == "executar" and a.aplicar and not dados["concluida"]:
            codigo, erro = 7, "Receita parcial; confira o estado de cada etapa"
        if a.comando == "projeto" and a.acao == "validar" and not dados["valido"]:
            codigo, erro = 5, "O projeto contém páginas inválidas"
    except ArgumentosInvalidos as exc:
        codigo, erro = 2, str(exc)
    except FileNotFoundError as exc:
        codigo, erro = 3, str(exc)
    except ConflitoDeTrava as exc:
        codigo, erro = 4, str(exc)
    except ValueError as exc:
        codigo, erro = 5, str(exc)
    except Indisponivel as exc:
        codigo, erro = 6, str(exc)
    except ImportError as exc:
        codigo, erro = 6, str(exc)
    except OSError as exc:
        codigo, erro = 7, str(exc)
    except KeyboardInterrupt:
        codigo, erro = 8, "Operação interrompida; confira se há recuperação pendente"
    except Exception as exc:
        codigo, erro = 9, str(exc)
    envelope = {"versao_contrato": "1.0", "ok": codigo == 0, "dados": dados,
                "avisos": [], "erro": None if erro is None else {"codigo": codigo, "mensagem": erro},
                "revisao": dados.get("revisao") if isinstance(dados, dict) else None,
                "operacao_id": dados.get("operacao_id") if isinstance(dados, dict) else None}
    if modo_mcp and codigo:
        print("Não foi possível iniciar o MCP: confira os argumentos.", file=sys.stderr)
        return codigo
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(envelope if "--json" in argumentos else (dados if not erro else envelope["erro"]), ensure_ascii=False, indent=2))
    return codigo
