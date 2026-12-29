r"""KV-2 (SPEC-ocr-comite): monta o banco de protótipos do V5 e mede a abstenção.

Roda no ambiente de treino (onnxruntime):

    <venv-treino>\Scripts\python.exe ferramentas\comite\banco.py --treino PASTA --onnx V5.onnx
        [--pacote PASTA] [--saida PASTA] [--por-classe 64] [--medida ARQUIVO]

1. **As imersões** saem do ONNX do V5 (o mesmo que o app roda), para os recortes do saco de
   treino do votante (a configuração do `treino.json`) e os da validação interna.
2. **Os protótipos:** k-means esférico por classe (até `--por-classe`, 64; a classe com menos
   recortes que isso entra com todos), semente fixa. Grava `v5.npz` e `v5.json` em `--saida`
   (padrão `%LOCALAPPDATA%\AbbyChessCraft\comite\banco\<sha256 da partição>`): só imersões.
3. **A medida** (validação interna; nada do teste nem da Seleção):
   - o acerto do k-NN, ao lado do da cabeça de cossenos do treino;
   - o **limiar provisório**: o 1º percentil do vizinho mais próximo nos glifos que o k-NN acerta
     (abstém-se em ~1 % dos certos); a Seleção o substitui (KV-2);
   - **CA-KV2.2, provisória**, a abstenção fora da distribuição em três tipos: manchas e ruído
     (sintéticos), casas de diagrama (vazias e ocupadas, das pastas de diagrama, **sem os livros
     do teste e da Seleção**) e **classes retidas** (o banco refeito sem 20 classes; os glifos
     delas da validação). A rede viu as classes retidas no treino: a medida honesta pede um V5
     treinado sem elas, e esta é a cota otimista.
   - o tempo do k-NN por página de 2.500 glifos.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import time
from pathlib import Path
from typing import Dict, List

import numpy as np

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(RAIZ))

from abbychess.comite import entrada  # noqa: E402
from abbychess.comite import prototipos as pt  # noqa: E402

POR_CLASSE = 64
ITERACOES = 25
QUANTIL_DO_LIMIAR = 0.01
RETIDAS = 20
LIVROS_PROIBIDOS = ("yusupov", "razuvaev", "rubinstein", "aagaard", "seirawan", "nunn", "attacking")


def pasta_base() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "AbbyChessCraft" / "comite"


# ----------------------------------------------------------------------
# Os protótipos
# ----------------------------------------------------------------------

def kmeans_esferico(x: np.ndarray, k: int, gerador: np.random.Generator,
                    iteracoes: int = ITERACOES) -> np.ndarray:
    """`k` centros de norma 1 das linhas (de norma 1) de `x`; com `len(x) <= k`, as próprias."""
    x = pt.normalizar_linhas(x)
    if len(x) <= k:
        return x
    centros = x[gerador.choice(len(x), k, replace=False)].copy()
    for _ in range(iteracoes):
        dono = np.argmax(x @ centros.T, axis=1)
        somas = np.zeros_like(centros)
        np.add.at(somas, dono, x)
        vazios = np.linalg.norm(somas, axis=1) < 1e-9
        somas[vazios] = x[gerador.choice(len(x), int(vazios.sum()), replace=False)]
        novos = pt.normalizar_linhas(somas)
        if np.allclose(novos, centros, atol=1e-6):
            break
        centros = novos
    return centros


def montar_banco(imersoes: np.ndarray, rotulos: np.ndarray, num_classes: int,
                 por_classe: int = POR_CLASSE, semente: int = 0, sem=()) -> pt.Banco:
    """O banco com até `por_classe` protótipos por classe; as classes em `sem` ficam de fora."""
    gerador = np.random.default_rng(semente)
    blocos, classes = [], []
    for classe in np.unique(rotulos):
        if int(classe) in set(sem):
            continue
        centros = kmeans_esferico(imersoes[rotulos == classe], por_classe, gerador)
        blocos.append(centros)
        classes.append(np.full(len(centros), classe, dtype=np.int16))
    return pt.Banco(np.concatenate(blocos).astype(np.float16), np.concatenate(classes), num_classes)


# ----------------------------------------------------------------------
# As imersões e os conjuntos fora da distribuição
# ----------------------------------------------------------------------

def imergir(sessao, receita_uint8: np.ndarray, lote: int = 2048) -> np.ndarray:
    saidas = []
    for i in range(0, len(receita_uint8), lote):
        x = (receita_uint8[i:i + lote].astype(np.float32) / 255.0)[:, None, :, :]
        saidas.append(sessao.run(None, {"entrada": x})[0])
    return np.concatenate(saidas) if saidas else np.zeros((0, 128), dtype=np.float32)


def manchas_e_ruido(n: int, semente: int = 0) -> np.ndarray:
    """Recortes 32×32 que não são glifo: ruído, borrões, tinta cheia, quase branco e listras."""
    gerador = np.random.default_rng(semente)
    yy, xx = np.mgrid[0:32, 0:32]
    saida = []
    for i in range(n):
        tipo = i % 5
        if tipo == 0:
            img = gerador.normal(gerador.uniform(80, 200), gerador.uniform(20, 70), (32, 32))
        elif tipo == 1:
            img = np.full((32, 32), 235.0)
            for _ in range(gerador.integers(1, 4)):
                cx, cy, rx, ry = gerador.uniform(4, 28, 2).tolist() + gerador.uniform(3, 12, 2).tolist()
                img[((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1] = gerador.uniform(10, 90)
        elif tipo == 2:
            img = np.full((32, 32), gerador.uniform(0, 60)) + gerador.normal(0, 10, (32, 32))
        elif tipo == 3:
            img = np.full((32, 32), 245.0) + gerador.normal(0, 6, (32, 32))
        else:
            passo = int(gerador.integers(3, 7))
            img = np.where(((xx + yy) // passo) % 2 == 0, 40.0, 230.0)
        saida.append(np.clip(img, 0, 255).astype(np.uint8))
    return np.stack(saida)


def casas_de_diagrama(raiz: Path, maximo: int, semente: int = 0) -> Dict[str, np.ndarray]:
    """As casas de diagrama (`r32e`), por pasta: vazias, ocupadas e do corpus, sem os livros do
    teste e da Seleção (pelo nome do arquivo)."""
    pastas = {"casa_vazia": raiz / "training_data_ocupacao" / "vazia",
              "casa_ocupada": raiz / "training_data_ocupacao" / "ocupada",
              "casa_do_corpus": raiz / "training_data_diagrama_corpus"}
    gerador = np.random.default_rng(semente)
    saida = {}
    for nome, pasta in pastas.items():
        arquivos = sorted(p for p in pasta.rglob("*.png")
                          if not any(livro in p.name.lower() for livro in LIVROS_PROIBIDOS))
        if not arquivos:
            continue
        escolhidos = [arquivos[i] for i in gerador.permutation(len(arquivos))[:maximo]]
        saida[nome] = np.stack([entrada.r32e(entrada.cinza_do_png(p.read_bytes())) for p in escolhidos])
    return saida


# ----------------------------------------------------------------------
# A medida
# ----------------------------------------------------------------------

def taxa(mascara: np.ndarray) -> float:
    return round(float(np.mean(mascara)), 4) if len(mascara) else None


def medir_validacao(banco: pt.Banco, imersoes: np.ndarray, rotulos: np.ndarray) -> dict:
    prob, proximo = pt.escores(imersoes, banco)
    previsto = prob.argmax(1)
    certo = previsto == rotulos
    limiar = float(np.quantile(proximo[certo], QUANTIL_DO_LIMIAR)) if certo.any() else None
    fora = pt.abstem(proximo, limiar)
    return {"n": int(len(rotulos)), "acerto_knn": taxa(certo), "limiar_provisorio": limiar,
            "abstencao": taxa(fora), "abstencao_nos_certos": taxa(fora[certo]),
            "abstencao_nos_erros": taxa(fora[~certo]),
            "acerto_sem_os_abstidos": taxa(certo[~fora]),
            "cosseno_mais_proximo_quantis": np.quantile(proximo, [0.01, 0.05, 0.5]).round(4).tolist()}


def medir_retidas(imersoes_treino, rotulos_treino, imersoes_val, rotulos_val, num_classes: int,
                  limiar: float, semente: int = 0) -> dict:
    """O banco sem 20 classes (sorteadas entre as que têm ao menos 30 recortes na validação)."""
    contagem = np.bincount(rotulos_val, minlength=num_classes)
    candidatas = np.flatnonzero(contagem >= 30)
    retidas = np.random.default_rng(semente).choice(candidatas, min(RETIDAS, len(candidatas)), replace=False)
    banco = montar_banco(imersoes_treino, rotulos_treino, num_classes, sem=retidas.tolist())
    delas = np.isin(rotulos_val, retidas)
    _prob, proximo = pt.escores(imersoes_val[delas], banco)
    return {"classes": sorted(int(c) for c in retidas), "n": int(delas.sum()),
            "abstencao": taxa(pt.abstem(proximo, limiar))}


def tempo_por_pagina(banco: pt.Banco, imersoes: np.ndarray, repeticoes: int = 5) -> float:
    pagina = np.resize(imersoes, (2500, imersoes.shape[1])).astype(np.float32)
    tempos = []
    for _ in range(repeticoes):
        t0 = time.perf_counter()
        pt.escores(pagina, banco)
        tempos.append(time.perf_counter() - t0)
    return round(float(np.median(tempos)), 4)


def indices_do_treino(pacote: dict, config: dict) -> np.ndarray:
    import treinar  # noqa: PLC0415 (torch só aqui, no ambiente de treino)

    i_treino = np.flatnonzero(np.asarray(pacote["parte"]) == 0)
    if config.get("saco"):
        i_treino = treinar.escolher_saco(i_treino, np.asarray(pacote["rotulos"], dtype=np.int64),
                                         np.asarray(pacote["grupo"]), config["saco"], int(config["semente"]))
    return i_treino


def main(argv=None) -> int:
    import onnxruntime as ort  # noqa: PLC0415

    import treinar  # noqa: PLC0415
    from abbychess.comite import cartao as ct  # noqa: PLC0415

    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--treino", type=Path, required=True)
    analisador.add_argument("--onnx", type=Path, required=True)
    analisador.add_argument("--pacote", type=Path, default=None)
    analisador.add_argument("--saida", type=Path, default=None)
    analisador.add_argument("--por-classe", type=int, default=POR_CLASSE)
    analisador.add_argument("--medida", type=Path, default=None)
    args = analisador.parse_args(argv)

    treino = json.loads((args.treino / "treino.json").read_text(encoding="utf-8"))
    config = treino["config"]
    pasta_do_pacote = args.pacote or pasta_base() / "dados" / treino["pacote"]["sha256_do_manifesto"]
    pacote = treinar.carregar_pacote(pasta_do_pacote)
    rotulos = np.asarray(pacote["rotulos"], dtype=np.int64)
    receita = np.asarray(pacote[config["receita"]])
    i_treino = indices_do_treino(pacote, config)
    i_val = np.flatnonzero(np.asarray(pacote["parte"]) == 1)

    opcoes = ort.SessionOptions()
    opcoes.intra_op_num_threads = 4
    sessao = ort.InferenceSession(str(args.onnx), opcoes, providers=["CPUExecutionProvider"])
    t0 = time.perf_counter()
    imersoes_treino = imergir(sessao, receita[i_treino])
    imersoes_val = imergir(sessao, receita[i_val])
    num_classes = int(pacote["num_classes"])
    banco = montar_banco(imersoes_treino, rotulos[i_treino], num_classes, args.por_classe)
    segundos = round(time.perf_counter() - t0, 1)

    validacao = medir_validacao(banco, imersoes_val, rotulos[i_val])
    limiar = validacao["limiar_provisorio"]
    fora_da_distribuicao: Dict[str, dict] = {}
    conjuntos = {"manchas_e_ruido": manchas_e_ruido(2000),
                 **casas_de_diagrama(pasta_base() / "training_data", 2000)}
    for nome, recortes in conjuntos.items():
        _prob, proximo = pt.escores(imergir(sessao, recortes), banco)
        fora_da_distribuicao[nome] = {"n": int(len(recortes)), "abstencao": taxa(pt.abstem(proximo, limiar))}
    fora_da_distribuicao["classes_retidas"] = medir_retidas(
        imersoes_treino, rotulos[i_treino], imersoes_val, rotulos[i_val], num_classes, limiar)

    banco = pt.Banco(banco.prototipos, banco.classes, num_classes, limiar)
    saida = args.saida or pasta_base() / "banco" / pacote["sha256_da_particao"]
    saida.mkdir(parents=True, exist_ok=True)
    extra = {"votante": treino["votante"], "onnx_sha256": ct.sha256_do_arquivo(args.onnx),
             "classes_sha256": pacote["classes_sha256"], "sha256_da_particao": pacote["sha256_da_particao"],
             "por_classe": args.por_classe, "vizinhos": pt.VIZINHOS, "escala": pt.ESCALA,
             "limiar_de": "validação interna, 1º percentil dos certos (provisório até a Seleção)",
             "montado_em": datetime.datetime.now().isoformat(timespec="seconds")}
    banco.salvar(saida / "v5", extra)
    medida = {"banco": {**extra, "prototipos": int(len(banco.classes)),
                        "bytes": int(banco.prototipos.astype(np.float16).nbytes),
                        "recortes_de_treino": int(len(i_treino)), "segundos": segundos},
              "acerto_da_cabeca_de_cossenos": treino["melhor"]["metricas"]["acerto"],
              "validacao_interna": validacao, "fora_da_distribuicao": fora_da_distribuicao,
              "knn_por_pagina_de_2500_s": tempo_por_pagina(banco, imersoes_val)}
    texto = json.dumps(medida, ensure_ascii=False, indent=1) + "\n"
    print(texto)
    if args.medida:
        args.medida.write_text(texto, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
