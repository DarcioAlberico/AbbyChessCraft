r"""KL-1 (SPEC-ocr-comite, §8.1): as caixas dos glifos de xadrez nas linhas reais, para o marcador.

Roda no `.venv-treino` (precisa do `onnxruntime`):

    <venv-treino>\Scripts\python.exe ferramentas\comite\caixas_de_xadrez.py
        [--modelo PASTA] [--reais PASTA] [--folha ARQUIVO.png]

As linhas reais (`linhas.py`) não trazem a caixa de cada caractere. Para pôr o marcador no lugar
das figurinas e dos sinais (`abbychess.comite.marcador`) no treino, a caixa sai assim:

1. a CRNN de linha lê a linha, e o **alinhamento forçado** do CTC (`ctc.alinhamento`) diz em
   que passos cada caractere do gabarito foi escrito; o centro deles é a coluna do caractere;
2. a tinta (Otsu) é partida em componentes conexos. O glifo que encosta no caractere vizinho
   (`♗x`) vem num componente só com ele, que é cortado na coluna mais fina entre os dois centros.
   Os do glifo são os que têm o centro entre o
   meio do caminho até o caractere anterior e até o seguinte, e que tocam a faixa do meio da
   linha (as pontas das linhas vizinhas, em cima e embaixo, não tocam);
3. a caixa é a união deles. Glifo sem componente fica sem caixa, e o treino não o marca.

A CRNN viu as linhas de treino, e por isso as alinha bem; as de validação ela não viu.
`--folha` grava as linhas com as caixas desenhadas, para conferir a olho (fica fora do git: é
imagem de livro).

Sai em `<reais>/xadrez.json`: `{nome: {"texto": ..., "caixas": [[posição, x0, y0, x1, y1], ...]}}`,
nas coordenadas da imagem do pacote (altura 48). O treino só usa a caixa se o texto ainda for o
mesmo (a grade pode corrigi-lo).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(RAIZ))

import linhas as ln  # noqa: E402
from abbychess.comite import ctc  # noqa: E402
from abbychess.comite import marcador as mc  # noqa: E402

PASSO = 4
FAIXA = (0.3, 0.75)
DENTRO = 1 / 16     # quanto o centro tem de entrar no componente para ele ser dos dois caracteres
FINA = 1 / 12       # a altura máxima da tinta na coluna do corte (as duas são frações da altura)


def centros(logp: np.ndarray, texto: str, alfabeto: str) -> Optional[List[float]]:
    """A coluna do centro de cada caractere, pelo alinhamento forçado; None se não alinha."""
    para_id = {c: i + 1 for i, c in enumerate(alfabeto)}
    if not all(c in para_id for c in texto):
        return None
    try:
        passos = ctc.alinhamento(logp, [para_id[c] for c in texto])
    except ValueError:
        return None
    return [PASSO * (a + b + 1) / 2 for a, b in passos]


def vizinhos(colunas: Sequence[float], texto: str) -> List[Tuple[float, float]]:
    """Os centros de cada par (glifo de xadrez, caractere vizinho que não é espaço)."""
    glifos = set(mc.posicoes_de_xadrez(texto))
    return [(colunas[k], colunas[k + 1]) for k in range(len(texto) - 1)
            if (k in glifos or k + 1 in glifos) and " " not in texto[k:k + 2]]


def separar(tinta: np.ndarray, pares: Sequence[Tuple[float, float]]) -> np.ndarray:
    """A tinta com um corte de uma coluna em cada componente que junta os dois caracteres de um par.

    Só corta se os dois centros entram no componente e se a tinta afina entre eles; a coluna do
    CTC que cai na borda da própria peça não é encosto."""
    altura = tinta.shape[0]
    _n, rotulos, caixas, _centroides = cv2.connectedComponentsWithStats(tinta, connectivity=8)
    saida = tinta.copy()
    for a, b in pares:
        for q, (x, _y, w, _h, _area) in enumerate(caixas):
            if q == 0 or a - x < DENTRO * altura or x + w - b < DENTRO * altura:
                continue
            por_coluna = (rotulos[:, int(a):int(b) + 1] == q).sum(axis=0)
            corte = int(np.argmin(por_coluna))
            if por_coluna[corte] <= FINA * altura:
                coluna = int(a) + corte
                saida[rotulos[:, coluna] == q, coluna] = 0
    return saida


def componentes(imagem: np.ndarray, pares: Sequence[Tuple[float, float]] = ()) -> np.ndarray:
    """(x0, y0, x1, y1, centro_x) de cada componente de tinta que toca a faixa do meio, com os
    pares de caracteres encostados já separados."""
    _limiar, tinta = cv2.threshold(imagem, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    tinta = separar(tinta, pares)
    n, _rotulos, caixas, centroides = cv2.connectedComponentsWithStats(tinta, connectivity=8)
    altura = imagem.shape[0]
    cima, baixo = FAIXA[0] * altura, FAIXA[1] * altura
    saida = [(x, y, x + w, y + h, centroides[k][0]) for k, (x, y, w, h, _area) in enumerate(caixas)
             if k and y < baixo and y + h > cima]
    return np.array(saida, dtype=np.float64).reshape(-1, 5)


def caixas_da_linha(imagem: np.ndarray, colunas: Sequence[float], texto: str) -> List[List[int]]:
    """`[posição, x0, y0, x1, y1]` de cada glifo de xadrez que tem componente."""
    pedacos = componentes(imagem, vizinhos(colunas, texto))
    saida = []
    for k in mc.posicoes_de_xadrez(texto):
        esquerda = (colunas[k - 1] + colunas[k]) / 2 if k else -1.0
        direita = (colunas[k] + colunas[k + 1]) / 2 if k + 1 < len(colunas) else float(imagem.shape[1] + 1)
        dentro = pedacos[(pedacos[:, 4] > esquerda) & (pedacos[:, 4] < direita)]
        if len(dentro):
            saida.append([k, int(dentro[:, 0].min()), int(dentro[:, 1].min()),
                          int(dentro[:, 2].max()), int(dentro[:, 3].max())])
    return saida


def folha(imagens: Sequence[np.ndarray], caixas: Sequence[List[List[int]]], destino: Path,
          largura: int = 1280) -> None:
    """As linhas uma embaixo da outra, cada uma com as caixas em vermelho e marcada ao lado."""
    faixas = []
    for imagem, lista in zip(imagens, caixas):
        cor = cv2.cvtColor(imagem, cv2.COLOR_GRAY2BGR)
        for _k, x0, y0, x1, y1 in lista:
            cv2.rectangle(cor, (x0, y0), (x1 - 1, y1 - 1), (0, 0, 255), 1)
        marcada = cv2.cvtColor(mc.marcar(imagem, [tuple(c[1:]) for c in lista]), cv2.COLOR_GRAY2BGR)
        for parte in (cor, marcada):
            faixa = np.full((parte.shape[0] + 4, largura, 3), 255, np.uint8)
            faixa[2:2 + parte.shape[0], :min(largura, parte.shape[1])] = parte[:, :largura]
            faixas.append(faixa)
    cv2.imencode(".png", np.concatenate(faixas, axis=0))[1].tofile(str(destino))


def main(argv=None) -> int:
    base = ln.pasta_base()
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--modelo", type=Path, default=ln.modelo_padrao())
    analisador.add_argument("--reais", type=Path, default=base / "linhas" / "reais")
    analisador.add_argument("--folha", type=Path, default=None)
    args = analisador.parse_args(argv)
    import exportar_linha as el  # noqa: PLC0415  (o onnxruntime só aqui)

    alfabeto = json.loads((args.modelo / "linha_crnn.json").read_text(encoding="utf-8"))["alfabeto"]
    sessao = el.sessao(args.modelo / "linha_crnn.onnx", 4)
    reais = ln.ler_conjunto(args.reais)
    saida: Dict[str, dict] = {}
    imagens, listas, sem_caixa, sem_alinhamento = [], [], 0, 0
    for i, r in enumerate(reais["linhas"]):
        if not mc.posicoes_de_xadrez(r["texto"]):
            continue
        imagem = ln.imagem_do_conjunto(reais, i)
        logp = sessao.run(None, {"entrada": el.entrada_da_linha(imagem)})[0][0]
        colunas = centros(logp, r["texto"], alfabeto)
        if colunas is None:
            sem_alinhamento += 1
            continue
        lista = caixas_da_linha(imagem, colunas, r["texto"])
        sem_caixa += len(mc.posicoes_de_xadrez(r["texto"])) - len(lista)
        saida[r["nome"]] = {"texto": r["texto"], "caixas": lista}
        imagens.append(imagem)
        listas.append(lista)
    (args.reais / "xadrez.json").write_text(json.dumps(saida, ensure_ascii=False) + "\n", encoding="utf-8",
                                            newline="\n")
    if args.folha:
        folha(imagens, listas, args.folha)
    print(json.dumps({"linhas": len(saida), "caixas": sum(len(v) for v in listas),
                      "glifos_sem_caixa": sem_caixa, "linhas_sem_alinhamento": sem_alinhamento}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
