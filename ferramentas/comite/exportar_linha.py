r"""KL-1 e KT-4 (SPEC-ocr-comite): a CRNN de linha vira ONNX, com paridade e cartão.

    <venv-treino>\Scripts\python.exe ferramentas\comite\exportar_linha.py --treino PASTA --versao NOME
        [--destino PASTA]

- **Exporta** o `melhor.pt` com `torch.onnx.export(..., dynamo=True, opset_version=18)`, o lote
  e a **largura dinâmicos** (múltipla de 4), sem estado inicial explícito do LSTM. Entrada
  `float32` (N, 1, 48, L) com a tinta alta (`1 − pixel/255`); saída, as log-probabilidades
  (N, L/4, classes). A decodificação (`abbychess.comite.ctc`) fica fora, em `numpy`.
- **Paridade** nas linhas reais de validação, de larguras diferentes: log-probabilidade a até
  1e-4 do torch e o mesmo texto guloso. Sem paridade, não grava.
- **A leitura da validação** pelo ONNX (1 thread, uma linha por vez, como o app): o texto
  guloso, os 3 melhores do feixe e o tempo por linha, em `<treino>/lidas_validacao.json` (fora
  do git), para o `medir_linhas.py` comparar com o Tesseract no ambiente do app.
- **O cartão** (`linha_crnn.json`): alfabeto, os `sha256` do ONNX e das classes de glifo, a
  configuração, o treino e o CER de validação.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
from pathlib import Path

import numpy as np
import torch

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(RAIZ))

import linhas as ln  # noqa: E402
import treinar_linhas as tl  # noqa: E402
from abbychess.comite import cartao as ct  # noqa: E402
from abbychess.comite import ctc  # noqa: E402

TOLERANCIA = 1e-4


def carregar(pasta: Path) -> tuple:
    melhor = torch.load(pasta / "melhor.pt", map_location="cpu", weights_only=False)
    modelo = tl.Crnn(len(melhor["alfabeto"]) + 1, melhor["larguras"], normalizada=melhor.get("normalizada", False))
    modelo.load_state_dict(melhor["modelo"])
    return modelo.eval(), melhor


def exportar(modelo: torch.nn.Module, destino: Path) -> None:
    exemplo = torch.zeros(3, 1, ln.ALTURA, 4 * 37)  # tamanhos primos: o traçado não confunde as dimensões
    lote = torch.export.Dim("lote", min=1, max=1024)
    quartos = torch.export.Dim("quartos", min=4, max=1024)
    programa = torch.onnx.export(modelo, (exemplo,), dynamo=True, opset_version=18,
                                 input_names=["entrada"], output_names=["logp"],
                                 dynamic_shapes=({0: lote, 3: 4 * quartos},), optimize=True)
    temporario = destino.with_suffix(".onnx.tmp")
    programa.save(str(temporario))
    os.replace(temporario, destino)


def entrada_da_linha(imagem: np.ndarray) -> np.ndarray:
    """A linha (`uint8`, altura 48) como o ONNX a quer: tinta alta, largura múltipla de 4."""
    largura = imagem.shape[1] + (-imagem.shape[1]) % tl.PASSO
    x = np.zeros((1, 1, ln.ALTURA, largura), dtype=np.float32)
    x[0, 0, :, :imagem.shape[1]] = 1.0 - imagem.astype(np.float32) / 255.0
    return x


def sessao(onnx: Path, threads: int = 1):
    import onnxruntime as ort  # noqa: PLC0415

    opcoes = ort.SessionOptions()
    opcoes.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    opcoes.intra_op_num_threads = threads
    opcoes.log_severity_level = 3  # o aviso da forma de saída do traçado (37 quadros) não importa
    return ort.InferenceSession(str(onnx), opcoes, providers=["CPUExecutionProvider"])


def paridade(modelo, onnx: Path, imagens, alfabeto: str) -> dict:
    s = sessao(onnx, 4)
    pior, trocas = 0.0, 0
    for imagem in imagens:
        x = entrada_da_linha(imagem)
        with torch.no_grad():
            do_torch = modelo(torch.from_numpy(x)).numpy()[0]
        do_onnx = s.run(None, {"entrada": x})[0][0]
        pior = max(pior, float(np.abs(do_torch - do_onnx).max()))
        trocas += ctc.gulosa(do_torch, alfabeto)[0] != ctc.gulosa(do_onnx, alfabeto)[0]
    return {"n": len(imagens), "logp_max_diferenca": pior, "textos_diferentes": int(trocas),
            "ok": bool(pior <= TOLERANCIA and trocas == 0)}


def ler_validacao(onnx: Path, reais: dict, indices, alfabeto: str) -> dict:
    import time  # noqa: PLC0415

    s = sessao(onnx, 1)
    lidas, tempos = [], []
    for i in indices:
        x = entrada_da_linha(ln.imagem_do_conjunto(reais, i))
        t0 = time.perf_counter()
        logp = s.run(None, {"entrada": x})[0][0]
        tempos.append(time.perf_counter() - t0)
        r = reais["linhas"][i]
        lidas.append({"nome": r["nome"], "pagina": r["pagina"], "verdade": r["texto"],
                      "gulosa": ctc.gulosa(logp, alfabeto)[0],
                      "feixe": [[t, round(v, 4)] for t, v in ctc.feixe(logp, alfabeto, largura=8, n=3)]})
    return {"linhas": lidas, "ms_por_linha_mediana": round(1000 * float(np.median(tempos)), 2),
            "ms_por_linha_p95": round(1000 * float(np.quantile(tempos, 0.95)), 2),
            "largura_mediana": int(np.median([reais["largura"][i] for i in indices]))}


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--treino", type=Path, default=ln.pasta_base() / "treinos" / "linha_crnn")
    analisador.add_argument("--versao", required=True)
    analisador.add_argument("--destino", type=Path, default=None)
    analisador.add_argument("--reais", type=Path, default=ln.pasta_base() / "linhas" / "reais")
    args = analisador.parse_args(argv)
    modelo, melhor = carregar(args.treino)
    treino = json.loads((args.treino / "treino.json").read_text(encoding="utf-8"))
    destino = args.destino or RAIZ / "models" / "comite" / args.versao
    destino.mkdir(parents=True, exist_ok=True)
    onnx = destino / "linha_crnn.onnx"
    exportar(modelo, onnx)
    reais = ln.ler_conjunto(args.reais)
    validacao = [i for i, r in enumerate(reais["linhas"]) if r["parte"] == "validacao"]
    par = paridade(modelo, onnx, [ln.imagem_do_conjunto(reais, i) for i in validacao], melhor["alfabeto"])
    print(json.dumps({"paridade": par}, ensure_ascii=False))
    if not par["ok"]:
        onnx.unlink(missing_ok=True)
        print("sem paridade: o ONNX não foi gravado", file=sys.stderr)
        return 1
    lidas = ler_validacao(onnx, reais, validacao, melhor["alfabeto"])
    (args.treino / "lidas_validacao.json").write_text(json.dumps(lidas, ensure_ascii=False, indent=0) + "\n",
                                                      encoding="utf-8", newline="\n")
    cartao = {"votante": "linha_crnn", "versao": args.versao, "onnx_sha256": ct.sha256_do_arquivo(onnx),
              "alfabeto": melhor["alfabeto"], "branco": 0, "classes_sha256": treino.get("classes_sha256"),
              "entrada": {"forma": [None, 1, ln.ALTURA, "4k"], "tipo": "float32",
                          "escala": "1 - pixel / 255 (tinta alta)", "altura": ln.ALTURA},
              "larguras": melhor["larguras"], "batchnorm": melhor.get("normalizada", False), "epoca": melhor["epoca"],
              "cer_validacao_interna": treino["melhor"]["cer"], "paridade": par,
              "marcador": melhor.get("marcador"), "chance_do_marcador": treino.get("chance_do_marcador"),
              "cer_validacao_sem_marcador": treino["melhor"].get("cer_sem_marcador"),
              "cer_validacao_marcada": treino["melhor"].get("cer_marcada"),
              "ms_por_linha_1_thread": lidas["ms_por_linha_mediana"],
              "treino": {k: treino[k] for k in ("reais_de_treino", "repetir_reais", "sinteticas",
                                                "validacao", "segundos", "gpu", "torch")},
              "exportado_em": datetime.datetime.now().isoformat(timespec="seconds")}
    onnx.with_suffix(".json").write_text(json.dumps(cartao, ensure_ascii=False, indent=1) + "\n",
                                         encoding="utf-8", newline="\n")
    print(json.dumps({"onnx": str(onnx)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
