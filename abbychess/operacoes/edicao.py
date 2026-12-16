"""Prévia de edição em cópia da página; não grava o projeto."""
import json
import re
from pathlib import Path

from abbychess import sessao
from abbychess.gravacao import ConflitoDeTrava
from abbychess.operacoes import revisoes
from abbychess.operacoes.identidade import identificar
from abbychess.operacoes.navegacao import imagem_da_pagina
from abbychess.operacoes.projetos import resolver_pagina, revisao_pagina
from abbychess.pagina_em_json import pagina_para_json

_LIMITE_DO_TEXTO = 100_000


def objeto_sem_duplicatas(pares):
    resultado = {}
    for chave, valor in pares:
        if chave in resultado:
            raise ValueError("Chave duplicada no JSON")
        resultado[chave] = valor
    return resultado


def constante_invalida(_valor):
    raise ValueError("Números não finitos não são permitidos")


def _conferir_tamanho(arquivo, limite, rotulo):
    if arquivo.stat().st_size > limite:
        raise ValueError(f"{rotulo} excede o limite de {limite // 1_000_000} MB")


def _json_estrito(arquivo):
    """JSON UTF-8 (BOM aceito) sem chave duplicada nem número não finito."""
    return json.loads(arquivo.read_text(encoding="utf-8-sig"),
                      object_pairs_hook=objeto_sem_duplicatas, parse_constant=constante_invalida)


def ler_json_estrito(caminho, limite, rotulo):
    arquivo = Path(caminho)
    _conferir_tamanho(arquivo, limite, rotulo)
    return _json_estrito(arquivo)


def carregar_proposta(caminho):
    arquivo = Path(caminho)
    _conferir_tamanho(arquivo, 1_000_000, "A proposta")
    try:
        proposta = _json_estrito(arquivo)
    except (UnicodeError, ValueError) as erro:
        raise ValueError("A proposta não é um JSON UTF-8 válido") from erro
    return validar_proposta(proposta)


def _texto_valido(valor, vazio_ok=False, aparar=False):
    """Uma string de até 200 caracteres; vazia (ou só espaços, com `aparar`) só com `vazio_ok`."""
    if not isinstance(valor, str) or len(valor) > 200:
        return False
    return vazio_ok or bool(valor.strip() if aparar else valor)


def _conferir_serializavel(proposta):
    try:
        if len(json.dumps(proposta, ensure_ascii=False, allow_nan=False).encode("utf-8")) > 1_000_000:
            raise ValueError("A proposta excede o limite de 1 MB")
    except (TypeError, UnicodeError) as erro:
        raise ValueError("A proposta contém valores inválidos") from erro


def _conferir_identificacao(proposta):
    if not _texto_valido(proposta.get("operacao_id"), aparar=True):
        raise ValueError("operacao_id deve ter de 1 a 200 caracteres")
    if "origem" in proposta and not _texto_valido(proposta["origem"], vazio_ok=True):
        raise ValueError("origem deve ser uma string de até 200 caracteres")
    if "projeto_id" in proposta and not _texto_valido(proposta["projeto_id"]):
        raise ValueError("projeto_id deve ser uma string não vazia de até 200 caracteres")


def validar_proposta(proposta):
    _conferir_serializavel(proposta)
    if not isinstance(proposta, dict) or proposta.get("versao_contrato") != "1.0":
        raise ValueError("A proposta deve usar o contrato 1.0")
    _conferir_identificacao(proposta)
    if "modelo_ia" in proposta:
        _validar_modelo(proposta["modelo_ia"])
    if not isinstance(proposta.get("revisao_base"), str):
        raise ValueError("revisao_base é obrigatória")
    alteracoes = proposta.get("alteracoes")
    if not isinstance(alteracoes, list) or not 1 <= len(alteracoes) <= 100:
        raise ValueError("Informe entre 1 e 100 alterações")
    return proposta


def _numero(valor):
    """int ou float de verdade (bool não conta)."""
    return type(valor) in (int, float)


def _parametros_validos(parametros, tempo):
    return (isinstance(parametros, dict) and set(parametros) == {"temperature"}
            and _numero(parametros["temperature"]) and 0 <= parametros["temperature"] <= 2
            and _numero(tempo) and 0 < tempo <= 600)


def _validar_modelo(modelo):
    if not isinstance(modelo, dict) or set(modelo) != {"nome", "digest", "parametros", "timeout_segundos"}:
        raise ValueError("Metadados do modelo inválidos")
    nome, digest, parametros, tempo = (modelo[k] for k in ("nome", "digest", "parametros", "timeout_segundos"))
    if not _texto_valido(nome, aparar=True):
        raise ValueError("Nome do modelo inválido")
    if digest is not None and not (isinstance(digest, str)
                                   and re.fullmatch(r"(?:sha256:)?[0-9a-f]{64}", digest)):
        raise ValueError("Digest do modelo inválido")
    if not _parametros_validos(parametros, tempo):
        raise ValueError("Parâmetros do modelo inválidos")


def _conferir_intervalo(texto, item, pid, anterior):
    if not isinstance(item, dict) or type(item.get("pid")) is not int or item["pid"] != pid:
        raise ValueError("Todas as alterações devem apontar para a mesma página")
    inicio, fim = item.get("inicio"), item.get("fim")
    if type(inicio) is not int or type(fim) is not int or not 0 <= inicio <= fim <= len(texto):
        raise ValueError("Intervalo Unicode inválido")
    if inicio <= anterior:
        raise ValueError("Intervalos sobrepostos ou fora de ordem")
    return inicio, fim


def _conferir_trecho(texto, item, inicio, fim):
    antes, depois, contexto = item.get("antes"), item.get("depois"), item.get("contexto")
    if not all(isinstance(v, str) for v in (antes, depois, contexto)) or not contexto:
        raise ValueError("antes, depois e contexto textual não vazio são obrigatórios")
    if texto[inicio:fim] != antes:
        raise ValueError("O trecho anterior não corresponde à página")
    if antes == depois:
        raise ValueError("A alteração não muda o texto")
    posicao = max(0, fim - len(contexto))
    encontrado = texto.find(contexto, posicao, min(len(texto), inicio + len(contexto)))
    if encontrado < 0 or encontrado > inicio or encontrado + len(contexto) < fim:
        raise ValueError("O contexto não corresponde ao intervalo")


def _conferir_alteracoes(texto, alteracoes, pid):
    anterior = -1
    for item in alteracoes:
        inicio, fim = _conferir_intervalo(texto, item, pid, anterior)
        _conferir_trecho(texto, item, inicio, fim)
        anterior = max(inicio, fim - 1)


def _gid_em_texto(gid):
    """Um gid decimal canônico em texto (sem zeros à esquerda), de até 128 dígitos ASCII."""
    return (isinstance(gid, str) and len(gid) <= 128 and gid.isascii() and gid.isdigit()
            and str(int(gid)) == gid)


def _gids_validos(gids):
    return (isinstance(gids, list) and bool(gids) and len(gids) <= 10000
            and all(_gid_em_texto(g) for g in gids) and len(set(gids)) == len(gids))


def _gids_presentes(unidades, indices):
    """Os gids da faixa na ordem do texto, cada um uma vez (um glifo pode ter várias unidades)."""
    return [unidades[i].gid for i in indices
            if i == indices[0] or unidades[i].gid != unidades[i - 1].gid]


def _faixa_dos_gids(gids, unidades):
    valores = [int(g) for g in gids]
    procurados = set(valores)
    indices = [i for i, u in enumerate(unidades) if u.gid in procurados]
    if not indices or indices != list(range(indices[0], indices[-1] + 1)):
        raise ValueError("Os gids devem corresponder a uma faixa textual contínua")
    if _gids_presentes(unidades, indices) != valores:
        raise ValueError("Gids ausentes, repetidos ou fora da ordem textual")
    return indices[0], indices[-1] + 1


def _resolver_item(item, unidades):
    if not isinstance(item, dict):
        raise ValueError("Cada alteração deve ser um objeto")
    item = dict(item)
    if "gids" not in item:
        return item
    if "inicio" in item or "fim" in item:
        raise ValueError("Use intervalo ou gids, não ambos")
    gids = item.pop("gids")
    if not _gids_validos(gids):
        raise ValueError("gids deve ser uma lista de identificadores decimais distintos")
    item["inicio"], item["fim"] = _faixa_dos_gids(gids, unidades)
    return item


def _resolver_gids(alteracoes, unidades):
    return [_resolver_item(item, unidades) for item in alteracoes]


def _efeitos(antes, depois):
    velho, novo = pagina_para_json(antes), pagina_para_json(depois)
    antigos = {box[0]: box for box in velho["boxes"]}
    atuais = {box[0]: box for box in novo["boxes"]}
    return {"gids_adicionados": [str(g) for g in sorted(atuais.keys() - antigos.keys())],
            "gids_removidos": [str(g) for g in sorted(antigos.keys() - atuais.keys())],
            "gids_alterados": [str(g) for g in sorted(antigos.keys() & atuais.keys())
                               if antigos[g] != atuais[g]],
            "decisoes_alteradas": velho["decisoes"] != novo["decisoes"],
            "diagramas_alterados": velho["diagramas"] != novo["diagramas"],
            "regioes_alteradas": velho["zonas"] != novo["zonas"],
            "estado_anterior": velho["estado"], "estado_resultante": novo["estado"]}


def _conferir_projeto(projeto, proposta):
    if "projeto_id" in proposta and proposta["projeto_id"] != identificar(projeto)["projeto_id"]:
        raise ConflitoDeTrava("A proposta pertence a outro projeto")


def _pagina_da_proposta(projeto, proposta):
    """(indice, pid, página, revisão) da página da primeira alteração, na revisão-base."""
    _conferir_projeto(projeto, proposta)
    primeiro = proposta["alteracoes"][0]
    if not isinstance(primeiro, dict) or type(primeiro.get("pid")) is not int:
        raise ValueError("A primeira alteração deve identificar um pid inteiro")
    indice, pid, pagina = resolver_pagina(projeto, None, primeiro["pid"])
    if pagina is None:
        raise ValueError("A página ainda não possui conteúdo OCR")
    revisao = revisao_pagina(projeto, indice, pid, pagina)
    if proposta["revisao_base"] != revisao:
        raise ConflitoDeTrava("A revisão da página mudou; consulte novamente")
    return indice, pid, pagina, revisao


def _texto_novo(texto, alteracoes):
    """O texto com as alterações e os pares (posição antiga, posição nova) do que não mudou."""
    partes, fixos, original, novo_indice = [], [], 0, 0
    for item in alteracoes:
        trecho = texto[original:item["inicio"]]
        partes.append(trecho)
        fixos.extend((original + i, novo_indice + i) for i in range(len(trecho)))
        partes.append(item["depois"])
        novo_indice += len(trecho) + len(item["depois"])
        original = item["fim"]
    partes.append(texto[original:])
    fixos.extend((original + i, novo_indice + i) for i in range(len(texto) - original))
    novo = "".join(partes)
    if len(novo) > _LIMITE_DO_TEXTO:
        raise ValueError("O texto proposto excede o limite de 100000 pontos de código")
    return novo, fixos


def _editar_copia(projeto, pagina, indice, unidades, alteracoes, novo, fixos):
    """A cópia da página com o texto novo, pelas mesmas regras da edição na janela."""
    # O controlador carrega a interface do domínio inteira: só a edição de verdade o importa.
    from abbychess.controlador import depois_de_editar

    try:
        plano = sessao.planejar(unidades, novo, fixos)
        tocados = {u.gid for item in alteracoes for u in unidades[item["inicio"]:item["fim"]]
                   if u.gid is not None}
        plano.revisar.intersection_update(tocados)
        copia = pagina.instantaneo()
        copia.boxes = list(copia.boxes)
        imagem = imagem_da_pagina(projeto, indice) if plano.dividir_boxes else None
        sessao.aplicar(copia, plano, imagem)
        depois_de_editar(copia, pagina, projeto.dados.chave_das_pecas)
    except sessao.Recusa as erro:
        raise ValueError(str(erro)) from erro
    return copia


def preparar(projeto, proposta):
    indice, pid, pagina, revisao = _pagina_da_proposta(projeto, proposta)
    texto, unidades = sessao.texto_e_unidades(pagina)
    if len(texto) > _LIMITE_DO_TEXTO:
        raise ValueError("A página excede o limite de 100000 pontos de código para prévia")
    alteracoes = _resolver_gids(proposta["alteracoes"], unidades)
    _conferir_alteracoes(texto, alteracoes, pid)
    novo, fixos = _texto_novo(texto, alteracoes)
    copia = _editar_copia(projeto, pagina, indice, unidades, alteracoes, novo, fixos)
    resultado, _ = sessao.texto_e_unidades(copia)
    if resultado != novo:
        raise ValueError("A edição não preserva exatamente o texto solicitado")
    return ({"pagina": indice + 1, "pid": pid, "revisao": revisao,
             "operacao_id": proposta["operacao_id"], "alteracoes": alteracoes,
             "texto_resultante": resultado, "efeitos": _efeitos(pagina, copia),
             "gravado": False}, pagina, copia)


def previa(projeto, proposta):
    return preparar(projeto, proposta)[0]


def aplicar(projeto, proposta, origem_padrao="cli"):
    """Edita uma página, com diário e snapshots persistentes antes da gravação."""
    if revisoes.ha_pendente(projeto.pasta):
        raise ConflitoDeTrava("Há uma operação pendente; execute historico recuperar")
    _conferir_projeto(projeto, proposta)
    assinatura = revisoes.hash_de(revisoes.json_canonico(proposta))
    ja_feita = revisoes.anterior(projeto, proposta["operacao_id"], assinatura)
    if ja_feita is not None:
        return ja_feita
    dados, pagina, copia = preparar(projeto, proposta)
    pid = pagina.pid
    arquivo = revisoes.arquivo_pagina(projeto, pid)
    if not arquivo.is_file():
        raise ValueError("A edição exige uma página já gravada no formato atual")
    antes = arquivo.read_bytes()
    depois = revisoes.json_canonico(pagina_para_json(copia, projeto.ordem.pagina_da_fonte(copia)))
    nova_revisao = revisao_pagina(projeto, copia.indice, pid, copia)
    resultado = {"pagina": dados["pagina"], "pid": pid,
                 "operacao_id": proposta["operacao_id"], "revisao_anterior": dados["revisao"],
                 "revisao": nova_revisao, "gravado": True,
                 "snapshot": f"{revisoes.PASTA}/{revisoes.chave_de(proposta['operacao_id'])}/antes.json"}
    revisoes.preparar(projeto, proposta["operacao_id"], assinatura, pid, antes, depois,
                      resultado, str(proposta.get("origem", origem_padrao)), proposta.get("modelo_ia"))
    return revisoes.recuperar(projeto)["resultado"]
