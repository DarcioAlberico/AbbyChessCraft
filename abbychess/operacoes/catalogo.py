"""Operações explícitas para o léxico e os padrões particulares do livro."""
import hashlib
import json
import uuid

import numpy as np
from core.lexico import Lexico

from abbychess import gravacao
from abbychess.gravacao import ConflitoDeTrava
from abbychess.leitor import nome_de_origem
from abbychess.operacoes.navegacao import imagem_da_pagina
from abbychess.operacoes.projetos import resolver_pagina, revisao_pagina
from abbychess.padroes import METADADOS, PadroesDoLivro
from abbychess.verificacao import formas_para_o_dicionario

_LIMITE_DO_LEXICO = 10_000_000


def _sem_pendencia(projeto):
    if gravacao.ha_diario_cli_pendente(projeto.pasta):
        raise ConflitoDeTrava("Há operação pendente; use historico recuperar")


def _recusar_links(caminhos, mensagem):
    if any(caminho.is_symlink() for caminho in caminhos):
        raise OSError(mensagem)


def _com_temporario(arquivo):
    return arquivo, arquivo.with_name(arquivo.name + ".tmp")


def _revisao(bruto):
    return "sha256:" + hashlib.sha256(bruto).hexdigest()


def _lexico(projeto):
    arquivo = projeto.arquivo_do_lexico
    _recusar_links(_com_temporario(arquivo), "Léxico e temporário não podem ser links")
    bruto = arquivo.read_bytes() if arquivo.exists() else b""
    if len(bruto) > _LIMITE_DO_LEXICO:
        raise ValueError("Léxico excede o limite de 10 MB")
    try:
        linhas = bruto.decode("utf-8").splitlines()
    except UnicodeError as erro:
        raise ValueError("Léxico não é UTF-8 válido") from erro
    return arquivo, linhas, _revisao(bruto)


def _fatia(itens, limite, cursor):
    trecho = itens[cursor:cursor + limite]
    seguinte = cursor + len(trecho)
    return {"itens": trecho, "total": len(itens),
            "proximo_cursor": seguinte if seguinte < len(itens) else None}


def listar_lexico(projeto, limite, cursor):
    _, linhas, revisao = _lexico(projeto)
    return {"revisao": revisao, **_fatia(sorted(set(linhas)), limite, cursor)}


def _validar_palavra(palavra):
    valida = isinstance(palavra, str) and palavra.strip() and len(palavra) <= 200
    if not valida or "\n" in palavra or "\r" in palavra:
        raise ValueError("Palavra inválida")


def _adicionar(palavras, palavra):
    lex = Lexico(do_usuario=set(palavras))
    for forma in formas_para_o_dicionario(palavra):
        if "." in forma:
            lex.do_usuario.add(forma.lower())
        else:
            lex.acrescentar(forma)
    if lex.do_usuario == palavras:
        raise ValueError("Palavra inválida ou já presente")
    return lex.do_usuario


def _remover(palavras, palavra):
    chave = palavra.strip().lower()
    if chave not in palavras:
        raise ValueError("Palavra não encontrada no léxico do livro")
    return palavras - {chave}


_EDICOES_DO_LEXICO = {"adicionar": _adicionar, "remover": _remover}


def editar_lexico(projeto, acao, palavra, revisao, aplicar):
    _sem_pendencia(projeto)
    arquivo, linhas, atual = _lexico(projeto)
    if revisao != atual:
        raise ConflitoDeTrava("O léxico mudou; consulte novamente")
    _validar_palavra(palavra)
    if acao not in _EDICOES_DO_LEXICO:
        raise ValueError("Operação de léxico desconhecida")
    palavras = set(linhas)
    novas = _EDICOES_DO_LEXICO[acao](palavras, palavra)
    bruto = ("\n".join(sorted(novas)) + ("\n" if novas else "")).encode("utf-8")
    resultado = {"revisao_anterior": atual, "revisao_resultante": _revisao(bruto),
                 "adicionadas": sorted(novas - palavras), "removidas": sorted(palavras - novas),
                 "gravado": aplicar}
    if aplicar:
        gravacao.gravar_bytes(arquivo, bruto)
    return resultado


def _conferir_metadados(meta):
    _recusar_links(_com_temporario(meta), "Metadados de padrões não podem ser links")
    if not meta.exists():
        return
    try:
        valor = json.loads(meta.read_text(encoding="utf-8"))
    except (ValueError, UnicodeError) as erro:
        raise ValueError("Metadados de padrões inválidos") from erro
    if not isinstance(valor, dict):
        raise ValueError("Metadados de padrões inválidos")


def _conferir_amostras(pasta):
    for sub in pasta.iterdir() if pasta.is_dir() else ():
        _recusar_links([sub], "Padrões não podem conter links")
        if sub.is_dir():
            _recusar_links(sub.iterdir(), "Amostras de padrões não podem ser links")


def _padroes(projeto):
    pasta = projeto.pasta_de_padroes
    if pasta.is_symlink() or pasta.resolve().parent != projeto.pasta.resolve():
        raise OSError("A pasta de padrões não pode ser um link")
    _conferir_metadados(pasta / METADADOS)
    _conferir_amostras(pasta)
    return PadroesDoLivro(pasta)


def listar_padroes(projeto, limite, cursor):
    padroes = _padroes(projeto)
    itens = [{"caractere": char, "caminho": caminho.relative_to(padroes.pasta).as_posix(),
              "sha256": hashlib.sha256(caminho.read_bytes()).hexdigest(), "metadados": padroes.meta_de(caminho)}
             for char, caminhos in sorted(padroes.por_caractere().items()) for caminho in caminhos]
    return _fatia(itens, limite, cursor)


def _caixa_do_glifo(pagina, gid, imagem):
    encontrados = [b for b in pagina.boxes if str(b.gid) == gid]
    if len(encontrados) != 1:
        raise ValueError("Gid físico não encontrado")
    box = encontrados[0].entry
    caixa = (box.x1, box.y1, box.x2, box.y2)
    if not (0 <= caixa[0] < caixa[2] <= imagem.width and 0 <= caixa[1] < caixa[3] <= imagem.height):
        raise ValueError("Caixa do glifo fora da imagem")
    return caixa


def ensinar(projeto, pid, gid, char, revisao, aplicar):
    _sem_pendencia(projeto)
    if not isinstance(char, str) or len(char) != 1 or not char.isprintable():
        raise ValueError("Informe um caractere imprimível")
    indice, pid, pagina = resolver_pagina(projeto, None, pid)
    if pagina is None or revisao_pagina(projeto, indice, pid, pagina) != revisao:
        raise ConflitoDeTrava("A página mudou; consulte novamente")
    imagem = imagem_da_pagina(projeto, indice)
    caixa = _caixa_do_glifo(pagina, gid, imagem)
    resultado = {"pid": pid, "gid": gid, "caractere": char, "caixa": caixa, "gravado": aplicar}
    if aplicar:
        padroes = _padroes(projeto)
        origem = uuid.uuid4().hex + nome_de_origem(projeto.dados.nome, indice, 0, int(gid))
        caminho = padroes.ensinar(np.asarray(imagem.crop(caixa).convert("L")), char, origem=origem)
        resultado["caminho"] = caminho.relative_to(padroes.pasta).as_posix()
    return resultado


def _amostra(padroes, caminho):
    alvo = (padroes.pasta / caminho).resolve()
    if padroes.pasta.resolve() not in alvo.parents or not alvo.is_file():
        raise ValueError("Padrão não encontrado no livro")
    if alvo not in [p.resolve() for ps in padroes.por_caractere().values() for p in ps]:
        raise ValueError("O arquivo não é uma amostra de padrão legível")
    return alvo


def remover_padrao(projeto, caminho, sha256, aplicar):
    _sem_pendencia(projeto)
    padroes = _padroes(projeto)
    alvo = _amostra(padroes, caminho)
    if not isinstance(sha256, str) or hashlib.sha256(alvo.read_bytes()).hexdigest() != sha256:
        raise ConflitoDeTrava("O padrão mudou; consulte novamente")
    if aplicar:
        padroes.esquecer(alvo)
    return {"caminho": alvo.relative_to(padroes.pasta.resolve()).as_posix(), "gravado": aplicar}
