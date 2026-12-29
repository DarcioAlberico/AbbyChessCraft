r"""A régua dos lances (plano python-chess + Stockfish, etapa 1; PP7 da página perfeita).

    python ferramentas\medir_lances.py --paginas <projeto>\paginas --pgn <livro>.pgn
    python ferramentas\medir_lances.py --paginas <projeto>\paginas --pgn X --cruas <pasta de lidas>

Lê as páginas gravadas (só os JSON: não abre o projeto nem grava nele), alinha os lances com o PGN
do livro (`verdade_do_pgn`) e diz, da **leitura** e da **posição**:

- **cobertura:** a fração dos lances do livro com posição conhecida, a do programa de hoje e a
  com volta às variantes, a simples (`lances_com_volta`) e a busca (`busca_de_lances`);
- nos lances **certos** com posição: a fração marcada ilegal (**alarme**) e a fração legal na
  posição errada (**posição errada**, que é silenciosa);
- nos **errados:** os que nem forma de lance têm, os marcados ilegais, os que passam como legais
  e os sem posição; e quantas sugestões acertam o lance do PGN.

`--cruas` mede também a leitura de antes das correções (`p<pid>.json` com a chave `pagina`). As
partidas pares são o **ajuste** e as ímpares a **validação**: a etapa 2 só olha o ajuste até o fim.
O **portão** da etapa 2 é sobre a validação: alarme da busca até `METAS`, e menos posição errada que
a volta simples. O JSON não leva texto de livro. Quatro processos; pouco mais de um minuto por
leitura de 900 páginas.
"""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "ferramentas"))

from comum import destino_da_medida, estado_do_git  # noqa: E402

import lances_com_volta as lv  # noqa: E402
import verdade_do_pgn as vp  # noqa: E402
from abbychess import busca_de_lances as lb  # noqa: E402
from abbychess import decodificador_de_lances as dl  # noqa: E402

PROCESSOS = 4
#: Em quantas partes a busca divide o livro: mais que os processos, que as partes são desiguais.
PARTES = 8
VOLTA, BUSCA = "volta", "busca"
AJUSTE, VALIDACAO = "ajuste", "validacao"
#: O portão da etapa 2, sobre a validação: com ~1 % de lances errados, mais alarme que isto afoga o erro.
METAS = {"alarme": 0.005}


def ler_a_pagina(arquivo: str, indice: int, letras: str) -> Tuple[List[lv.Passo], Dict[str, int]]:
    """Os passos de uma página gravada, e a conta dos estados do programa de hoje nela."""
    from abbychess import diagramas as dg
    from abbychess import texto as tx
    from abbychess.pagina_em_json import pagina_de_json

    bruto = json.loads(Path(arquivo).read_text(encoding="utf-8"))
    pagina = pagina_de_json(bruto.get("pagina", bruto))
    documento, diagramas = tx.montar(pagina), dg.com_ids(list(pagina.diagramas))
    hoje = Counter(t.estado for t in dl.decodificar(documento, diagramas, letras).lances)
    negritos = {b.gid for b in pagina.boxes if b.estilo.negrito}
    return lv.passos_da_pagina(indice, documento, diagramas, letras, negritos), dict(hoje)


def arquivos_das_paginas(pasta: Path) -> Dict[int, Path]:
    """O arquivo de cada `pid`, na ordem deles (a do livro, se ninguém reordenou as páginas)."""
    achados = {int(a.stem[1:]): a for a in pasta.glob("p*.json") if a.stem[1:].isdigit()}
    return dict(sorted(achados.items()))


def ler_o_livro(arquivos: Dict[int, Path], letras: str) -> Tuple[List[lv.Passo], Counter]:
    passos: List[lv.Passo] = []
    hoje: Counter = Counter()
    with ProcessPoolExecutor(PROCESSOS) as processos:
        lidas = processos.map(ler_a_pagina, map(str, arquivos.values()), arquivos,
                              [letras] * len(arquivos), chunksize=12)
        for da_pagina, estados in lidas:
            passos += da_pagina
            hoje.update(estados)
    return passos, hoje


def _razao(a: int, b: int) -> Optional[float]:
    return round(a / b, 4) if b else None


def cobertura(estados: Counter) -> dict:
    total = sum(estados.values())
    com = total - estados[dl.SEM_POSICAO]
    return {"lances": total, "com_posicao": com, "ilegais": estados[dl.ILEGAL],
            "cobertura": _razao(com, total)}


def contar(verdadeiros: Sequence[vp.Verdadeiro], por_passo: Dict[int, lv.Estado]) -> dict:
    """O que a volta diz dos lances que o PGN confirma ou desmente."""
    c: Counter = Counter()
    for v in verdadeiros:
        c["certos" if v.certo else "errados"] += 1
        (_num_certo if v.certo else _num_errado)(c, v, por_passo.get(v.passo))
    com_posicao = c["certos_na_posicao"] + c["certos_na_posicao_errada"] + c["certos_marcados"]
    campos = ("certos", "certos_na_posicao", "certos_na_posicao_errada", "certos_marcados",
              "certos_sem_posicao", "errados", "errados_sem_forma", "errados_marcados",
              "errados_legais", "errados_sem_posicao", "sugestoes", "sugestoes_certas")
    return {**{k: c[k] for k in campos},
            "cobertura": _razao(com_posicao, c["certos"]),
            "alarme": _razao(c["certos_marcados"], com_posicao),
            "posicao_errada": _razao(c["certos_na_posicao_errada"], com_posicao),
            "erros_vistos": _razao(c["errados_marcados"] + c["errados_sem_forma"], c["errados"])}


def _num_certo(c: Counter, v: vp.Verdadeiro, estado: lv.Estado) -> None:
    if estado.estado == dl.LEGAL:
        certa = estado.posicao == v.lance.posicao
        c["certos_na_posicao" if certa else "certos_na_posicao_errada"] += 1
    else:
        c["certos_marcados" if estado.estado == dl.ILEGAL else "certos_sem_posicao"] += 1


def _num_errado(c: Counter, v: vp.Verdadeiro, estado: Optional[lv.Estado]) -> None:
    if estado is None:
        c["errados_sem_forma"] += 1
        return
    c[{dl.LEGAL: "errados_legais", dl.ILEGAL: "errados_marcados",
       dl.SEM_POSICAO: "errados_sem_posicao"}[estado.estado]] += 1
    c["sugestoes"] += bool(estado.sugestao)
    c["sugestoes_certas"] += vp.sem_enfeite(estado.sugestao) == v.lance.san


def alinhar(passos: Sequence[lv.Passo], jogos, letras: str) -> Tuple[List[vp.Verdadeiro], int]:
    livro = vp.LivroIndexado(passos, letras)
    achados, ausentes = [], 0
    for n, jogo in enumerate(jogos):
        do_jogo, faltam = vp.alinhar_o_jogo(livro, jogo, n)
        achados += do_jogo
        ausentes += faltam
    return achados, ausentes


def estados_por_passo(passos: Sequence[lv.Passo]) -> Dict[int, lv.Estado]:
    """O que a volta simples diz de cada lance, pelo índice do passo dele."""
    return dict(zip((k for k, p in enumerate(passos) if p.e_lance),
                    lv.Volta().andar(passos).estados, strict=True))


def buscar(passos: Sequence[lv.Passo]) -> Dict[int, lv.Estado]:
    with ProcessPoolExecutor(PROCESSOS) as processos:
        return lb.em_partes(passos, processos, PARTES)


def medir(passos: Sequence[lv.Passo], hoje: Counter, jogos, letras: str,
          buscados: Dict[int, lv.Estado]) -> dict:
    modos = {VOLTA: estados_por_passo(passos), BUSCA: {k: e for k, e in buscados.items() if passos[k].e_lance}}
    achados, ausentes = alinhar(passos, jogos, letras)
    partes = {AJUSTE: [v for v in achados if v.partida % 2 == 0],
              VALIDACAO: [v for v in achados if v.partida % 2]}
    return {"paginas": len({p.pagina for p in passos}),
            "hoje": cobertura(hoje),
            **{modo: cobertura(Counter(e.estado for e in por_passo.values()))
               for modo, por_passo in modos.items()},
            "pgn": {"partidas": len(jogos), "lances": sum(map(len, jogos)), "ausentes": ausentes,
                    "paginas": len({passos[v.passo].pagina for v in achados})},
            **{nome: {modo: contar(parte, por_passo) for modo, por_passo in modos.items()}
               for nome, parte in partes.items()}}


def portao(leituras: Dict[str, dict]) -> dict:
    """O portão da etapa 2, em todas as leituras: o alarme da busca, e a posição errada dela contra
    a da volta simples. Sem lance com posição, não passa."""
    das_leituras = [leitura[VALIDACAO] for leitura in leituras.values()]
    alarmes = [v[BUSCA]["alarme"] for v in das_leituras]
    alarme = None not in alarmes and max(alarmes) <= METAS["alarme"]
    posicao = None not in alarmes and all(
        v[BUSCA]["posicao_errada"] < (v[VOLTA]["posicao_errada"] or 0) for v in das_leituras)
    return {"alarme": alarme, "posicao_errada": posicao, "passa": alarme and posicao}


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--paginas", type=Path, required=True, help="a pasta `paginas` do projeto")
    analisador.add_argument("--pgn", type=Path, required=True)
    analisador.add_argument("--cruas", type=Path, help="as páginas de antes das correções")
    analisador.add_argument("--letras", default="en")
    analisador.add_argument("--livro", default="aagaard")
    args = analisador.parse_args(argv)
    jogos = vp.ler_o_pgn(args.pgn)
    arquivos = arquivos_das_paginas(args.paginas)
    leituras = {"gravada": arquivos}
    if args.cruas:                      # a página sem leitura crua guardada segue a gravada
        leituras["crua"] = {**arquivos, **arquivos_das_paginas(args.cruas)}
    medidas = {}
    for nome, da_leitura in leituras.items():
        passos, hoje = ler_o_livro(da_leitura, args.letras)
        medidas[nome] = medir(passos, hoje, jogos, args.letras, buscar(passos))
    resultado = {"livro": args.livro, "metas": METAS,
                 "leituras": medidas, "portao": portao(medidas), "data": datetime.date.today().isoformat(), **estado_do_git()}
    destino = destino_da_medida(resultado["data"], f"lances-{args.livro}")
    destino.write_text(json.dumps(resultado, ensure_ascii=False, indent=1) + "\n",
                       encoding="utf-8", newline="\n")
    print(json.dumps({k: resultado[k] for k in ("leituras", "portao")}, ensure_ascii=False, indent=1))
    print(destino.relative_to(RAIZ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
