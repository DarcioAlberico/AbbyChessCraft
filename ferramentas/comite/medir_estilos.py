"""KL-1 (SPEC-ocr-comite): a CRNN de linha diante de figurinas de um estilo que ela não viu.

Roda no `.venv-treino` (precisa do `onnxruntime`):

    python ferramentas/comite/medir_estilos.py --modelos PASTA ... [--provas PASTA ...] [--saida ARQUIVO]

As linhas reais de validação são do mesmo livro do treino, e a figurina delas a rede conhece. As
**provas** são sintéticas, com os mesmos textos, fontes e degradação (`sintetico_de_linhas.py
--semente 99`), e só a figurina muda: a da fonte do Windows (`fonte`), a dos recortes de treino
(`estilos_do_treino`) e a dos recortes da validação interna, grupos inteiros que nenhum treino
de linha usou (`estilos_guardados`).

Em cada modelo e prova, só nas linhas com glifo de xadrez, e sem e com o marcador:

- `pecas_certas`: as figurinas lidas certas, pelo alinhamento de menor distância (sem marcador);
- `cer_fora`: o CER do resto da linha, e `cer_fora_sem_espacos`, que tira os espaços dos dois lados;
- `linhas_exatas_fora`: as linhas em que o resto saiu certo;
- `diferenca_do_primeiro`: o `cer_fora` menos o do primeiro modelo, nas mesmas linhas, com IC95 por
  reamostragem de linhas.

É prova de laboratório: a fonte da letra é conhecida da rede. Quem decide é a Seleção.
"""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path
from typing import List, Sequence, Tuple

import numpy as np

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(RAIZ))

import exportar_linha as el  # noqa: E402
import linhas as ln  # noqa: E402
import treinar_linhas as tl  # noqa: E402
from abbychess.comite import ctc  # noqa: E402
from abbychess.comite import marcador as mc  # noqa: E402

PROVAS = ("fonte", "estilos_do_treino", "estilos_guardados")
REAMOSTRAS = 2000


def fora_do_xadrez(texto: str) -> str:
    return "".join(c for c in texto if not mc.de_xadrez(c) and c != mc.MARCADOR)


def alinhar(lido: str, verdade: str) -> List[str]:
    """O que foi lido em cada caractere da verdade ('' se faltou), pelo caminho de menor distância."""
    d = np.zeros((len(lido) + 1, len(verdade) + 1), dtype=np.int32)
    d[:, 0], d[0] = np.arange(len(lido) + 1), np.arange(len(verdade) + 1)
    for i, a in enumerate(lido, 1):
        for j, b in enumerate(verdade, 1):
            d[i, j] = min(d[i - 1, j] + 1, d[i, j - 1] + 1, d[i - 1, j - 1] + (a != b))
    saida, i, j = [""] * len(verdade), len(lido), len(verdade)
    while j:
        if i and d[i, j] == d[i - 1, j - 1] + (lido[i - 1] != verdade[j - 1]):
            i, j = i - 1, j - 1
            saida[j] = lido[i]
        elif i and d[i, j] == d[i - 1, j] + 1:
            i -= 1
        else:
            j -= 1
    return saida


def ic95_da_diferenca(erros: np.ndarray, do_primeiro: np.ndarray, letras: np.ndarray, semente: int = 0) -> List[float]:
    sorteio = np.random.default_rng(semente)
    i = sorteio.integers(0, len(letras), (REAMOSTRAS, len(letras)))
    d = (erros - do_primeiro)[i].sum(axis=1) / np.maximum(1, letras[i].sum(axis=1))
    return [round(float(v), 5) for v in np.percentile(d, [2.5, 97.5])]


def resumir(lidos: Sequence[str], verdade: Sequence[str]) -> Tuple[dict, np.ndarray, np.ndarray]:
    """(os números, os erros e os caracteres fora do xadrez, por linha)."""
    fora = [(fora_do_xadrez(a), fora_do_xadrez(b)) for a, b in zip(lidos, verdade)]
    erros = np.array([tl.distancia(a, b) for a, b in fora])
    letras = np.array([len(b) for _a, b in fora])
    secos = [(a.replace(" ", ""), b.replace(" ", "")) for a, b in fora]
    pares = [(a, b) for lido, certo in zip(lidos, verdade) for a, b in zip(alinhar(lido, certo), certo)
             if b in mc.FIGURINAS]
    return {"linhas": len(fora), "linhas_exatas_fora": int((erros == 0).sum()),
            "cer_fora": round(float(erros.sum() / max(1, letras.sum())), 5),
            "cer_fora_sem_espacos": round(tl.cer(*zip(*secos)), 5),
            "pecas": len(pares), "pecas_certas": sum(a == b for a, b in pares)}, erros, letras


def ler(sessao, alfabeto: str, conjunto: dict, marcar: bool) -> Tuple[List[str], List[str]]:
    """(o lido, a verdade) das linhas com glifo de xadrez e todas as letras no alfabeto."""
    dados = tl.Linhas([conjunto], alfabeto, "treino", chance=1.0 if marcar else 0.0)
    lidos, verdade = [], []
    for item in dados.itens:
        if mc.posicoes_de_xadrez(dados.texto(item)):
            imagem, texto = dados.exemplo(item)
            logp = sessao.run(None, {"entrada": el.entrada_da_linha(imagem)})[0][0]
            lidos.append(ctc.gulosa(logp, alfabeto)[0])
            verdade.append(texto)
    return lidos, verdade


def main(argv=None) -> int:
    base = ln.pasta_base()
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--modelos", type=Path, nargs="+", required=True)
    analisador.add_argument("--provas", type=Path, nargs="*", default=[base / "linhas" / "prova" / p for p in PROVAS])
    analisador.add_argument("--saida", type=Path,
                            default=RAIZ / "docs" / "medidas" / f"{datetime.date.today()}-comite-kc8-estilos.json")
    args = analisador.parse_args(argv)
    provas = {p.name: ln.ler_conjunto(p) for p in args.provas}
    medidas, primeiro = [], {}
    for pasta in args.modelos:
        cartao = json.loads((pasta / "linha_crnn.json").read_text(encoding="utf-8"))
        sessao = el.sessao(pasta / "linha_crnn.onnx", 1)
        for nome, conjunto in provas.items():
            for marcar in (False, True) if mc.MARCADOR in cartao["alfabeto"] else (False,):
                numeros, erros, letras = resumir(*ler(sessao, cartao["alfabeto"], conjunto, marcar))
                if marcar:
                    del numeros["pecas"], numeros["pecas_certas"]
                do_primeiro = primeiro.setdefault(nome, erros)
                if do_primeiro is not erros and len(do_primeiro) == len(erros):
                    numeros["diferenca_do_primeiro_ic95"] = ic95_da_diferenca(erros, do_primeiro, letras)
                medidas.append({"modelo": pasta.name, "onnx_sha256": cartao["onnx_sha256"][:16], "prova": nome,
                                "marcador": marcar, **numeros})
                print(json.dumps(medidas[-1], ensure_ascii=False), flush=True)
    resumo = {"data": str(datetime.date.today()), "item": "KL-1, glifos do treino colados no sintético",
              "provas": {n: c.get("colagem", {"parte": "fonte do Windows"}) for n, c in provas.items()},
              "medidas": medidas}
    args.saida.write_text(json.dumps(resumo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
