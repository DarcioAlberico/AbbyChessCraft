"""Relatório estrutural do documento editorial antes/depois da exportação."""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from abbychess.migracoes_editoriais import validar_recursos
from abbychess.modelo_editorial import DocumentoEditorial, mudou_desde_origem

@dataclass
class RelatorioEditorial:
    elementos_sem_origem: list[str] = field(default_factory=list)
    recursos_ausentes: list[str] = field(default_factory=list)
    paginas_geradas: int = 0
    diagramas: int = 0
    imagens: int = 0
    tabelas: int = 0
    elementos_editados: int = 0
    conflitos_origem: list[int] = field(default_factory=list)
    elementos_manuais: int = 0
    _secoes_geradas: int = 0
    _nao_revisados: int = 0
    _estilos: tuple[str, ...] = ()

    def linhas(self) -> list[str]:
        return [f"{self.paginas_geradas} página(s) gerada(s)",
                f"{len(self.elementos_sem_origem)} elemento(s) sem origem",
                f"{len(self.recursos_ausentes)} recurso(s) ausente(s)",
                f"{self.diagramas} diagrama(s), {self.imagens} imagem(ns), {self.tabelas} tabela(s)",
                f"{self.elementos_editados} elemento(s) editado(s)",
                f"{len(self.conflitos_origem)} conflito(s) de origem",
                f"{self._secoes_geradas} seção(ões)",
                f"{self._nao_revisados} elemento(s) não revisado(s)"]

    @property
    def tem_alertas(self) -> bool:
        return bool(self.elementos_sem_origem or self.recursos_ausentes or self.conflitos_origem)

    @property
    def resumo(self) -> str:
        return " · ".join(self.linhas())

    @property
    def paginas_com_conflito(self) -> int:
        return len(self.conflitos_origem)

    @property
    def elementos_sem_origem_count(self) -> int:
        return len(self.elementos_sem_origem)

    @property
    def secoes_geradas(self) -> int:
        return self._secoes_geradas

    @property
    def elementos_nao_revisados(self) -> int:
        return self._nao_revisados

    @property
    def recursos_count(self) -> int:
        return len(self.recursos_ausentes)

    @property
    def estilos_count(self) -> int:
        return len(self._estilos)

    @property
    def tem_secoes(self) -> bool:
        return self._secoes_geradas > 0

def analisar(documento: DocumentoEditorial, pasta_recursos: str | Path | None = None,
             revisoes_atuais: dict[int, str] | None = None) -> RelatorioEditorial:
    relatorio = RelatorioEditorial()
    relatorio.elementos_sem_origem = _sem_origem(documento)
    relatorio.elementos_editados = sum(mudou_desde_origem(e) for e in documento.elements)
    relatorio.elementos_manuais = sum(e.origem is None and e.tipo != "page_break" for e in documento.elements)
    relatorio._nao_revisados = sum(e.nao_revisado for e in documento.elements)
    relatorio._estilos = documento.estilos_em_uso
    relatorio.conflitos_origem = _conflitos(documento, revisoes_atuais)
    if pasta_recursos is not None:
        relatorio.recursos_ausentes = validar_recursos(documento, pasta_recursos)
    relatorio.paginas_geradas = documento.paginas
    relatorio._secoes_geradas = len(documento.secoes())
    relatorio.diagramas = sum(e.tipo == "diagram" for e in documento.elements)
    relatorio.imagens = sum(e.tipo == "image" for e in documento.elements)
    relatorio.tabelas = sum(e.tipo == "table" for e in documento.elements)
    return relatorio

def _sem_origem(documento: DocumentoEditorial) -> list[str]:
    return [e.id for e in documento.elements if e.tipo != "page_break" and e.origem is None]

def _conflitos(documento: DocumentoEditorial, atuais: dict[int, str] | None) -> list[int]:
    if atuais is None:
        return []
    return [pid for pid, rev in documento.source_revision.items() if atuais.get(pid) != rev]
