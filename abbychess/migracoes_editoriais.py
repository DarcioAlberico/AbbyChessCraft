"""Migrações explícitas do documento editorial."""
from __future__ import annotations
import json
import shutil
from copy import deepcopy
from pathlib import Path
from typing import Any
from abbychess.modelo_editorial import SCHEMA_VERSION, DocumentoEditorial, salvar

def paginas_com_origem_mudada(documento: DocumentoEditorial, revisoes_atuais: dict[int, str]) -> list[int]:
    """Lista páginas cuja revisão OCR divergiu da capturada na importação."""
    return sorted(pid for pid, revisao in documento.source_revision.items()
                  if revisoes_atuais.get(pid) != revisao)

def resolver_conflito(documento: DocumentoEditorial, pid: int, acao: str,
                      revisao_atual: str) -> int:
    """Resolve um conflito de página: mantém elementos ou remove-os para recriação.

    Retorna quantos elementos editoriais foram afetados. A importação da nova
    página é responsabilidade do chamador, evitando inventar texto OCR aqui.
    """
    if acao not in {"manter", "recriar"}:
        raise ValueError("ação deve ser manter ou recriar")
    if acao == "manter":
        documento.source_revision[pid] = revisao_atual
        return 0
    antes = len(documento.elements)
    documento.elements[:] = [e for e in documento.elements
                             if not e.origem or e.origem.get("pid") != pid]
    documento.source_revision.pop(pid, None)
    return antes - len(documento.elements)

def validar_recursos(documento: DocumentoEditorial, pasta: str | Path) -> list[str]:
    raiz = Path(pasta)
    problemas = []
    for elemento in documento.elements:
        recurso = elemento.propriedades.get("resource")
        if not recurso:
            continue
        caminho = Path(recurso)
        if caminho.is_absolute() or caminho.name != recurso:
            problemas.append(f"recurso fora de edicao/recursos: {recurso}")
        elif not (raiz / caminho).is_file():
            problemas.append(f"recurso ausente: {recurso}")
    return problemas

def copiar_recurso(origem: str | Path, pasta_recursos: str | Path, *, nome: str | None = None) -> str:
    origem, pasta = Path(origem), Path(pasta_recursos)
    destino_nome = _nome_recurso(origem, nome)
    if not origem.is_file():
        raise FileNotFoundError(origem)
    pasta.mkdir(parents=True, exist_ok=True)
    final = pasta / destino_nome
    if _conflita(final, origem):
        raise FileExistsError(f"recurso já existe com conteúdo diferente: {destino_nome}")
    if not final.exists():
        shutil.copy2(origem, final)
    return destino_nome

def _nome_recurso(origem: Path, nome: str | None) -> str:
    if nome is not None and not nome:
        raise ValueError("nome de recurso inválido")
    destino_nome = nome or origem.name
    destino = Path(destino_nome)
    if not destino_nome or destino_nome in {".", ".."} or destino.is_absolute() or destino.name != destino_nome:
        raise ValueError("nome de recurso deve ser relativo e sem subpastas")
    return destino_nome

def _conflita(destino: Path, origem: Path) -> bool:
    return destino.exists() and destino.read_bytes() != origem.read_bytes()

def migrar(dados: dict[str, Any]) -> dict[str, Any]:
    """Converte versões conhecidas em memória; nunca modifica o argumento."""
    if not isinstance(dados, dict) or "schema_version" not in dados:
        raise ValueError("documento editorial sem schema_version")
    versao = int(dados["schema_version"])
    if versao == SCHEMA_VERSION:
        return deepcopy(dados)
    if versao == 0:
        resultado = dict(dados)
        resultado.setdefault("modified_at", "")
        resultado.setdefault("styles", {})
        resultado.setdefault("elements", [])
        resultado.setdefault("source_revision", {})
        resultado["schema_version"] = SCHEMA_VERSION
        return resultado
    raise ValueError(f"não há migração editorial da versão {versao}")

def migrar_arquivo(origem: str | Path, destino: str | Path) -> Path:
    origem, destino = Path(origem), Path(destino)
    if origem.resolve() == destino.resolve():
        raise ValueError("origem e destino da migração devem ser diferentes")
    destino.parent.mkdir(parents=True, exist_ok=True)
    with origem.open(encoding="utf-8") as arquivo:
        dados = migrar(json.load(arquivo))
    documento = DocumentoEditorial.from_dict(dados)
    return salvar(documento, destino, backup=False)
