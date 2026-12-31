r"""A folha do itálico em escaneado de verdade (I0 do `plans/plano-italico.md`, Dec-I3): linhas de
livros já lidos, com a leitura do programa, para o usuário conferir.

    .venv\Scripts\python.exe ferramentas\folha_do_italico.py colher --livro Aagaard [--paginas 20]
    .venv\Scripts\python.exe ferramentas\folha_do_italico.py montar
    .venv\Scripts\python.exe ferramentas\folha_do_italico.py medir --resposta folha-do-italico.json

`colher` lê os boxes gravados nas páginas de um projeto (sem mudar nada nele), refaz o itálico e a
leitura pela linha, e guarda três tipos de linha: `marcada`, com palavra itálica; `suspeita`, sem
nenhuma, mas com palavra inclinada; e `sorteada`, qualquer outra. `montar` faz uma página HTML
só, com as imagens dentro: em cada linha, o usuário deixa no campo só as palavras em itálico, como
estão impressas. O botão do fim baixa o JSON que o `medir` confere.

O campo já vem com a leitura do programa: é mais rápido, e o conferente pode deixar passar um erro
que não procurou. Tudo fica fora do git (`.rotulagem/`), porque é texto de livro.
"""

from __future__ import annotations

import argparse
import base64
import html
import io
import json
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "ferramentas"))

LIVROS = RAIZ.parent / "Livros"
PASTA = RAIZ.parent / "AbbyChessCraft" / ".rotulagem" / "italico"
#: Quantas linhas de cada tipo um livro dá à folha, no máximo.
COTAS = {"marcada": 40, "suspeita": 8, "sorteada": 8}
#: A inclinação (graus) que faz da palavra não marcada uma suspeita: o itálico passa de 7.
INCLINACAO_SUSPEITA = 6.0
MINIMO_DE_BOXES = 400


# ------------------------------------------------------------------ colher

def colher(args) -> int:
    pasta = LIVROS / args.livro
    projeto = next(p for p in pasta.iterdir() if (p / "paginas").is_dir())
    paginas = _as_paginas(projeto, args.paginas)
    linhas = [linha for dados in _abertas(pasta, paginas) for linha in _linhas(args.livro, *dados)]
    sorteio, saida = random.Random(args.livro), []
    for tipo, cota in COTAS.items():
        do_tipo = [linha for linha in linhas if linha["tipo"] == tipo]
        saida += sorteio.sample(do_tipo, min(cota, len(do_tipo)))
    PASTA.mkdir(parents=True, exist_ok=True)
    (PASTA / f"{args.livro}.json").write_text(json.dumps(saida, ensure_ascii=False),
                                              encoding="utf-8")
    print(args.livro, len(paginas), "páginas,", {t: sum(x["tipo"] == t for x in saida)
                                                  for t in COTAS})
    return 0


def _as_paginas(projeto: Path, quantas: int) -> list:
    """As páginas gravadas com mais glifos itálicos, entre 300 sorteadas."""
    arquivos = sorted((projeto / "paginas").glob("*.json"))
    arquivos = random.Random(3).sample(arquivos, min(300, len(arquivos)))
    lidas = [json.loads(a.read_text(encoding="utf-8")) for a in arquivos]
    lidas = [d for d in lidas if len(d.get("boxes", [])) >= MINIMO_DE_BOXES]
    return sorted(lidas, key=lambda d: -sum(b[3][1] == 1 for b in d["boxes"]))[:quantas]


def _abertas(pasta: Path, paginas: list):
    """`(índice, imagem, boxes)` de cada página; a leitura do usuário volta a poder mudar."""
    from abbychess import pagina as pg, trama
    from core.box_model import BoxEntry

    fonte = pg.FonteDePaginas(next(pasta.glob("*.pdf")))
    for dados in paginas:
        boxes = [BoxEntry.from_state(b[1]) for b in dados["boxes"]]
        for box in boxes:
            box.source = "neural"
        yield (dados["indice"],
               Image.fromarray(np.asarray(trama.sem_trama(fonte.pagina(dados["indice"])
                                                          .convert("L")))), boxes)


def _linhas(livro: str, indice: int, imagem, boxes: list) -> list:
    from abbychess import efeitos as ef, italico_pela_linha as il, leitor_de_linha as ll
    from abbychess import texto as tx
    from abbychess.letra_pela_palavra import dicionario_do_texto

    leitor = ll.carregar()
    if leitor is None:
        raise SystemExit(f"falta {ll.falta()}")
    negritos, italicos = ef.efeitos_da_pagina(imagem, boxes)
    encaixe = il.encaixar(imagem, boxes, italicos, [negritos], leitor.ler,
                          lambda linhas: dicionario_do_texto(linhas, boxes))
    pagina, tons = tx.pagina_avulsa(list(boxes)), np.asarray(imagem)
    onde = {b.gid: i for i, b in enumerate(pagina.boxes)}
    depois_do_espaco = {id(b) for b in encaixe.espacos}
    pagina.espacos = frozenset(b.gid for b in pagina.boxes if id(b.entry) in depois_do_espaco)
    saida = []
    for linha in tx.linhas_dos_gids(pagina):
        palavras = [[onde[g] for g in p] for p in linha if p]
        if sum(map(len, palavras)) >= 6:
            saida.append(_linha(livro, indice, tons, boxes, italicos, palavras))
    return saida


def _linha(livro: str, indice: int, tons, boxes, italicos, palavras: list) -> dict:
    da_linha = [boxes[i] for p in palavras for i in p]
    y1, y2 = min(b.y1 for b in da_linha) - 10, max(b.y2 for b in da_linha) + 10
    x1, x2 = min(b.x1 for b in da_linha) - 20, max(b.x2 for b in da_linha) + 20
    marcadas = ["".join(boxes[i].char or "□" for i in p) for p in palavras
                if any(italicos[i] for i in p)]
    if marcadas:
        tipo = "marcada"
    else:
        tipo = "suspeita" if _suspeita(tons, boxes, palavras) else "sorteada"
    imagem = io.BytesIO()
    Image.fromarray(np.ascontiguousarray(tons[max(0, y1):y2, max(0, x1):x2])).save(imagem, "PNG")
    return {"livro": livro, "pagina": indice, "tipo": tipo, "lido": " ".join(marcadas),
            "imagem": base64.b64encode(imagem.getvalue()).decode("ascii")}


def _suspeita(tons, boxes, palavras: list) -> bool:
    from abbychess import efeitos as ef

    for p in palavras:
        if len(p) >= 4 and ef.e_de_prosa(boxes, p):
            pontos = ef._pontos_da_palavra(tons, [boxes[i] for i in p])
            if pontos is not None and ef._pico(pontos)[0] > INCLINACAO_SUSPEITA:
                return True
    return False


# ------------------------------------------------------------------ montar

def montar(_args) -> int:
    linhas = [linha for a in sorted(PASTA.glob("*.json")) for linha in
              json.loads(a.read_text(encoding="utf-8"))]
    random.Random(1).shuffle(linhas)
    corpo = "".join(
        f'<section><p>{k} · {html.escape(x["livro"])}, p. {x["pagina"] + 1}</p>'
        f'<img alt="" src="data:image/png;base64,{x["imagem"]}">'
        f'<input data-k="{k}" value="{html.escape(x["lido"], quote=True)}" '
        f'aria-label="Palavras em itálico da linha {k}" spellcheck="false"></section>'
        for k, x in enumerate(linhas, 1))
    dados = json.dumps([{c: x[c] for c in ("livro", "pagina", "tipo", "lido")} for x in linhas],
                       ensure_ascii=False).replace("</", "<\\/")
    destino = PASTA / "folha.html"
    destino.write_text(_FOLHA.replace("@CORPO@", corpo).replace("@DADOS@", dados)
                       .replace("@TOTAL@", str(len(linhas))), encoding="utf-8")
    print(destino, len(linhas), "linhas")
    return 0


_FOLHA = """<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<title>Folha do itálico</title>
<style>
body{font:16px/1.5 system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem 6rem;
 color:#222;background:#fafafa}
section{background:#fff;border:1px solid #ddd;border-radius:6px;padding:.6rem 1rem;margin:1rem 0}
section p{margin:0;color:#666;font-size:.85rem} img{max-width:100%;display:block;margin:.4rem 0}
input{width:100%;box-sizing:border-box;font:18px Georgia,serif;padding:.4rem;border:1px solid #999;
 border-radius:4px} input:focus{outline:3px solid #4a6fa5} .mudou{background:#fff6d6}
footer{position:fixed;bottom:0;left:0;right:0;background:#fff;border-top:1px solid #ccc;
 padding:.7rem 1rem;text-align:center} button{font:inherit;padding:.4rem 1.2rem}
</style>
<h1>Folha do itálico: @TOTAL@ linhas</h1>
<p>Em cada linha, deixe no campo <b>só as palavras em itálico</b>, como estão impressas (com
acento e pontuação). O campo já vem com o que o programa leu. Sem nenhuma palavra em itálico,
deixe vazio. Tab passa à linha seguinte. O que você digita fica guardado neste navegador.</p>
@CORPO@
<footer><button id="baixar">Baixar o resultado</button></footer>
<script>
const dados = @DADOS@, campos = [...document.querySelectorAll("input")];
const chave = "folha-do-italico-" + dados.length;
const antes = JSON.parse(localStorage.getItem(chave) || "{}");
campos.forEach((c, i) => {
  const pintar = () => c.classList.toggle("mudou", c.value !== dados[i].lido);
  if (i in antes) c.value = antes[i];
  pintar();
  c.addEventListener("input", () => {
    antes[i] = c.value; localStorage.setItem(chave, JSON.stringify(antes)); pintar();
  });
});
document.getElementById("baixar").addEventListener("click", () => {
  const saida = dados.map((d, i) => ({...d, certo: campos[i].value.trim()}));
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(saida)], {type: "application/json"}));
  a.download = "folha-do-italico.json"; a.click();
});
</script></html>
"""


# ------------------------------------------------------------------ medir

def contas(linhas: list) -> dict:
    """As contas da folha conferida, por livro e no total, sem texto."""
    saida = {}
    for nome in [*sorted({x["livro"] for x in linhas}), "todos"]:
        grupo = [x for x in linhas if nome in (x["livro"], "todos")]
        letras = sum(len(x["certo"].replace(" ", "")) for x in grupo if x["lido"])
        erros = sum(_erros(x) for x in grupo)
        saida[nome] = {"linhas": len(grupo), "com_italico": sum(bool(x["certo"]) for x in grupo),
                       "perdidas": sum(bool(x["certo"]) and not x["lido"] for x in grupo),
                       "falsas": sum(bool(x["lido"]) and not x["certo"] for x in grupo),
                       "letras": letras, "cer": round(erros / letras, 4) if letras else None}
    return saida


def _erros(linha: dict) -> int:
    """A distância entre o lido e o certo, sem os espaços; a linha perdida ou falsa conta à
    parte."""
    from medir_leitura_do_italico import distancia, normal

    if not linha["lido"] or not linha["certo"]:
        return 0
    return distancia(*(normal(linha[c]).replace(" ", "") for c in ("certo", "lido")))


def medir(args) -> int:
    linhas = json.loads(args.resposta.read_text(encoding="utf-8"))
    print(json.dumps(contas(linhas), ensure_ascii=False, indent=1))
    return 0


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    partes = analisador.add_subparsers(dest="parte", required=True)
    p = partes.add_parser("colher", help="as linhas de um projeto já lido")
    p.add_argument("--livro", required=True, help="a pasta do livro em Livros/")
    p.add_argument("--paginas", type=int, default=20)
    partes.add_parser("montar", help="a folha HTML das linhas colhidas")
    p = partes.add_parser("medir", help="as contas da folha conferida")
    p.add_argument("--resposta", type=Path, required=True)
    args = analisador.parse_args(argv)
    return {"colher": colher, "montar": montar, "medir": medir}[args.parte](args)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
