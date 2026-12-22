r"""KD-2 (SPEC-ocr-comite): os recortes divididos em treino e validação interna.

As outras duas partes (Seleção e teste congelado) são páginas de livros fora da pasta de recortes
(`particao.py`); aqui só os recortes da base se dividem, **por grupo, nunca por recorte**:

- **o grupo** é o de estilo do inventário (`grupo`, k-means que não olha o rótulo): nenhum nome
  traz o livro, e a KC1 mediu que o grupo prevê a rodada de coleta melhor que o acaso (38,8 %
  contra 13,2 %, margem de 10 pontos);
- **a validação interna** junta grupos inteiros, na ordem sorteada pela semente, até
  `FRACAO_DA_VALIDACAO` dos recortes únicos; o grupo que a levaria acima de `TETO_DA_VALIDACAO`
  é pulado;
- **o que tem de ficar junto fica junto (CA-KD2.1):** a cópia exata (`copia_de`), a componente
  de quase duplicatas (`duplicata_de`) e os mesmos pixels noutra classe (`rotulo_em_conflito`)
  vão todos para a parte do primeiro deles, mesmo que caiam em grupos diferentes;
- **as classes sem validação (CA-KD2.2):** a classe com pelo menos `RARA` recortes únicos e menos
  de `MINIMO_NA_VALIDACAO` deles na validação é listada; o comitê nunca a aceita em silêncio.

O que ainda não está aqui: tirar do treino os recortes que batem com as páginas da Seleção e do
teste (CA-KD2.3, que pede a segmentação do app nessas páginas e os controles).
"""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from typing import Dict, List, Sequence

TREINO = "treino"
VALIDACAO = "validacao"
FRACAO_DA_VALIDACAO = 0.10
TETO_DA_VALIDACAO = 0.15
MINIMO_NA_VALIDACAO = 3
RARA = 20
SEMENTE = 0


class _Uniao:
    def __init__(self, n: int):
        self.pai = list(range(n))

    def raiz(self, x: int) -> int:
        while self.pai[x] != x:
            self.pai[x] = self.pai[self.pai[x]]
            x = self.pai[x]
        return x

    def juntar(self, a: int, b: int) -> None:
        ra, rb = self.raiz(a), self.raiz(b)
        if ra != rb:
            self.pai[max(ra, rb)] = min(ra, rb)


def ancoras(registros: Sequence[dict]) -> List[int]:
    """Para cada registro, o índice do primeiro registro do conjunto que tem de ficar junto com
    ele: cópia exata, componente de quase duplicatas e mesmos pixels noutra classe."""
    indice = {r["caminho"]: k for k, r in enumerate(registros)}
    uniao = _Uniao(len(registros))
    primeiro_do_pixel: Dict[str, int] = {}
    for k, r in enumerate(registros):
        for campo in ("copia_de", "duplicata_de"):
            alvo = r.get(campo)
            if alvo is not None and alvo in indice:
                uniao.juntar(k, indice[alvo])
        dono = primeiro_do_pixel.setdefault(r["sha1_pixels"], k)
        if dono != k:
            uniao.juntar(k, dono)
    return [uniao.raiz(k) for k in range(len(registros))]


def escolher_validacao(tamanhos: Dict[int, int], semente: int = SEMENTE,
                       fracao: float = FRACAO_DA_VALIDACAO,
                       teto: float = TETO_DA_VALIDACAO) -> List[int]:
    """Os grupos da validação: na ordem sorteada, até `fracao` do total, sem passar de `teto`."""
    total = sum(tamanhos.values())
    ordem = sorted(tamanhos)
    random.Random(semente).shuffle(ordem)
    escolhidos, soma = [], 0
    for grupo in ordem:
        if soma >= fracao * total:
            break
        if soma + tamanhos[grupo] > teto * total:
            continue
        escolhidos.append(grupo)
        soma += tamanhos[grupo]
    return sorted(escolhidos)


def dividir(registros: Sequence[dict], semente: int = SEMENTE) -> dict:
    """A parte de cada registro e o resumo. Os registros vêm do `manifesto.jsonl` do inventário,
    na ordem dele; o grupo de cada conjunto junto é o do primeiro registro do conjunto."""
    anc = ancoras(registros)
    unicos = [k for k, r in enumerate(registros) if r.get("copia_de") is None]
    tamanhos = Counter(int(registros[anc[k]]["grupo"]) for k in unicos)
    validacao = set(escolher_validacao(dict(tamanhos), semente))
    partes = [VALIDACAO if int(registros[anc[k]]["grupo"]) in validacao else TREINO
              for k in range(len(registros))]
    return {"partes": partes, "grupos_da_validacao": sorted(validacao),
            "resumo": resumir(registros, partes, unicos, semente)}


def resumir(registros: Sequence[dict], partes: Sequence[str], unicos: Sequence[int],
            semente: int) -> dict:
    por_classe: Dict[str, Counter] = defaultdict(Counter)
    for k in unicos:
        por_classe[registros[k]["classe"]][partes[k]] += 1
    sem_validacao = sorted(c for c, n in por_classe.items()
                           if sum(n.values()) >= RARA and n[VALIDACAO] < MINIMO_NA_VALIDACAO)
    contagem = Counter(partes[k] for k in unicos)
    return {"semente": semente, "fracao_pedida": FRACAO_DA_VALIDACAO,
            "teto": TETO_DA_VALIDACAO, "unicos": len(unicos),
            "treino": contagem[TREINO], "validacao": contagem[VALIDACAO],
            "fracao_da_validacao": round(contagem[VALIDACAO] / max(1, len(unicos)), 4),
            "classes": len(por_classe),
            "classes_so_no_treino": sorted(c for c, n in por_classe.items() if not n[VALIDACAO]),
            "classes_sem_validacao": sem_validacao,
            "vazamentos": vazamentos(registros, partes)}


def vazamentos(registros: Sequence[dict], partes: Sequence[str]) -> dict:
    """CA-KD2.1: quantos `sha1` de pixels e quantos grupos de duplicatas aparecem em duas partes
    (tem de dar zero)."""
    por_pixel: Dict[str, set] = defaultdict(set)
    por_componente: Dict[str, set] = defaultdict(set)
    for r, parte in zip(registros, partes):
        por_pixel[r["sha1_pixels"]].add(parte)
        dono = r.get("duplicata_de") or r.get("copia_de") or r["caminho"]
        por_componente[dono].add(parte)
    return {"pixels_em_duas_partes": sum(len(p) > 1 for p in por_pixel.values()),
            "duplicatas_em_duas_partes": sum(len(p) > 1 for p in por_componente.values())}
