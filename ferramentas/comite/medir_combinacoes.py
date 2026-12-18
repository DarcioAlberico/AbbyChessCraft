"""KG-3, passo 1, fora do app: a CRNN de linha acha a combinação certa de um token disputado?

Roda no `.venv-treino` (precisa do `onnxruntime`). Usa as linhas de validação interna, que a CRNN
não viu, com a verdade corrigida (`linhas/correcoes_validacao.json`). Não há ainda saída do
comitê de glifo nessas linhas, então a disputa é **simulada**:

- **confusões:** cada glifo de um token que tem par confundível (`l`/`1`/`I`, `d`/`cl`/`a`,
  `rn`/`m`, `e`/`c`...) vira disputado com chance `--chance`, até 6 por token. O votante dá
  `p` à classe certa e `1 - p` ao par, com `p` sorteado entre 0,2 e 0,8, de modo que a escolha
  só pelo glifo acerta perto de metade das vezes;
- **pior caso:** em cada linha, um token de 6 ou mais caracteres com 6 glifos disputados contra
  uma letra qualquer (64 combinações). Mede o tempo por token (CA-KG3.2: abaixo de 2 ms).

Grava só números em `docs/medidas/AAAA-MM-DD-comite-kc8-combinacoes.json`.
"""

from __future__ import annotations

import argparse
import datetime
import json
import string
import sys
import time
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(RAIZ))

import exportar_linha as el  # noqa: E402
import linhas as ln  # noqa: E402
from abbychess.comite import combinacoes as cb  # noqa: E402
from abbychess.comite import ctc  # noqa: E402

CONFUSOES = {
    "l": "1I", "1": "lI", "I": "l1", "i": "l", "d": ["cl", "a"], "m": ["rn"], "e": "c", "c": "e",
    "n": "uh", "u": "n", "h": "bn", "b": "h", "o": "0a", "0": "oO", "O": "0", "a": "o", "5": "S",
    "S": "5", "8": "B", "B": "8", "t": "f", "f": "t", "r": "t", ",": ".", ".": ",", "g": "q",
}
MAXIMO_DISPUTADOS = 6


def tokens(texto: str):
    """(inicio, fim) de cada palavra (separada por espaço)."""
    inicio = None
    for i, c in enumerate(texto + " "):
        if c != " " and inicio is None:
            inicio = i
        elif c == " " and inicio is not None:
            yield inicio, i
            inicio = None


def disputar(palavra: str, sorteio: np.random.Generator, chance: float):
    """Os glifos da palavra com as alternativas; None se nenhum ficou disputado."""
    glifos, disputados = [], 0
    for c in palavra:
        pares = CONFUSOES.get(c)
        if pares and disputados < MAXIMO_DISPUTADOS and sorteio.random() < chance:
            p = float(sorteio.uniform(0.2, 0.8))
            glifos.append([(c, p), (pares[int(sorteio.integers(len(pares)))], 1.0 - p)])
            disputados += 1
        else:
            glifos.append([(c, 1.0)])
    return (glifos, disputados) if disputados else (None, 0)


def pior_caso(palavra: str, sorteio: np.random.Generator):
    posicoes = set(sorteio.choice(len(palavra), MAXIMO_DISPUTADOS, replace=False).tolist())
    letras = string.ascii_lowercase
    return [[(c, 0.5), (letras[int(sorteio.integers(26))], 0.5)] if i in posicoes else [(c, 1.0)]
            for i, c in enumerate(palavra)]


def medir_linha(logp, alfabeto, verdade, sorteio, chance, casos, tempos_pior):
    if any(c not in alfabeto for c in verdade):
        return
    linha = cb.Linha(logp, alfabeto, verdade)
    longas = []
    for inicio, fim in tokens(verdade):
        palavra = verdade[inicio:fim]
        if len(palavra) >= MAXIMO_DISPUTADOS:
            longas.append((inicio, fim))
        glifos, disputados = disputar(palavra, sorteio, chance)
        if glifos is None:
            continue
        sugestao = cb.sugerir(linha, inicio, fim, glifos)
        so_glifo = "".join(cb.enumerar(glifos, 1)[0][0])
        casos.append({"disputados": disputados, "certa": bool(sugestao and sugestao.texto == palavra),
                      "glifo_certo": so_glifo == palavra, "folga": sugestao.folga if sugestao else None})
    if longas:
        inicio, fim = longas[int(sorteio.integers(len(longas)))]
        glifos = pior_caso(verdade[inicio:fim], sorteio)
        t0 = time.perf_counter()
        cb.sugerir(linha, inicio, fim, glifos)
        tempos_pior.append(1000 * (time.perf_counter() - t0))


def resumir(casos, tempos_pior, tempos_linha):
    def taxa(sel, chave):
        return {"n": len(sel), "certas": sum(c[chave] for c in sel)}

    por_numero = {str(k): {"crnn": taxa([c for c in casos if c["disputados"] == k], "certa"),
                           "so_glifo": taxa([c for c in casos if c["disputados"] == k], "glifo_certo")}
                  for k in sorted({c["disputados"] for c in casos})}
    folgas_certas = [c["folga"] for c in casos if c["certa"] and c["folga"] is not None]
    folgas_erradas = [c["folga"] for c in casos if not c["certa"] and c["folga"] is not None]
    return {
        "tokens_disputados": len(casos),
        "crnn": taxa(casos, "certa"),
        "so_glifo": taxa(casos, "glifo_certo"),
        "por_numero_de_glifos_disputados": por_numero,
        "folga_mediana_quando_certa": round(float(np.median(folgas_certas)), 2) if folgas_certas else None,
        "folgas_quando_errada": [round(f, 2) for f in sorted(folgas_erradas)],
        "pior_caso_ms_por_token": {"n": len(tempos_pior),
                                   "mediana": round(float(np.median(tempos_pior)), 3),
                                   "p95": round(float(np.quantile(tempos_pior, 0.95)), 3),
                                   "maximo": round(float(np.max(tempos_pior)), 3)},
        "alfa_e_beta_ms_por_linha": {"mediana": round(float(np.median(tempos_linha)), 3),
                                     "p95": round(float(np.quantile(tempos_linha, 0.95)), 3)},
    }


def main(argv=None) -> int:
    base = ln.pasta_base()
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--modelo", type=Path, default=base / "modelos" / "kc8-previa-leve")
    analisador.add_argument("--reais", type=Path, default=base / "linhas" / "reais")
    analisador.add_argument("--correcoes", type=Path, default=base / "linhas" / "correcoes_validacao.json")
    analisador.add_argument("--chance", type=float, default=0.5)
    analisador.add_argument("--semente", type=int, default=0)
    analisador.add_argument("--saida", type=Path,
                            default=RAIZ / "docs" / "medidas" / f"{datetime.date.today()}-comite-kc8-combinacoes.json")
    args = analisador.parse_args(argv)
    cartao = json.loads((args.modelo / "linha_crnn.json").read_text(encoding="utf-8"))
    alfabeto = cartao["alfabeto"]
    sessao = el.sessao(args.modelo / "linha_crnn.onnx", 1)
    reais = ln.ler_conjunto(args.reais)
    correcoes = json.loads(args.correcoes.read_text(encoding="utf-8"))["correcoes"] if args.correcoes.is_file() else {}
    sorteio = np.random.default_rng(args.semente)
    casos, tempos_pior, tempos_linha = [], [], []
    for i, r in enumerate(reais["linhas"]):
        if r["parte"] != "validacao":
            continue
        verdade = correcoes.get(r["nome"], {}).get("corrigida", r["texto"])
        logp = sessao.run(None, {"entrada": el.entrada_da_linha(ln.imagem_do_conjunto(reais, i))})[0][0]
        t0 = time.perf_counter()
        if all(c in alfabeto for c in verdade):
            cb.Linha(logp, alfabeto, verdade)
            tempos_linha.append(1000 * (time.perf_counter() - t0))
        medir_linha(logp, alfabeto, verdade, sorteio, args.chance, casos, tempos_pior)
    resumo = {"data": str(datetime.date.today()), "modelo": cartao["versao"] + "-leve",
              "onnx_sha256": cartao["onnx_sha256"][:16], "linhas": "validação interna (páginas 11, 122, 606)",
              "verdade": "corrigida", "disputa": "simulada", "chance": args.chance, "semente": args.semente,
              **resumir(casos, tempos_pior, tempos_linha)}
    args.saida.write_text(json.dumps(resumo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in resumo.items() if k != "folgas_quando_errada"}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
