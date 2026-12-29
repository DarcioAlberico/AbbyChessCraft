r"""KD-3, primeira passada (SPEC-ocr-comite): os suspeitos de rótulo errado e a amostra da grade.

    python ferramentas\comite\suspeitos.py [--pacote PASTA] [--dobras PASTA] [--inventario PASTA]
        [--suspeitos 300] [--sem-suspeita 200]

Lê a probabilidade fora da dobra (`dobras.py`) e decide, recorte a recorte, como a
aprendizagem confiante (Northcutt et al., 2021):

- **o limiar da classe** é a média da probabilidade da própria classe nos recortes que a pasta
  diz serem dela;
- **suspeito** é o recorte cuja probabilidade da própria classe fica abaixo do limiar dela e
  que tem **outra classe acima do limiar daquela e mais provável que a própria**. A candidata
  é a mais provável dessas; a margem, a probabilidade dela menos a da própria, é sempre
  positiva. Sem a segunda condição, a classe que o modelo nunca acerta (limiar perto de zero,
  como a `|` na primeira rodada) passava por candidata de quase todo recorte;
- o recorte cuja classe não teve exemplo no treino da dobra (`sem_modelo.npy`) não é julgado.

**A amostra da grade** (Dec-K8 a): 300 suspeitos e 200 sem suspeita de alta confiança (a
própria classe é a mais provável e passa de 0,9), cada metade sorteada de forma sistemática
na ordem (origem do rótulo, classe), o que a estratifica pelas duas na proporção. As 500
saem **embaralhadas e às cegas**: a grade não mostra quem é suspeito, para que a conferência
não se incline para o que o modelo acha.

**A origem do rótulo** é a do inventário quando o nome a diz; senão, o padrão do nome
(`coleta` quando o nome traz página e confiança, que é o recorte colhido pelo modelo antigo;
`uuid` quando não diz nada).

Sai na pasta das dobras: `suspeitos.jsonl` (todos, da maior margem para a menor),
`amostra.jsonl` (as 500, na ordem da grade) e `suspeitos.json` (o resumo). Os caminhos são
os de `training_data`, que só têm a classe e um nome sem texto de livro; ficam fora do git.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

SUSPEITOS = 300
SEM_SUSPEITA = 200
ALTA_CONFIANCA = 0.9
SEMENTE = 0
TOPO = 3


def pasta_base() -> Path:
    import os

    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "AbbyChessCraft" / "comite"


def limiares(fora: np.ndarray, rotulos: np.ndarray, julgados: np.ndarray) -> np.ndarray:
    """A média da probabilidade da própria classe, por classe (NaN na classe sem recorte julgado)."""
    num_classes = fora.shape[1]
    proprias = fora[np.arange(len(rotulos)), rotulos].astype(np.float64)
    soma = np.bincount(rotulos[julgados], weights=proprias[julgados], minlength=num_classes)
    n = np.bincount(rotulos[julgados], minlength=num_classes)
    return np.divide(soma, n, out=np.full(num_classes, np.nan), where=n > 0)


def julgar(fora: np.ndarray, rotulos: np.ndarray, sem_modelo: np.ndarray) -> Dict[str, np.ndarray]:
    """Para cada recorte: suspeito, a classe candidata e a margem; e os limiares."""
    fora = fora.astype(np.float32)
    rotulos = np.asarray(rotulos, dtype=np.int64)
    julgados = ~np.asarray(sem_modelo, dtype=bool)
    t = limiares(fora, rotulos, julgados)
    linhas = np.arange(len(rotulos))
    propria = fora[linhas, rotulos]
    acima = (fora >= np.nan_to_num(t, nan=np.inf)[None, :]) & (fora > propria[:, None])
    acima[linhas, rotulos] = False
    outras = np.where(acima, fora, -1.0)
    candidata = outras.argmax(1)
    tem_outra = outras[linhas, candidata] >= 0
    suspeito = julgados & tem_outra & (propria < t[rotulos])
    margem = np.where(suspeito, fora[linhas, candidata] - propria, np.nan)
    confiante = julgados & ~suspeito & (fora.argmax(1) == rotulos) & (propria >= ALTA_CONFIANCA)
    return {"limiares": t, "propria": propria, "suspeito": suspeito, "candidata": candidata,
            "margem": margem, "confiante": confiante}


def origem_do_rotulo(registro: Optional[dict]) -> str:
    if registro is None:
        return "desconhecida"
    if registro.get("origem_do_rotulo"):
        return str(registro["origem_do_rotulo"])
    if registro.get("confianca") is not None:
        return "coleta"
    return str(registro.get("padrao_do_nome") or "desconhecida")


def sistematica(indices: Sequence[int], chave, n: int, semente: int) -> List[int]:
    """`n` de `indices` a passo fixo na ordem de `chave`, com início sorteado: estratifica pela
    chave na proporção de cada estrato."""
    ordem = sorted(indices, key=chave)
    if n >= len(ordem):
        return list(ordem)
    passo = len(ordem) / n
    inicio = random.Random(semente).random() * passo
    return [ordem[int(inicio + k * passo)] for k in range(n)]


def _topo(probs: np.ndarray, pastas: Sequence[str], idx_to_char: dict) -> List[list]:
    melhores = np.argsort(-probs)[:TOPO]
    return [[pastas[c], idx_to_char[str(int(c))], round(float(probs[c]), 4)] for c in melhores]


def montar(pacote: dict, caminhos: Sequence[str], fora: np.ndarray, sem_modelo: np.ndarray,
           dobra: np.ndarray, registros: Dict[str, dict], n_suspeitos: int = SUSPEITOS,
           n_sem_suspeita: int = SEM_SUSPEITA, semente: int = SEMENTE) -> dict:
    """Os suspeitos (todos), a amostra da grade e o resumo."""
    rotulos = np.asarray(pacote["rotulos"], dtype=np.int64)
    pastas, idx_to_char = pacote["pastas"], pacote["idx_to_char"]
    juizo = julgar(fora, rotulos, sem_modelo)
    copias = Counter(r["copia_de"] for r in registros.values() if r.get("copia_de"))
    origem = [origem_do_rotulo(registros.get(c)) for c in caminhos]

    def item(i: int, tipo: str) -> dict:
        return {"caminho": caminhos[i], "classe": pastas[rotulos[i]],
                "caractere": idx_to_char[str(int(rotulos[i]))], "tipo": tipo,
                "propria": round(float(juizo["propria"][i]), 4),
                "candidata": pastas[juizo["candidata"][i]] if tipo == "suspeito" else None,
                "margem": (round(float(juizo["margem"][i]), 4) if tipo == "suspeito" else None),
                "topo": _topo(fora[i].astype(np.float32), pastas, idx_to_char),
                "dobra": int(dobra[i]), "origem": origem[i], "copias": copias[caminhos[i]]}

    i_susp = np.flatnonzero(juizo["suspeito"])
    i_susp = i_susp[np.argsort(-juizo["margem"][i_susp], kind="stable")]
    suspeitos = [item(int(i), "suspeito") for i in i_susp]
    chave = lambda i: (origem[i], int(rotulos[i]), caminhos[i])  # noqa: E731
    amostra = ([item(i, "suspeito") for i in sistematica(i_susp.tolist(), chave, n_suspeitos, semente)]
               + [item(i, "sem_suspeita") for i in sistematica(
                   np.flatnonzero(juizo["confiante"]).tolist(), chave, n_sem_suspeita, semente + 1)])
    random.Random(semente + 2).shuffle(amostra)
    return {"suspeitos": suspeitos, "amostra": amostra,
            "resumo": resumir(juizo, rotulos, pastas, origem, sem_modelo, amostra)}


def resumir(juizo: dict, rotulos: np.ndarray, pastas: Sequence[str], origem: Sequence[str],
            sem_modelo: np.ndarray, amostra: Sequence[dict]) -> dict:
    por_origem: Dict[str, Counter] = defaultdict(Counter)
    for o, s, c in zip(origem, juizo["suspeito"], juizo["confiante"]):
        por_origem[o]["recortes"] += 1
        por_origem[o]["suspeitos"] += int(s)
        por_origem[o]["confiantes"] += int(c)
    por_classe = Counter(pastas[r] for r in rotulos[juizo["suspeito"]])
    return {"recortes": int(len(rotulos)), "sem_modelo": int(np.sum(sem_modelo)),
            "suspeitos": int(juizo["suspeito"].sum()),
            "confiantes_sem_suspeita": int(juizo["confiante"].sum()),
            "por_origem": {o: dict(c) for o, c in sorted(por_origem.items())},
            "classes_com_mais_suspeitos": por_classe.most_common(30),
            "limiares": {pastas[c]: (None if np.isnan(t) else round(float(t), 4))
                         for c, t in enumerate(juizo["limiares"])},
            "amostra": dict(Counter(a["tipo"] for a in amostra))}


def gravar_jsonl(destino: Path, itens: Sequence[dict]) -> None:
    destino.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in itens),
                       encoding="utf-8", newline="\n")


def ler_registros(inventario: Path) -> Dict[str, dict]:
    registros = {}
    with open(inventario / "manifesto.jsonl", encoding="utf-8") as f:
        for linha in f:
            if linha.strip():
                r = json.loads(linha)
                registros[r["caminho"]] = r
    return registros


def main(argv=None) -> int:
    import treinar as tr

    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--pacote", type=Path, default=None)
    analisador.add_argument("--dobras", type=Path, default=None)
    analisador.add_argument("--inventario", type=Path, default=None)
    analisador.add_argument("--suspeitos", type=int, default=SUSPEITOS)
    analisador.add_argument("--sem-suspeita", type=int, default=SEM_SUSPEITA)
    args = analisador.parse_args(argv)
    pasta_do_pacote = args.pacote or tr.pacote_mais_novo()
    pacote = tr.carregar_pacote(pasta_do_pacote)
    dobras = args.dobras or pasta_base() / "kc4" / pacote["sha256_da_particao"]
    caminhos = (pasta_do_pacote / "caminhos.txt").read_text(encoding="utf-8").splitlines()
    feito = montar(pacote, caminhos, np.load(dobras / "fora.npy"), np.load(dobras / "sem_modelo.npy"),
                   np.load(dobras / "dobra.npy"),
                   ler_registros(args.inventario or pasta_base() / "inventario"),
                   args.suspeitos, args.sem_suspeita)
    gravar_jsonl(dobras / "suspeitos.jsonl", feito["suspeitos"])
    gravar_jsonl(dobras / "amostra.jsonl", feito["amostra"])
    (dobras / "suspeitos.json").write_text(json.dumps(feito["resumo"], ensure_ascii=False, indent=1)
                                           + "\n", encoding="utf-8", newline="\n")
    r = feito["resumo"]
    print(f"{r['suspeitos']} suspeitos em {r['recortes']} ({r['sem_modelo']} sem modelo); "
          f"amostra {r['amostra']}; {dobras}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
