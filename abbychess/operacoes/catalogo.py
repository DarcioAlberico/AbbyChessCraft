"""Operações explícitas para o léxico e os padrões particulares do livro."""
import hashlib
import uuid

from abbychess import gravacao
from abbychess.gravacao import ConflitoDeTrava


def _lexico(projeto):
    arquivo = projeto.arquivo_do_lexico
    if arquivo.is_symlink() or arquivo.with_name(arquivo.name + ".tmp").is_symlink():
        raise OSError("Léxico e temporário não podem ser links")
    bruto = arquivo.read_bytes() if arquivo.exists() else b""
    if len(bruto) > 10_000_000:
        raise ValueError("Léxico excede o limite de 10 MB")
    try:
        linhas = bruto.decode("utf-8").splitlines()
    except UnicodeError as erro:
        raise ValueError("Léxico não é UTF-8 válido") from erro
    return arquivo, linhas, "sha256:" + hashlib.sha256(bruto).hexdigest()


def listar_lexico(projeto, limite, cursor):
    _, linhas, revisao = _lexico(projeto)
    itens = sorted(set(linhas))
    fatia = itens[cursor:cursor + limite]
    seguinte = cursor + len(fatia)
    return {"revisao": revisao, "itens": fatia, "total": len(itens),
            "proximo_cursor": seguinte if seguinte < len(itens) else None}


def editar_lexico(projeto, acao, palavra, revisao, aplicar):
    from core.lexico import Lexico
    from abbychess.verificacao import formas_para_o_dicionario

    if gravacao.ha_diario_cli_pendente(projeto.pasta):
        raise ConflitoDeTrava("Há operação pendente; use historico recuperar")
    arquivo, linhas, atual = _lexico(projeto)
    if revisao != atual:
        raise ConflitoDeTrava("O léxico mudou; consulte novamente")
    if not isinstance(palavra, str) or not palavra.strip() or len(palavra) > 200 or "\n" in palavra or "\r" in palavra:
        raise ValueError("Palavra inválida")
    palavras = set(linhas)
    if acao == "adicionar":
        lex = Lexico(do_usuario=set(palavras))
        for forma in formas_para_o_dicionario(palavra):
            if "." in forma:
                lex.do_usuario.add(forma.lower())
            else:
                lex.acrescentar(forma)
        novas = lex.do_usuario
        if novas == palavras:
            raise ValueError("Palavra inválida ou já presente")
    elif acao == "remover":
        chave = palavra.strip().lower()
        if chave not in palavras:
            raise ValueError("Palavra não encontrada no léxico do livro")
        novas = palavras - {chave}
    else:
        raise ValueError("Operação de léxico desconhecida")
    bruto = ("\n".join(sorted(novas)) + ("\n" if novas else "")).encode("utf-8")
    resultado = {"revisao_anterior": atual, "revisao_resultante": "sha256:" + hashlib.sha256(bruto).hexdigest(),
                 "adicionadas": sorted(novas - palavras), "removidas": sorted(palavras - novas), "gravado": aplicar}
    if aplicar:
        gravacao.gravar_bytes(arquivo, bruto)
    return resultado


def _padroes(projeto):
    from abbychess.padroes import METADADOS, PadroesDoLivro
    import json

    raiz = projeto.pasta.resolve()
    pasta = projeto.pasta_de_padroes
    if pasta.is_symlink() or pasta.resolve().parent != raiz:
        raise OSError("A pasta de padrões não pode ser um link")
    meta = pasta / METADADOS
    if meta.is_symlink() or meta.with_name(meta.name + ".tmp").is_symlink():
        raise OSError("Metadados de padrões não podem ser links")
    if meta.exists():
        try:
            valor = json.loads(meta.read_text(encoding="utf-8"))
            if not isinstance(valor, dict):
                raise ValueError("metadados devem ser objeto")
        except (ValueError, UnicodeError) as erro:
            raise ValueError("Metadados de padrões inválidos") from erro
    for sub in pasta.iterdir() if pasta.is_dir() else ():
        if sub.is_symlink():
            raise OSError("Padrões não podem conter links")
        if sub.is_dir() and any(p.is_symlink() for p in sub.iterdir()):
            raise OSError("Amostras de padrões não podem ser links")
    return PadroesDoLivro(pasta)


def listar_padroes(projeto, limite, cursor):
    padroes = _padroes(projeto)
    itens = [{"caractere": char, "caminho": caminho.relative_to(padroes.pasta).as_posix(),
              "sha256": hashlib.sha256(caminho.read_bytes()).hexdigest(), "metadados": padroes.meta_de(caminho)}
             for char, caminhos in sorted(padroes.por_caractere().items()) for caminho in caminhos]
    trecho = itens[cursor:cursor + limite]
    seguinte = cursor + len(trecho)
    return {"itens": trecho, "total": len(itens), "proximo_cursor": seguinte if seguinte < len(itens) else None}


def ensinar(projeto, pid, gid, char, revisao, aplicar):
    import numpy as np
    from abbychess.leitor import nome_de_origem
    from abbychess.operacoes.consulta import revisao_pagina
    from abbychess.operacoes.navegacao import imagem_da_pagina
    from abbychess.operacoes.projetos import resolver_pagina

    if gravacao.ha_diario_cli_pendente(projeto.pasta):
        raise ConflitoDeTrava("Há operação pendente; use historico recuperar")
    if not isinstance(char, str) or len(char) != 1 or not char.isprintable():
        raise ValueError("Informe um caractere imprimível")
    indice, pid, pagina = resolver_pagina(projeto, None, pid)
    if pagina is None or revisao_pagina(projeto, indice, pid, pagina) != revisao:
        raise ConflitoDeTrava("A página mudou; consulte novamente")
    encontrados = [b for b in pagina.boxes if str(b.gid) == gid]
    if len(encontrados) != 1:
        raise ValueError("Gid físico não encontrado")
    box = encontrados[0].entry
    imagem = imagem_da_pagina(projeto, indice)
    caixa = (box.x1, box.y1, box.x2, box.y2)
    if not (0 <= caixa[0] < caixa[2] <= imagem.width and 0 <= caixa[1] < caixa[3] <= imagem.height):
        raise ValueError("Caixa do glifo fora da imagem")
    resultado = {"pid": pid, "gid": gid, "caractere": char, "caixa": caixa, "gravado": aplicar}
    if aplicar:
        padroes = _padroes(projeto)
        origem = uuid.uuid4().hex + nome_de_origem(projeto.dados.nome, indice, 0, int(gid))
        caminho = padroes.ensinar(np.asarray(imagem.crop(caixa).convert("L")), char, origem=origem)
        resultado["caminho"] = caminho.relative_to(padroes.pasta).as_posix()
    return resultado


def remover_padrao(projeto, caminho, sha256, aplicar):
    if gravacao.ha_diario_cli_pendente(projeto.pasta):
        raise ConflitoDeTrava("Há operação pendente; use historico recuperar")
    padroes = _padroes(projeto)
    alvo = (padroes.pasta / caminho).resolve()
    if padroes.pasta.resolve() not in alvo.parents or not alvo.is_file():
        raise ValueError("Padrão não encontrado no livro")
    if alvo not in [p.resolve() for ps in padroes.por_caractere().values() for p in ps]:
        raise ValueError("O arquivo não é uma amostra de padrão legível")
    if not isinstance(sha256, str) or hashlib.sha256(alvo.read_bytes()).hexdigest() != sha256:
        raise ConflitoDeTrava("O padrão mudou; consulte novamente")
    if aplicar:
        padroes.esquecer(alvo)
    return {"caminho": alvo.relative_to(padroes.pasta.resolve()).as_posix(), "gravado": aplicar}
