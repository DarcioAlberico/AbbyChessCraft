r"""KT-3 e KT-4 (SPEC-ocr-comite): o votante treinado vira ONNX, com paridade e cartão.

Roda no ambiente de treino (torch, onnx, onnxscript e onnxruntime):

    <venv-treino>\Scripts\python.exe ferramentas\comite\exportar.py --treino PASTA --versao NOME
        [--destino PASTA] [--pacote PASTA] [--paridade 10000]

- **Exporta** o `melhor.pt` de `--treino` com `torch.onnx.export(..., dynamo=True,
  opset_version=18)`, o lote dinâmico. Entrada `float32` (N, 1, 32, 32) em [0, 1]; saída, os
  logits. A temperatura, o softmax e o top-3 ficam fora do ONNX, em `numpy`.
- **Paridade FP32 (CA-KT4.1)** em até `--paridade` recortes da validação interna, no ONNX
  Runtime CPU com `ORT_ENABLE_ALL`: o logit a até 1e-4 do torch, e a top-1 igual onde a margem
  top-1 − top-2 é de pelo menos 1e-4 (os empates são listados). Sem paridade, não grava.
- **Custo:** MMACs por glifo; latência por lote de 256 e por página de 2.500 glifos (de uma vez
  e em lotes de 256, como o app, KI-3), com 1 e 4 threads; os bytes privados que a sessão acrescenta ao processo.
- **O cartão** (`<votante>.json`, `abbychess.comite.cartao`): classes, receita, aumento, prior
  de treino, os `sha256` (ONNX, manifesto, partição), commit, configuração, semente, duração,
  GPU, as métricas da validação interna e o custo. A temperatura e o ajuste de prior (KV-2) e
  as métricas da Seleção ficam vazios até a Seleção existir.

Grava em `--destino` (padrão `models/comite/<versao>/`) `<votante>.onnx` e `<votante>.json`, e
confere o par pelo carregador do app antes de sair.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, Optional

import numpy as np
import psutil
import torch

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(RAIZ))

import redes  # noqa: E402
import treinar  # noqa: E402
from abbychess.comite import cartao as ct  # noqa: E402

TOLERANCIA_DO_LOGIT = 1e-4
MARGEM_DE_EMPATE = 1e-4
AUMENTOS_DECLARADOS = {
    "core": {"sem_aumento": "1/9", "rotacao_graus": 15, "deslocamento_px": 3,
             "escala": [0.8, 1.2], "ruido_sigma": 15, "brilho": 30, "morfologia": "2x2",
             "espelho": False, "giro_de_90": False,
             "diferencas_do_core": "rotação, deslocamento e escala numa transformação só; "
                                   "float, sem arredondar a uint8 entre os passos"},
    "nenhum": {}}


def aumento_declarado(aumento) -> dict:
    """O aumento como o cartão o declara: o nome com as faixas do core, ou o dicionário da
    configuração sobre a sua base (`treinar.parametros_do_aumento`)."""
    if isinstance(aumento, str):
        return {"nome": aumento, **AUMENTOS_DECLARADOS.get(aumento, {})}
    parametros = treinar.parametros_do_aumento(aumento)
    return {"nome": aumento.get("base", "core"), **{k: (list(v) if isinstance(v, tuple) else v)
                                                    for k, v in parametros.items()},
            "espelho": False, "giro_de_90": False}


def commit_do_repositorio() -> Optional[str]:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=RAIZ, capture_output=True,
                              text=True, check=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def carregar_modelo(pasta_do_treino: Path) -> tuple:
    melhor = torch.load(pasta_do_treino / "melhor.pt", map_location="cpu", weights_only=False)
    modelo = redes.criar(melhor["config"]["arquitetura"], melhor["num_classes"])
    modelo.load_state_dict(melhor["modelo"])
    return modelo.eval(), melhor


def nome_da_saida(modelo: torch.nn.Module) -> str:
    return "imersao" if isinstance(modelo, redes.ImersaoArcFace) else "logits"


def exportar_onnx(modelo: torch.nn.Module, destino: Path) -> None:
    """Exporta `redes.para_onnx(modelo)`: os logits, ou a imersão no V5."""
    exemplo = torch.zeros(2, 1, 32, 32)
    lote = torch.export.Dim("lote", min=1, max=65536)
    programa = torch.onnx.export(redes.para_onnx(modelo).eval(), (exemplo,), dynamo=True, opset_version=18,
                                 input_names=["entrada"], output_names=[nome_da_saida(modelo)],
                                 dynamic_shapes=({0: lote},), optimize=True)
    temporario = destino.with_suffix(".onnx.tmp")
    programa.save(str(temporario))
    os.replace(temporario, destino)


def sessao(onnx: Path, threads: int = 1):
    import onnxruntime as ort

    opcoes = ort.SessionOptions()
    opcoes.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    opcoes.intra_op_num_threads = threads
    opcoes.inter_op_num_threads = 1
    return ort.InferenceSession(str(onnx), opcoes, providers=["CPUExecutionProvider"])


def paridade(modelo: torch.nn.Module, onnx: Path, entradas: np.ndarray) -> dict:
    """CA-KT4.1 em `entradas` (`float32`, N×1×32×32)."""
    s = sessao(onnx, threads=4)
    modelo = redes.para_onnx(modelo).eval()
    with torch.no_grad():
        do_torch = np.concatenate([modelo(torch.from_numpy(entradas[i:i + 2048])).numpy()
                                   for i in range(0, len(entradas), 2048)])
    do_onnx = np.concatenate([s.run(None, {"entrada": entradas[i:i + 2048]})[0]
                              for i in range(0, len(entradas), 2048)])
    diferenca = float(np.abs(do_torch - do_onnx).max()) if len(entradas) else 0.0
    ordenado = np.sort(do_torch, axis=1)
    margem = ordenado[:, -1] - ordenado[:, -2]
    decide = margem >= MARGEM_DE_EMPATE
    trocas = np.flatnonzero(decide & (do_torch.argmax(1) != do_onnx.argmax(1)))
    return {"n": int(len(entradas)), "logit_max_diferenca": diferenca,
            "top1_trocadas_com_margem": int(len(trocas)), "empates": int((~decide).sum()),
            "ok": bool(diferenca <= TOLERANCIA_DO_LOGIT and len(trocas) == 0)}


def custo(modelo: torch.nn.Module, onnx: Path, amostra: np.ndarray, repeticoes: int = 5) -> dict:
    """Latência mediana no ONNX Runtime CPU e os bytes privados que a sessão acrescenta."""
    processo = psutil.Process()

    def privados() -> int:
        info = processo.memory_info()
        return int(getattr(info, "private", info.rss))

    pagina = np.resize(amostra, (2500, 1, 32, 32)).astype(np.float32)
    resultado: Dict[str, object] = {"mmacs_por_glifo": round(redes.mmacs_por_glifo(modelo), 3)}
    antes = privados()
    for threads in (1, 4):
        s = sessao(onnx, threads)
        for nome, lote, passo in (("lote_256", pagina[:256], 256), ("pagina_2500", pagina, 2500),
                                  ("pagina_2500_em_lotes_de_256", pagina, 256)):
            s.run(None, {"entrada": lote[:passo]})
            tempos = []
            for _ in range(repeticoes):
                t0 = time.perf_counter()
                for i in range(0, len(lote), passo):
                    s.run(None, {"entrada": lote[i:i + passo]})
                tempos.append(time.perf_counter() - t0)
            resultado[f"{nome}_{threads}t_s"] = round(float(np.median(tempos)), 4)
        resultado[f"bytes_privados_da_sessao_{threads}t"] = privados() - antes
        del s
    return resultado


def montar_cartao(votante: str, versao: str, onnx: Path, treino: dict, pacote: dict,
                  melhor: dict, par: dict, gasto: dict,
                  melhor_modelo: Optional[torch.nn.Module] = None) -> dict:
    pastas = pacote["pastas"]
    contagem = np.asarray(treino["contagem_treino"], dtype=np.float64)
    m = treino["melhor"]["metricas"]
    nome = lambda i: pastas[int(i)]  # noqa: E731
    return {
        "versao_do_cartao": ct.VERSAO_DO_CARTAO, "votante": votante, "versao": versao,
        "onnx_sha256": ct.sha256_do_arquivo(onnx), "classes_sha256": pacote["classes_sha256"],
        "idx_to_char": pacote["idx_to_char"], "num_classes": pacote["num_classes"],
        "pastas": pastas,
        "classes_vistas": [pastas[i] for i in np.flatnonzero(contagem > 0)],
        "receita": treino["config"]["receita"],
        "entrada": {"forma": [None, 1, 32, 32], "tipo": "float32", "escala": "pixel / 255"},
        "saida": nome_da_saida(melhor_modelo) if melhor_modelo is not None else "logits",
        "aumento": aumento_declarado(treino["config"]["aumento"]),
        "prior_de_treino": (contagem / contagem.sum()).round(8).tolist(),
        "ajuste_de_prior": None, "temperatura": None, "ece_adaptativo": None,
        "sha256_do_manifesto": pacote["sha256_do_manifesto"],
        "sha256_da_particao": pacote["sha256_da_particao"],
        "commit": commit_do_repositorio(), "config": treino["config"],
        "semente": treino["config"]["semente"], "epoca": melhor["epoca"],
        "duracao_s": treino["segundos"], "gpu": treino["gpu"], "torch": treino["torch"],
        "validacao_interna": {
            "n": m["n"], "acerto": m["acerto"], "macro_f1": m["macro_f1"],
            "macro_revocacao": m["macro_revocacao"],
            "macro_revocacao_raras": m["macro_revocacao_raras"],
            "revocacao": {nome(i): r for i, r in m["revocacao"].items()},
            "confusoes": [[nome(a), nome(b), n] for a, b, n in m["confusoes"]]},
        "selecao": None, "paridade": par, "custo": gasto,
        "exportado_em": datetime.datetime.now().isoformat(timespec="seconds")}


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--treino", type=Path, required=True)
    analisador.add_argument("--versao", required=True)
    analisador.add_argument("--destino", type=Path, default=None)
    analisador.add_argument("--pacote", type=Path, default=None)
    analisador.add_argument("--paridade", type=int, default=10_000)
    args = analisador.parse_args(argv)
    modelo, melhor = carregar_modelo(args.treino)
    treino = json.loads((args.treino / "treino.json").read_text(encoding="utf-8"))
    votante = treino["votante"]
    pasta_do_pacote = args.pacote or treinar.pasta_base() / "dados" / treino["pacote"]["sha256_do_manifesto"]
    pacote = treinar.carregar_pacote(pasta_do_pacote)
    if pacote["sha256_da_particao"] != treino["pacote"]["sha256_da_particao"]:
        print("o pacote não é o do treino (sha256 da partição difere)", file=sys.stderr)
        return 1
    destino = args.destino or RAIZ / "models" / "comite" / args.versao
    destino.mkdir(parents=True, exist_ok=True)
    onnx = destino / f"{votante}.onnx"
    exportar_onnx(modelo, onnx)
    validacao = np.flatnonzero(pacote["parte"] == 1)
    escolhidos = np.random.default_rng(0).permutation(validacao)[:args.paridade]
    receita = pacote[treino["config"]["receita"]]
    entradas = (receita[np.sort(escolhidos)].astype(np.float32) / 255.0)[:, None, :, :]
    par = paridade(modelo, onnx, entradas)
    print(json.dumps({"paridade": par}, ensure_ascii=False))
    if not par["ok"]:
        onnx.unlink(missing_ok=True)
        print("sem paridade: o ONNX não foi gravado", file=sys.stderr)
        return 1
    gasto = custo(modelo, onnx, entradas[:2500])
    cartao = montar_cartao(votante, args.versao, onnx, treino, pacote, melhor, par, gasto, modelo)
    onnx.with_suffix(".json").write_text(json.dumps(cartao, ensure_ascii=False, indent=1) + "\n",
                                         encoding="utf-8", newline="\n")
    ct.ler_cartao(onnx)
    print(json.dumps({"custo": gasto, "onnx": str(onnx)}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
