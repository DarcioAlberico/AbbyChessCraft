"""As receitas de entrada dos votantes de glifo (SPEC-ocr-comite, KD-5), em `numpy` e `cv2`.

A mesma função normaliza o recorte no empacotamento (o treino) e no app (a hora de votar): os
bytes têm de ser os mesmos dos dois lados (CA-KD5.2), e por isso não há torch aqui.

- `r32e`: 32×32 **esticado**, o `cv2.resize` do core (`CharDataset.load_data` e
  `NeuralTrainer.predict`, interpolação bilinear do OpenCV). Um recorte que já chega em 32×32
  passa como está.
- `r32b`: o `r32e` binarizado por Sauvola (janela 15, k = 0,2, R = 128), tinta 0 e fundo 255.

O cinza vem como no core: o PNG decodificado por `cv2.imdecode(..., IMREAD_GRAYSCALE)`, e a
imagem colorida da página por `cv2.cvtColor(..., COLOR_RGB2GRAY)`.

`r32p`, `r40p` (com proporção, só para os não esticados) ficam para o votante com proporção
(KV-4): nenhum votante da primeira rodada os usa.
"""

from __future__ import annotations

from typing import Callable, Dict, Iterable

import cv2
import numpy as np

LADO = 32
JANELA_SAUVOLA = 15
K_SAUVOLA = 0.2
R_SAUVOLA = 128.0


def cinza_do_png(dados: bytes) -> np.ndarray:
    """O PNG em cinza, como o core lê a base (`open` + `imdecode`, que aceita caminho não-ASCII)."""
    imagem = cv2.imdecode(np.frombuffer(dados, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if imagem is None:
        raise ValueError("PNG ilegível")
    return imagem


def cinza(imagem: np.ndarray) -> np.ndarray:
    """O recorte da página em cinza, como `NeuralTrainer.predict`."""
    if imagem.ndim == 3:
        return cv2.cvtColor(imagem, cv2.COLOR_RGB2GRAY)
    return imagem


def r32e(imagem: np.ndarray) -> np.ndarray:
    """32×32 esticado, `uint8`, idêntico ao do core."""
    imagem = np.ascontiguousarray(cinza(imagem), dtype=np.uint8)
    if imagem.shape == (LADO, LADO):
        return imagem.copy()
    return cv2.resize(imagem, (LADO, LADO))


def sauvola(imagem: np.ndarray, janela: int = JANELA_SAUVOLA, k: float = K_SAUVOLA,
            r: float = R_SAUVOLA) -> np.ndarray:
    """Binarização de Sauvola: limiar `m·(1 + k·(s/R − 1))` com a média e o desvio da janela
    (borda espelhada). Tinta (abaixo do limiar) vira 0; o resto, 255."""
    f = imagem.astype(np.float64)
    media = cv2.boxFilter(f, cv2.CV_64F, (janela, janela), borderType=cv2.BORDER_REFLECT)
    quadrado = cv2.boxFilter(f * f, cv2.CV_64F, (janela, janela), borderType=cv2.BORDER_REFLECT)
    desvio = np.sqrt(np.maximum(quadrado - media * media, 0.0))
    limiar = media * (1.0 + k * (desvio / r - 1.0))
    return np.where(f > limiar, 255, 0).astype(np.uint8)


def r32b(imagem: np.ndarray) -> np.ndarray:
    """O `r32e` binarizado (Sauvola)."""
    return sauvola(r32e(imagem))


RECEITAS: Dict[str, Callable[[np.ndarray], np.ndarray]] = {"r32e": r32e, "r32b": r32b}


def aplicar(receita: str, imagem: np.ndarray) -> np.ndarray:
    try:
        funcao = RECEITAS[receita]
    except KeyError:
        raise ValueError(f"receita desconhecida: {receita!r} (há {sorted(RECEITAS)})") from None
    return funcao(imagem)


def lote(receita: str, imagens: Iterable[np.ndarray]) -> np.ndarray:
    """O tensor de entrada do ONNX: `float32` (N, 1, 32, 32) em [0, 1], como o core divide por
    255 antes da rede."""
    pilha = [aplicar(receita, imagem) for imagem in imagens]
    if not pilha:
        return np.zeros((0, 1, LADO, LADO), dtype=np.float32)
    return (np.stack(pilha).astype(np.float32) / 255.0)[:, None, :, :]
