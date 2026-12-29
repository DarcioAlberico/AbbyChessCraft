"""KV-2 (SPEC-ocr-comite): o banco de protótipos do V5 e o k-NN, em `numpy` (sem torch).

O V5 dá uma imersão de 128 números, de norma 1, por glifo (o ONNX dele). O banco guarda até 64
protótipos por classe (k-means das imersões do treino), em `float16`, **só imersões, nunca
recortes**, em `%LOCALAPPDATA%\\AbbyChessCraft\\comite\\banco\\`. O voto:

- **os k vizinhos** de cada glifo, pelo cosseno, em blocos de 256 consultas com `argpartition`:
  a matriz glifos × banco inteira nunca existe (com o banco cheio e 2.500 glifos, 5,5 GB). A
  busca poda pelo máximo de cada grupo de 64 colunas (`_topo`), com o mesmo resultado;
- **o escore da classe** é o maior cosseno entre os vizinhos dela; a probabilidade, o softmax de
  `escala · escore` só sobre as classes que aparecem entre os vizinhos (as outras ficam em 0);
- **a abstenção:** o glifo cujo vizinho mais próximo fica abaixo do limiar não vota. O limiar
  vem da Seleção; até lá, o da validação interna, gravado no banco como provisório.

Sem o banco, o V5 se abstém (`Banco` ausente: quem chama não pede o voto dele).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

import numpy as np

VIZINHOS = 10
BLOCO = 256
ESCALA = 30.0


@dataclass(frozen=True)
class Banco:
    prototipos: np.ndarray   # (M, D) float16, linhas de norma 1
    classes: np.ndarray      # (M,) int16: a classe de cada protótipo
    num_classes: int
    limiar: Optional[float] = None

    def salvar(self, caminho: Path, extra: Optional[dict] = None) -> None:
        """`caminho.npz` com os números e `caminho.json` com o resto (o limiar e o `extra`)."""
        caminho = Path(caminho)
        np.savez(caminho.with_suffix(".npz"), prototipos=self.prototipos.astype(np.float16),
                 classes=self.classes.astype(np.int16))
        meta = {"num_classes": int(self.num_classes), "limiar": self.limiar,
                "prototipos": int(len(self.classes)), "dimensao": int(self.prototipos.shape[1]),
                **(extra or {})}
        caminho.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n",
                                                encoding="utf-8", newline="\n")


def carregar(caminho: Path) -> Banco:
    caminho = Path(caminho)
    meta = json.loads(caminho.with_suffix(".json").read_text(encoding="utf-8"))
    with np.load(caminho.with_suffix(".npz")) as dados:
        return Banco(dados["prototipos"], dados["classes"], int(meta["num_classes"]), meta.get("limiar"))


def normalizar_linhas(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=np.float32)
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)


def _topo(sim: np.ndarray, k: int, grupo: int) -> np.ndarray:
    """Os índices (não ordenados) dos `k` maiores de cada linha. Poda: o maior de cada grupo de
    `grupo` colunas (a sobra do fim é um grupo menor); os `k` vizinhos estão sempre nos `k`
    grupos de maior máximo (cada grupo com um deles tem máximo de pelo menos o k-ésimo valor, e
    são no máximo k grupos assim)."""
    n, m = sim.shape
    inteiros = m // grupo
    if inteiros + 1 <= k:
        return np.argpartition(-sim, k - 1, axis=1)[:, :k]
    blocos = sim[:, :inteiros * grupo].reshape(n, inteiros, grupo)
    maximos = blocos.max(axis=2)
    if m > inteiros * grupo:
        maximos = np.concatenate([maximos, sim[:, inteiros * grupo:].max(axis=1, keepdims=True)], axis=1)
    melhores = np.argpartition(-maximos, k - 1, axis=1)[:, :k]
    colunas = (melhores[:, :, None] * grupo + np.arange(grupo)).reshape(n, k * grupo)
    validas = colunas < m
    candidatos = np.where(validas, np.take_along_axis(sim, np.minimum(colunas, m - 1), axis=1), -np.inf)
    escolha = np.argpartition(-candidatos, k - 1, axis=1)[:, :k]
    return np.take_along_axis(colunas, escolha, axis=1)


def vizinhos(consultas: np.ndarray, prototipos: np.ndarray, k: int = VIZINHOS,
             bloco: int = BLOCO, grupo: int = 64) -> Tuple[np.ndarray, np.ndarray]:
    """Os `k` protótipos mais próximos de cada consulta, do mais ao menos parecido:
    (índices, cossenos), ambos (N, k)."""
    n, m = len(consultas), len(prototipos)
    k = min(k, m)
    indices = np.zeros((n, k), dtype=np.int64)
    cossenos = np.zeros((n, k), dtype=np.float32)
    p = np.ascontiguousarray(np.asarray(prototipos, dtype=np.float32).T)
    for i in range(0, n, bloco):
        sim = np.asarray(consultas[i:i + bloco], dtype=np.float32) @ p
        topo = _topo(sim, k, grupo) if k < m else np.tile(np.arange(m), (len(sim), 1))
        valores = np.take_along_axis(sim, topo, axis=1)
        ordem = np.argsort(-valores, axis=1, kind="stable")
        indices[i:i + bloco] = np.take_along_axis(topo, ordem, axis=1)
        cossenos[i:i + bloco] = np.take_along_axis(valores, ordem, axis=1)
    return indices, cossenos


def escores(consultas: np.ndarray, banco: Banco, k: int = VIZINHOS,
            escala: float = ESCALA) -> Tuple[np.ndarray, np.ndarray]:
    """(probabilidades (N, C), cosseno do vizinho mais próximo (N,))."""
    indices, cossenos = vizinhos(consultas, banco.prototipos, k)
    n = len(indices)
    por_classe = np.full((n, banco.num_classes), -np.inf, dtype=np.float32)
    classes = banco.classes[indices].astype(np.int64)
    linhas = np.arange(n)
    for j in range(indices.shape[1] - 1, -1, -1):  # do menos ao mais parecido: o maior fica
        por_classe[linhas, classes[:, j]] = cossenos[:, j]
    logits = escala * por_classe
    logits -= logits.max(axis=1, keepdims=True)
    prob = np.exp(logits)
    prob /= prob.sum(axis=1, keepdims=True)
    return prob, cossenos[:, 0]


def abstem(mais_proximo: np.ndarray, limiar: Optional[float]) -> np.ndarray:
    """Quem não vota: abaixo do limiar. Sem limiar, ninguém se abstém por ele."""
    if limiar is None:
        return np.zeros(len(mais_proximo), dtype=bool)
    return np.asarray(mais_proximo) < limiar
