r"""KD-1 (SPEC-ocr-comite): o inventário dos recortes de glifo, com procedência e duplicatas.

    python ferramentas\comite\inventario.py [--origem PASTA] [--saida PASTA] [--processos 4]

Lê cada PNG de `--origem` (padrão: o `training_data` do core) **uma vez**, em `--processos`
processos, e grava em `--saida` (padrão: `%LOCALAPPDATA%\AbbyChessCraft\comite\inventario`, fora
do git):

- `manifesto.jsonl`, uma linha por arquivo, em ordem de caminho: classe, tamanho, `mtime`, `sha1`
  dos bytes e dos pixels, pHash de 64 bits, largura, altura, modo, **`esticado`** (32×32 exato,
  sem metadado no PNG), página e confiança do nome, **`origem_do_rotulo`** (quando o nome a diz),
  a **rodada** de coleta, o **grupo** de estilo e a **deduplicação**: `copia_de` (o primeiro com
  os mesmos pixels na classe), `duplicata_de` (o primeiro da componente de quase duplicatas) e
  `rotulo_em_conflito` (os mesmos pixels noutra classe);
- `pixels32.npy`, o recorte em 32×32 (o esticado como está), na ordem do manifesto: o cache de
  pixels.

Rodar de novo sem mudança no disco reaproveita o manifesto (mesmo tamanho e `mtime`), confere o
`sha1` dos bytes numa amostra de 1 %, e dá o mesmo `sha256` (CA-KD1.1). O relatório (CA-KD1.2)
vai a `docs/medidas/AAAA-MM-DD-comite-inventario.json`, sem caminho de arquivo nem texto de livro.

**Procedência, nesta ordem (KD-1):** o nome `pNNNN_cNNN` / `cNNN_pNNNN` dá página e confiança (o
livro, só pelo `_o<sha>` da M-26); o `mtime`, agrupado em rodadas (lacuna de mais de 6 h separa),
fora dos dias de cópia em massa (mais de 20 mil arquivos); a lista de livros recusados do core; e,
para o resto, o grupo de estilo (k-means sobre um vetor que não olha o rótulo), cuja pureza é
conferida contra as rodadas.

**Duplicatas:** exatas pelos pixels; quase, dentro da classe, pelos pares de pHash a até 2
(índice multibloco) **confirmados nos pixels** (diferença média até `DIFERENCA_QUASE`): o pHash
sozinho junta recortes diferentes da mesma letra (16/12: uma componente de 27 mil no `lower_a`).
A deduplicação vem antes de qualquer partição (KD-2): o grupo de um recorte é `duplicata_de`.

**Só lê** (CA-KD1.3): não move, não apaga e não reescreve recorte nenhum.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import io
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "ferramentas"))

from comum import destino_da_medida, estado_do_git  # noqa: E402

LADO = 32
LACUNA_DA_RODADA_S = 6 * 3600
DIA_DE_COPIA = 20_000
DISTANCIA_QUASE = 2
#: Diferença média de pixels (0–255, no 32×32) que confirma a quase duplicata: os pares de
#: mesmo pHash têm mediana 3,4; os sorteados da mesma classe, 40, e só 0,45 % até 2 (16/12).
DIFERENCA_QUASE = 2.0
COMPONENTE_GRANDE = 0.02
GRUPOS = 45
MARGEM_DA_PUREZA = 0.10
RARA = 20
AMOSTRA_DE_BYTES = 100
SEMENTE = 0
#: Os campos que dependem do conjunto todo, refeitos a cada passada.
DERIVADOS = ("rodada", "grupo", "copia_de", "duplicata_de", "rotulo_em_conflito")
NOME = re.compile(r"^(?:c(?P<c1>\d{3})_p(?P<p1>\d{4})|p(?P<p2>\d{4})_c(?P<c2>\d{3}))"
                  r"(?:_o(?P<origem>[0-9a-f]+))?_")
_DCT = np.cos(np.pi * (2 * np.arange(LADO)[None, :] + 1) * np.arange(LADO)[:, None] / (2 * LADO))


def pasta_de_saida() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "AbbyChessCraft" / "comite" / "inventario"


def pasta_de_origem() -> Path:
    import core

    return Path(core.__file__).resolve().parent.parent / "training_data"


def listar(origem: Path) -> List[Tuple[str, int, int]]:
    """(caminho relativo, tamanho, mtime_ns) de cada PNG, em ordem de caminho."""
    saida = []
    for classe in sorted(p for p in origem.iterdir() if p.is_dir()):
        with os.scandir(classe) as entradas:
            for e in entradas:
                if e.is_file() and e.name.lower().endswith(".png"):
                    st = e.stat()
                    saida.append((f"{classe.name}/{e.name}", st.st_size, st.st_mtime_ns))
    return sorted(saida)


def do_nome(nome: str) -> dict:
    """Página, confiança e origem que o nome diz; o padrão do nome."""
    achado = NOME.match(nome)
    if not achado:
        return {"padrao": "uuid" if re.match(r"^[0-9a-f]{8}-", nome) else "outro",
                "pagina": None, "confianca": None, "origem": None}
    pagina = achado["p1"] or achado["p2"]
    confianca = achado["c1"] or achado["c2"]
    return {"padrao": "c_p" if achado["c1"] else "p_c", "pagina": int(pagina),
            "confianca": int(confianca) / 100, "origem": achado["origem"]}


def phash(pixels32: np.ndarray) -> int:
    """pHash de 64 bits: a DCT do 32×32, os 8×8 de baixa frequência contra a mediana."""
    coef = (_DCT @ pixels32.astype(np.float64) @ _DCT.T)[:8, :8].ravel()
    bits = coef > np.median(coef[1:])
    return int(sum(1 << i for i, b in enumerate(bits) if b))


def _otsu(pixels: np.ndarray) -> int:
    hist = np.bincount(pixels.ravel(), minlength=256).astype(np.float64)
    peso = np.cumsum(hist)
    media = np.cumsum(hist * np.arange(256))
    total = peso[-1]
    fundo = total - peso
    with np.errstate(divide="ignore", invalid="ignore"):
        entre = (media[-1] * peso - media * total) ** 2 / (peso * fundo)
    return int(np.nanargmax(entre[:-1])) if total else 127


def estilo(pixels: np.ndarray, esticado: bool) -> List[float]:
    """O vetor de estilo, que não olha o rótulo: espessura do traço ÷ altura, tom do fundo e do
    traço, nitidez, ruído do fundo e a altura original (NaN no esticado)."""
    limiar = _otsu(pixels)
    tinta = pixels <= limiar
    fundo = pixels[~tinta]
    traco = pixels[tinta]
    tom_fundo = float(np.median(fundo)) if fundo.size else 255.0
    tom_traco = float(np.median(traco)) if traco.size else tom_fundo
    borda = tinta & ~(np.roll(tinta, 1, 0) & np.roll(tinta, -1, 0) & np.roll(tinta, 1, 1)
                      & np.roll(tinta, -1, 1))
    espessura = 2 * tinta.sum() / max(1, borda.sum()) / pixels.shape[0]
    p = pixels.astype(np.float64)
    laplace = np.abs(4 * p[1:-1, 1:-1] - p[:-2, 1:-1] - p[2:, 1:-1] - p[1:-1, :-2] - p[1:-1, 2:])
    nitidez = float(laplace.mean()) / (tom_fundo - tom_traco + 1) if laplace.size else 0.0
    ruido = float(fundo.std()) if fundo.size else 0.0
    altura = float("nan") if esticado else float(pixels.shape[0])
    return [round(x, 5) for x in (espessura, tom_fundo, tom_traco, nitidez, ruido, altura)]


def ler_um(args: Tuple[str, str, int, int]) -> Tuple[dict, bytes]:
    """O registro de um arquivo e o 32×32 dele (em bytes). Só lê."""
    origem, caminho, tamanho, mtime = args
    dados = Path(origem, caminho).read_bytes()
    imagem = Image.open(io.BytesIO(dados))
    metadado = bool(imagem.info)
    modo, (largura, altura) = imagem.mode, imagem.size
    pixels = np.asarray(imagem.convert("L"))
    esticado = (largura, altura) == (LADO, LADO) and not metadado
    p32 = pixels if esticado else np.asarray(Image.fromarray(pixels).resize((LADO, LADO),
                                                                          Image.BILINEAR))
    classe, nome = caminho.split("/", 1)
    registro = {"caminho": caminho, "classe": classe, "tamanho_bytes": tamanho, "mtime_ns": mtime,
                "sha1_bytes": hashlib.sha1(dados).hexdigest(),
                "sha1_pixels": hashlib.sha1(f"{largura}x{altura}".encode() + pixels.tobytes()
                                            ).hexdigest(),
                "phash": f"{phash(p32):016x}", "largura": largura, "altura": altura, "modo": modo,
                "esticado": esticado, **_procedencia_do_nome(nome),
                "estilo": estilo(pixels, esticado)}
    return registro, np.ascontiguousarray(p32, dtype=np.uint8).tobytes()


def _procedencia_do_nome(nome: str) -> dict:
    n = do_nome(nome)
    # O coletor grava `cNNN_pNNNN` com a confiança do modelo; o aprendizado automático grava UUID
    # em 32×32 na classe prevista, sem revisão; mas UUID também vem de outros caminhos.
    origem = "coleta" if n["padrao"] in ("c_p", "p_c") else None
    return {"padrao_do_nome": n["padrao"], "pagina": n["pagina"], "confianca": n["confianca"],
            "livro_sha": n["origem"], "origem_do_rotulo": origem}


def _na_amostra(caminho: str) -> bool:
    return int(hashlib.sha1(caminho.encode()).hexdigest(), 16) % AMOSTRA_DE_BYTES == 0


def carregar_cache(saida: Path) -> Tuple[Dict[str, Tuple[dict, int]], Optional[np.ndarray]]:
    manifesto, pixels = saida / "manifesto.jsonl", saida / "pixels32.npy"
    if not manifesto.is_file() or not pixels.is_file():
        return {}, None
    cache = {}
    with manifesto.open(encoding="utf-8") as f:
        for n, linha in enumerate(f):
            registro = json.loads(linha)
            cache[registro["caminho"]] = (registro, n)
    return cache, np.load(pixels, mmap_mode="r")


def _reaproveitavel(origem: Path, item, cache) -> Optional[Tuple[dict, int]]:
    caminho, tamanho, mtime = item
    antigo = cache.get(caminho)
    if not antigo or (antigo[0]["tamanho_bytes"], antigo[0]["mtime_ns"]) != (tamanho, mtime):
        return None
    if _na_amostra(caminho) and hashlib.sha1((origem / caminho).read_bytes()).hexdigest() \
            != antigo[0]["sha1_bytes"]:
        return None
    return antigo


def ler_todos(origem: Path, itens: Sequence, cache, pixels_antigos, processos: int):
    """Os registros e o 32×32 de cada item, na ordem; do cache o que não mudou."""
    registros: List[Optional[dict]] = [None] * len(itens)
    pixels = np.zeros((len(itens), LADO, LADO), dtype=np.uint8)
    faltam = []
    for k, item in enumerate(itens):
        antigo = _reaproveitavel(origem, item, cache)
        if antigo is None:
            faltam.append(k)
            continue
        registros[k] = {c: v for c, v in antigo[0].items() if c not in DERIVADOS}
        pixels[k] = pixels_antigos[antigo[1]]
    tarefas = [(str(origem), *itens[k]) for k in faltam]
    with Pool(processos) as pool:
        for k, (registro, p32) in zip(faltam, pool.imap(ler_um, tarefas, chunksize=256)):
            registros[k] = registro
            pixels[k] = np.frombuffer(p32, dtype=np.uint8).reshape(LADO, LADO)
    return registros, pixels, len(faltam)


def dias_de_copia(registros: Sequence[dict]) -> Dict[str, int]:
    """Os dias com mais de `DIA_DE_COPIA` arquivos: cópia em massa, não livro."""
    por_dia = Counter(_dia(r["mtime_ns"]) for r in registros)
    return {dia: n for dia, n in sorted(por_dia.items()) if n > DIA_DE_COPIA}


def _dia(mtime_ns: int) -> str:
    return datetime.datetime.fromtimestamp(mtime_ns / 1e9).date().isoformat()


def rodadas(registros: Sequence[dict], copias: Iterable[str]) -> List[Optional[str]]:
    """A rodada de cada registro: o `mtime` em ordem, uma lacuna de mais de 6 h abre outra. Os
    dos dias de cópia ficam sem rodada."""
    copias = set(copias)
    ordem = sorted((r["mtime_ns"], k) for k, r in enumerate(registros)
                   if _dia(r["mtime_ns"]) not in copias)
    saida: List[Optional[str]] = [None] * len(registros)
    numero, anterior = 0, None
    for mtime, k in ordem:
        if anterior is not None and mtime - anterior > LACUNA_DA_RODADA_S * 1e9:
            numero += 1
        saida[k] = f"r{numero:03d}"
        anterior = mtime
    return saida


def _blocos(hashes: np.ndarray) -> List[np.ndarray]:
    return [(hashes >> np.uint64(16 * i)) & np.uint64(0xFFFF) for i in range(4)]


def pares_quase(hashes: np.ndarray, distancia: int = DISTANCIA_QUASE) -> List[Tuple[int, int]]:
    """Os pares (i < j) com Hamming ≤ `distancia` ≤ 2, pelo índice multi-bloco: com 4 blocos de 16
    bits e até 2 bits diferentes, pelo menos 2 blocos são iguais; cada par de blocos é uma chave."""
    blocos = _blocos(hashes)
    pares = set()
    for a in range(4):
        for b in range(a + 1, 4):
            chave = (blocos[a] << np.uint64(16)) | blocos[b]
            ordem = np.argsort(chave, kind="stable")
            fronteiras = np.flatnonzero(np.diff(chave[ordem])) + 1
            for grupo in np.split(ordem, fronteiras):
                if len(grupo) > 1:
                    pares.update(_comparar(hashes, grupo, distancia))
    return sorted(pares)


def _comparar(hashes, grupo, distancia) -> Iterable[Tuple[int, int]]:
    valores = hashes[grupo]
    for n in range(len(grupo) - 1):
        dist = np.bitwise_count(valores[n + 1:] ^ valores[n])
        for m in np.flatnonzero(dist <= distancia):
            i, j = int(grupo[n]), int(grupo[n + 1 + m])
            yield (min(i, j), max(i, j))


def _pares_candidatos(hashes: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Os pares (i, j) de recortes da classe com pHash a até `DISTANCIA_QUASE`: os de mesmo
    pHash, e os de valores vizinhos pelo índice multibloco."""
    valores, inversa = np.unique(hashes, return_inverse=True)
    membros = [np.flatnonzero(inversa == v) for v in range(len(valores))] if len(valores) < 64 \
        else _membros(inversa, len(valores))
    pares_i, pares_j = [], []
    for m in membros:
        if len(m) > 1:
            a, b = np.triu_indices(len(m), 1)
            pares_i.append(m[a])
            pares_j.append(m[b])
    for a, b in pares_quase(valores):
        ii, jj = np.meshgrid(membros[a], membros[b], indexing="ij")
        pares_i.append(ii.ravel())
        pares_j.append(jj.ravel())
    if not pares_i:
        return np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64)
    return np.concatenate(pares_i), np.concatenate(pares_j)


def _membros(inversa: np.ndarray, n: int) -> List[np.ndarray]:
    ordem = np.argsort(inversa, kind="stable")
    return np.split(ordem, np.flatnonzero(np.diff(inversa[ordem])) + 1)[:n]


def _diferenca_media(pixels: np.ndarray, i: np.ndarray, j: np.ndarray, lote: int = 200_000):
    """A diferença média absoluta dos pixels 32×32 de cada par, em lotes."""
    saida = np.empty(len(i), dtype=np.float32)
    for k in range(0, len(i), lote):
        a = pixels[i[k:k + lote]].astype(np.int16)
        b = pixels[j[k:k + lote]].astype(np.int16)
        saida[k:k + lote] = np.abs(a - b).mean(axis=(1, 2))
    return saida


def _componentes(n: int, i: np.ndarray, j: np.ndarray) -> np.ndarray:
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    grafo = coo_matrix((np.ones(len(i), dtype=np.int8), (i, j)), shape=(n, n))
    return connected_components(grafo, directed=False)[1]


def marcar_duplicatas(registros: Sequence[dict], pixels: np.ndarray) -> dict:
    """Marca no registro: `copia_de` (o primeiro com os mesmos pixels na classe), `duplicata_de` (o
    primeiro da componente de quase duplicatas: pHash a até 2 e diferença média de pixels até
    `DIFERENCA_QUASE`, dentro da classe) e `rotulo_em_conflito` (os mesmos pixels noutra classe).
    Devolve as contagens."""
    primeiro: Dict[Tuple[str, str], int] = {}
    classes_do_pixel: Dict[str, set] = defaultdict(set)
    for k, r in enumerate(registros):
        dono = primeiro.setdefault((r["classe"], r["sha1_pixels"]), k)
        r["copia_de"] = registros[dono]["caminho"] if dono != k else None
        classes_do_pixel[r["sha1_pixels"]].add(r["classe"])
    for r in registros:
        r["rotulo_em_conflito"] = len(classes_do_pixel[r["sha1_pixels"]]) > 1
    reps: Dict[str, List[int]] = defaultdict(list)
    for (classe, _sha), k in sorted(primeiro.items(), key=lambda x: x[1]):
        reps[classe].append(k)
    contagem = {"candidatos": 0, "confirmados": 0, "componentes": 0, "grandes": []}
    for classe, indices in sorted(reps.items()):
        _quase_da_classe(registros, pixels, classe, np.array(indices), contagem)
    for r in registros:
        if r["copia_de"] is not None:
            dono = registros[primeiro[(r["classe"], r["sha1_pixels"])]]
            r["duplicata_de"] = dono["duplicata_de"] or dono["caminho"]
    return contagem


def _quase_da_classe(registros, pixels, classe, indices: np.ndarray, contagem: dict) -> None:
    hashes = np.array([int(registros[k]["phash"], 16) for k in indices], dtype=np.uint64)
    i, j = _pares_candidatos(hashes)
    perto = _diferenca_media(pixels, indices[i], indices[j]) <= DIFERENCA_QUASE
    rotulo = _componentes(len(indices), i[perto], j[perto])
    contagem["candidatos"] += len(i)
    contagem["confirmados"] += int(perto.sum())
    contagem["componentes"] += int(rotulo.max()) + 1 if len(rotulo) else 0
    primeiro_da: Dict[int, int] = {}
    for n, c in enumerate(rotulo):
        dono = primeiro_da.setdefault(int(c), n)
        registros[indices[n]]["duplicata_de"] = (registros[indices[dono]]["caminho"]
                                                 if dono != n else None)
    tamanhos = Counter(int(c) for c in rotulo)
    for c, tamanho in tamanhos.items():
        if tamanho > 1 and tamanho > COMPONENTE_GRANDE * len(indices):
            contagem["grandes"].append({"classe": classe, "tamanho": tamanho,
                                        "unicos_da_classe": len(indices)})


def duplicatas(registros: Sequence[dict], contagem: dict) -> dict:
    """O relatório das duplicatas, depois de `marcar_duplicatas`."""
    exatas = sum(r["copia_de"] is not None for r in registros)
    unicos = len(registros) - exatas
    grupos_exatos = Counter((r["classe"], r["sha1_pixels"]) for r in registros)
    return {"exatas_arquivos_a_mais": exatas,
            "exatas_grupos": sum(n > 1 for n in grupos_exatos.values()),
            "unicos_exatos": unicos,
            "pixels_em_mais_de_uma_classe": len({r["sha1_pixels"] for r in registros
                                                 if r["rotulo_em_conflito"]}),
            "recortes_com_rotulo_em_conflito": sum(r["rotulo_em_conflito"] for r in registros),
            "quase_pares_candidatos_phash": contagem["candidatos"],
            "quase_pares_confirmados_pixels": contagem["confirmados"],
            "quase_arquivos_a_mais": unicos - contagem["componentes"],
            "unicos_depois_da_quase": contagem["componentes"],
            "componentes_grandes": sorted(contagem["grandes"], key=lambda g: -g["tamanho"])}


def grupos_de_estilo(registros: Sequence[dict], k: int = GRUPOS) -> np.ndarray:
    """O grupo de cada registro: k-means sobre o estilo padronizado, todas as classes juntas."""
    from sklearn.cluster import MiniBatchKMeans

    x = np.array([r["estilo"] for r in registros], dtype=np.float64)
    altura = x[:, 5]
    x[:, 5] = np.where(np.isnan(altura), np.nanmedian(altura) if np.isfinite(altura).any() else 0,
                       np.log1p(np.nan_to_num(altura)))
    x = np.column_stack([x, [r["esticado"] for r in registros]])
    x = (x - x.mean(0)) / np.where(x.std(0) > 0, x.std(0), 1)
    k = max(1, min(k, len(registros)))
    modelo = MiniBatchKMeans(n_clusters=k, random_state=SEMENTE, batch_size=10_000, n_init=3)
    return modelo.fit_predict(x)


def pureza(grupos: Sequence[int], rodada: Sequence[Optional[str]]) -> dict:
    """O grupo prevê a rodada melhor que o acaso? Acerto da rodada mais comum de cada grupo,
    contra o da rodada mais comum de todas, nos registros com rodada."""
    pares = [(g, r) for g, r in zip(grupos, rodada) if r is not None]
    if not pares:
        return {"n": 0, "acerto": None, "acaso": None, "margem": MARGEM_DA_PUREZA,
                "grupo_substitui_o_livro": False}
    por_grupo: Dict[int, Counter] = defaultdict(Counter)
    for g, r in pares:
        por_grupo[g][r] += 1
    acerto = sum(c.most_common(1)[0][1] for c in por_grupo.values()) / len(pares)
    acaso = Counter(r for _g, r in pares).most_common(1)[0][1] / len(pares)
    return {"n": len(pares), "acerto": round(acerto, 4), "acaso": round(acaso, 4),
            "margem": MARGEM_DA_PUREZA,
            "grupo_substitui_o_livro": acerto >= acaso + MARGEM_DA_PUREZA}


def classes_do_modelo(origem: Path) -> Optional[set]:
    meta = origem.parent / "model_meta.json"
    if not meta.is_file():
        return None
    return set(json.loads(meta.read_text(encoding="utf-8")).get("label_map", {}))


def recusados(origem: Path) -> dict:
    """Os livros que não podem estar no treino, e quantos recortes os nomeiam (pelo `_o<sha>`)."""
    lista = origem.parent / "benchmarks" / "proveniencia_recusada.json"
    if not lista.is_file():
        return {"livros": None}
    livros = json.loads(lista.read_text(encoding="utf-8")).get("livros", [])
    return {"livros": len(livros), "prefixos": [lv["sha256"][:16] for lv in livros]}


def relatorio(registros, rodada, grupos, dups, copias, origem: Path, sha_do_manifesto: str) -> dict:
    por_classe = Counter(r["classe"] for r in registros)
    modelo = classes_do_modelo(origem)
    recusa = recusados(origem)
    prefixos = set(recusa.pop("prefixos", []))
    com_livro = sum(bool(r["livro_sha"]) for r in registros)
    com_rodada = sum(r is not None for r in rodada)
    tamanhos_dos_grupos = Counter(int(g) for g in grupos)
    return {
        "arquivos": len(registros), "classes": len(por_classe),
        "por_classe": dict(sorted(por_classe.items())),
        "classes_raras": sorted(c for c, n in por_classe.items() if n < RARA),
        "classes_novas": sorted(set(por_classe) - modelo) if modelo is not None else None,
        "classes_do_modelo": len(modelo) if modelo is not None else None,
        "esticado": _razao(sum(r["esticado"] for r in registros), len(registros)),
        "esticado_por_padrao": _por_padrao(registros, "esticado"),
        "padroes_do_nome": dict(Counter(r["padrao_do_nome"] for r in registros)),
        "origem_do_rotulo": dict(Counter(str(r["origem_do_rotulo"]) for r in registros)),
        "procedencia": {"com_livro": com_livro, "so_com_rodada": com_rodada - _ambos(registros, rodada),
                        "so_com_grupo": len(registros) - com_rodada - com_livro
                        + _ambos(registros, rodada),
                        "rodadas": len(set(rodada) - {None}), "dias_de_copia": copias,
                        "recusados": {**recusa, "recortes_nomeados": sum(
                            bool(r["livro_sha"]) and r["livro_sha"][:16] in prefixos
                            for r in registros)}},
        "grupos": {"k": len(tamanhos_dos_grupos), "maior": max(tamanhos_dos_grupos.values()),
                   "pureza": pureza(grupos, rodada)},
        "duplicatas": dups, "sha256_do_manifesto": sha_do_manifesto,
        "parametros": {"lacuna_da_rodada_h": LACUNA_DA_RODADA_S / 3600, "dia_de_copia": DIA_DE_COPIA,
                       "distancia_quase": DISTANCIA_QUASE, "componente_grande": COMPONENTE_GRANDE,
                       "semente": SEMENTE},
    }


def _ambos(registros, rodada) -> int:
    return sum(bool(r["livro_sha"]) and d is not None for r, d in zip(registros, rodada))


def _por_padrao(registros, campo) -> dict:
    total, sim = Counter(), Counter()
    for r in registros:
        total[r["padrao_do_nome"]] += 1
        sim[r["padrao_do_nome"]] += bool(r[campo])
    return {p: _razao(sim[p], n) for p, n in sorted(total.items())}


def _razao(a, b):
    return round(a / b, 4) if b else None


def gravar(saida: Path, registros, pixels) -> str:
    """O manifesto e o cache de pixels, por arquivo temporário e troca; o `sha256` do manifesto."""
    saida.mkdir(parents=True, exist_ok=True)
    texto = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in registros)
    temporario = saida / "manifesto.jsonl.tmp"
    temporario.write_text(texto, encoding="utf-8", newline="\n")
    with open(saida / "pixels32.npy.tmp", "wb") as f:
        np.save(f, pixels)
    os.replace(temporario, saida / "manifesto.jsonl")
    os.replace(saida / "pixels32.npy.tmp", saida / "pixels32.npy")
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def inventariar(origem: Path, saida: Path, processos: int = 4, k: int = GRUPOS) -> dict:
    inicio = time.perf_counter()
    itens = listar(origem)
    cache, pixels_antigos = carregar_cache(saida)
    registros, pixels, lidos = ler_todos(origem, itens, cache, pixels_antigos, processos)
    del cache, pixels_antigos
    copias = dias_de_copia(registros)
    rodada = rodadas(registros, copias)
    grupos = grupos_de_estilo(registros, k)
    for r, d, g in zip(registros, rodada, grupos):
        r["rodada"], r["grupo"] = d, int(g)
    contagem = marcar_duplicatas(registros, pixels)
    sha = gravar(saida, registros, pixels)
    resultado = relatorio(registros, rodada, grupos, duplicatas(registros, contagem), copias,
                          origem, sha)
    resultado["lidos_agora"] = lidos
    resultado["segundos"] = round(time.perf_counter() - inicio, 1)
    return resultado


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--origem", type=Path, default=None)
    analisador.add_argument("--saida", type=Path, default=None)
    analisador.add_argument("--processos", type=int, default=4)
    analisador.add_argument("--sem-relatorio", action="store_true",
                            help="não grava em docs/medidas (testes)")
    args = analisador.parse_args(argv)
    origem = args.origem or pasta_de_origem()
    resultado = inventariar(origem, args.saida or pasta_de_saida(), args.processos)
    data = datetime.date.today().isoformat()
    resultado = {"data": data, **estado_do_git(), **resultado}
    print(json.dumps({c: resultado[c] for c in ("arquivos", "classes", "esticado",
                                                "sha256_do_manifesto", "segundos")}, indent=1))
    if not args.sem_relatorio:
        destino = destino_da_medida(data, "comite-inventario")
        destino.write_text(json.dumps(resultado, ensure_ascii=False, indent=1) + "\n",
                           encoding="utf-8", newline="\n")
        print(destino.relative_to(RAIZ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
