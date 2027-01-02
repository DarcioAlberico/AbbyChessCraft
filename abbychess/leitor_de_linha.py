"""O leitor de linha (I2 do `plans/plano-italico.md`): o PP-OCRv6 small, em ONNX e na CPU.

A rede de glifos lê uma letra por vez e não conhece a letra inclinada. Este modelo lê a tira
inteira de uma linha e devolve, de cada caractere, a confiança e o lugar na tira. Quem encaixa a
leitura nos boxes é o `italico_pela_linha`.

O modelo (Apache 2.0, 21 MB) não vem no repositório: `ferramentas/instalar_modelos.py` o baixa da
fonte oficial para a pasta da máquina (`pasta_do_modelo`) e confere o SHA-256. Sem ele, ou sem o
`onnxruntime`, `carregar` devolve `None` e o programa lê só com a rede de glifos.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import numpy as np
import yaml

from abbychess.log_em_arquivo import pasta_de_dados

log = logging.getLogger(__name__)

NOME_DO_MODELO = "ppocrv6-small-rec"
#: O modelo dos idiomas que o de cima não lê: ele não tem o cirílico (`plans/plano-russo.md`).
MODELOS = {"ru": "eslav-ppocrv5-mobile-rec"}
ARQUIVO_DO_MODELO = "inference.onnx"
ARQUIVO_DO_ALFABETO = "inference.yml"

#: A altura da tira na entrada da rede, e a menor e a maior largura dela.
ALTURA = 48
LARGURA_MINIMA = 320
LARGURA_MAXIMA = 3200
#: As threads da rede em cada linha, e quantas linhas quem tem várias lê ao mesmo tempo: a
#: leitura já divide a máquina com a interface. Medido nas 76 linhas de
#: uma página, com a mesma saída: 1,7 s com 4 × 1, 1,5 com 2 × 2 e 1,3 com 2 × 3.
THREADS, LINHAS_JUNTAS = 2, 3
#: Quantos caracteres além do lido se guardam em cada passo.
OUTROS = 4


@dataclass(frozen=True)
class Letra:
    """Um caractere lido na tira: a confiança (0 a 1), o centro dele, em pixels da tira, e os
    outros que a rede viu no mesmo passo, do mais provável ao menos."""

    char: str
    confianca: float
    x: float
    outros: Tuple[str, ...] = ()
    #: O que a linha leu, antes de a palavra ir para um alfabeto só (`escrita`).
    lida: str = ""


def pasta_do_modelo(idioma: str = "") -> Path:
    """A pasta do modelo que lê o `idioma` do livro."""
    return pasta_de_dados() / "modelos" / MODELOS.get(idioma, NOME_DO_MODELO)


class LeitorDeLinha:
    """A sessão do ONNX e o alfabeto dela. Abre em menos de um segundo."""

    def __init__(self, pasta: Path):
        import onnxruntime

        opcoes = onnxruntime.SessionOptions()
        opcoes.intra_op_num_threads = THREADS
        opcoes.log_severity_level = 3       # só os erros: o do russo dá 40 avisos ao abrir
        self._sessao = onnxruntime.InferenceSession(
            str(pasta / ARQUIVO_DO_MODELO), opcoes, providers=["CPUExecutionProvider"])
        self._entrada = self._sessao.get_inputs()[0].name
        dados = yaml.load((pasta / ARQUIVO_DO_ALFABETO).read_text(encoding="utf-8"),
                          Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
        #: O índice 0 é o branco do CTC, e o último, o espaço.
        self._alfabeto = ["", *dados["PostProcess"]["character_dict"], " "]

    def ler(self, tira: np.ndarray) -> List[Letra]:
        """Os caracteres da tira em tons de cinza, escura sobre clara, da esquerda à direita,
        com os espaços."""
        if tira is None or tira.size == 0:
            return []
        entrada, largura = preparar(tira)
        passos = self._sessao.run(None, {self._entrada: entrada})[0][0]
        por_passo = entrada.shape[3] / len(passos) * tira.shape[1] / largura
        return decodificar(passos, self._alfabeto, por_passo)


def preparar(tira: np.ndarray) -> tuple:
    """`(entrada da rede, largura usada nela)`: a tira na `ALTURA`, de -1 a 1, com o resto da
    largura mínima em cinza médio."""
    altura, largura = tira.shape
    nova = min(LARGURA_MAXIMA, max(1, math.ceil(ALTURA * largura / altura)))
    menor = cv2.resize(tira, (nova, ALTURA), interpolation=cv2.INTER_LINEAR)
    entrada = np.zeros((1, 3, ALTURA, max(LARGURA_MINIMA, nova)), np.float32)
    entrada[0, :, :, :nova] = (menor.astype(np.float32) / 255 - 0.5) / 0.5
    return entrada, nova


def decodificar(passos: np.ndarray, alfabeto: List[str], por_passo: float) -> List[Letra]:
    """O CTC guloso: junta os passos repetidos e tira os brancos. A confiança é a do melhor
    passo do caractere, e o lugar, o meio dos passos dele (`por_passo` pixels cada um), menos
    meio passo: medido em 3.686 letras de três livros, o pico sai essa fração à direita do
    centro da letra."""
    indices = passos.argmax(1)
    saida, comeco = [], 0
    for t in range(1, len(indices) + 1):
        if t < len(indices) and indices[t] == indices[comeco]:
            continue
        k = int(indices[comeco])
        if k:
            melhor = passos[comeco + int(passos[comeco:t, k].argmax())]
            outros = tuple(alfabeto[i] for i in np.argsort(-melhor)[:OUTROS + 2]
                           if i not in (0, k))[:OUTROS]
            saida.append(Letra(alfabeto[k], float(melhor[k]),
                               (comeco + t - 1) / 2 * por_passo, outros))
        comeco = t
    return saida


def carregar(pasta: Optional[Path] = None) -> Optional[LeitorDeLinha]:
    """O leitor, ou `None` sem o modelo ou sem o `onnxruntime` (`falta` diz o quê)."""
    pasta = pasta or pasta_do_modelo()
    if falta(pasta):
        return None
    try:
        return LeitorDeLinha(pasta)
    except Exception:  # o modelo estragado não pode impedir a leitura sem ele
        log.warning("o leitor de linha não abriu", exc_info=True)
        return None


def falta(pasta: Optional[Path] = None) -> str:
    """O que falta para o leitor de linha abrir; "" se não falta nada."""
    if find_spec("onnxruntime") is None:
        return "o pacote onnxruntime"
    pasta = pasta or pasta_do_modelo()
    for nome in (ARQUIVO_DO_MODELO, ARQUIVO_DO_ALFABETO):
        if not (pasta / nome).is_file():
            return f"o arquivo {pasta / nome}"
    return ""
