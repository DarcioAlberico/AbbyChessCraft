"""Refaz as unidades do checkup de novembro (§3): recortes das linhas do programa e a verdade.

Seirawan: 213 linhas verificadas (i020-i026), unidade = linha (motores.py).
corpus_v2 (Aagaard, Nunn, Yusupov x2): unidade = página (motores2.py).
Dvoretsky: 6 páginas digitais a 300 dpi, unidade = linha da camada (motores2.py).

    python ppsmall_unidades.py <raiz-do-repo> <pasta-de-saida>
"""
import json
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(sys.argv[1])
SAIDA = Path(sys.argv[2])
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "ferramentas"))
sys.stdout.reconfigure(encoding="utf-8")
BENCH = Path(r"C:\Python-Chess2\PyBoxEditor_Tkinter\benchmarks")
DVORETSKY = "Dvoretsky - Dvoretsky's Endgame Manual 6*(2025).pdf"
PAG_DVORETSKY = [100, 101, 200, 201, 300, 400]
PAG_SEIRAWAN = [20, 21, 22, 23, 24, 25, 26]
FIG = {"K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘"}
CROPS = SAIDA / "crops"


def linhas_nativas(pdf, i):
    import fitz
    doc = fitz.open(pdf)
    saida = []
    for b in doc[i].get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            spans = l["spans"]
            if any("Merida" in s["font"] or s["font"] == "ArialMT" for s in spans):
                continue
            t = "".join("".join(FIG.get(c, c) for c in s["text"]) if "SemFig" in s["font"]
                        else s["text"] for s in spans).strip()
            if t:
                saida.append((t, [v * 300 / 72 for v in l["bbox"]]))
    doc.close()
    return saida


def ler(pdf, indices, tag):
    """Por página: textos do programa, caixas em px, caixas relativas e os nomes dos recortes."""
    from abbychess import livro as lv, montagem as mo, pagina as pg
    from abbychess.leitor import LeitorDoLivro
    from abbychess.projeto import ProjetoDeLivro
    from medir import _caixa_relativa

    saida = {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
        projeto = ProjetoDeLivro.criar(Path(pasta), "ppsmall", pdf)
        leitor = LeitorDoLivro.com_modelos_globais(projeto.pasta_de_padroes,
                                                   limiares=projeto.dados.limiares)
        fonte = pg.fonte_do_projeto(projeto)
        t0 = time.time()
        lv.reconhecer_paginas(projeto, fonte, leitor, indices)
        print(tag, "programa s/pág", round((time.time() - t0) / len(indices), 1), flush=True)
        for i in indices:
            boxes = [b for b in (projeto.carregar_pagina(i) or []) if b.char]
            imagem = fonte.pagina(i)
            largura, altura = imagem.width, imagem.height
            angulo = fonte.inclinacao(i)
            linhas = mo._linhas(boxes)
            px = [(min(boxes[k].x1 for k in ln.indices), ln.topo,
                   max(boxes[k].x2 for k in ln.indices), ln.pe) for ln in linhas]
            nomes = []
            for k, c in enumerate(px):
                nome = f"{tag}_{i:04d}_{k:03d}.png"
                imagem.crop((max(0, c[0] - 8), max(0, c[1] - 6), min(largura, c[2] + 8),
                             min(altura, c[3] + 6))).convert("L").save(CROPS / nome)
                nomes.append(nome)
            saida[i] = {"textos": [ln.texto for ln in linhas], "caixas": [list(map(int, c)) for c in px],
                        "rel": [_caixa_relativa(c, angulo, largura, altura) for c in px],
                        "crops": nomes}
    return saida


def main():
    import fitz
    from comum import PASTA_DOS_PDFS
    from medir import casar
    from rotular import VERDADE

    CROPS.mkdir(parents=True, exist_ok=True)
    unidades = []

    # Seirawan, por linha verificada
    gab = {i: json.loads((VERDADE / "xv" / f"i{i:03d}.json").read_text(encoding="utf-8"))
           for i in PAG_SEIRAWAN}
    pdf = next(Path(PASTA_DOS_PDFS).rglob(gab[PAG_SEIRAWAN[0]]["pdf"]))
    lidos = ler(pdf, PAG_SEIRAWAN, "xv")
    for i in PAG_SEIRAWAN:
        d = lidos[i]
        corpo = gab[i]["linhas_corpo"]
        par = {jv: ip for ip, jv in casar(d["rel"], [c["caixa_rel"] for c in corpo])}
        for jv, verd in enumerate(corpo):
            if not verd.get("texto_verificado"):
                continue
            ip = par.get(jv)
            unidades.append({"livro": "seirawan", "tipo": "escaneado", "lang": "por", "pagina": i,
                             "verdade": verd["texto"],
                             "programa": d["textos"][ip] if ip is not None else "",
                             "crops": [d["crops"][ip]] if ip is not None else []})

    # corpus_v2, por página
    corpus = json.loads((BENCH / "corpus_v2.json").read_text(encoding="utf-8"))
    for doc in corpus["documents"]:
        pdf = BENCH / doc["source"]
        n = fitz.open(pdf).page_count
        tarefas = [(p["page_index"] - 1 if n > p["page_index"] - 1 and n > 1 else 0, BENCH / p["reference"])
                   for p in doc["pages"]]
        lidos = ler(pdf, [i for i, _ in tarefas], doc["id"].split("-")[0])
        for i, ref in tarefas:
            d = lidos[i]
            unidades.append({"livro": doc["id"], "tipo": "escaneado", "lang": "eng", "pagina": i,
                             "verdade": ref.read_text(encoding="utf-8"),
                             "programa": "\n".join(d["textos"]), "crops": d["crops"]})

    # Dvoretsky, por linha da camada
    pdf_d = next(Path(PASTA_DOS_PDFS).rglob(DVORETSKY))
    lidos = ler(pdf_d, PAG_DVORETSKY, "dvoretsky")
    for i in PAG_DVORETSKY:
        d = lidos[i]
        nat = linhas_nativas(pdf_d, i)
        par = {jv: ip for ip, jv in casar(d["caixas"], [c for _, c in nat])}
        for jv, (t, _) in enumerate(nat):
            ip = par.get(jv)
            unidades.append({"livro": "dvoretsky", "tipo": "digital", "lang": "eng", "pagina": i,
                             "verdade": t, "programa": d["textos"][ip] if ip is not None else "",
                             "crops": [d["crops"][ip]] if ip is not None else []})

    (SAIDA / "unidades.json").write_text(json.dumps(unidades, ensure_ascii=False), encoding="utf-8", newline="\n")
    print("unidades", len(unidades), "recortes", len(list(CROPS.glob("*.png"))), flush=True)


if __name__ == "__main__":
    main()
