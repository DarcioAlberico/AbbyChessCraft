"""KL-1 e KT-4 (SPEC-ocr-comite): a decodificação CTC do leitor de linha, em `numpy`.

O ONNX da CRNN dá as log-probabilidades (T, classes) de cada linha, com o branco no índice 0 e o
caractere `alfabeto[i - 1]` no índice `i`. Fora do ONNX, aqui:

- `gulosa`: o mais provável a cada passo, juntando repetições e tirando os brancos; a confiança
  de cada caractere é a probabilidade média dele nos passos que o formaram;
- `feixe`: a busca por prefixos (CTC prefix beam search), com a soma das probabilidades dos
  caminhos que levam ao mesmo texto (o prefixo guarda separado o fim em branco e o fim no
  caractere, para que `aa` só saia com um branco no meio). Devolve os `n` melhores textos e o
  log da probabilidade de cada um, que é o que o comitê pontua (KG-3, passo 1).
"""

from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

import numpy as np

MENOS_INFINITO = -np.inf


def gulosa(logp: np.ndarray, alfabeto: str) -> Tuple[str, List[float]]:
    """(texto, confiança por caractere) pelo caminho mais provável."""
    melhores = np.argmax(logp, axis=1)
    prob = np.exp(logp[np.arange(len(melhores)), melhores])
    texto, confiancas = [], []
    anterior = 0
    for indice, p in zip(melhores.tolist(), prob.tolist()):
        if indice and indice != anterior:
            texto.append(alfabeto[indice - 1])
            confiancas.append([p])
        elif indice and indice == anterior:
            confiancas[-1].append(p)
        anterior = indice
    return "".join(texto), [float(np.mean(c)) for c in confiancas]


def _somar(a: float, b: float) -> float:
    return float(np.logaddexp(a, b))


def _expandir(feixes: Dict[tuple, list], passo: np.ndarray, candidatos: Sequence[int]) -> Dict[tuple, list]:
    """Um passo da busca: `feixes[prefixo] = [log p(fim em branco), log p(fim no caractere)]`."""
    novos: Dict[tuple, list] = {}

    def pegar(prefixo):
        return novos.setdefault(prefixo, [MENOS_INFINITO, MENOS_INFINITO])

    for prefixo, (branco, caractere) in feixes.items():
        total = _somar(branco, caractere)
        alvo = pegar(prefixo)
        alvo[0] = _somar(alvo[0], total + passo[0])
        for c in candidatos:
            if c == 0:
                continue
            estendido = prefixo + (c,)
            if prefixo and prefixo[-1] == c:
                alvo[1] = _somar(alvo[1], caractere + passo[c])          # a repetição colapsa
                pegar(estendido)[1] = _somar(pegar(estendido)[1], branco + passo[c])
            else:
                pegar(estendido)[1] = _somar(pegar(estendido)[1], total + passo[c])
    return novos


def feixe(logp: np.ndarray, alfabeto: str, largura: int = 8, n: int = 3,
          poda: float = -12.0) -> List[Tuple[str, float]]:
    """Os `n` melhores textos, com o log da probabilidade de cada um. `poda`: só os caracteres
    com log-probabilidade acima dela entram no passo (o branco e o melhor sempre)."""
    feixes: Dict[tuple, list] = {(): [0.0, MENOS_INFINITO]}
    for passo in np.asarray(logp, dtype=np.float64):
        candidatos = set(np.flatnonzero(passo > poda).tolist()) | {int(np.argmax(passo))}
        novos = _expandir(feixes, passo, sorted(candidatos))
        feixes = dict(sorted(novos.items(), key=lambda kv: -_somar(*kv[1]))[:largura])
    melhores = sorted(feixes.items(), key=lambda kv: -_somar(*kv[1]))[:n]
    return [("".join(alfabeto[c - 1] for c in prefixo), _somar(*valores)) for prefixo, valores in melhores]


def alinhamento(logp: np.ndarray, rotulos: Sequence[int]) -> List[Tuple[int, int]]:
    """O caminho mais provável que escreve `rotulos` (ids, sem o branco): o primeiro e o último
    passo de cada rótulo. Serve para achar onde cada caractere está na linha (o marcador nas
    linhas reais, que não têm as caixas). Sem caminho possível, ValueError."""
    rotulos = list(rotulos)
    if not rotulos:
        return []
    logp = np.asarray(logp, dtype=np.float64)
    estendido = np.zeros(2 * len(rotulos) + 1, dtype=np.int64)
    estendido[1::2] = rotulos
    s_total = len(estendido)
    pode_pular = np.zeros(s_total, dtype=bool)
    pode_pular[3::2] = np.asarray(rotulos[1:]) != np.asarray(rotulos[:-1])
    passos = len(logp)
    melhor = np.full(s_total, MENOS_INFINITO)
    melhor[:2] = logp[0, estendido[:2]]
    de_onde = np.zeros((passos, s_total), dtype=np.int8)
    for t in range(1, passos):
        um = np.concatenate([[MENOS_INFINITO], melhor[:-1]])
        dois = np.where(pode_pular, np.concatenate([[MENOS_INFINITO] * 2, melhor[:-2]]), MENOS_INFINITO)
        opcoes = np.stack([melhor, um, dois])
        de_onde[t] = np.argmax(opcoes, axis=0)
        melhor = opcoes[de_onde[t], np.arange(s_total)] + logp[t, estendido]
    fim = s_total - 1 if s_total == 1 or melhor[-1] >= melhor[-2] else s_total - 2
    if not np.isfinite(melhor[fim]):
        raise ValueError("o texto não cabe nos passos da linha")
    estados = np.empty(passos, dtype=np.int64)
    for t in range(passos - 1, -1, -1):
        estados[t] = fim
        fim -= int(de_onde[t, fim])
    saida = []
    for k in range(len(rotulos)):
        onde = np.flatnonzero(estados == 2 * k + 1)
        saida.append((int(onde[0]), int(onde[-1])))
    return saida
