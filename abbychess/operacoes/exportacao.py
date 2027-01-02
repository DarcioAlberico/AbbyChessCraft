"""Exportação externa sem interface, com publicação apenas após validação.

O módulo carrega os exportadores (centenas de milissegundos): a CLI só o importa em `exportar`."""
from dataclasses import asdict
import os
from pathlib import Path
import tempfile

from abbychess import exportador_editorial as editorial
from abbychess import exportar as ocr
from abbychess import modelo_editorial
from abbychess.pedido import idioma_do_arquivo, idioma_do_livro

FORMATOS = {"ocr": {"txt", "docx", "epub", "pdf", "pgn"},
            "editorial": {"html", "docx", "epub", "pdf"}}
_VALIDADOS_NO_OCR = {"docx", "epub", "pdf"}


def _conferir_formato(origem, formato, destino):
    if origem not in FORMATOS or formato not in FORMATOS[origem]:
        raise ValueError("Formato incompatível com a origem escolhida")
    if destino.suffix.lower() != "." + formato:
        raise ValueError("A extensão do destino deve corresponder ao formato")


def _conferir_destino(projeto, raiz, destino):
    if destino == raiz or raiz in destino.parents:
        raise ValueError("O destino deve ficar fora do projeto")
    if destino == Path(projeto.fonte).resolve():
        raise ValueError("O destino não pode ser a fonte do livro")


def _conferir_publicacao(destino, sobrescrever):
    if destino.exists() and not sobrescrever:
        raise FileExistsError("O destino já existe; use --sobrescrever para substituí-lo")
    if not destino.parent.is_dir():
        raise FileNotFoundError("A pasta de destino não existe")


def _exportar_ocr(projeto, temporario, formato):
    resumo, relatorio = ocr.exportar_com_relatorio(projeto, temporario)
    problemas = editorial.validar_exportacao(temporario, formato) if formato in _VALIDADOS_NO_OCR else []
    return resumo, {**asdict(relatorio), "avisos": relatorio.avisos()}, problemas


def _documento_editorial(raiz):
    """O documento editorial válido e a pasta dos recursos dele, todos dentro do projeto."""
    documento = modelo_editorial.abrir(raiz / "edicao" / "documento-editorial.json")
    erros = modelo_editorial.validar_documento(documento)
    pasta_recursos = (raiz / "edicao" / "recursos").resolve()
    if erros:
        raise ValueError("Documento editorial inválido: " + "; ".join(erros))
    if raiz not in pasta_recursos.parents:
        raise ValueError("A pasta de recursos deve ficar dentro do projeto")
    for nome in documento.recursos_referenciados():
        arquivo = pasta_recursos / nome
        if not arquivo.is_file() or arquivo.resolve().parent != pasta_recursos:
            raise ValueError(f"Recurso editorial ausente ou fora do projeto: {nome}")
    return documento, pasta_recursos


def _exportar_editorial(projeto, raiz, temporario, formato):
    documento, pasta_recursos = _documento_editorial(raiz)
    recursos = editorial.carregar_recursos(pasta_recursos, documento)
    titulo = projeto.dados.nome
    idioma = idioma_do_arquivo(idioma_do_livro(projeto))
    if formato == "html":
        editorial.gravar_html(documento, temporario, titulo=titulo, recursos=recursos, idioma=idioma)
        relatorio = {"avisos": editorial.analisar(documento).linhas()}
        problemas = editorial.validar_exportacao(temporario, formato)
    else:
        _, avisos, problemas = editorial.exportar_com_relatorio(
            documento, temporario, formato=formato, titulo=titulo, recursos=recursos,
            idioma=idioma)
        relatorio = {"avisos": avisos}
    return "Documento editorial exportado", relatorio, problemas


def exportar(projeto, destino, origem, formato, sobrescrever=False):
    destino = Path(destino).resolve()
    raiz = Path(projeto.pasta).resolve()
    _conferir_destino(projeto, raiz, destino)
    _conferir_formato(origem, formato, destino)
    _conferir_publicacao(destino, sobrescrever)
    fd, nome = tempfile.mkstemp(prefix=".abby-export-", suffix="." + formato, dir=destino.parent)
    os.close(fd)
    temporario = Path(nome)
    try:
        if origem == "ocr":
            resumo, relatorio, problemas = _exportar_ocr(projeto, temporario, formato)
        else:
            resumo, relatorio, problemas = _exportar_editorial(projeto, raiz, temporario, formato)
        if problemas:
            raise ValueError("Arquivo exportado não passou na validação: " + "; ".join(map(str, problemas)))
        if sobrescrever:
            os.replace(temporario, destino)
        else:
            os.link(temporario, destino)
        return {"caminho": str(destino), "origem": origem, "formato": formato,
                "resumo": resumo, "relatorio": relatorio, "validacao": problemas,
                "avisos": relatorio["avisos"]}
    finally:
        temporario.unlink(missing_ok=True)
