"""CER por livro e por classe, com as mesmas contas de final_resumo.py / motores2_resumo.py.

    python ppsmall_resumo.py <pasta> [motor ...]
Grava resumo.json (só números) na pasta.
"""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

PASTA = Path(sys.argv[1])
MOTORES = sys.argv[2:] or ["tesseract", "medium", "small"]
sys.stdout.reconfigure(encoding="utf-8")
PRETA = str.maketrans("♚♛♜♝♞♟", "♔♕♖♗♘♙")
FIG = set("♔♕♖♗♘♙")
SIMB = set("±∓⩲⩱=+#!?∞⨁⨀△□◯→↑⇆⟫")
SAN = re.compile(r"^(\d+\.{1,3})?([♔♕♖♗♘KQRBNDTCFP]?[a-h]?[1-8]?x?[a-h][1-8](=[♕♖♗♘QRBNDTCF])?|O-O(-O)?|0-0(-0)?)[+#]*[!?]*[.,;)]*$")
TOKEN_LANCE = re.compile(r"(\d+\.{1,3}|[♔♕♖♗♘]|[a-h]x?[a-h]?[1-8]|O-O)")


def limpar(s):
    return re.sub(r"\s+", " ", s.translate(PRETA)).strip()


def ops(p, t):
    n, m = len(p), len(t)
    d = np.zeros((n + 1, m + 1), dtype=np.int32)
    d[0, :] = np.arange(m + 1)
    tt = np.frombuffer(t.encode("utf-32-le"), dtype=np.uint32) if m else np.array([], dtype=np.uint32)
    for i in range(1, n + 1):
        c = ord(p[i - 1])
        sub = d[i - 1, :-1] + (tt != c)
        ini = np.minimum(d[i - 1, 1:] + 1, sub)
        linha = np.empty(m + 1, dtype=np.int32)
        linha[0] = i
        linha[1:] = ini
        linha = np.minimum.accumulate(linha - np.arange(m + 1)) + np.arange(m + 1)
        d[i] = linha
    saida, i, j = [], n, m
    while i or j:
        if i and j and d[i, j] == d[i - 1, j - 1] + (p[i - 1] != t[j - 1]):
            saida.append(("ok" if p[i - 1] == t[j - 1] else "troca", i - 1, j - 1))
            i, j = i - 1, j - 1
        elif i and d[i, j] == d[i - 1, j] + 1:
            saida.append(("sobra", i - 1, None))
            i -= 1
        else:
            saida.append(("falta", None, j - 1))
            j -= 1
    return saida[::-1]


def classe(c):
    if c == " ":
        return "espaco"
    if c in FIG:
        return "figurina"
    if c in SIMB:
        return "simbolo"
    if c.isdigit():
        return "digito"
    if c.isalpha():
        return "letra"
    return "pontuacao"


def marca(t):
    m = [False] * len(t)
    for x in re.finditer(r"\S+", t):
        if TOKEN_LANCE.search(x.group()):
            for k in range(x.start(), x.end()):
                m[k] = True
    return m


def medir(us, m):
    tot, err = Counter(), Counter()
    e = n = sob = el = tl = perf = tok = toke = 0
    for u in us:
        t, p = limpar(u["verdade"]), limpar(u[m])
        perf += p == t
        mk = marca(t)
        for op, a, b in ops(p, t):
            if b is not None:
                tot[classe(t[b])] += 1
                tl += mk[b]
                if op != "ok":
                    err[classe(t[b])] += 1
                    el += mk[b]
            if op != "ok":
                e += 1
            sob += op == "sobra"
        n += len(t)
        lidos = p.split()
        for tk in t.split():
            if SAN.match(tk):
                tok += 1
                toke += tk not in lidos
    return {"cer": round(e / n, 4), "n": n, "erros": e, "sobras": sob,
            "cer_prosa": round((e - el - sob) / max(n - tl, 1), 4), "cer_lance": round(el / max(tl, 1), 4),
            "figurinas": err["figurina"], "de_figurinas": tot["figurina"], "unidades_perfeitas": perf,
            "tokens_lance": tok, "tokens_lance_errados": toke}


def discordancia(us, outro):
    n = sel = er = peg = 0
    for u in us:
        p, t, o = limpar(u["programa"]), limpar(u["verdade"]), limpar(u[outro])
        if not p or not o:
            continue
        prot = [False] * len(p)
        for mm in re.finditer(r"\S+", p):
            if any(c in FIG for c in mm.group()):
                for k in range(mm.start(), mm.end()):
                    prot[k] = True
        errado = {a for op, a, _ in ops(p, t) if op in ("troca", "sobra")}
        dif = {a for op, a, _ in ops(p, o) if op in ("troca", "sobra") and not prot[a]}
        n += len(p)
        sel += len(dif)
        er += len(errado)
        peg += len(errado & dif)
    return {"fracao": round(sel / max(n, 1), 4), "revocacao": round(peg / max(er, 1), 4),
            "precisao": round(peg / max(sel, 1), 4)}


def main():
    unidades = json.loads((PASTA / "unidades.json").read_text(encoding="utf-8"))
    info = {}
    for m in MOTORES:
        d = json.loads((PASTA / f"leituras-{m}.json").read_text(encoding="utf-8"))
        info[m] = d["info"]
        for u in unidades:
            u[m] = "\n".join(d["leituras"].get(c, "") for c in u["crops"])
    grupos = defaultdict(list)
    for u in unidades:
        grupos[u["livro"]].append(u)
    grupos["livros com figurinas"] = [u for u in unidades if u["livro"] != "seirawan"]
    res = {"info": info}
    for nome, us in grupos.items():
        res[nome] = {"motores": {m: medir(us, m) for m in ["programa", *MOTORES]},
                     "discordancia": {m: discordancia(us, m) for m in MOTORES}, "unidades": len(us)}
        print(f"\n=== {nome} ({len(us)} unidades, {res[nome]['motores']['programa']['n']} chars)")
        for m, r in res[nome]["motores"].items():
            print(f"  {m:10s} CER {r['cer']:.4f}  prosa {r['cer_prosa']:.4f}  lance {r['cer_lance']:.4f}  "
                  f"sobras {r['sobras']:4d}  fig {r['figurinas']}/{r['de_figurinas']}  "
                  f"tok.lance {r['tokens_lance_errados']}/{r['tokens_lance']}  perf {r['unidades_perfeitas']}")
        for m, r in res[nome]["discordancia"].items():
            print(f"  P×{m:9s} marca {r['fracao']:.1%}  pega {r['revocacao']:.1%}  precisão {r['precisao']:.1%}")
    print("\n", json.dumps(info))
    (PASTA / "resumo.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
