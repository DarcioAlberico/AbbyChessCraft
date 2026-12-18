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
