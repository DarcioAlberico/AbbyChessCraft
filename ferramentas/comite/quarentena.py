r"""KD-3 (SPEC-ocr-comite): o relatório da grade, o derruba e a `quarentena.jsonl`.

    python ferramentas\comite\quarentena.py [--dobras PASTA] [--sem-relatorio]

Lê a amostra (`suspeitos.py`) e as decisões da grade (`grade.py`) e:

1. **mede** (CA-KD3.1), nos suspeitos e na amostra sem suspeita, por origem do rótulo e por
   classe: quantos foram conferidos, quantos estavam errados (trocar ou descartar) e a fração,
   com o IC95 de Wilson;
2. **aplica o derruba**: se menos de 10 % dos suspeitos conferidos estiverem errados **e** a
   amostra sem suspeita tiver menos de 1 % de erro, a grade sai e a quarentena fica só com as
   duplicatas (que o empacotamento já tira). Senão, as trocas e os descartes conferidos entram;
3. **grava** `docs/medidas/comite-quarentena.jsonl` (versionado: caminho, decisão e a classe
   na troca; sem imagem) e o relatório `docs/medidas/AAAA-MM-DD-comite-kd3.json`.

A quarentena vale só no treino (`empacotar.py --quarentena`). A CA-KD3.2 (a quarentena só entra
se o silencioso na Seleção não piorar) espera a Seleção.
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(RAIZ / "ferramentas"))

LIMITE_DOS_SUSPEITOS = 0.10
LIMITE_SEM_SUSPEITA = 0.01
DESTINO = RAIZ / "docs" / "medidas" / "comite-quarentena.jsonl"


def wilson(errados: int, n: int, z: float = 1.959964) -> Tuple[Optional[float], Optional[float]]:
    """O IC95 de Wilson de uma proporção."""
    if n == 0:
        return None, None
    p = errados / n
    centro = (p + z * z / (2 * n)) / (1 + z * z / n)
    meio = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return round(max(0.0, centro - meio), 4), round(min(1.0, centro + meio), 4)


def proporcao(errados: int, n: int) -> dict:
    baixo, alto = wilson(errados, n)
    return {"conferidos": n, "errados": errados,
            "fracao": round(errados / n, 4) if n else None, "ic95": [baixo, alto]}


def errado(decisao: dict) -> bool:
    return decisao["decisao"] != "confirmar"


def medir(amostra: Sequence[dict], decisoes: Dict[str, dict]) -> dict:
    """CA-KD3.1: por tipo, e dentro dele por origem e por classe."""
    contas: Dict[str, Dict[str, Dict[str, List[int]]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(lambda: [0, 0])))
    for item in amostra:
        d = decisoes.get(item["caminho"])
        if d is None:
            continue
        for eixo, chave in (("total", "total"), ("origem", item["origem"]), ("classe", item["classe"])):
            conta = contas[item["tipo"]][eixo][chave]
            conta[0] += int(errado(d))
            conta[1] += 1
    return {tipo: {"total": proporcao(*eixos["total"]["total"]),
                   "por_origem": {k: proporcao(*v) for k, v in sorted(eixos["origem"].items())},
                   "por_classe": {k: proporcao(*v) for k, v in sorted(eixos["classe"].items())}}
            for tipo, eixos in sorted(contas.items())}


def derruba(medida: dict) -> dict:
    """A regra da KD-3 sobre a fração observada."""
    susp = medida.get("suspeito", {}).get("total", {})
    sem = medida.get("sem_suspeita", {}).get("total", {})
    if not susp.get("conferidos") or not sem.get("conferidos"):
        return {"derrubada": None, "motivo": "a grade não foi conferida"}
    derrubada = susp["fracao"] < LIMITE_DOS_SUSPEITOS and sem["fracao"] < LIMITE_SEM_SUSPEITA
    motivo = (f"{susp['fracao']:.1%} dos suspeitos e {sem['fracao']:.1%} dos sem suspeita errados; "
              f"limites {LIMITE_DOS_SUSPEITOS:.0%} e {LIMITE_SEM_SUSPEITA:.0%}")
    return {"derrubada": derrubada, "motivo": motivo}


def linhas_da_quarentena(decisoes: Iterable[dict], derrubada: bool) -> List[dict]:
    if derrubada:
        return []
    linhas = []
    for d in sorted(decisoes, key=lambda d: d["caminho"]):
        if errado(d):
            linhas.append({"caminho": d["caminho"], "decisao": d["decisao"],
                           **({"classe": d["classe"]} if d["decisao"] == "trocar" else {})})
    return linhas


def ler_jsonl(caminho: Path) -> List[dict]:
    if not caminho.is_file():
        return []
    return [json.loads(x) for x in caminho.read_text(encoding="utf-8").splitlines() if x.strip()]


def main(argv=None) -> int:
    from comum import destino_da_medida, estado_do_git
    import treinar as tr

    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--dobras", type=Path, default=None)
    analisador.add_argument("--destino", type=Path, default=DESTINO)
    analisador.add_argument("--sem-relatorio", action="store_true")
    args = analisador.parse_args(argv)
    pacote = tr.carregar_pacote(tr.pacote_mais_novo())
    dobras = args.dobras or tr.pasta_base() / "kc4" / pacote["sha256_da_particao"]
    amostra = ler_jsonl(dobras / "amostra.jsonl")
    decisoes = {d["caminho"]: d for d in ler_jsonl(dobras / "decisoes.jsonl")}
    medida = medir(amostra, decisoes)
    regra = derruba(medida)
    if regra["derrubada"] is None:
        print(f"{len(decisoes)} de {len(amostra)} decididos: {regra['motivo']}", file=sys.stderr)
        return 1
    linhas = linhas_da_quarentena(decisoes.values(), regra["derrubada"])
    args.destino.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in linhas),
                            encoding="utf-8", newline="\n")
    relatorio = {"data": datetime.date.today().isoformat(), **estado_do_git(),
                 "pacote": {c: pacote.get(c) for c in ("sha256_do_manifesto", "sha256_da_particao",
                                                       "classes_sha256")},
                 "decididos": len(decisoes), "amostra": len(amostra), "medida": medida,
                 "derruba": regra, "quarentena": len(linhas),
                 "segundos_na_grade": round(sum(d.get("segundos", 0) for d in decisoes.values()), 1)}
    print(json.dumps({"derruba": regra, "quarentena": len(linhas)}, ensure_ascii=False))
    if not args.sem_relatorio:
        destino = destino_da_medida(relatorio["data"], "comite-kd3")
        destino.write_text(json.dumps(relatorio, ensure_ascii=False, indent=1) + "\n",
                           encoding="utf-8", newline="\n")
        print(destino.relative_to(RAIZ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
