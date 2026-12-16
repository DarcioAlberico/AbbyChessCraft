"""Receitas declarativas de edições, com progresso persistente por página."""
from datetime import datetime, timezone

from abbychess import gravacao
from abbychess.gravacao import ConflitoDeTrava
from abbychess.operacoes import edicao, revisoes


def _arquivo(projeto, identificador):
    chave = revisoes._chave(identificador)
    raiz = projeto.pasta.resolve()
    pasta = raiz / ".cli-receitas"
    if pasta.is_symlink() or pasta.resolve().parent != raiz:
        raise OSError("A pasta de receitas não pode ser um link")
    arquivo = pasta / (chave + ".json")
    if arquivo.is_symlink() or arquivo.with_name(arquivo.name + ".tmp").is_symlink():
        raise OSError("O registro de receita não pode ser um link")
    return arquivo


def _validar(receita):
    if not isinstance(receita, dict) or set(receita) != {"versao", "receita_id", "politica", "etapas"} or receita["versao"] != 1:
        raise ValueError("Receita deve conter versão 1, receita_id, politica e etapas")
    revisoes._chave(receita["receita_id"])
    if receita["politica"] not in ("parar", "continuar"):
        raise ValueError("Política deve ser parar ou continuar")
    if not isinstance(receita["etapas"], list) or not 1 <= len(receita["etapas"]) <= 100:
        raise ValueError("Receita deve ter entre 1 e 100 etapas")
    pids = set()
    for etapa in receita["etapas"]:
        if not isinstance(etapa, dict) or set(etapa) != {"tipo", "proposta"} or etapa["tipo"] != "texto":
            raise ValueError("Cada etapa deve ser uma proposta de texto")
        proposta = edicao.validar_proposta(etapa["proposta"])
        primeiro = proposta["alteracoes"][0]
        if not isinstance(primeiro, dict):
            raise ValueError("Alteração de texto inválida")
        p = primeiro.get("pid")
        if type(p) is not int or p in pids:
            raise ValueError("Cada etapa deve apontar para uma página distinta")
        pids.add(p)
    return receita


def _proposta(receita, indice):
    proposta = dict(receita["etapas"][indice]["proposta"])
    proposta["operacao_id"] = "receita-" + revisoes._hash(
        revisoes._json({"id": receita["receita_id"], "etapa": indice}))
    proposta["origem"] = "receita"
    return proposta


def status(projeto, identificador):
    import json

    arquivo = _arquivo(projeto, identificador)
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    if dados.get("receita_id") != identificador or dados.get("versao") != 1:
        raise OSError("Registro de receita inválido")
    return dados


def executar(projeto, receita, aplicar):
    _validar(receita)
    if revisoes.ha_pendente(projeto.pasta):
        raise ConflitoDeTrava("Há operação pendente; use historico recuperar")
    if not aplicar:
        return {"receita_id": receita["receita_id"], "gravado": False,
                "etapas": [edicao.previa(projeto, _proposta(receita, i))
                           for i in range(len(receita["etapas"]))]}
    arquivo = _arquivo(projeto, receita["receita_id"])
    assinatura = revisoes._hash(revisoes._json(receita))
    if arquivo.exists():
        registro = status(projeto, receita["receita_id"])
        if registro.get("assinatura") != assinatura:
            raise ConflitoDeTrava("receita_id já foi usado com outro conteúdo")
        if not isinstance(registro.get("etapas"), list) or len(registro["etapas"]) != len(receita["etapas"]):
            raise OSError("Registro de receita inválido")
    else:
        registro = {"versao": 1, "receita_id": receita["receita_id"], "assinatura": assinatura,
                    "politica": receita["politica"], "criado_utc": datetime.now(timezone.utc).isoformat(),
                    "etapas": [{"indice": i, "pid": e["proposta"]["alteracoes"][0]["pid"],
                                "estado": "pendente"} for i, e in enumerate(receita["etapas"])]}
        gravacao.gravar_json(arquivo, registro)
    for i, etapa in enumerate(registro["etapas"]):
        if etapa.get("estado") == "concluida":
            continue
        etapa["estado"] = "em_andamento"
        etapa.pop("erro", None)
        gravacao.gravar_json(arquivo, registro)
        try:
            resultado = edicao.aplicar(projeto, _proposta(receita, i), "receita")
        except (ValueError, OSError) as erro:
            etapa.update(estado="falhou", erro=str(erro))
            gravacao.gravar_json(arquivo, registro)
            if receita["politica"] == "parar" or revisoes.ha_pendente(projeto.pasta):
                break
        else:
            etapa.update(estado="concluida", resultado=resultado)
            gravacao.gravar_json(arquivo, registro)
    registro["concluida"] = all(e.get("estado") == "concluida" for e in registro["etapas"])
    gravacao.gravar_json(arquivo, registro)
    return registro
