r"""O que a revisão mostra num livro russo (R5 do `plans/plano-russo.md`): das palavras lidas erradas,
quantas ela marca, e quantas certas marca à toa.

    .venv\Scripts\python.exe ferramentas\medir_verificacao_russa.py [--filtro GLOB]
        [--sem-dicionario] [--palavras] [--gravar]

Usa as páginas guardadas pelo `medir_russo.py ler` e o leitor de linha instalado. Só as palavras de
prosa: a do gabarito que tem letra russa e nem algarismo nem figurina. A palavra lida é certa se está
no gabarito da mesma linha, na ordem. Marcada é a que tem uma letra na revisão (abaixo do limiar) ou
que o dicionário não conhece. `--palavras` mostra as certas que ele não conhece (texto de livro: não
vai para o JSON)."""

from __future__ import annotations

import argparse
import datetime
import json
import pickle
import sys
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "ferramentas"))

import medir_russo as mr  # noqa: E402
from comum import destino_da_medida, estado_do_git  # noqa: E402

from abbychess import contexto, lexicos, verificacao as vf  # noqa: E402
from abbychess.leitor import Limiares  # noqa: E402
from abbychess.leitor_de_linha import LeitorDeLinha, pasta_do_modelo  # noqa: E402


def palavras_das_linhas(dados: dict) -> list:
    """Por linha do gabarito, `(texto, índices dos boxes)` de cada palavra lida."""
    from medir_leitura_do_italico import centros

    boxes, c = dados["boxes"], centros(dados["boxes"], dados["inversa"], dados["escala"])
    comecos, saida = mr._comecos_de_palavra(boxes, dados["espacos"]), []
    for linha in dados["linhas"]:
        x1, y1, x2, y2 = linha.caixa
        dela = sorted((i for i in range(len(boxes)) if x1 - 1 <= c[i][0] <= x2 + 1
                       and y1 <= c[i][1] <= y2), key=lambda i: c[i][0])
        palavras: list = []
        for i in dela:
            if i in comecos or not palavras:
                palavras.append([])
            palavras[-1].append(i)
        saida.append([("".join(boxes[i].char or "□" for i in p), p) for p in palavras])
    return saida


def _nucleo(texto: str) -> str:
    from core.lexico import nucleo

    return nucleo(mr.normal(texto))[0]


def _de_prosa(texto: str) -> bool:
    return (len(texto) > 1 and any("а" <= c <= "я" for c in texto.lower())
            and not any(c.isdigit() or c in mr.FIGURINAS for c in texto))


def contar(dados: dict, lex) -> tuple:
    """As contas da página, e as palavras certas que o dicionário não conhece."""
    boxes, conta, estranhas = dados["boxes"], Counter(), []
    fora = {i for d in vf.desconhecidas(boxes, lex, (), dados["espacos"]) for i in d.indices}
    revisao = {i for i, p in enumerate(contexto.pendentes(boxes, Limiares())) if p}
    for linha, lidas in zip(dados["linhas"], palavras_das_linhas(dados)):
        certas = [_nucleo(p) for p in linha.texto.split()]
        nucleos = [_nucleo(p) for p, _i in lidas]
        iguais = {b + k for _a, b, n in SequenceMatcher(None, certas, nucleos, False)
                  .get_matching_blocks() for k in range(n)}
        for k, (_texto, indices) in enumerate(lidas):
            if not _de_prosa(nucleos[k]):
                continue
            desconhecida, na_revisao = bool(fora & set(indices)), bool(revisao & set(indices))
            tipo = "certas" if k in iguais else "erradas"
            conta.update({tipo: 1, f"{tipo}_desconhecidas": desconhecida,
                          f"{tipo}_na_revisao": na_revisao,
                          f"{tipo}_marcadas": desconhecida or na_revisao})
            if desconhecida and k in iguais:
                estranhas.append(nucleos[k])
    return conta, estranhas


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--filtro", default="*")
    parser.add_argument("--sem-dicionario", action="store_true")
    parser.add_argument("--palavras", action="store_true")
    parser.add_argument("--gravar", action="store_true")
    args = parser.parse_args(argv)
    if args.sem_dicionario:
        lexicos.BAIXADOS.clear()
    lex, modelo = lexicos.carregar_lexico("ru"), LeitorDeLinha(pasta_do_modelo("ru"))
    grupos, estranhas = defaultdict(Counter), Counter()
    for arquivo in sorted(mr.CACHE.glob(f"{args.filtro}.pkl")):
        dados = pickle.loads(arquivo.read_bytes())
        dados["linhas"] = [mr.Linha(*x) for x in dados["linhas"]]
        conta, novas = contar(mr.encaixada(dados, modelo), lex)
        grupos[f"{dados['conjunto']}/{dados['perfil']}"] += conta
        estranhas.update(novas)
    for nome, conta in grupos.items():
        print(nome, dict(conta))
    if args.palavras:
        print(len(estranhas), ", ".join(f"{p} {n}" for p, n in estranhas.most_common(80)))
    if args.gravar:
        saida = {"data": datetime.date.today().isoformat(), "git": estado_do_git(),
                 "dicionario": not args.sem_dicionario, "grupos": grupos}
        destino_da_medida(saida["data"], "verificacao-do-russo").write_text(
            json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
