"""KG-3, passo 1 (SPEC-ocr-comite): o leitor de linha pontua as combinações de um token disputado.

Os votantes de glifo deixam, em cada glifo disputado do token, as 2 melhores classes. As
combinações são o produto delas, das mais prováveis para as menos, até 64. Para cada uma, o leitor
de linha dá `log P(linha | combinação)`, com a linha inteira e o token trocado pela combinação.
A preferida vira a sugestão. Os picos do CTC não entram, porque não se alinham ao glifo.

A conta é a do CTC (a soma de todos os alinhamentos), feita em `numpy` em três partes:

- `Linha` faz uma vez, para o texto da linha, o alfa (para a frente) e o beta (para trás). O alfa
  dos primeiros estados não depende do que vem depois, e o beta dos últimos não depende do que vem
  antes. Por isso o alfa do texto inteiro serve para o prefixo de qualquer token, e o beta para o
  sufixo;
- `Linha.pontuar` só anda o miolo, os caracteres da combinação, entre o fim do prefixo e o começo
  do sufixo, para todas as combinações do mesmo tamanho de uma vez;
- o miolo anda só na janela de tempo em que o prefixo pode ter acabado e o sufixo pode começar
  (até `margem` abaixo do pico, em log). O que fica fora pesa menos que e^-margem.

O desempate escolhe a sugestão e nunca aceita sozinho; aceitar é da Dec-K3.
"""

from __future__ import annotations

import heapq
import itertools
import math
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

import numpy as np

MENOS_INFINITO = -np.inf
TETO_DE_COMBINACOES = 64
POR_GLIFO = 2
MARGEM = 25.0

Alternativas = Sequence[Tuple[str, float]]


def indices(texto: str, alfabeto: str) -> List[int]:
    """Os índices do CTC (o branco é 0). Caractere fora do alfabeto: ValueError."""
    fora = sorted({c for c in texto if c not in alfabeto})
    if fora:
        raise ValueError(f"fora do alfabeto do leitor de linha: {''.join(fora)!r}")
    posicao = {c: i + 1 for i, c in enumerate(alfabeto)}
    return [posicao[c] for c in texto]


def _estendido(rotulos: Sequence[int]) -> np.ndarray:
    estendido = np.zeros(2 * len(rotulos) + 1, dtype=np.int64)
    estendido[1::2] = rotulos
    return estendido


def _pulos(estendido: np.ndarray) -> np.ndarray:
    """`pulos[s]`: o estado s pode vir de s - 2 (caractere diferente do anterior, sem branco)."""
    pulos = np.zeros(len(estendido), dtype=bool)
    pulos[2:] = (estendido[2:] != 0) & (estendido[2:] != estendido[:-2])
    return pulos


def alfa(logp: np.ndarray, rotulos: Sequence[int]) -> np.ndarray:
    """O alfa do CTC: `[t, s]` = log P(quadros 0..t, terminando no estado s), com emissão em t."""
    estendido = _estendido(rotulos)
    pulos = _pulos(estendido)
    quadros = len(logp)
    saida = np.full((quadros, len(estendido)), MENOS_INFINITO)
    saida[0, :2] = logp[0, estendido[:2]]
    for t in range(1, quadros):
        anterior = saida[t - 1]
        atual = anterior.copy()
        atual[1:] = np.logaddexp(atual[1:], anterior[:-1])
        atual[2:] = np.where(pulos[2:], np.logaddexp(atual[2:], anterior[:-2]), atual[2:])
        saida[t] = atual + logp[t, estendido]
    return saida


def beta(logp: np.ndarray, rotulos: Sequence[int]) -> np.ndarray:
    """O beta do CTC: `[t, s]` = log P(quadros t..T-1, saindo do estado s em t), com emissão em t."""
    invertido = alfa(logp[::-1], list(rotulos)[::-1])
    return invertido[::-1, ::-1]


def verossimilhanca(logp: np.ndarray, rotulos: Sequence[int]) -> float:
    """log P(texto | quadros), somando todos os alinhamentos."""
    final = alfa(logp, rotulos)[-1]
    return float(np.logaddexp(final[-1], final[-2])) if len(final) > 1 else float(final[-1])


def _textos(opcoes, escolha) -> Tuple[str, ...]:
    return tuple(opcoes[g][i][0] for g, i in enumerate(escolha))


def _escore(logs, escolha) -> float:
    return sum(logs[g][i] for g, i in enumerate(escolha))


def _vizinhas(escolha: tuple, opcoes):
    """As escolhas que trocam um glifo pela classe seguinte dele."""
    for g, i in enumerate(escolha):
        if i + 1 < len(opcoes[g]):
            yield escolha[:g] + (i + 1,) + escolha[g + 1:]


def _melhores(opcoes, logs, teto: int) -> List[Tuple[Tuple[str, ...], float]]:
    """As `teto` melhores do produto, pela fila de prioridade (a melhor ainda não tirada sempre é
    vizinha de uma já tirada)."""
    inicio = (0,) * len(opcoes)
    fila, vistas, saida = [(-_escore(logs, inicio), inicio)], {inicio}, []
    while fila and len(saida) < teto:
        negativo, escolha = heapq.heappop(fila)
        saida.append((_textos(opcoes, escolha), -negativo))
        for vizinha in _vizinhas(escolha, opcoes):
            if vizinha not in vistas:
                vistas.add(vizinha)
                heapq.heappush(fila, (-_escore(logs, vizinha), vizinha))
    return saida


def enumerar(glifos: Sequence[Alternativas], teto: int = TETO_DE_COMBINACOES,
             por_glifo: int = POR_GLIFO) -> List[Tuple[Tuple[str, ...], float]]:
    """As combinações das `por_glifo` melhores classes de cada glifo, das mais prováveis para as
    menos (soma dos log das probabilidades dos votantes), cortadas em `teto`."""
    opcoes = [sorted(g, key=lambda par: -par[1])[:por_glifo] for g in glifos]
    if not opcoes or not all(opcoes):
        return []
    logs = [[math.log(max(p, 1e-300)) for _t, p in o] for o in opcoes]
    if math.prod(map(len, opcoes)) > teto:
        return _melhores(opcoes, logs, teto)
    todas = itertools.product(*(range(len(o)) for o in opcoes))
    return sorted(((_textos(opcoes, e), _escore(logs, e)) for e in todas), key=lambda par: -par[1])


def _janela(curva: np.ndarray, margem: float) -> np.ndarray:
    """Os quadros em que a curva fica a no máximo `margem` do seu pico."""
    pico = np.max(curva)
    if not np.isfinite(pico):
        return np.array([], dtype=np.int64)
    return np.flatnonzero(curva >= pico - margem)


def _miolo(emissoes: np.ndarray, pulos: np.ndarray, entrada: np.ndarray, saida: np.ndarray) -> np.ndarray:
    """Anda o miolo (lote de combinações do mesmo tamanho) pela janela e soma as saídas.

    `emissoes` (W, B, estados): as probabilidades de cada estado do miolo em cada quadro;
    `entrada` (W, B): log P(prefixo acabado no quadro anterior); `saida` (W, B): log P(sufixo a
    partir do quadro seguinte, vindo do último caractere do miolo). Em espaço linear, cada linha
    do lote na escala da sua maior entrada e da sua maior saída: o miolo não passa de W vezes a
    entrada, e só uma combinação ruim ao ponto de ficar a e^-700 da escala vira -inf."""
    with np.errstate(divide="ignore", invalid="ignore"):
        escala_entrada = np.where(np.isfinite(entrada.max(axis=0)), entrada.max(axis=0), 0.0)
        escala_saida = np.where(np.isfinite(saida.max(axis=0)), saida.max(axis=0), 0.0)
        entra = np.exp(entrada - escala_entrada)
        sai = np.exp(saida - escala_saida)
        atual = np.zeros(emissoes.shape[1:])
        total = np.zeros(emissoes.shape[1])
        for w in range(len(emissoes)):
            anterior = atual
            atual = anterior.copy()
            atual[:, 0] += entra[w]
            atual[:, 1:] += anterior[:, :-1]
            atual[:, 2:] += pulos[:, 2:] * anterior[:, :-2]
            atual *= emissoes[w]
            total += atual[:, -1] * sai[w]
        return np.log(total) + escala_entrada + escala_saida


def _lote(rotulos: np.ndarray, prob_da_janela: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """As emissões (W, B, estados) e os pulos (B, estados) do miolo: caractere, branco, caractere..."""
    lote, tamanho = rotulos.shape
    estendido = np.zeros((lote, 2 * tamanho - 1), dtype=np.int64)
    estendido[:, 0::2] = rotulos
    pulos = np.zeros(estendido.shape)
    pulos[:, 2::2] = rotulos[:, 1:] != rotulos[:, :-1]
    return prob_da_janela[:, estendido], pulos


class Linha:
    """Uma linha lida pelo leitor (`logp` (T, classes), branco 0) e o texto que a página tem nela."""

    def __init__(self, logp: np.ndarray, alfabeto: str, texto: str, margem: float = MARGEM):
        self.logp = np.asarray(logp, dtype=np.float64)
        self.alfabeto = alfabeto
        self.posicao = {c: i + 1 for i, c in enumerate(alfabeto)}
        self.texto = texto
        self.margem = margem
        self.rotulos = indices(texto, alfabeto)
        self.alfa = alfa(self.logp, self.rotulos)
        self.beta = beta(self.logp, self.rotulos)

    def _entrada(self, inicio: int, primeiros: np.ndarray, janela: np.ndarray) -> np.ndarray:
        """(W, B): log P(prefixo acabado no quadro anterior), pelo branco final ou, se o primeiro
        do miolo difere do último do prefixo, pelo último caractere. No quadro 0, só sem prefixo."""
        ultimo = 2 * inicio
        antes = np.maximum(janela - 1, 0)
        primeiro_quadro = janela == 0
        pelo_branco = np.where(primeiro_quadro, 0.0 if inicio == 0 else MENOS_INFINITO, self.alfa[antes, ultimo])
        entrada = np.repeat(pelo_branco[:, None], len(primeiros), axis=1)
        if inicio > 0:
            pelo_caractere = np.where(primeiro_quadro, MENOS_INFINITO, self.alfa[antes, ultimo - 1])
            difere = primeiros != self.rotulos[inicio - 1]
            entrada[:, difere] = np.logaddexp(entrada[:, difere], pelo_caractere[:, None])
        return entrada

    def _saida(self, fim: int, ultimos: np.ndarray, janela: np.ndarray) -> np.ndarray:
        """(W, B): log P(sufixo a partir do quadro seguinte), pelo branco inicial ou, se o último
        do miolo difere do primeiro do sufixo, pelo primeiro caractere. No último quadro, só sem
        sufixo (a linha acaba no miolo)."""
        primeiro, quadros = 2 * fim, len(self.logp)
        depois = np.minimum(janela + 1, quadros - 1)
        ultimo_quadro = janela == quadros - 1
        sem_sufixo = fim == len(self.rotulos)
        pelo_branco = np.where(ultimo_quadro, 0.0 if sem_sufixo else MENOS_INFINITO, self.beta[depois, primeiro])
        saida = np.repeat(pelo_branco[:, None], len(ultimos), axis=1)
        if not sem_sufixo:
            pelo_caractere = np.where(ultimo_quadro, MENOS_INFINITO, self.beta[depois, primeiro + 1])
            difere = ultimos != self.rotulos[fim]
            saida[:, difere] = np.logaddexp(saida[:, difere], pelo_caractere[:, None])
        return saida

    def _quadros(self, inicio: int, fim: int) -> np.ndarray:
        """A janela de tempo do miolo: depois de o prefixo poder ter acabado, antes de o sufixo
        precisar começar (a `margem` do pico de cada um)."""
        ultimo, primeiro, quadros = 2 * inicio, 2 * fim, len(self.logp)
        acabou = self.alfa[:, ultimo] if inicio == 0 else np.logaddexp(self.alfa[:, ultimo],
                                                                         self.alfa[:, ultimo - 1])
        comeca = self.beta[:, primeiro] if fim == len(self.rotulos) else np.logaddexp(
            self.beta[:, primeiro], self.beta[:, primeiro + 1])
        depois, antes = _janela(acabou, self.margem), _janela(comeca, self.margem)
        primeiro_quadro = 0 if inicio == 0 or not len(depois) else int(depois[0]) + 1
        sem_sufixo = fim == len(self.rotulos) or not len(antes)
        ultimo_quadro = quadros - 1 if sem_sufixo else int(antes[-1]) - 1
        if ultimo_quadro < primeiro_quadro:
            return np.arange(quadros)
        return np.arange(primeiro_quadro, min(ultimo_quadro, quadros - 1) + 1)

    def pontuar(self, inicio: int, fim: int, textos: Sequence[str]) -> np.ndarray:
        """log P(linha | texto[:inicio] + t + texto[fim:]) para cada t de `textos`. Texto com
        caractere fora do alfabeto, ou vazio, fica com -inf."""
        escores = np.full(len(textos), MENOS_INFINITO)
        grupos: Dict[int, List[int]] = {}
        for i, t in enumerate(textos):
            if t and all(c in self.posicao for c in t):
                grupos.setdefault(len(t), []).append(i)
        janela = self._quadros(inicio, fim)
        prob_da_janela = np.exp(self.logp[janela])
        for membros in grupos.values():
            rotulos = np.array([[self.posicao[c] for c in textos[i]] for i in membros], dtype=np.int64)
            emissoes, pulos = _lote(rotulos, prob_da_janela)
            entrada = self._entrada(inicio, rotulos[:, 0], janela)
            saida = self._saida(fim, rotulos[:, -1], janela)
            escores[membros] = _miolo(emissoes, pulos, entrada, saida)
        return escores


@dataclass(frozen=True)
class Sugestao:
    """A combinação que o leitor de linha prefere, e a distância dela para a segunda (em log)."""

    texto: str
    combinacao: Tuple[str, ...]
    log_p: float
    folga: float
    ranking: Tuple[Tuple[str, float], ...]


def sugerir(linha: Linha, inicio: int, fim: int, glifos: Sequence[Alternativas],
            teto: int = TETO_DE_COMBINACOES) -> Sugestao | None:
    """A sugestão do leitor de linha para o token `texto[inicio:fim]`, cujos glifos trazem as
    alternativas dos votantes (um glifo sem disputa traz uma só). Nenhuma se nada cabe no alfabeto."""
    combinacoes = enumerar(glifos, teto)
    textos = ["".join(c) for c, _p in combinacoes]
    escores = linha.pontuar(inicio, fim, textos)
    ordem = np.argsort(-escores, kind="stable")
    if not len(ordem) or not np.isfinite(escores[ordem[0]]):
        return None
    melhor = int(ordem[0])
    segunda = float(escores[ordem[1]]) if len(ordem) > 1 else MENOS_INFINITO
    ranking = tuple((textos[i], float(escores[i])) for i in ordem)
    return Sugestao(textos[melhor], combinacoes[melhor][0], float(escores[melhor]),
                    float(escores[melhor] - segunda), ranking)
