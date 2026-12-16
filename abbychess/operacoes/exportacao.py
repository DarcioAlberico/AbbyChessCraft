"""Exportação externa sem interface, com publicação apenas após validação."""
from dataclasses import asdict
import os
from pathlib import Path
import tempfile


def exportar(projeto, destino, origem, formato, sobrescrever=False):
    from abbychess import exportador_editorial as editorial

    destino = Path(destino).resolve()
    raiz = Path(projeto.pasta).resolve()
    if destino == raiz or raiz in destino.parents:
        raise ValueError("O destino deve ficar fora do projeto")
    if destino == Path(projeto.fonte).resolve():
        raise ValueError("O destino não pode ser a fonte do livro")
    formatos = {"ocr": {"txt", "docx", "epub", "pdf", "pgn"},
                "editorial": {"html", "docx", "epub", "pdf"}}
    if origem not in formatos or formato not in formatos[origem]:
        raise ValueError("Formato incompatível com a origem escolhida")
    if destino.suffix.lower() != "." + formato:
        raise ValueError("A extensão do destino deve corresponder ao formato")
    if destino.exists() and not sobrescrever:
        raise FileExistsError("O destino já existe; use --sobrescrever para substituí-lo")
    if not destino.parent.is_dir():
        raise FileNotFoundError("A pasta de destino não existe")
    fd, nome = tempfile.mkstemp(prefix=".abby-export-", suffix="." + formato, dir=destino.parent)
    os.close(fd)
    temporario = Path(nome)
    try:
        if origem == "ocr":
            from abbychess import exportar as ocr
            resumo, relatorio = ocr.exportar_com_relatorio(projeto, temporario)
            relatorio = asdict(relatorio)
            problemas = editorial.validar_exportacao(temporario, formato) if formato in {"docx", "epub", "pdf"} else []
        else:
            from abbychess import modelo_editorial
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
            recursos = editorial.carregar_recursos(pasta_recursos, documento)
            titulo = projeto.dados.nome
            if formato == "html":
                editorial.gravar_html(documento, temporario, titulo=titulo, recursos=recursos)
                relatorio = {"avisos": editorial.analisar(documento).linhas()}
                problemas = editorial.validar_exportacao(temporario, formato)
            else:
                _, avisos, problemas = editorial.exportar_com_relatorio(
                    documento, temporario, formato=formato, titulo=titulo, recursos=recursos)
                relatorio = {"avisos": avisos}
            resumo = "Documento editorial exportado"
        if problemas:
            raise ValueError("Arquivo exportado não passou na validação: " + "; ".join(map(str, problemas)))
        if sobrescrever:
            os.replace(temporario, destino)
        else:
            os.link(temporario, destino)
        return {"caminho": str(destino), "origem": origem, "formato": formato,
                "resumo": resumo, "relatorio": relatorio, "validacao": problemas}
    finally:
        temporario.unlink(missing_ok=True)
