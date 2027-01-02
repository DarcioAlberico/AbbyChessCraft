r"""O negrito e o itálico contra um gabarito, com a leitura de verdade: as páginas de um projeto
rotuladas a olho e as de PDFs nascidos digitais. É a régua da rotina (`docs/ROTINA_DE_MELHORIA.md`).

    .venv\Scripts\python.exe ferramentas\gabarito_de_efeitos.py folhas --projeto <pasta> --livro suba
        [--paginas 27,28,30]
    .venv\Scripts\python.exe ferramentas\gabarito_de_efeitos.py rotulos --livro suba
        --validacao 9,16,29
    .venv\Scripts\python.exe ferramentas\gabarito_de_efeitos.py digitais --pdf ulf=<Ulf.pdf>
        --pdf hansen=<vol 1.pdf>,<vol 2.pdf>
    .venv\Scripts\python.exe ferramentas\gabarito_de_efeitos.py medir [--gravar <json>]
        [--contra <json>] [--erros]

`folhas` copia as páginas lidas do projeto e desenha cada uma em duas metades, com o número da
linha à margem e **sem as marcas do programa**; o `.txt` ao lado numera as palavras. Quem rotula
(de preferência quem não escreveu a regra) grava um `p<N>.gab` por página, só com as linhas que
têm efeito, uma por linha:

    L0: N 0-8
    L7: NI 0; N 2-5; ? 6

`N` negrito, `I` itálico, `NI` os dois, `?` fora da conta. `rotulos` prende os rótulos aos
glifos, e não ao número da palavra: a regra que parte as palavras pode mudar depois.

`digitais` tira o rótulo da fonte do PDF para as páginas já lidas por
`medir_leitura_do_italico.py ler`. Com mais de um PDF para o livro, vale o que tem o texto.

`medir` conta por palavra, com a régua do livro das outras páginas, e leva segundos. Com
`--contra`, compara com uma medida gravada e **sai com erro se algum conjunto piorou**: perdeu
mais palavras com o efeito do que achou, ou marcou mais falsos.

Tudo mora em `%LOCALAPPDATA%\AbbyChessCraft\efeitos` (texto de livro: fora do git)."""

from __future__ import annotations

import argparse
import json
import pickle
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "ferramentas"))

from comum import DADOS_DOS_LIVROS  # noqa: E402

PASTA = DADOS_DOS_LIVROS / "efeitos"
PAGINAS = PASTA / "paginas"
LIDAS = DADOS_DOS_LIVROS / "italico"
EFEITOS = ("negrito", "italico")
#: Quantas palavras um conjunto pode perder ou marcar a mais sem ser piora (`--contra`).
FOLGA = 0


# ----------------------------------------------------------------------
# As folhas e os rótulos de um projeto
# ----------------------------------------------------------------------

def folhas(args) -> int:
    from abbychess import efeitos as ef, pagina as pg
    from abbychess.projeto import ProjetoDeLivro

    projeto = ProjetoDeLivro.abrir(args.projeto)
    fonte = pg.fonte_do_projeto(projeto)
    destino = PASTA / "folhas" / args.livro
    destino.mkdir(parents=True, exist_ok=True)
    pedidas = numeros(args.paginas) if args.paginas else None
    for arquivo in sorted((Path(projeto.pasta) / "paginas").glob("p*.json")):
        n = int(arquivo.stem[1:])
        if pedidas is not None and n not in pedidas:
            continue
        pagina = projeto.carregar_modelo(n)
        boxes = [b.entry for b in pagina.boxes]
        if not boxes:
            continue
        imagem = fonte.pagina(n).convert("L")
        linhas = ef.linhas_de_palavras(boxes)
        dados = {"livro": args.livro, "pagina": n, "imagem": np.asarray(imagem),
                 "boxes": boxes, "linhas": linhas}
        (destino / f"p{n}.pkl").write_bytes(pickle.dumps(dados))
        (destino / f"p{n}.txt").write_text(_texto_das_linhas(boxes, linhas), encoding="utf-8")
        _desenhar(imagem, boxes, linhas, destino / f"p{n}")
        print(f"p{n}: {len(linhas)} linhas")
    print(destino)
    return 0


def _texto_das_linhas(boxes, linhas) -> str:
    return "\n".join(f"L{n}: " + " ".join(
        f"{k}:" + "".join(boxes[i].char or "□" for i in palavra)
        for k, palavra in enumerate(linha)) for n, linha in enumerate(linhas))


def _desenhar(imagem, boxes, linhas, destino: Path) -> None:
    """As duas metades da página, com o número de cada linha à esquerda dela."""
    tela = imagem.convert("RGB")
    pincel = ImageDraw.Draw(tela)
    letra = ImageFont.load_default(19)
    for n, linha in enumerate(linhas):
        x = min(boxes[i].x1 for palavra in linha for i in palavra)
        y = sum(boxes[p[0]].y1 + boxes[p[0]].y2 for p in linha) // (2 * len(linha))
        pincel.text((max(0, x - 38), y - 11), str(n), font=letra, fill=(0, 90, 255))
    meio = tela.height // 2
    tela.crop((0, 0, tela.width, meio + 40)).save(f"{destino}a.png")
    tela.crop((0, meio - 40, tela.width, tela.height)).save(f"{destino}b.png")


def ler_gab(texto: str) -> dict:
    """`{(linha, palavra): efeito}` de um `.gab`."""
    saida = {}
    for bruta in filter(None, map(str.strip, texto.splitlines())):
        linha, grupos = bruta.split(":", 1)
        for grupo in filter(None, map(str.strip, grupos.split(";"))):
            efeito, palavras = grupo.split(None, 1)
            if efeito not in ("N", "I", "NI", "?"):
                raise ValueError(f"efeito desconhecido em {bruta!r}")
            for k in numeros(palavras):
                saida[int(linha[1:]), k] = efeito
    return saida


def numeros(texto: str) -> list:
    """`"0-2,5"` em `[0, 1, 2, 5]`."""
    saida = []
    for parte in filter(None, re.split(r"[,\s]+", texto.strip())):
        inicio, _, fim = parte.partition("-")
        saida.extend(range(int(inicio), int(fim or inicio) + 1))
    return saida


def rotulos(args) -> int:
    origem = PASTA / "folhas" / args.livro
    validacao = set(numeros(args.validacao or ""))
    PAGINAS.mkdir(parents=True, exist_ok=True)
    for gab in sorted(origem.glob("p*.gab")):
        dados = pickle.loads((origem / f"{gab.stem}.pkl").read_bytes())
        efeitos = ler_gab(gab.read_text(encoding="utf-8"))
        linhas = dados.pop("linhas")
        sobra = [c for c in efeitos if c[0] >= len(linhas) or c[1] >= len(linhas[c[0]])]
        if sobra:
            raise SystemExit(f"{gab.name}: não há a palavra {sobra[:3]}")
        dados["palavras"] = [
            (palavra, "N" in efeito, "I" in efeito)
            for n, linha in enumerate(linhas) for k, palavra in enumerate(linha)
            if (efeito := efeitos.get((n, k), "")) != "?"]
        conjunto = "validacao" if dados["pagina"] in validacao else "ajuste"
        dados["grupo"] = f"{args.livro}/{conjunto}"
        _gravar(dados, args.livro)
    return 0


def _gravar(dados: dict, livro: str) -> None:
    destino = PAGINAS / f"{livro}-{dados['pagina']:04d}.pkl"
    destino.write_bytes(pickle.dumps(dados))
    print(f"{destino.name}: {dados['grupo']}, {len(dados['palavras'])} palavras, "
          f"{sum(p[1] for p in dados['palavras'])} em negrito, "
          f"{sum(p[2] for p in dados['palavras'])} em itálico")


# ----------------------------------------------------------------------
# As páginas dos PDFs digitais
# ----------------------------------------------------------------------

def digitais(args) -> int:
    PAGINAS.mkdir(parents=True, exist_ok=True)
    for par in args.pdf:
        livro, _, caminhos = par.partition("=")
        arquivos = sorted(LIDAS.glob(f"{livro}-global-*.pkl"))
        if not arquivos:
            print(f"{livro}: nenhuma página lida em {LIDAS}")
            continue
        primeira = pickle.loads(arquivos[0].read_bytes())
        doc = _pdf_da_pagina(caminhos.split(","), primeira)
        if doc is None:
            print(f"{livro}: nenhum dos PDFs tem o texto da página {primeira['pagina']}")
            continue
        for arquivo in arquivos:
            lida = pickle.loads(arquivo.read_bytes())
            dados = {"livro": f"{livro}-{lida['perfil']}", "pagina": lida["pagina"],
                     "imagem": lida["imagem"], "boxes": lida["boxes"],
                     "grupo": f"{livro}/{lida['perfil']}",
                     "palavras": _palavras_da_camada(doc[lida["pagina"]], lida)}
            _gravar(dados, dados["livro"])
    return 0


def _pdf_da_pagina(caminhos, lida: dict):
    """O primeiro PDF cuja página traz o texto da página lida."""
    import fitz

    for caminho in caminhos:
        doc = fitz.open(caminho)
        if lida["pagina"] < len(doc):
            texto = doc[lida["pagina"]].get_text()
            if sum(p["texto"] in texto for p in lida["palavras"]) > 0.8 * len(lida["palavras"]):
                return doc
    return None


def _palavras_da_camada(page, lida: dict) -> list:
    """As palavras lidas cujos glifos têm todos o mesmo rótulo na camada."""
    from abbychess import efeitos as ef
    from medir_efeitos import _glifos_da_camada
    from medir_leitura_do_italico import centros

    boxes = lida["boxes"]
    glifos = _glifos_da_camada(page)
    caixas = np.array([g[:4] for g in glifos])
    rotulo = []
    for x, y in centros(boxes, lida["inversa"], lida["escala"]):
        dentro = np.nonzero((caixas[:, 0] <= x) & (x <= caixas[:, 2])
                            & (caixas[:, 1] <= y) & (y <= caixas[:, 3]))[0]
        rotulo.append((glifos[dentro[0]][6], glifos[dentro[0]][5]) if len(dentro) else None)
    saida = []
    for linha in ef.linhas_de_palavras(boxes):
        for palavra in linha:
            achados = {rotulo[i] for i in palavra}
            if len(achados) == 1 and None not in achados:
                saida.append((palavra, *achados.pop()))
    return saida


# ----------------------------------------------------------------------
# A medida
# ----------------------------------------------------------------------

def medir(args) -> int:
    paginas = [pickle.loads(a.read_bytes()) for a in sorted(PAGINAS.glob(f"{args.filtro}.pkl"))]
    if not paginas:
        print(f"nenhuma página em {PAGINAS}: rode `rotulos` ou `digitais` antes")
        return 1
    contas, erros = contar(paginas)
    for grupo, conta in sorted(contas.items()):
        print(f"{grupo:22s}" + "  ".join(
            f"{e}: {c['achados']}/{c['com']} ({c['achados'] / max(1, c['com']):.1%}), "
            f"{c['falsos']} falsos em {c['sem']}" for e, c in conta.items()))
        if args.erros:
            for (efeito, tipo), exemplos in sorted(erros[grupo].items()):
                print(f"    {efeito} {tipo}: " + " ".join(exemplos[:30]))
    if args.gravar:
        args.gravar.parent.mkdir(parents=True, exist_ok=True)
        args.gravar.write_text(json.dumps(contas, ensure_ascii=False, indent=1) + "\n",
                               encoding="utf-8", newline="\n")
    if not args.contra:
        return 0
    queixas = pioras(json.loads(args.contra.read_text(encoding="utf-8")), contas)
    print("\n".join(queixas) or "nenhum conjunto piorou")
    return 2 if queixas else 0


def contar(paginas: list) -> tuple:
    """`(contas, erros)` por grupo: as palavras com o efeito que foram achadas, e as falsas."""
    from abbychess import efeitos as ef, regua_do_negrito as rn

    reguas = defaultdict(dict)
    for p in paginas:
        medidas = ef.espessuras_da_pagina(p["imagem"], p["boxes"])
        reguas[p["livro"]][p["pagina"]] = rn.regua_da_pagina(
            [b.char for b in p["boxes"]], medidas)
    contagem, erros = defaultdict(Counter), defaultdict(lambda: defaultdict(list))
    for p in paginas:
        outras = rn.juntar(r for n, r in reguas[p["livro"]].items() if n != p["pagina"])
        medidos = ef.medir_efeitos(Image.fromarray(p["imagem"]), p["boxes"], outras)
        for indices, *certos in p["palavras"]:
            texto = "".join(p["boxes"][i].char or "□" for i in indices)
            if not any(c.isalnum() for c in texto):
                continue                          # o travessão entre os nomes dos jogadores
            for efeito, certo, marcas in zip(EFEITOS, certos,
                                             (medidos.negritos, medidos.italicos)):
                marcada = 2 * sum(marcas[i] is True for i in indices) > len(indices)
                contagem[p["grupo"]][efeito, certo, marcada] += 1
                if marcada != certo:
                    tipo = "falso" if marcada else "perdido"
                    erros[p["grupo"]][efeito, tipo].append(f"p{p['pagina']}:{texto}")
    contas = {grupo: {e: {"com": c[e, True, True] + c[e, True, False],
                          "achados": c[e, True, True], "falsos": c[e, False, True],
                          "sem": c[e, False, True] + c[e, False, False]} for e in EFEITOS}
              for grupo, c in contagem.items()}
    return contas, erros


def pioras(antes: dict, agora: dict) -> list:
    """As queixas de `--contra`: cada conjunto e efeito que achou menos ou marcou mais falsos."""
    saida = []
    for grupo, conta in antes.items():
        for efeito, velha in conta.items():
            nova = agora.get(grupo, {}).get(efeito)
            if nova is None:
                saida.append(f"SUMIU {grupo} {efeito}")
                continue
            if nova["achados"] < velha["achados"] - FOLGA:
                saida.append(f"PIOROU {grupo} {efeito}: achados {velha['achados']} → "
                             f"{nova['achados']}")
            if nova["falsos"] > velha["falsos"] + FOLGA:
                saida.append(f"PIOROU {grupo} {efeito}: falsos {velha['falsos']} → "
                             f"{nova['falsos']}")
    return saida


def main(argv=None) -> int:
    for saida in (sys.stdout, sys.stderr):
        if hasattr(saida, "reconfigure"):
            saida.reconfigure(encoding="utf-8")
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    comandos = analisador.add_subparsers(dest="comando", required=True)
    c = comandos.add_parser("folhas")
    c.add_argument("--projeto", type=Path, required=True, help="use uma cópia do projeto")
    c.add_argument("--livro", required=True)
    c.add_argument("--paginas", help="os números dos arquivos p<N>.json")
    c = comandos.add_parser("rotulos")
    c.add_argument("--livro", required=True)
    c.add_argument("--validacao", help="as páginas que não entram no ajuste")
    c = comandos.add_parser("digitais")
    c.add_argument("--pdf", action="append", required=True, metavar="livro=a.pdf,b.pdf")
    c = comandos.add_parser("medir")
    c.add_argument("--filtro", default="*")
    c.add_argument("--gravar", type=Path)
    c.add_argument("--contra", type=Path)
    c.add_argument("--erros", action="store_true")
    args = analisador.parse_args(argv)
    return {"folhas": folhas, "rotulos": rotulos, "digitais": digitais,
            "medir": medir}[args.comando](args)


if __name__ == "__main__":
    raise SystemExit(main())
