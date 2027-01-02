"""Modelo editorial persistente, independente de Qt (roadmap ED-M1)."""
from __future__ import annotations

import json
import hashlib
import pickle
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping
from uuid import uuid4
from copy import deepcopy

from abbychess import gravacao as gv

from abbychess.layout_editorial import LayoutEditorial, folha_gravada

TIPOS = {"section", "paragraph", "heading", "note", "caption", "text_run",
         "diagram", "image", "table", "page_break"}
SCHEMA_VERSION = 1
ESTILOS_INICIAIS = ("Corpo", "Título 1", "Título 2", "Título 3", "Nota",
                    "Legenda", "Cabeçalho", "Rodapé", "Tabela")

LINHAS_IMPRESSAS, LINHAS_CORRIDAS = "impressas", "corridas"

@dataclass
class ElementoEditorial:
    tipo: str
    id: str = field(default_factory=lambda: str(uuid4()))
    propriedades: dict[str, Any] = field(default_factory=dict)
    estilo: str | None = None
    origem: dict[str, Any] | None = None
    metadados: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if self.tipo not in TIPOS:
            raise ValueError(f"tipo editorial desconhecido: {self.tipo}")
        if not self.id:
            raise ValueError("elemento editorial sem id")

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "tipo": self.tipo, "properties": self.propriedades,
                "style": self.estilo, "origin": self.origem, "metadata": self.metadados}

    @property
    def texto(self) -> str:
        return str(self.propriedades.get("text", ""))

    def definir_texto(self, texto: str) -> None:
        self.propriedades["text"] = str(texto)

    @property
    def tem_texto(self) -> bool:
        return bool(self.texto)

    @property
    def tem_recurso(self) -> bool:
        return bool(self.propriedades.get("resource"))

    @property
    def tem_estilo(self) -> bool:
        return bool(self.estilo)

    @property
    def tipo_e_origem(self) -> tuple[str, str | None]:
        return self.tipo, self.tipo_de_origem

    @property
    def tipo_de_origem(self) -> str | None:
        return self.origem.get("kind") if self.origem else None

    @property
    def ancora(self) -> str:
        return self.id

    @property
    def papel(self) -> str:
        return str(self.propriedades.get("papel", ""))

    @property
    def nao_revisado(self) -> bool:
        return bool(self.metadados.get("nao_revisada"))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ElementoEditorial":
        if not isinstance(data, Mapping):
            raise ValueError("elemento editorial deve ser objeto")
        return cls(tipo=data.get("tipo", ""), id=data.get("id", ""),
                   propriedades=dict(data.get("properties") or {}), estilo=data.get("style"),
                   origem=dict(data["origin"]) if data.get("origin") else None,
                   metadados=dict(data.get("metadata") or {}))

@dataclass
class DocumentoEditorial:
    project_id: str
    source_revision: dict[int, str] = field(default_factory=dict)
    styles: dict[str, dict[str, Any]] = field(default_factory=dict)
    elements: list[ElementoEditorial] = field(default_factory=list)
    schema_version: int = SCHEMA_VERSION
    modified_at: str = ""
    #: Os campos de cada `PaginaExtraida` importada (`campos_editoriais`), pelo pid: o que a
    #: exportação pela árvore devolve aos escritores além dos blocos (Dec-ED6).
    paginas_de_origem: dict[int, dict[str, Any]] = field(default_factory=dict)
    #: Como o texto entrou da leitura: ``impressas`` (uma quebra em cada linha do livro) ou
    #: ``corridas`` (o parágrafo refluído). Recriar uma página e o aviso de página mudada leem
    #: do mesmo jeito; o documento gravado sem o campo é de antes dele, com as impressas.
    linhas: str = LINHAS_IMPRESSAS
    #: O papel do livro: margens, orientação, cabeçalho, rodapé e número. É o mesmo na vista em
    #: folhas, na impressão e no PDF.
    folha: LayoutEditorial = LayoutEditorial()

    def __post_init__(self):
        if not self.project_id:
            raise ValueError("project_id obrigatório")
        if self.schema_version < 1:
            raise ValueError("schema editorial inválido")
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError(f"schema editorial não suportado: {self.schema_version}")
        if self.linhas not in (LINHAS_IMPRESSAS, LINHAS_CORRIDAS):
            raise ValueError(f"modo das linhas desconhecido: {self.linhas}")
        ids = [e.id for e in self.elements]
        if len(ids) != len(set(ids)):
            raise ValueError("ids editoriais repetidos")
        self._normalizar_paginas()

    def _normalizar_paginas(self) -> None:
        """As chaves por página como int (o JSON as grava como texto)."""
        self.source_revision = {int(k): str(v) for k, v in self.source_revision.items()}
        self.paginas_de_origem = {int(k): dict(v) for k, v in self.paginas_de_origem.items()}
        if any(pid < 0 for pid in self.source_revision):
            raise ValueError("pid de source_revision não pode ser negativo")

    def to_dict(self) -> dict[str, Any]:
        return {"schema_version": self.schema_version, "project_id": self.project_id,
                "source_revision": {str(k): v for k, v in sorted(self.source_revision.items())},
                "modified_at": self.modified_at, "styles": self.styles,
                "elements": [e.to_dict() for e in self.elements],
                **({"lines": self.linhas} if self.linhas != LINHAS_IMPRESSAS else {}),
                **({"page_setup": self.folha.to_dict()} if self.folha != LayoutEditorial() else {}),
                **({"source_pages": {str(k): v for k, v in sorted(self.paginas_de_origem.items())}}
                   if self.paginas_de_origem else {})}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DocumentoEditorial":
        obrigatorios = {"schema_version", "project_id", "source_revision", "modified_at",
                        "styles", "elements"}
        faltantes = obrigatorios - set(data) if isinstance(data, Mapping) else obrigatorios
        if faltantes:
            raise ValueError("documento editorial incompleto: " + ", ".join(sorted(faltantes)))
        return cls(project_id=str(data["project_id"]), schema_version=int(data["schema_version"]),
                   source_revision=data["source_revision"], modified_at=str(data["modified_at"]),
                   styles=dict(data["styles"]),
                   elements=[ElementoEditorial.from_dict(e) for e in data["elements"]],
                   paginas_de_origem=dict(data.get("source_pages") or {}),
                   linhas=str(data.get("lines") or LINHAS_IMPRESSAS),
                   folha=folha_gravada(data.get("page_setup", {})))

    def inserir(self, elemento: ElementoEditorial, indice: int | None = None) -> None:
        if any(e.id == elemento.id for e in self.elements):
            raise ValueError(f"id editorial repetido: {elemento.id}")
        if indice is not None and not 0 <= indice <= len(self.elements):
            raise IndexError(indice)
        if indice is None:
            self.elements.append(elemento)
        else:
            self.elements.insert(indice, elemento)

    def acrescentar(self, novos: Iterable[ElementoEditorial]) -> None:
        """Põe os `novos` no fim, todos ou nenhum. Num livro inteiro, `inserir` um a um
        compararia cada id com todos os anteriores."""
        novos = list(novos)
        vistos = {e.id for e in self.elements}
        for elemento in novos:
            if elemento.id in vistos:
                raise ValueError(f"id editorial repetido: {elemento.id}")
            vistos.add(elemento.id)
        self.elements.extend(novos)

    def apagar(self, elemento_id: str) -> ElementoEditorial:
        for i, elemento in enumerate(self.elements):
            if elemento.id == elemento_id:
                return self.elements.pop(i)
        raise KeyError(elemento_id)

    def elemento(self, elemento_id: str) -> ElementoEditorial:
        for elemento in self.elements:
            if elemento.id == elemento_id:
                return elemento
        raise KeyError(elemento_id)

    def clonar(self) -> "DocumentoEditorial":
        return DocumentoEditorial.from_dict(deepcopy(self.to_dict()))

    @property
    def ordem_ids(self) -> tuple[str, ...]:
        return tuple(elemento.id for elemento in self.elements)

    @property
    def paginas(self) -> int:
        return 1 + sum(e.tipo == "page_break" for e in self.elements)

    @property
    def tem_elementos(self) -> bool:
        return bool(self.elements)

    def elementos_do_tipo(self, tipo: str) -> tuple[ElementoEditorial, ...]:
        if tipo not in TIPOS:
            raise ValueError(tipo)
        return tuple(e for e in self.elements if e.tipo == tipo)

    def secoes(self) -> tuple[ElementoEditorial, ...]:
        return self.elementos_do_tipo("section")

    def titulos(self) -> tuple[ElementoEditorial, ...]:
        return self.elementos_do_tipo("heading")

    def recursos_referenciados(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(e.propriedades["resource"] for e in self.elements
                                   if e.propriedades.get("resource")))

    def elementos_da_pagina(self, pid: int) -> tuple[ElementoEditorial, ...]:
        return tuple(e for e in self.elements if e.origem and e.origem.get("pid") == pid)

    def ids_da_pagina(self, pid: int) -> tuple[str, ...]:
        return tuple(e.id for e in self.elementos_da_pagina(pid))

    def elementos_com_origem(self, tipo: str | None = None) -> tuple[ElementoEditorial, ...]:
        return tuple(e for e in self.elements if tem_origem(e) and (tipo is None or e.tipo == tipo))

    def elemento_por_origem(self, pid: int, gid: int | None = None) -> ElementoEditorial | None:
        candidatos = self.elementos_da_pagina(pid)
        if gid is None:
            return candidatos[0] if candidatos else None
        return next((e for e in candidatos
                     if e.origem.get("gid_inicio", gid) <= gid <= e.origem.get("gid_fim", gid)), None)

    def elementos_com_estilo(self, nome: str) -> tuple[ElementoEditorial, ...]:
        return tuple(e for e in self.elements if e.estilo == nome)

    @property
    def estilos_em_uso(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(e.estilo for e in self.elements if e.estilo))

    def elementos_manuais(self) -> tuple[ElementoEditorial, ...]:
        return tuple(e for e in self.elements if e.tipo != "page_break" and not tem_origem(e))

    def elementos_nao_revisados(self) -> tuple[ElementoEditorial, ...]:
        return tuple(e for e in self.elements if e.nao_revisado)

    def validar(self) -> list[str]:
        return validar_documento(self)

    @property
    def ids_sem_origem(self) -> tuple[str, ...]:
        return tuple(e.id for e in self.elements if e.tipo != "page_break" and not tem_origem(e))

@dataclass(frozen=True)
class _Foto:
    """O documento num passo do histórico. O que não mudou de um passo para o outro é o mesmo
    objeto nos dois, e por isso nada aqui dentro pode ser alterado."""
    elementos: tuple[dict[str, Any], ...]
    #: `source_revision`, `styles` e `paginas_de_origem`, nesta ordem.
    tabelas: tuple[dict, dict, dict]
    linhas: str
    folha: LayoutEditorial


def _copiar(valor: Any) -> Any:
    """Cópia funda pelo pickle, umas dez vezes mais rápida que o `deepcopy` nestes dados."""
    return pickle.loads(pickle.dumps(valor, pickle.HIGHEST_PROTOCOL))


class HistoricoEditorial:
    """Desfazer/refazer por fotos do documento, sem depender do Qt ou do OCR.

    Cada foto copia só os elementos que mudaram desde a anterior e reaproveita os outros: num
    livro de 900 páginas, copiar tudo parava a tela 1 s a cada rajada de digitação e guardava
    18 MB por passo. Cada uma pode levar um ``contexto`` (o editor guarda a página e o cursor),
    que ``desfazer`` e ``refazer`` deixam em ``self.contexto``."""
    def __init__(self, documento: DocumentoEditorial):
        self.documento = documento
        self._antes: list[_Foto] = []
        self._depois: list[_Foto] = []
        self._contextos_antes: list[Any] = []
        self._contextos_depois: list[Any] = []
        #: A última foto, de onde a seguinte reaproveita, e os elementos dela pelo id.
        self._ultima: _Foto | None = None
        self._ultimos: dict[str, dict[str, Any]] = {}
        self.contexto: Any = None

    def executar(self, operacao, *args, **kwargs):
        antes = self._fotografar()
        resultado = operacao(self.documento, *args, **kwargs)
        self._empilhar(antes, None)
        return resultado

    def marcar(self, contexto: Any = None) -> None:
        """Guarda o estado de agora como um passo a desfazer: o editor chama antes de mudar o
        documento por fora de ``executar`` (uma rajada de digitação, uma formatação)."""
        self._empilhar(self._fotografar(), contexto)

    def _fotografar(self) -> _Foto:
        doc, ultimos = self.documento, self._ultimos
        elementos = [e.to_dict() for e in doc.elements]
        mudaram = []
        for i, elemento in enumerate(elementos):
            anterior = ultimos.get(elemento["id"])
            if anterior == elemento:
                elementos[i] = anterior
            else:
                mudaram.append(i)
        for i, copia in zip(mudaram, _copiar([elementos[i] for i in mudaram])):
            elementos[i] = copia
        tabelas = (doc.source_revision, doc.styles, doc.paginas_de_origem)
        velhas = self._ultima.tabelas if self._ultima else (None, None, None)
        foto = _Foto(tuple(elementos),
                     tuple(v if v == t else _copiar(t) for v, t in zip(velhas, tabelas)),
                     doc.linhas, doc.folha)
        self._lembrar(foto)
        return foto

    def dados(self) -> dict[str, Any]:
        """O ``to_dict`` do documento de agora, que não muda com o que se editar depois: outra
        thread pode lê-lo. É a foto dos passos: não o altere por dentro."""
        foto = self._fotografar()
        revisoes, estilos, paginas = foto.tabelas
        capa = DocumentoEditorial(self.documento.project_id, revisoes, estilos, linhas=foto.linhas,
                                  folha=foto.folha, paginas_de_origem=paginas)
        return {**capa.to_dict(), "elements": list(foto.elementos)}

    def _lembrar(self, foto: _Foto) -> None:
        self._ultima = foto
        self._ultimos = {e["id"]: e for e in foto.elementos}

    def _voltar_a(self, foto: _Foto) -> None:
        """O documento como na `foto`. Vem logo depois de ``_fotografar``: o elemento cuja foto
        de agora é a mesma já está como deve, e fica."""
        doc, agora = self.documento, self._ultimos
        vivos = {e.id: e for e in doc.elements}
        outros = [e for e in foto.elementos if agora.get(e["id"]) is not e]
        refeitos = {e["id"]: ElementoEditorial.from_dict(e) for e in _copiar(outros)}
        doc.elements = [refeitos.get(e["id"]) or vivos[e["id"]] for e in foto.elementos]
        doc.source_revision, doc.styles, doc.paginas_de_origem = _copiar(foto.tabelas)
        doc.linhas, doc.folha = foto.linhas, foto.folha
        doc.modified_at = _agora()
        self._lembrar(foto)

    def _empilhar(self, antes: _Foto, contexto: Any) -> None:
        self._antes.append(antes)
        self._contextos_antes.append(contexto)
        self._depois.clear()
        self._contextos_depois.clear()
        self.documento.modified_at = _agora()

    def desfazer(self, contexto_atual: Any = None) -> bool:
        if not self._antes:
            return False
        self._depois.append(self._fotografar())
        self.contexto = self._contextos_antes.pop()
        self._contextos_depois.append(contexto_atual if contexto_atual is not None else self.contexto)
        self._voltar_a(self._antes.pop())
        return True

    def refazer(self, contexto_atual: Any = None) -> bool:
        if not self._depois:
            return False
        self._antes.append(self._fotografar())
        self.contexto = self._contextos_depois.pop()
        self._contextos_antes.append(contexto_atual if contexto_atual is not None else self.contexto)
        self._voltar_a(self._depois.pop())
        return True

    def descartar_ultimo(self) -> None:
        """Tira o último passo marcado (o que acabou não mudando nada)."""
        if self._antes:
            self._antes.pop()
            self._contextos_antes.pop()

    def limpar(self) -> None:
        self._antes.clear()
        self._depois.clear()
        self._contextos_antes.clear()
        self._contextos_depois.clear()

    @property
    def tem_desfazer(self) -> bool:
        return bool(self._antes)

    @property
    def tem_refazer(self) -> bool:
        return bool(self._depois)

def mover(documento: DocumentoEditorial, elemento_id: str, indice: int) -> None:
    if indice < 0 or indice >= len(documento.elements):
        raise IndexError(indice)
    elemento = documento.apagar(elemento_id)
    documento.elements.insert(indice, elemento)

def formatar(documento: DocumentoEditorial, elemento_id: str, **propriedades) -> None:
    elemento = next((e for e in documento.elements if e.id == elemento_id), None)
    if elemento is None:
        raise KeyError(elemento_id)
    elemento.propriedades.update(propriedades)

def aplicar_estilo(documento: DocumentoEditorial, elemento_id: str, nome: str) -> None:
    if nome not in documento.styles:
        raise KeyError(nome)
    elemento = next((e for e in documento.elements if e.id == elemento_id), None)
    if elemento is None:
        raise KeyError(elemento_id)
    elemento.estilo = nome

def adicionar_estilo(documento: DocumentoEditorial, nome: str, definicao: dict[str, Any]) -> None:
    if not nome or nome in documento.styles:
        raise ValueError("nome de estilo vazio ou já existente")
    documento.styles[nome] = dict(definicao)

def remover_estilo(documento: DocumentoEditorial, nome: str) -> None:
    if nome not in documento.styles:
        raise KeyError(nome)
    if any(elemento.estilo == nome for elemento in documento.elements):
        raise ValueError("não é possível remover um estilo em uso")
    del documento.styles[nome]

def dividir_paragrafo(documento: DocumentoEditorial, elemento_id: str, posicao: int) -> tuple[str, str]:
    """Divide um bloco textual, preservando a identidade da parte esquerda."""
    indice = next((i for i, e in enumerate(documento.elements) if e.id == elemento_id), None)
    if indice is None:
        raise KeyError(elemento_id)
    original = documento.elements[indice]
    texto = str(original.propriedades.get("text", ""))
    if original.tipo not in {"paragraph", "heading", "note", "caption", "text_run"}:
        raise ValueError("só blocos textuais podem ser divididos")
    if not 0 < posicao < len(texto):
        raise ValueError("a divisão precisa ficar dentro do texto")
    original.propriedades["text"] = texto[:posicao]
    novo = ElementoEditorial(original.tipo, propriedades={**original.propriedades, "text": texto[posicao:]},
                              estilo=original.estilo, origem=None)
    documento.elements.insert(indice + 1, novo)
    return original.id, novo.id

def juntar_blocos(documento: DocumentoEditorial, primeiro_id: str, segundo_id: str,
                  separador: str = " ") -> str:
    if primeiro_id == segundo_id:
        raise ValueError("um bloco não pode juntar-se consigo mesmo")
    i, j = _indices_dos(documento, primeiro_id, segundo_id)
    a, b = documento.elements[i], documento.elements[j]
    if not _mesmo_bloco_textual(a, b):
        raise ValueError("só blocos textuais do mesmo tipo podem ser juntados")
    a.propriedades["text"] = str(a.propriedades.get("text", "")) + separador + str(b.propriedades.get("text", ""))
    documento.elements.pop(j)
    return a.id

def _mesmo_bloco_textual(a: ElementoEditorial, b: ElementoEditorial) -> bool:
    return a.tipo in {"paragraph", "heading", "note", "caption", "text_run"} and b.tipo == a.tipo

def _indices_dos(documento: DocumentoEditorial, primeiro_id: str, segundo_id: str) -> tuple[int, int]:
    indices = {e.id: i for i, e in enumerate(documento.elements)}
    if primeiro_id not in indices:
        raise KeyError(primeiro_id)
    if segundo_id not in indices:
        raise KeyError(segundo_id)
    return indices[primeiro_id], indices[segundo_id]

def inserir_diagrama(documento: DocumentoEditorial, *, fen: str, lado_a_jogar: str = "w",
                     legenda: str = "", texto_alternativo: str = "", indice: int | None = None) -> str:
    elemento = ElementoEditorial("diagram", propriedades={
        "fen": fen, "lado_a_jogar": lado_a_jogar, "caption": legenda,
        "alt": texto_alternativo or f"Diagrama de xadrez: {fen}"})
    documento.inserir(elemento, indice)
    return elemento.id

def inserir_imagem(documento: DocumentoEditorial, recurso: str, *, alt: str,
                   indice: int | None = None) -> str:
    caminho = Path(recurso)
    if caminho.is_absolute() or caminho.name != recurso:
        raise ValueError("recurso deve ser um nome relativo de edicao/recursos")
    elemento = ElementoEditorial("image", propriedades={"resource": recurso, "alt": alt})
    documento.inserir(elemento, indice)
    return elemento.id

def inserir_tabela(documento: DocumentoEditorial, linhas: list[list[str]], *,
                   indice: int | None = None) -> str:
    if not linhas or any(len(linha) != len(linhas[0]) for linha in linhas):
        raise ValueError("tabela precisa ter linhas retangulares")
    elemento = ElementoEditorial("table", propriedades={"rows": linhas})
    documento.inserir(elemento, indice)
    return elemento.id

def inserir_quebra_de_pagina(documento: DocumentoEditorial, indice: int | None = None) -> str:
    elemento = ElementoEditorial("page_break")
    documento.inserir(elemento, indice)
    return elemento.id

def novo_documento(project_id: str, source_revision: Mapping[int, str] | None = None,
                   linhas: str = LINHAS_IMPRESSAS) -> DocumentoEditorial:
    return DocumentoEditorial(project_id, dict(source_revision or {}), estilos_de_fabrica(linhas),
                              modified_at=_agora(), linhas=linhas)

#: O "Corpo" do texto corrido: justificado e com o recuo de primeira linha do DOCX exportado
#: (1,2 do corpo 11). Com as linhas impressas não serve: a que acaba em quebra não se estica.
_CORPO_CORRIDO = {"align": "justify", "first_indent": 13.2}

#: A aparência de cada estilo inicial: (corpo em pt, negrito, itálico, alinhamento, espaço
#: antes, espaço depois, cor). O corpo do livro em Georgia 11; os títulos maiores.
_ASPECTO_DOS_ESTILOS = {
    "Corpo": (11, False, False, "left", 0, 6, ""),
    "Título 1": (20, True, False, "left", 18, 8, ""),
    "Título 2": (15, True, False, "left", 12, 6, ""),
    "Título 3": (12.5, True, False, "left", 10, 4, ""),
    "Nota": (9.5, False, False, "left", 0, 6, ""),
    "Legenda": (9.5, False, True, "center", 2, 8, ""),
    "Cabeçalho": (9, False, False, "left", 0, 4, "#777777"),
    "Rodapé": (9, False, False, "left", 4, 0, "#777777"),
    "Tabela": (10, False, False, "left", 0, 4, ""),
}


def estilos_iniciais() -> dict[str, dict[str, Any]]:
    saida = {}
    for nome in ESTILOS_INICIAIS:
        corpo, negrito, italico, alinhamento, antes, depois, cor = _ASPECTO_DOS_ESTILOS[nome]
        saida[nome] = {"font": "Georgia", "size": corpo, "bold": negrito, "italic": italico,
                       "align": alinhamento, "spacing": 1.0, "space_before": antes,
                       "space_after": depois, "color": cor}
    return saida


def estilos_de_fabrica(linhas: str) -> dict[str, dict[str, Any]]:
    """Os estilos de um documento novo, com as linhas corridas ou as do impresso."""
    estilos = estilos_iniciais()
    if linhas == LINHAS_CORRIDAS:
        estilos["Corpo"].update(_CORPO_CORRIDO)
    return estilos


def normalizar_estilos(documento: DocumentoEditorial) -> bool:
    """Os estilos iniciais gravados pela versão que dava corpo 11 a todos (os títulos do
    tamanho do texto) ganham a aparência de agora; um estilo que o usuário mudou fica.
    Devolve se mudou algo."""
    novos = estilos_iniciais()
    mudou = False
    for nome, definicao in novos.items():
        atual = documento.styles.get(nome)
        if atual is None:
            documento.styles[nome] = dict(definicao)
            mudou = True
            continue
        antigo = {"font": "Georgia", "size": 11, "bold": nome.startswith("Título"),
                  "italic": nome in {"Nota", "Legenda"}, "align": "left", "spacing": 1.0}
        if atual == antigo:
            documento.styles[nome] = dict(definicao)
            mudou = True
    return mudou


def salvar(documento: DocumentoEditorial, caminho: str | Path, *, backup: bool = True) -> Path:
    """Valida e grava atomicamente pelo `gravacao` (recusa em projeto só para leitura e tenta de
    novo com o arquivo preso); o backup ``.bak`` é a versão anterior."""
    texto = texto_a_gravar(documento)
    destino = Path(caminho)
    if backup and destino.exists():
        gv.gravar_bytes(destino.with_suffix(destino.suffix + ".bak"), destino.read_bytes())
    gv.gravar_texto(destino, texto)
    (destino.parent / "recursos").mkdir(exist_ok=True)
    return destino

def texto_a_gravar(documento: DocumentoEditorial) -> str:
    """O JSON do documento, com a data de agora; `ValueError` se ele não é válido."""
    documento.modified_at = _agora()
    problemas = validar_documento(documento)
    if problemas:
        raise ValueError("documento editorial inválido: " + "; ".join(problemas))
    dados = documento.to_dict()
    DocumentoEditorial.from_dict(dados)
    return json.dumps(dados, ensure_ascii=False, indent=2, sort_keys=True) + "\n"

def abrir(caminho: str | Path) -> DocumentoEditorial:
    try:
        with Path(caminho).open(encoding="utf-8") as arquivo:
            data = json.load(arquivo)
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON editorial inválido: {exc.msg}") from exc
    return DocumentoEditorial.from_dict(data)

def validar_documento(documento: DocumentoEditorial) -> list[str]:
    """Retorna avisos estruturais; não acessa o projeto OCR."""
    problemas = []
    for elemento in documento.elements:
        if elemento.estilo and elemento.estilo not in documento.styles:
            problemas.append(f"estilo inexistente: {elemento.estilo}")
        recurso = elemento.propriedades.get("resource")
        if recurso:
            caminho = Path(str(recurso))
            if caminho.is_absolute() or caminho.name != str(recurso):
                problemas.append(f"recurso não relativo: {recurso}")
        if any(isinstance(valor, (bytes, bytearray)) for valor in elemento.propriedades.values()):
            problemas.append(f"binário embutido no elemento: {elemento.id}")
    return problemas

def mudou_desde_origem(elemento: ElementoEditorial) -> bool:
    """Indica edição editorial sem confundir com alteração do OCR."""
    if "texto_origem" not in elemento.metadados:
        return False
    return elemento.propriedades.get("text", "") != elemento.metadados["texto_origem"]

def documento_vazio(documento: DocumentoEditorial) -> bool:
    return not any(elemento.tipo != "page_break" for elemento in documento.elements)

def checksum_documento(documento: DocumentoEditorial) -> str:
    bruto = json.dumps(documento.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(bruto.encode("utf-8")).hexdigest()

def source_revision_da_pagina(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()

def tem_origem(elemento: ElementoEditorial) -> bool:
    return bool(elemento.origem and elemento.origem.get("pid") is not None)

def _agora() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
