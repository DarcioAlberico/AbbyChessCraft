"""Os parágrafos reconhecidos levados à edição que já existe, com as quebras de linha do impresso
tiradas: o que o usuário editou fica, ao contrário de recriar do OCR.

A leitura da página (com as linhas do impresso) diz com que palavra cada parágrafo começa; as
palavras dela e as da edição se emparelham, e o parágrafo se parte na edição antes da mesma
palavra. A palavra que a edição mudou se acha pela de antes dela. Sem Qt.
"""

from __future__ import annotations

import difflib
import re
from copy import copy, deepcopy
from dataclasses import dataclass, replace
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

from core.pagina import PaginaExtraida, Paragrafo

from abbychess.campos_editoriais import DESLOCAMENTOS_DA_LEITURA, valores_de
from abbychess.modelo_editorial import (LINHAS_CORRIDAS, DocumentoEditorial, ElementoEditorial,
                                        novo_documento)
from abbychess.paragrafos import e_hifen_de_quebra

#: Os elementos de texto, de onde as quebras saem; e os que os parágrafos partem e juntam.
_DE_TEXTO = ("paragraph", "heading", "note", "caption")
_DE_PARAGRAFO = ("paragraph", "note")
_TRECHOS = ("negrito", "italico", "sublinhado", "formatos")

#: Uma palavra da edição: (o elemento, onde ela começa no texto dele).
_Lugar = Tuple[int, int]


@dataclass
class Contagem:
    """O que o reconhecimento mudou."""

    separados: int = 0
    juntados: int = 0
    quebras: int = 0

    def __bool__(self) -> bool:
        return bool(self.separados or self.juntados or self.quebras)

    def somar(self, outra: "Contagem") -> None:
        self.separados += outra.separados
        self.juntados += outra.juntados
        self.quebras += outra.quebras

    def frase(self) -> str:
        if not self:
            return "Os parágrafos já estavam separados e sem quebras de linha"
        partes = [f"{self.separados} parágrafo(s) separado(s)"]
        if self.juntados:
            partes.append(f"{self.juntados} juntado(s)")
        return ", ".join(partes + [f"{self.quebras} quebra(s) de linha tirada(s)"])


def reconhecer(elementos: Sequence[ElementoEditorial], lida: Optional[PaginaExtraida]
               ) -> Tuple[List[ElementoEditorial], Contagem]:
    """Os elementos de uma página da edição com os parágrafos da `lida` e sem as quebras de linha
    do impresso. Sem a `lida` (a página que não veio do livro), só as quebras saem. Os elementos
    recebidos não mudam: os que mudariam saem em cópia."""
    conta = Contagem()
    saida = [deepcopy(e) for e in elementos]
    if lida is not None:
        cortes, juntar = _cortes_e_juncoes(saida, lida)
        saida = _partidos(saida, cortes, juntar, conta)
    for k, e in enumerate(saida):
        if e.tipo in _DE_TEXTO and "\n" in e.texto:
            antes = e.texto
            conta.quebras += _tirar_as_quebras(e)
            _titulo_da_secao(saida[k - 1] if k else None, antes, e.texto)
    return saida, conta


def em_texto_corrido(documento: DocumentoEditorial) -> None:
    """O livro inteiro ficou sem as linhas do impresso: o documento passa a dizê-lo, e o "Corpo"
    ganha o justificado e o recuo do texto corrido, se ainda é o de fábrica."""
    if documento.linhas == LINHAS_CORRIDAS:
        return
    fabrica = novo_documento("x", linhas=documento.linhas).styles["Corpo"]
    corrido = novo_documento("x", linhas=LINHAS_CORRIDAS).styles["Corpo"]
    corpo = documento.styles.get("Corpo")
    if corpo is not None and all(corpo.get(k) == fabrica.get(k) for k in corrido
                                 if corrido[k] != fabrica.get(k)):
        documento.styles["Corpo"] = {**corpo, **{k: v for k, v in corrido.items()
                                                 if v != fabrica.get(k)}}
    documento.linhas = LINHAS_CORRIDAS


# ---------------------------------------------------------------- emparelhar

def _cortes_e_juncoes(elementos: Sequence[ElementoEditorial], lida: PaginaExtraida
                      ) -> Tuple[Dict[int, Set[int]], Set[int]]:
    """(onde partir cada elemento, os elementos que continuam o de antes)."""
    palavras, comecam = _palavras_da_leitura(lida)
    da_edicao, lugares = _palavras_da_edicao(elementos)
    par = _pares(palavras, da_edicao)
    cortes: Dict[int, Set[int]] = {}
    juntar: Set[int] = set()
    for k in range(1, len(palavras)):
        lugar = _lugar_da_palavra(par, k, len(lugares))
        if lugar is None:
            continue
        elemento, inicio = lugares[lugar]
        if k in comecam:
            if inicio > 0 and elementos[elemento].tipo in _DE_PARAGRAFO:
                cortes.setdefault(elemento, set()).add(inicio)
        elif (inicio == 0 and par.get(k - 1) == lugar - 1
              and _continua(elementos, lugares[lugar - 1][0], elemento)):
            juntar.add(elemento)
    return cortes, juntar


def _lugar_da_palavra(par: Dict[int, int], k: int, quantas: int) -> Optional[int]:
    """A palavra da edição que é a `k` lida; a corrigida à mão, a seguinte à par da anterior."""
    if k in par:
        return par[k]
    seguinte = par.get(k - 1, quantas) + 1
    return seguinte if seguinte < quantas else None


def _palavras_da_leitura(lida: PaginaExtraida) -> Tuple[List[str], Set[int]]:
    """As palavras da página lida e os índices das que começam parágrafo."""
    palavras: List[str] = []
    comecam: Set[int] = set()
    for bloco in lida.blocos:
        if isinstance(bloco, Paragrafo) and bloco.texto.strip():
            comecam.add(len(palavras))
            palavras += bloco.texto.split()
    return palavras, comecam


def _palavras_da_edicao(elementos: Sequence[ElementoEditorial]
                        ) -> Tuple[List[str], List[_Lugar]]:
    palavras: List[str] = []
    lugares: List[_Lugar] = []
    for k, e in enumerate(elementos):
        if e.tipo in _DE_TEXTO:
            for achado in re.finditer(r"\S+", e.texto):
                palavras.append(achado.group())
                lugares.append((k, achado.start()))
    return palavras, lugares


def _pares(lidas: List[str], da_edicao: List[str]) -> Dict[int, int]:
    """A palavra da edição que é cada palavra lida, nos trechos em que as duas são iguais."""
    comparar = difflib.SequenceMatcher(None, lidas, da_edicao, autojunk=False)
    return {bloco.a + n: bloco.b + n for bloco in comparar.get_matching_blocks()
            for n in range(bloco.size)}


def _continua(elementos: Sequence[ElementoEditorial], antes: int, elemento: int) -> bool:
    """A leitura emenda os dois, eles são vizinhos e do mesmo tipo, e a separação não é do
    usuário: o parágrafo que ele partiu ou criou não tem origem no OCR."""
    a, b = elementos[antes], elementos[elemento]
    return (antes == elemento - 1 and a.tipo == b.tipo and b.tipo in _DE_PARAGRAFO
            and a.estilo == b.estilo and a.origem is not None and b.origem is not None)


# ---------------------------------------------------------------- partir e juntar

def _partidos(elementos: List[ElementoEditorial], cortes: Dict[int, Set[int]],
              juntar: Set[int], conta: Contagem) -> List[ElementoEditorial]:
    saida: List[ElementoEditorial] = []
    for k, e in enumerate(elementos):
        partes = _partes(e, sorted(cortes.get(k, ())))
        conta.separados += len(partes) - 1
        if k in juntar:
            _emendar(saida[-1], partes.pop(0))
            conta.juntados += 1
        saida += partes
    return saida


def _partes(e: ElementoEditorial, cortes: Sequence[int]) -> List[ElementoEditorial]:
    """O elemento partido nos `cortes`: o primeiro guarda o id e a origem; os outros são novos,
    com o mesmo estilo e a mesma formatação, como os do Enter no editor."""
    if not cortes:
        return [e]
    texto, props = e.texto, e.propriedades
    limites = [0, *cortes, len(texto)]
    partes = []
    for n, (inicio, fim) in enumerate(zip(limites, limites[1:])):
        novas = {**deepcopy(props), "text": texto[inicio:fim].rstrip()}
        _por_os_trechos(novas, lambda p, a=inicio, t=len(novas["text"]): min(max(p - a, 0), t))
        for chave in ("inicios", "registros"):
            if chave in novas:
                novas[chave] = []
        if n == 0:
            e.propriedades = novas
            partes.append(e)
            continue
        metadados = {"dividido_de": e.id}
        if e.origem:
            metadados["origem_do_pai"] = dict(e.origem)
        if e.nao_revisado:
            metadados["nao_revisada"] = True
        partes.append(ElementoEditorial(e.tipo, propriedades=novas, estilo=e.estilo,
                                        metadados=metadados))
    return partes


def _emendar(a: ElementoEditorial, b: ElementoEditorial) -> None:
    """O texto de `b` no fim do de `a`, numa linha impressa nova (a quebra sai depois)."""
    base = len(a.texto) + 1
    a.propriedades["text"] = a.texto + "\n" + b.texto
    for chave in _TRECHOS:
        somados = [[t[0] + base, t[1] + base, *t[2:]] for t in b.propriedades.get(chave) or ()]
        if somados:
            a.propriedades[chave] = [*(a.propriedades.get(chave) or ()), *somados]


# ---------------------------------------------------------------- as quebras

def com_linhas_juntas(documento: DocumentoEditorial) -> DocumentoEditorial:
    """O documento para a saída que não mostra as linhas do impresso: cada parágrafo numa linha
    só, sem o hífen que partia a palavra, como a leitura em texto corrido o daria. O recebido
    não muda; o texto corrido volta ele mesmo, porque as quebras dele são do usuário."""
    if documento.linhas == LINHAS_CORRIDAS:
        return documento
    saida = copy(documento)
    saida.elements = [_numa_linha_so(e) if e.tipo in _DE_TEXTO and "\n" in e.texto else e
                      for e in documento.elements]
    for k, (antes, depois) in enumerate(zip(documento.elements, saida.elements)):
        if k and depois is not antes and saida.elements[k - 1].tipo == "section":
            saida.elements[k - 1] = deepcopy(saida.elements[k - 1])
            _titulo_da_secao(saida.elements[k - 1], antes.texto, depois.texto)
    return saida


def _numa_linha_so(e: ElementoEditorial) -> ElementoEditorial:
    """A cópia do elemento sem as quebras. O texto que o usuário não mudou continua a valer como
    o da leitura, com os trechos duvidosos dela no lugar novo."""
    novo = replace(e, propriedades=dict(e.propriedades), metadados=dict(e.metadados))
    texto, onde, _quebras = _sem_quebras(e.texto)
    novo.propriedades["text"] = texto
    _por_os_trechos(novo.propriedades, onde)
    campos = e.metadados.get("campos") or {}
    if campos.get("texto") == e.texto:
        duvidosos = {"duvidosos": valores_de(campos).get("duvidosos") or []}
        _por_os_trechos(duvidosos, onde, ("duvidosos",))
        novo.metadados["campos"] = {**{k: v for k, v in campos.items() if k not in DESLOCAMENTOS_DA_LEITURA},
                                    "texto": texto, **duvidosos}
    return novo


def _tirar_as_quebras(e: ElementoEditorial) -> int:
    """Cada quebra vira espaço, e o hífen de quebra sai com ela; os trechos acompanham."""
    e.propriedades["text"], onde, quebras = _sem_quebras(e.texto)
    _por_os_trechos(e.propriedades, onde)
    return quebras


def _sem_quebras(texto: str) -> Tuple[str, Callable[[int], int], int]:
    """(o texto numa linha só, onde cada posição de antes fica nele, quantas quebras saíram)."""
    novo: List[str] = []
    #: Onde cada posição do texto de antes fica no novo.
    destino = []
    quebras = 0
    for k, c in enumerate(texto):
        destino.append(len(novo))
        if c != "\n":
            novo.append(c)
            continue
        quebras += 1
        if e_hifen_de_quebra("".join(novo[-3:]), texto[k + 1:k + 2]):
            novo.pop()
            destino[-1] = len(novo)
        elif novo and novo[-1] != " " and texto[k + 1:k + 2] not in ("", " ", "\n"):
            novo.append(" ")
    destino.append(len(novo))
    return "".join(novo), lambda p: min(destino[min(p, len(texto))], len(novo)), quebras


def _por_os_trechos(props: dict, onde: Callable[[int], int], chaves: Sequence[str] = _TRECHOS) -> None:
    """Os trechos de formatação nas posições novas; os que ficaram vazios saem."""
    for chave in chaves:
        if not props.get(chave):
            continue
        novos = [[onde(int(t[0])), onde(int(t[1])), *t[2:]] for t in props[chave]]
        novos = [t for t in novos if t[1] > t[0]]
        if novos:
            props[chave] = novos
        else:
            del props[chave]


def _titulo_da_secao(secao: Optional[ElementoEditorial], antes: str, depois: str) -> None:
    """A seção logo antes do título leva o nome dele."""
    if secao is not None and secao.tipo == "section" and secao.propriedades.get("title") == antes:
        secao.propriedades["title"] = depois
