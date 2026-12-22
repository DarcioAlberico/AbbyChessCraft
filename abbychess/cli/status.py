"""Informações de disponibilidade que não carregam modelos nem interface gráfica."""
import importlib.metadata
import importlib.util
import platform
import shutil


def disponivel(modulo):
    try:
        return importlib.util.find_spec(modulo) is not None
    except (ImportError, ValueError):
        return False


def versao_distribuicao(nome):
    try:
        return importlib.metadata.version(nome)
    except importlib.metadata.PackageNotFoundError:
        return None


def mcp_compativel():
    versao = versao_distribuicao("mcp")
    if not versao or not disponivel("mcp"):
        return False
    try:
        partes = versao.split(".")
        return (int(partes[0]), int(partes[1])) >= (1, 30) and int(partes[0]) == 1
    except (ValueError, IndexError):
        return False


def versao():
    return {"programa": versao_distribuicao("abbychesscraft") or "desconhecida",
            "contrato": "1.0", "core": versao_distribuicao("PyBoxEditor"),
            "core_disponivel": disponivel("core"),
            "opcionais": {"mcp": mcp_compativel(), "mcp_versao": versao_distribuicao("mcp"),
                          "ollama_cli": shutil.which("ollama") is not None}}


def capacidades():
    consultas = ["projeto info", "projeto paginas", "projeto identificar", "projeto validar", "projeto migrar", "pagina mostrar",
                 "pagina imagem", "pagina regioes", "pagina glifos", "pagina diagramas",
                 "livro resumo", "livro sequencia", "livro pendencias", "livro apagadas",
                 "livro mover", "livro apagar", "livro restaurar", "pagina area-definir",
                 "pagina area-criar", "pagina area-apagar", "pagina diagrama-fen",
                 "pagina diagrama-criar", "pagina diagrama-apagar", "ocr", "exportar",
                 "transacao aplicar", "transacao restaurar", "receita executar", "receita status",
                 "lexico listar", "lexico adicionar", "lexico remover",
                 "padroes listar", "padroes ensinar", "padroes remover",
                 "texto mostrar", "texto buscar", "texto contexto", "texto aplicar --previa",
                 "texto aplicar --aplicar", "historico listar", "historico restaurar",
                 "historico recuperar", "ia contexto", "ia revisar", "ia aplicar --previa",
                 "ia aplicar --aplicar"]
    core = disponivel("core")
    mcp = mcp_compativel()
    return {"operacoes": ["versao", "capacidades", "diagnostico"] + consultas + ["ia mcp"],
            "disponibilidade": {**{nome: core for nome in consultas}, "ia mcp": core and mcp},
            "permissoes": {"leitura": True, "escrita": True, "gravar_imagem_externa": True,
                           "escopo_escrita": "páginas, sequência, padrões e léxico sob trava exclusiva; exportação externa"},
            "limites": {"limite_paginacao_maximo": 1000, "texto_maximo": 10000,
                        "contexto_maximo": 10000, "margem_contexto_maxima": 1000,
                        "imagem_maximo_pixels": 80000000},
            "escrita": True}


def diagnostico(caminho=None):
    dados = {"python": platform.python_version(), "core_disponivel": disponivel("core"),
             "core_versao": versao_distribuicao("PyBoxEditor"),
             "ollama_cli_disponivel": shutil.which("ollama") is not None,
             "modelos": "não verificados", "projeto": None}
    if caminho:
        from abbychess.operacoes import projetos

        with projetos.abrir_consulta(caminho) as projeto:
            dados["projeto"] = {"versao": projeto.dados.versao,
                                "fonte_ausente": projeto.origem.ausente,
                                "somente_leitura": True,
                                "espaco_livre_bytes": shutil.disk_usage(projeto.pasta).free}
    return dados
