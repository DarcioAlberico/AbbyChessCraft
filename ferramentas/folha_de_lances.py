r"""A folha de conferência dos lances: uma página HTML com um lance por vez, a imagem e a leitura.

    python ferramentas\folha_de_lances.py --projeto <pasta> --pgn <livro>.pgn --saida .rotulagem\lances-aagaard
    python ferramentas\folha_de_lances.py --respostas respostas-lances.json --saida .rotulagem\lances-aagaard

O PGN (`verdade_do_pgn`) só alcança as partidas inteiras. A folha cobre o resto do livro, com lances
sorteados por estrato (o que a volta às variantes diz deles: ilegal, legal, sem posição), e os que o
PGN desmente. **Quem confere não vê o estrato:** ele fica em `itens.json`. As respostas saem do
navegador num arquivo, e `--respostas` as resume por estrato.

A folha e os itens têm texto do livro: ficam em `.rotulagem/`, fora do git. O projeto só é lido: o
render usa uma cópia, numa pasta temporária, do `projeto.json` e das inclinações.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import random
import shutil
import sys
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "ferramentas"))

import lances_com_volta as lv  # noqa: E402
import medir_lances as ml  # noqa: E402
import verdade_do_pgn as vp  # noqa: E402
from abbychess import decodificador_de_lances as dl  # noqa: E402

#: Quantos lances de cada estrato vão à folha; os que o PGN desmente vão todos.
POR_ESTRATO = {dl.ILEGAL: 70, dl.LEGAL: 40, dl.SEM_POSICAO: 40}
DESMENTIDO = "pgn"
SEMENTE = 20261223
#: O que se copia do projeto para renderizar.
DO_PROJETO = ("projeto.json", "livro.json", "inclinacoes.json")


def sortear(passos: Sequence[lv.Passo], estados: Dict[int, lv.Estado],
            verdadeiros: Sequence[vp.Verdadeiro], semente: int = SEMENTE) -> List[dict]:
    """Os itens da folha, embaralhados: fora das páginas que o PGN cobre, por estrato."""
    cobertas = {passos[v.passo].pagina for v in verdadeiros}
    grupos: Dict[str, List[int]] = defaultdict(list)
    for k, estado in estados.items():
        if passos[k].pagina not in cobertas:
            grupos[estado.estado].append(k)
    sorteio = random.Random(semente)
    escolhidos = [(k, nome) for nome, quantos in POR_ESTRATO.items()
                  for k in sorteio.sample(grupos[nome], min(quantos, len(grupos[nome])))]
    escolhidos += [(v.passo, DESMENTIDO) for v in verdadeiros if not v.certo]
    sorteio.shuffle(escolhidos)
    return [{"id": n, "pagina": passos[k].pagina, "gids": sorted(set(passos[k].gids)),
             "lido": passos[k].token.texto, "estrato": nome,
             "do_estrato": len(grupos[nome]) if nome in grupos else None}
            for n, (k, nome) in enumerate(escolhidos)]


# ---------------------------------------------------------------- as imagens (nos processos)

_FONTE = None


def _abrir(projeto: str, raiz_temporaria: str) -> None:
    """Cada processo abre a sua cópia do `projeto.json`: o projeto do usuário não é aberto."""
    global _FONTE
    from abbychess import pagina as pg
    from abbychess.projeto import ProjetoDeLivro

    pasta = Path(tempfile.mkdtemp(dir=raiz_temporaria))
    for nome in DO_PROJETO:
        if (Path(projeto) / nome).is_file():
            shutil.copy2(Path(projeto) / nome, pasta / nome)
    copia = ProjetoDeLivro.abrir(pasta)
    _FONTE = pg.fonte_do_projeto(copia), {copia.ordem.pid_em(i): i
                                          for i in range(len(copia.sequencia))}


def _recortes(arquivo: str, itens: List[dict]) -> List[Tuple[int, str]]:
    """O recorte da linha de cada item da página, com a caixa do lance, em PNG base64."""
    from abbychess import texto as tx
    from abbychess.pagina_em_json import pagina_de_json

    fonte, posicoes = _FONTE
    pagina = pagina_de_json(json.loads(Path(arquivo).read_text(encoding="utf-8")))
    imagem = fonte.pagina(posicoes[pagina.pid]).convert("RGB")
    caixas = {b.gid: (b.entry.x1, b.entry.y1, b.entry.x2, b.entry.y2) for b in pagina.boxes}
    linhas = [tuple(g for p in linha.palavras for g in p.gids)
              for bloco in tx.montar(pagina).blocos for linha in bloco.linhas]
    return [(item["id"], _recortar(imagem, caixas, linhas, item["gids"])) for item in itens]


def uniao(caixas: Sequence[Tuple[int, int, int, int]]) -> Tuple[int, int, int, int]:
    return (min(c[0] for c in caixas), min(c[1] for c in caixas),
            max(c[2] for c in caixas), max(c[3] for c in caixas))


def _recortar(imagem, caixas, linhas, gids: Sequence[int]) -> str:
    from PIL import ImageDraw

    do_lance = uniao([caixas[g] for g in gids if g in caixas])
    da_linha = next((ln for ln in linhas if gids[0] in ln), gids)
    x1, y1, x2, y2 = uniao([caixas[g] for g in da_linha if g in caixas] + [do_lance])
    folga = max(12, (do_lance[3] - do_lance[1]))
    quadro = (max(0, x1 - folga), max(0, y1 - folga),
              min(imagem.width, x2 + folga), min(imagem.height, y2 + folga))
    corte = imagem.crop(quadro)
    a, b, c, d = (do_lance[0] - quadro[0], do_lance[1] - quadro[1],
                  do_lance[2] - quadro[0], do_lance[3] - quadro[1])
    ImageDraw.Draw(corte).rectangle((a - 5, b - 5, c + 5, d + 5), outline=(200, 30, 30), width=2)
    saida = io.BytesIO()
    corte.save(saida, "PNG", optimize=True)
    return base64.b64encode(saida.getvalue()).decode("ascii")


def imagens(projeto: Path, itens: Sequence[dict]) -> Dict[int, str]:
    por_pagina: Dict[int, List[dict]] = defaultdict(list)
    for item in itens:
        por_pagina[item["pagina"]].append(item)
    arquivos = [str(projeto / "paginas" / f"p{pid}.json") for pid in por_pagina]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporaria:
        with ProcessPoolExecutor(ml.PROCESSOS, initializer=_abrir,
                                 initargs=(str(projeto), temporaria)) as processos:
            return dict(par for pares in processos.map(_recortes, arquivos, por_pagina.values())
                        for par in pares)


# ---------------------------------------------------------------- a página e as respostas

PAGINA = """<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<meta name="viewport" content="width=device-width"><title>Conferência dos lances</title>
<style>
body{font:18px/1.5 system-ui,sans-serif;margin:0 auto;max-width:1100px;padding:24px;color:#1b1f24;background:#f6f6f3}
img{display:block;max-width:100%;background:#fff;border:1px solid #c9c9c2}
#lido{font-size:34px;font-family:"Segoe UI Symbol",serif;margin:16px 0}
button,input{font:inherit;padding:10px 16px;margin:0 8px 8px 0}
input{width:12em;font-family:"Segoe UI Symbol",serif}
button:focus-visible,input:focus-visible{outline:3px solid #1f5fd1}
#ajuda{color:#4a4f55;font-size:16px}
</style>
<h1 style="font-size:22px">O lance marcado está lido como está impresso?</h1>
<p id="conta" aria-live="polite"></p><img id="img" alt="linha do livro com o lance marcado">
<div id="lido"></div>
<button id="igual">1 · Igual</button><button id="outro">2 · Diferente</button>
<button id="nao">3 · Não é lance</button><button id="volta">← Voltar</button>
<form id="forma" hidden><label>Como está impresso: <input id="texto" autocomplete="off"></label>
<button>Enter · Gravar</button></form>
<p id="ajuda">Teclas 1, 2, 3 e ← . Letra no lugar da figurina vale (Nf3). Ignore a pontuação em volta.
As respostas ficam neste navegador; no fim, baixe o arquivo.</p>
<button id="baixar">Baixar respostas</button>
<script>
const itens=/*ITENS*/[],chave="lances-/*CHAVE*/",$=i=>document.getElementById(i);
let r={};try{r=JSON.parse(localStorage.getItem(chave)||"{}")}catch(e){}
let n=itens.findIndex(i=>!r[i.id]);if(n<0)n=itens.length;
function mostrar(){const i=itens[n],fim=!i;$("forma").hidden=true;
 $("conta").textContent=fim?`Pronto: ${Object.keys(r).length} respostas. Baixe o arquivo.`:`${n+1} de ${itens.length} · página ${i.pagina+1} do PDF`;
 for(const b of["igual","outro","nao","img"])$(b).hidden=fim;
 $("lido").textContent=fim?"":i.lido;if(!fim)$("img").src="data:image/png;base64,"+i.img;$("volta").disabled=n==0}
function gravar(v,texto){if(!itens[n])return;r[itens[n].id]={v,texto:texto||""};
 try{localStorage.setItem(chave,JSON.stringify(r))}catch(e){}n++;mostrar()}
function outro(){if(!itens[n])return;$("forma").hidden=false;$("texto").value=itens[n].lido;$("texto").focus();$("texto").select()}
function voltar(){if(n>0){n--;mostrar()}}
$("igual").onclick=()=>gravar("igual");$("nao").onclick=()=>gravar("nao");$("outro").onclick=outro;$("volta").onclick=voltar;
$("forma").onsubmit=e=>{e.preventDefault();const t=$("texto").value.trim();if(t){$("texto").blur();gravar("outro",t)}};
document.onkeydown=e=>{if(e.target.id=="texto"){if(e.key=="Escape")mostrar();return}
 if(e.ctrlKey||e.altKey||e.metaKey)return;
 const f={"1":()=>gravar("igual"),"2":outro,"3":()=>gravar("nao"),"ArrowLeft":voltar}[e.key];if(f){e.preventDefault();f()}};
$("baixar").onclick=()=>{const a=document.createElement("a");
 a.href=URL.createObjectURL(new Blob([JSON.stringify({chave,respostas:r})],{type:"application/json"}));
 a.download="respostas-lances.json";a.click()};
mostrar();
</script></html>
"""


def pagina_html(itens: Sequence[dict], recortes: Dict[int, str], chave: str) -> str:
    """A folha, sem o estrato de cada item: quem confere não pode saber o que a régua disse."""
    dados = [{"id": i["id"], "pagina": i["pagina"], "lido": i["lido"], "img": recortes[i["id"]]}
             for i in itens]
    seguro = json.dumps(dados, ensure_ascii=False).replace("<", "\\u003c")
    return PAGINA.replace("/*CHAVE*/", chave).replace("/*ITENS*/[]", seguro)


def resumir(itens: Sequence[dict], respostas: Dict[str, dict]) -> Dict[str, dict]:
    """Por estrato: quantos conferidos, quantos lidos errado e quantos nem lance são."""
    contas: Dict[str, Counter] = defaultdict(Counter)
    for item in itens:
        resposta = respostas.get(str(item["id"]))
        conta = contas[item["estrato"]]
        conta["na_folha"] += 1
        if resposta is not None:
            conta["conferidos"] += 1
            conta[resposta["v"]] += 1
    return {nome: {k: c[k] for k in ("na_folha", "conferidos", "igual", "outro", "nao")}
            for nome, c in sorted(contas.items())}


def gerar(projeto: Path, pgn: Path, letras: str, saida: Path) -> int:
    passos, _hoje = ml.ler_o_livro(ml.arquivos_das_paginas(projeto / "paginas"), letras)
    verdadeiros, _ausentes = ml.alinhar(passos, vp.ler_o_pgn(pgn), letras)
    itens = sortear(passos, ml.estados_por_passo(passos), verdadeiros)
    saida.mkdir(parents=True, exist_ok=True)
    (saida / "itens.json").write_text(json.dumps(itens, ensure_ascii=False, indent=1) + "\n",
                                      encoding="utf-8", newline="\n")
    (saida / "index.html").write_text(pagina_html(itens, imagens(projeto, itens), saida.name),
                                      encoding="utf-8", newline="\n")
    print(f"{len(itens)} lances em {saida / 'index.html'}")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--projeto", type=Path)
    analisador.add_argument("--pgn", type=Path)
    analisador.add_argument("--letras", default="en")
    analisador.add_argument("--saida", type=Path, required=True)
    analisador.add_argument("--respostas", type=Path, help="o arquivo baixado da folha: resume")
    args = analisador.parse_args(argv)
    if args.respostas:
        itens = json.loads((args.saida / "itens.json").read_text(encoding="utf-8"))
        respostas = json.loads(args.respostas.read_text(encoding="utf-8"))["respostas"]
        print(json.dumps(resumir(itens, respostas), ensure_ascii=False, indent=1))
        return 0
    if not (args.projeto and args.pgn):
        analisador.error("para gerar a folha: --projeto e --pgn")
    return gerar(args.projeto, args.pgn, args.letras, args.saida)


if __name__ == "__main__":
    sys.exit(main())
