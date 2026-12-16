"""Consultas de projeto sem migração nem gravação."""
from contextlib import contextmanager
from dataclasses import asdict
import hashlib
import json
from pathlib import Path

from abbychess import gravacao
from abbychess.modelo import CAMPOS_DO_BOX
from abbychess.operacoes.identidade import identificar
from abbychess.pagina_em_json import pagina_para_json
from abbychess.pasta_do_projeto import VERSAO
from abbychess.projeto import ProjetoDeLivro, _projeto_lido


def _arquivo_do_projeto(caminho):
    pasta = Path(caminho).resolve()
    arquivo = pasta / "projeto.json"
    if not arquivo.is_file():
        raise FileNotFoundError(f"Não há projeto.json em {pasta}")
    return pasta, arquivo


@contextmanager
def abrir_consulta(caminho):
    # A abertura pública normal migra e limpa temporários; esta usa o mesmo
    # caminho de leitura empregado quando outra janela possui o projeto.
    pasta, arquivo = _arquivo_do_projeto(caminho)
    reserva = gravacao.tomar_para_consulta(pasta)
    try:
        if gravacao.ha_diario_cli_pendente(pasta):
            raise gravacao.ConflitoDeTrava("Há operação pendente; use historico recuperar")
        dados, gravada, _, _ = _projeto_lido(arquivo)
        projeto = ProjetoDeLivro.abrir_so_para_leitura(
            pasta, dados, gravada, v1_vence=dados.versao < 2)
        try:
            yield projeto
        finally:
            projeto.fechar()
    finally:
        gravacao.soltar_consulta(reserva)


@contextmanager
def abrir_edicao(caminho):
    """Abre o formato atual sob reserva exclusiva, sem migrar nem limpar arquivos."""
    pasta, arquivo = _arquivo_do_projeto(caminho)
    if not (pasta / gravacao.ARQUIVO_DA_TRAVA).is_file():
        raise gravacao.ConflitoDeTrava(
            "A trava do projeto não existe; abra e feche o projeto na versão atual antes de editar.")
    reserva = gravacao.tomar_para_consulta(pasta)
    try:
        dados, gravada, _, _ = _projeto_lido(arquivo)
        if dados.versao != VERSAO or dados.campos_do_box > CAMPOS_DO_BOX or gravada[0] is None:
            raise gravacao.ConflitoDeTrava(
                "A edição exige um projeto no formato atual, sem migração pendente")
        projeto = ProjetoDeLivro(pasta, dados, gravada)
        try:
            yield projeto
        finally:
            if not projeto.fechar():
                raise OSError("Não foi possível concluir as gravações do projeto")
    finally:
        gravacao.soltar_consulta(reserva)


def info(projeto):
    return {"caminho": str(projeto.pasta), "projeto": asdict(projeto.dados),
            "total_paginas": len(projeto.sequencia), "somente_leitura": True,
            "fonte_ausente": projeto.origem.ausente, **identificar(projeto)}


def validar(projeto):
    """Lê as páginas da sequência sem reparar nem migrar o projeto."""
    problemas = []
    gravadas = 0
    for numero in range(1, len(projeto.sequencia) + 1):
        try:
            _, _, pagina = resolver_pagina(projeto, numero, None)
            gravadas += pagina is not None
        except (ValueError, OSError, KeyError, TypeError) as erro:
            problemas.append({"pagina": numero, "erro": str(erro)})
    return {"valido": not problemas, "total_paginas": len(projeto.sequencia),
            "paginas_gravadas": gravadas, "fonte_ausente": projeto.origem.ausente,
            "problemas": problemas}


def migrar(caminho):
    """Usa o caminho público de migração com trava e backups do domínio."""
    pasta = Path(caminho).resolve()
    if gravacao.ha_diario_cli_pendente(pasta):
        raise gravacao.ConflitoDeTrava("Há operação pendente; use historico recuperar")
    with abrir_consulta(pasta) as projeto:
        anterior = projeto.dados.versao
    projeto = ProjetoDeLivro.abrir(pasta)
    try:
        if projeto.somente_leitura:
            raise gravacao.ConflitoDeTrava(projeto.motivo_so_leitura or "Projeto disponível somente para leitura")
        if projeto.dados.versao != VERSAO:
            raise ValueError("Migração incompleta; confira a fonte e os backups do projeto")
        resultado = {"versao_anterior": anterior, "versao": projeto.dados.versao,
                     "backups": [str(p) for p in projeto.backups_da_migracao],
                     "gravado": anterior != VERSAO}
    finally:
        if not projeto.fechar():
            raise OSError("Não foi possível concluir a migração")
    return resultado


def paginas(projeto, limite, cursor):
    entradas = projeto.sequencia.entradas
    itens = [{"pagina": i + 1, "pid": entrada.pid, "origem": entrada.para_json()}
             for i, entrada in enumerate(entradas[cursor:cursor + limite], cursor)]
    proximo = cursor + len(itens)
    return {"itens": itens, "proximo_cursor": proximo if proximo < len(entradas) else None,
            "total": len(entradas)}


def _ids_como_texto(valor):
    if isinstance(valor, list):
        return [_ids_como_texto(item) for item in valor]
    if isinstance(valor, dict):
        return {chave: str(item) if chave == "gid" and isinstance(item, int)
                else _ids_como_texto(item) for chave, item in valor.items()}
    return valor


def resolver_pagina(projeto, numero, pid):
    indice = numero - 1 if numero is not None else projeto.ordem.posicao_de(pid)
    if indice is None or indice < 0 or indice >= len(projeto.sequencia):
        raise FileNotFoundError("Página não encontrada na sequência do livro")
    pid = projeto.ordem.pid_em(indice)
    # pagina_gravada reporta arquivos danificados pelo callback; não confundir com página vazia.
    erros = []
    projeto.ao_achar_ilegivel = lambda *args: erros.append(args)
    modelo = projeto.pagina_gravada(indice)
    if erros:
        raise OSError(f"Página {indice + 1} está ilegível")
    return indice, pid, modelo


def revisao_pagina(projeto, indice, pid, modelo):
    entrada = projeto.sequencia.entrada_em(indice).para_json()
    pagina = None if modelo is None else pagina_para_json(modelo)
    if pagina is not None:
        pagina.pop("gravado_em", None)
    estado = {"pid": pid, "entrada": entrada, "pagina": pagina}
    canonico = json.dumps(estado, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(canonico).hexdigest()


def _gids_das_decisoes(decisoes):
    for chave in ("quebras", "paragrafo_antes", "hifen_de_quebra"):
        decisoes[chave] = [str(gid) for gid in decisoes[chave]]
    decisoes["juncoes"] = [[str(gid) for gid in par] for par in decisoes["juncoes"]]
    for virtual in decisoes["virtuais"]:
        for posicao in (0, 2, 5):
            if posicao < len(virtual) and virtual[posicao] is not None:
                virtual[posicao] = str(virtual[posicao])


def _conteudo(modelo):
    """A página no formato do domínio, com cada gid em texto (o primeiro item de cada box)."""
    if modelo is None:
        return None
    conteudo = pagina_para_json(modelo)
    for box in conteudo["boxes"]:
        box[0] = str(box[0])
    for _, box in conteudo["fora"]:
        box[0] = str(box[0])
    _gids_das_decisoes(conteudo["decisoes"])
    return _ids_como_texto(conteudo)


def pagina(projeto, numero, pid):
    indice, pid, modelo = resolver_pagina(projeto, numero, pid)
    revisao = revisao_pagina(projeto, indice, pid, modelo)
    conteudo = _conteudo(modelo)
    identidade = identificar(projeto)
    return {"projeto_id": identidade["projeto_id"], "projeto_id_tipo": identidade["tipo"],
            "pagina": indice + 1, "pid": pid, "revisao": revisao, "conteudo": conteudo}
