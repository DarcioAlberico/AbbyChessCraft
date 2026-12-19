r"""KL-1 (SPEC-ocr-comite): os recortes reais das figurinas e dos sinais, para colar no sintético.

As fontes de símbolos da máquina são duas, e cada livro traz a sua figurina. Os recortes do
pacote de glifos (`empacotar.py`) têm dezenas de estilos. Aqui eles viram um **banco**:

- **só a parte pedida do pacote**: o treino para as linhas de treino, a validação interna
  (outros grupos de estilo, inteiros) para a prova com estilo que a rede não viu;
- **só os não esticados**: o esticado para 32×32 perdeu a proporção. A classe que só tem
  esticados (`★`, por exemplo) continua desenhada pela fonte;
- só os de proporção comum na classe (o corte errado come o topo do cavalo, e ele sai largo);
- sem os **suspeitos** da KC4 (`suspeitos.jsonl`) e sem o que a conferência trocou ou descartou;
- no máximo `MAXIMO` por classe e grupo, para o banco caber na memória.

Uma linha usa um **estilo** só: o grupo do inventário, o tamanho, o pé e o vão, com uma variação
pequena por glifo. O glifo que o grupo não tem vem de outro.
O recorte vira uma **máscara de tinta** de 0 a 1, e a linha a pinta com a sua tinta.

**O tamanho e o lugar** vêm das 531 figurinas das linhas reais de treino (18/12, p10 a p90, em
alturas do algarismo): altura de 1,0 a 1,3, o pé entre a linha de base e 0,1 acima, e de 0,04 a
0,2 até a letra seguinte. A faixa sorteada é um pouco mais larga, porque outro livro compõe
diferente. O sinal que não é figurina toma o tamanho e o lugar que a fonte lhe dá.

**A procedência.** Nenhum recorte nomeia o livro (KC1). O banco é o mesmo em que os votantes de
glifo treinam, com a mesma ressalva: se a CA-KD2.3 tirar recortes do treino, ele se refaz.
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, NamedTuple, Optional, Set

import cv2
import numpy as np

PECAS = "♔♕♖♗♘"
CRUZ = "✝"
MAXIMO = 150
#: Contraste mínimo entre o papel e a tinta do recorte, e o menor lado dele em pixels.
CONTRASTE, LADO = 60, 12
#: Um estilo precisa destas peças, com este mínimo de recortes de cada uma.
PECAS_DO_ESTILO, RECORTES_DO_ESTILO = 3, 5
#: Em alturas do algarismo: a altura da peça, o pé acima da linha de base, o vão de cada lado.
ALTURA_DA_PECA, PE_DA_PECA, VAO = (0.95, 1.35), (-0.08, 0.10), (0.03, 0.22)
ALTURA_DA_CRUZ, PE_DA_CRUZ = (1.0, 1.2), (-0.2, -0.05)
VARIACAO = 0.04
#: A largura/altura aceita, em vezes a mediana da classe.
PROPORCAO = (0.75, 1.3)


class Estilo(NamedTuple):
    """O que as figurinas de uma linha têm em comum."""

    grupo: Optional[int]
    altura: float
    pe: float
    vao: float


class Colado(NamedTuple):
    """Um glifo pronto para a linha: a máscara (0–255), o topo em relação à base e os vãos."""

    mascara: np.ndarray
    topo: int
    antes: int
    depois: int

    @property
    def avanco(self) -> int:
        return self.antes + self.mascara.shape[1] + self.depois


def mascara_de_tinta(recorte: np.ndarray) -> Optional[np.ndarray]:
    """A tinta do recorte, de 0 a 255, justa nas bordas; None se ele não serve."""
    papel, tinta = np.percentile(recorte, 95), np.percentile(recorte, 5)
    if papel - tinta < CONTRASTE:
        return None
    mascara = np.clip((papel - recorte.astype(np.float32)) / (papel - tinta), 0, 1)
    cheios = np.argwhere(mascara > 0.5)
    (y0, x0), (y1, x1) = cheios.min(axis=0), cheios.max(axis=0) + 1
    if min(y1 - y0, x1 - x0) < LADO // 2 or max(y1 - y0, x1 - x0) < LADO:
        return None
    return np.round(255 * mascara[y0:y1, x0:x1]).astype(np.uint8)


def proporcionais(por_grupo: Dict[int, List[np.ndarray]]) -> Dict[int, List[np.ndarray]]:
    """Só as máscaras de proporção comum na classe, sem os grupos que ficaram vazios."""
    proporcoes = [m.shape[1] / m.shape[0] for v in por_grupo.values() for m in v]
    if not proporcoes:
        return {}
    minimo, maximo = (np.median(proporcoes) * p for p in PROPORCAO)
    boas = {g: [m for m in v if minimo <= m.shape[1] / m.shape[0] <= maximo] for g, v in sorted(por_grupo.items())}
    return {g: v for g, v in boas.items() if v}


class Banco:
    """As máscaras por caractere e estilo."""

    def __init__(self, glifos: Dict[str, Dict[int, List[np.ndarray]]]):
        self.glifos = {c: proporcionais(por) for c, por in sorted(glifos.items())}
        self.glifos = {c: por for c, por in self.glifos.items() if por}
        grupos = sorted({g for por in self.glifos.values() for g in por})
        self.estilos = [g for g in grupos if sum(
            len(self.glifos.get(p, {}).get(g, ())) >= RECORTES_DO_ESTILO for p in PECAS) >= PECAS_DO_ESTILO]

    def sortear_estilo(self, sorteio: random.Random) -> Estilo:
        return Estilo(sorteio.choice(self.estilos) if self.estilos else None,
                      *(sorteio.uniform(*faixa) for faixa in (ALTURA_DA_PECA, PE_DA_PECA, VAO)))

    def sortear(self, c: str, grupo: Optional[int], sorteio: random.Random) -> Optional[np.ndarray]:
        por = self.glifos.get(c)
        if not por:
            return None
        return sorteio.choice(por[grupo] if grupo in por else por[sorteio.choice(list(por))])

    def resumo(self) -> dict:
        return {"estilos": len(self.estilos), "por_classe": {c: {"recortes": sum(map(len, por.values())),
                                                                "grupos": len(por)}
                                                            for c, por in self.glifos.items()}}


def recusados(kc4: Path) -> Set[str]:
    """Os recortes suspeitos da KC4, menos os que a conferência confirmou, mais os que ela recusou."""
    def linhas(arquivo: Path) -> Iterable[dict]:
        texto = arquivo.read_text(encoding="utf-8") if arquivo.is_file() else ""
        return [json.loads(linha) for linha in texto.splitlines() if linha.strip()]

    fora = {r["caminho"] for r in linhas(kc4 / "suspeitos.jsonl")}
    for d in linhas(kc4 / "decisoes.jsonl"):
        (fora.discard if d["decisao"] == "confirmar" else fora.add)(d["caminho"])
    return fora


def montar(pacote: Path, origem: Path, caracteres: Iterable[str], parte: int = 0,
           fora: Iterable[str] = (), maximo: int = MAXIMO, semente: int = 0) -> Banco:
    """O banco de uma parte do pacote (0 treino, 1 validação interna)."""
    classes = json.loads((pacote / "pacote.json").read_text(encoding="utf-8"))["idx_to_char"]
    rotulos, partes, grupos, esticado = (np.load(pacote / f"{n}.npy") for n in ("rotulos", "parte", "grupo", "esticado"))
    caminhos = (pacote / "caminhos.txt").read_text(encoding="utf-8").splitlines()
    fora, sorteio = set(fora), np.random.default_rng(semente)
    glifos: Dict[str, Dict[int, List[np.ndarray]]] = defaultdict(lambda: defaultdict(list))
    for k, c in classes.items():
        if c not in set(caracteres):
            continue
        indices = np.flatnonzero((rotulos == int(k)) & (partes == parte) & ~esticado.astype(bool))
        for i in sorteio.permutation(indices):
            destino = glifos[c][int(grupos[i])]
            if len(destino) < maximo and caminhos[i] not in fora:
                recorte = cv2.imdecode(np.fromfile(origem / caminhos[i], np.uint8), cv2.IMREAD_GRAYSCALE)
                mascara = None if recorte is None else mascara_de_tinta(recorte)
                if mascara is not None:
                    destino.append(mascara)
    return Banco(glifos)


def medida_da_fonte(fonte, c: str) -> tuple:
    """(topo em relação à base, altura) da tinta do caractere na fonte."""
    mascara, (_dx, dy) = fonte.getmask2(c, mode="L", anchor="ls")
    _x0, y0, _x1, y1 = mascara.getbbox() or (0, 0, 1, 1)
    return dy + y0, y1 - y0


def preparar(banco: Banco, c: str, estilo: Estilo, fonte, algarismo: float,
             sorteio: random.Random) -> Optional[Colado]:
    """O glifo no tamanho e no lugar da linha; None se o banco não o tem."""
    mascara = banco.sortear(c, estilo.grupo, sorteio)
    if mascara is None:
        return None
    if c == CRUZ:
        altura, pe = algarismo * sorteio.uniform(*ALTURA_DA_CRUZ), algarismo * sorteio.uniform(*PE_DA_CRUZ)
        topo = -altura - pe
    elif c in PECAS + "♙":
        altura = algarismo * estilo.altura * sorteio.uniform(1 - VARIACAO, 1 + VARIACAO)
        topo = -altura - algarismo * estilo.pe
    else:
        topo_da_fonte, altura_da_fonte = medida_da_fonte(fonte, c)
        altura = altura_da_fonte * sorteio.uniform(0.9, 1.15)
        topo = topo_da_fonte + (altura_da_fonte - altura) / 2
    h = max(3, round(altura))
    w = max(2, round(mascara.shape[1] * h / mascara.shape[0]))
    mascara = cv2.resize(mascara, (w, h), interpolation=cv2.INTER_AREA if h < mascara.shape[0] else cv2.INTER_LINEAR)
    antes, depois = (max(0, round(algarismo * (estilo.vao + sorteio.uniform(-VARIACAO, VARIACAO)))) for _ in range(2))
    return Colado(mascara, round(topo), antes, depois)
