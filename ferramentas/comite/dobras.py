r"""KD-3, primeira passada (SPEC-ocr-comite): validação cruzada em 5 dobras por grupo, com o V1.

Roda no ambiente de treino (`.venv-treino`, torch com CUDA):

    <venv-treino>\Scripts\python.exe ferramentas\comite\dobras.py
        [--config ferramentas\comite\configs\v1.yaml] [--pacote PASTA] [--saida PASTA]
        [--dobras 5] [--cpu] [--forcar] [--sem-trava]

**As dobras.** A unidade é o grupo de estilo do pacote (`grupo.npy`, que já é o do conjunto de
duplicatas: cópia e quase duplicata ficam na mesma dobra). Os grupos vão, do maior ao menor,
para a dobra com menos recortes; a semente desempata. Treino e validação interna do pacote
entram todos: a validação interna serve à parada, não à medida, e a KD-3 quer uma
probabilidade fora da dobra para cada recorte.

**Cada dobra** é um treino completo do V1 (`treinar.treinar`, a mesma receita, o mesmo
sorteio): treina nas outras quatro, menos um décimo dos grupos delas, sorteado como em
`partes.escolher_validacao`, que fica como validação interna para a parada pela macro-F1. O
modelo da melhor época dá a probabilidade de cada classe para cada recorte da dobra que ficou
de fora.

**CA-KD3.3:** antes de treinar, `conferir_entrada` recusa a lista com caminho fora de
`training_data` (absoluto, com `..` ou sob a verdade) ou com recorte de livro do teste congelado
ou da Seleção (`livro_sha` do inventário contra `docs/medidas/comite-particao.json`).

**Retomável:** a dobra com `fora.npy` gravado é pulada; a interrompida retoma pelo ponto.

Sai em `--saida` (padrão `%LOCALAPPDATA%\AbbyChessCraft\comite\kc4\<sha256 da partição>`):
`dobraN\` (o treino), `fora.npy` (N, C) `float16` na ordem do pacote, `dobra.npy` (`int8`),
`sem_modelo.npy` (o recorte cuja classe não teve exemplo no treino da dobra) e `dobras.json`.
"""

from __future__ import annotations

import argparse
import datetime
import json
import random
import sys
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import partes as pt  # noqa: E402

DOBRAS = 5
SEMENTE = 0
FORA = 2
SAIDA_DO_VIGIA = 3


def shas_proibidos(particao: dict) -> set:
    """Os `sha256` dos PDF do teste congelado e da Seleção na partição."""
    shas = set()
    for parte in ("teste", "selecao"):
        for livro in (particao.get(parte) or {}).values():
            if isinstance(livro, dict) and livro.get("pdf_sha256"):
                shas.add(livro["pdf_sha256"])
    return shas


def conferir_entrada(caminhos, registros: Dict[str, dict], particao: dict) -> List[str]:
    """CA-KD3.3: os problemas da lista de entrada (vazia quando está limpa)."""
    proibidos = shas_proibidos(particao)
    problemas = []
    for caminho in caminhos:
        partes_do_caminho = Path(caminho).parts
        if (Path(caminho).is_absolute() or ".." in partes_do_caminho or ":" in caminho
                or any(p.lower() == "verdade" for p in partes_do_caminho)):
            problemas.append(f"fora de training_data: {caminho}")
            continue
        livro = (registros.get(caminho) or {}).get("livro_sha")
        if livro and livro in proibidos:
            problemas.append(f"recorte de livro do teste ou da Seleção: {caminho}")
    return problemas


def pasta_base() -> Path:
    import os

    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "AbbyChessCraft" / "comite"


def dividir_em_dobras(grupo: np.ndarray, dobras: int = DOBRAS, semente: int = SEMENTE) -> np.ndarray:
    """A dobra de cada recorte: grupos inteiros, do maior ao menor, na dobra com menos recortes."""
    grupos, tamanhos = np.unique(np.asarray(grupo), return_counts=True)
    desempate = list(range(len(grupos)))
    random.Random(semente).shuffle(desempate)
    ordem = sorted(range(len(grupos)), key=lambda i: (-int(tamanhos[i]), desempate[i]))
    carga = [0] * dobras
    dobra_do_grupo: Dict[int, int] = {}
    for i in ordem:
        d = min(range(dobras), key=lambda j: (carga[j], j))
        dobra_do_grupo[int(grupos[i])] = d
        carga[d] += int(tamanhos[i])
    return np.array([dobra_do_grupo[int(g)] for g in np.asarray(grupo)], dtype=np.int8)


def partes_da_dobra(grupo: np.ndarray, dobra: np.ndarray, d: int, semente: int = SEMENTE) -> np.ndarray:
    """0 treino, 1 validação interna (um décimo dos grupos das outras dobras), 2 fora da dobra."""
    grupo = np.asarray(grupo)
    dentro = dobra != d
    g, n = np.unique(grupo[dentro], return_counts=True)
    validacao = set(pt.escolher_validacao({int(a): int(b) for a, b in zip(g, n)}, semente + d))
    parte = np.where(dentro, 0, FORA).astype(np.uint8)
    parte[dentro & np.isin(grupo, sorted(validacao))] = 1
    return parte


def sem_modelo(rotulos: np.ndarray, parte: np.ndarray) -> np.ndarray:
    """Os recortes fora da dobra cuja classe não teve nenhum exemplo de treino na dobra: a
    probabilidade deles não diz nada do rótulo."""
    vistas = np.zeros(int(rotulos.max()) + 1, dtype=bool)
    vistas[np.unique(rotulos[parte == 0])] = True
    return (parte == FORA) & ~vistas[rotulos]


def probabilidades(modelo, x, lote: int = 4096) -> np.ndarray:
    """O softmax do modelo para cada recorte (`uint8` no dispositivo), em `float16`."""
    import torch

    modelo.eval()
    saidas = []
    with torch.no_grad():
        for i in range(0, len(x), lote):
            entrada = x[i:i + lote].float().div_(255.0).unsqueeze(1)
            saidas.append(torch.softmax(modelo(entrada).float(), 1).half().cpu())
    return torch.cat(saidas).numpy()


def _uma_dobra(config: dict, pacote: dict, dobra: np.ndarray, d: int, saida: Path,
               dispositivo: str, parar, aviso: Callable) -> Optional[dict]:
    import torch

    import redes
    import treinar as tr

    pasta = saida / f"dobra{d}"
    parte = partes_da_dobra(pacote["grupo"], dobra, d, int(config["semente"]))
    resumo = tr.treinar(config, dict(pacote, parte=parte), pasta, dispositivo, retomar=True,
                        parar=parar, aviso=aviso)
    if resumo["interrompido"]:
        return None
    melhor = torch.load(pasta / "melhor.pt", map_location="cpu", weights_only=False)
    modelo = redes.criar(config["arquitetura"], int(pacote["num_classes"]))
    modelo.load_state_dict(melhor["modelo"])
    modelo.to(dispositivo)
    fora = np.flatnonzero(parte == FORA)
    x = torch.from_numpy(np.ascontiguousarray(np.asarray(pacote[config["receita"]])[fora]))
    probs = probabilidades(modelo, x.to(dispositivo))
    np.save(pasta / "fora.npy", probs)
    rotulos = np.asarray(pacote["rotulos"], dtype=np.int64)
    return {"dobra": d, "fora": int(len(fora)), "treino": resumo["treino"],
            "validacao": resumo["validacao"], "melhor": {k: v for k, v in resumo["melhor"].items()
                                                          if k != "metricas"},
            "acerto_fora": round(float((probs.argmax(1) == rotulos[fora]).mean()), 6),
            "sem_modelo": int(sem_modelo(rotulos, parte).sum()),
            "segundos": resumo["segundos"]}


def validar(config: dict, pacote: dict, saida: Path, dispositivo: str = "cuda",
            dobras: int = DOBRAS, parar=None, aviso: Callable = print) -> dict:
    """As `dobras` dobras, uma por vez, e a junção das probabilidades fora da dobra."""
    inicio = time.perf_counter()
    saida.mkdir(parents=True, exist_ok=True)
    dobra = dividir_em_dobras(pacote["grupo"], dobras, int(config["semente"]))
    resumos: List[dict] = []
    for d in range(dobras):
        anterior = saida / f"dobra{d}" / "resumo.json"
        if (saida / f"dobra{d}" / "fora.npy").is_file() and anterior.is_file():
            resumos.append(json.loads(anterior.read_text(encoding="utf-8")))
            continue
        resumo = _uma_dobra(config, pacote, dobra, d, saida, dispositivo, parar, aviso)
        if resumo is None:
            return {"interrompido": "vigia", "dobra": d}
        anterior.write_text(json.dumps(resumo, ensure_ascii=False, indent=1) + "\n",
                            encoding="utf-8", newline="\n")
        resumos.append(resumo)
    return juntar(pacote, dobra, saida, resumos, config, round(time.perf_counter() - inicio, 1))


def juntar(pacote: dict, dobra: np.ndarray, saida: Path, resumos: List[dict], config: dict,
           segundos: float) -> dict:
    """`fora.npy` na ordem do pacote, `dobra.npy`, `sem_modelo.npy` e `dobras.json`."""
    rotulos = np.asarray(pacote["rotulos"], dtype=np.int64)
    fora = np.zeros((len(rotulos), int(pacote["num_classes"])), dtype=np.float16)
    vazios = np.zeros(len(rotulos), dtype=bool)
    for d in range(len(resumos)):
        indices = np.flatnonzero(dobra == d)
        fora[indices] = np.load(saida / f"dobra{d}" / "fora.npy")
        parte = partes_da_dobra(pacote["grupo"], dobra, d, int(config["semente"]))
        vazios |= sem_modelo(rotulos, parte)
    np.save(saida / "fora.npy", fora)
    np.save(saida / "dobra.npy", dobra)
    np.save(saida / "sem_modelo.npy", vazios)
    resumo = {"pacote": {c: pacote.get(c) for c in ("sha256_do_manifesto", "sha256_da_particao",
                                                    "classes_sha256", "num_classes", "recortes")},
              "config": config, "dobras": resumos,
              "acerto_fora": round(float((fora.argmax(1) == rotulos).mean()), 6),
              "sem_modelo": int(vazios.sum()), "segundos": segundos,
              "terminado_em": datetime.datetime.now().isoformat(timespec="seconds")}
    (saida / "dobras.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=1) + "\n",
                                       encoding="utf-8", newline="\n")
    return resumo


def _conferir_o_pacote(pasta_do_pacote: Path, inventario: Path, particao: Path) -> List[str]:
    caminhos = (pasta_do_pacote / "caminhos.txt").read_text(encoding="utf-8").splitlines()
    registros = {}
    with open(inventario / "manifesto.jsonl", encoding="utf-8") as f:
        for linha in f:
            if linha.strip():
                r = json.loads(linha)
                registros[r["caminho"]] = r
    return conferir_entrada(caminhos, registros, json.loads(particao.read_text(encoding="utf-8")))


def main(argv=None) -> int:
    import torch

    import trava
    import treinar as tr

    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--config", type=Path, default=AQUI / "configs" / "v1.yaml")
    analisador.add_argument("--pacote", type=Path, default=None)
    analisador.add_argument("--saida", type=Path, default=None)
    analisador.add_argument("--dobras", type=int, default=DOBRAS)
    analisador.add_argument("--cpu", action="store_true")
    analisador.add_argument("--forcar", action="store_true")
    analisador.add_argument("--sem-trava", action="store_true")
    analisador.add_argument("--inventario", type=Path, default=None)
    analisador.add_argument("--particao", type=Path,
                            default=AQUI.parents[1] / "docs" / "medidas" / "comite-particao.json")
    args = analisador.parse_args(argv)
    config = tr.ler_config(args.config)
    pasta_do_pacote = args.pacote or tr.pacote_mais_novo()
    pacote = tr.carregar_pacote(pasta_do_pacote)
    problemas = _conferir_o_pacote(pasta_do_pacote, args.inventario or pasta_base() / "inventario",
                                   args.particao)
    if problemas:
        print(f"CA-KD3.3: {len(problemas)} recortes proibidos na entrada, por exemplo:\n  "
              + "\n  ".join(problemas[:10]), file=sys.stderr)
        return 1
    saida = args.saida or pasta_base() / "kc4" / pacote["sha256_da_particao"]
    dispositivo = "cpu" if args.cpu else "cuda"
    if dispositivo == "cuda" and not torch.cuda.is_available():
        print("sem CUDA neste torch: rode no .venv-treino (ou --cpu)", file=sys.stderr)
        return 1
    if args.sem_trava:
        resumo = validar(config, pacote, saida, dispositivo, args.dobras)
        return SAIDA_DO_VIGIA if resumo.get("interrompido") else 0
    motivos = trava.podem_comecar(pasta_base(), com_gpu=dispositivo == "cuda")
    if motivos and not args.forcar:
        print("não começo:\n  " + "\n  ".join(motivos), file=sys.stderr)
        return 1
    if motivos:
        print("começo pelo --forcar, apesar de:\n  " + "\n  ".join(motivos), file=sys.stderr)
    with trava.tomar("dobras"):
        if dispositivo == "cuda":
            torch.cuda.set_per_process_memory_fraction(0.8)
        vigia = trava.Vigia(lambda: trava.medir(pasta_base()))
        vigia.start()
        try:
            resumo = validar(config, pacote, saida, dispositivo, args.dobras, parar=vigia.parar)
        finally:
            vigia.encerrar()
    if resumo.get("interrompido"):
        print(f"parado pelo vigia na dobra {resumo['dobra']}: {vigia.motivo}; rode de novo para "
              f"continuar", file=sys.stderr)
        return SAIDA_DO_VIGIA
    print(f"acerto fora da dobra {resumo['acerto_fora']}; {saida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
