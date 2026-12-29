r"""KL-1 (SPEC-ocr-comite): as linhas sintéticas para o leitor de linha.

Roda no ambiente do app (python-chess, PyMuPDF, Pillow):

    .venv\Scripts\python.exe ferramentas\comite\sintetico_de_linhas.py [--n 60000] [--semente 0]
        [--pdfs PASTA ...] [--saida PASTA] [--colar 0.7] [--parte-dos-glifos treino|validacao]

**Os textos**, em três fontes:

- **lances** gerados pelo `python-chess` (partidas de lances legais sorteados, com preferência por
  capturas e xeques), em notação algébrica com figurinas (`♘f3`, `0-0`), numeração dos livros
  (`12.♘f3 ♗e7`, `12...♘xe4`, `24 ♘f5!` em duas colunas), sinais (`! ? !? +`) e avaliações;
- **prosa** da camada de texto dos PDFs da máquina, **sem os livros do teste nem da Seleção**
  (pelo nome: Yusupov, Razuvaev/Rubinstein, Seirawan, Nunn, Aagaard e Attacking Manual; o
  *A Matter of Endgame Technique* fica, pois é o livro das linhas reais) e só com linhas de
  caracteres do alfabeto; às vezes com um lance no meio;
- **réguas de diagrama** (`8`, `a b c d e f g h`), que as linhas reais trazem às centenas.

**O desenho:** uma fonte serifada do Windows por linha (Times, Georgia, Palatino, Cambria, Book
Antiqua, Century, Garamond, Constantia, Sylfaen; normal, itálico ou negrito), com troca para a
fonte de símbolos (`NotoSansSymbols2`, `seguisym`) onde ela não tem o caractere: as figurinas
saem assim. Corpo e espaçamento sorteados; depois giro pequeno, borrão, contraste, ruído e
erosão ou dilatação, e a altura de 48 pela mesma `linhas.normalizar_imagem` das reais. **Nunca com as
fontes dos livros do teste** (não as temos: os livros usam fontes próprias embutidas).

**A colagem** (`--colar`, a chance de a linha levar recortes reais): as figurinas e os sinais vêm do
banco de `glifos_colados.py`, um estilo por linha, e o resto continua na fonte. O sorteio da
colagem é à parte: com a mesma semente, o texto, a fonte e a degradação são os da linha sem
colagem. Sem `--colar`, a saída é a de antes, byte a byte. As linhas coladas vão a `sinteticas_coladas`.

Grava no formato de `linhas.gravar_conjunto`, em `%LOCALAPPDATA%\AbbyChessCraft\comite\linhas\
sinteticas\<semente>`: só pixels gerados e textos curtos, fora do git.
"""

from __future__ import annotations

import argparse
import itertools
import json
import random
import sys
from functools import lru_cache
from pathlib import Path
from typing import Callable, Dict, List, NamedTuple, Optional, Sequence

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import glifos_colados as gc  # noqa: E402
import linhas as ln  # noqa: E402

sys.path.insert(0, str(AQUI.parents[1]))
from abbychess.comite import marcador as mc  # noqa: E402

FONTES = Path(r"C:\Windows\Fonts")
FAMILIAS = (("times.ttf", "timesi.ttf", "timesbd.ttf"), ("georgia.ttf", "georgiai.ttf", "georgiab.ttf"),
            ("pala.ttf", "palai.ttf", "palab.ttf"), ("cambria.ttc", "cambriai.ttf", "cambriab.ttf"),
            ("BOOKOS.TTF", "BOOKOSI.TTF", "BOOKOSB.TTF"), ("CENTURY.TTF",), ("GARA.TTF", "GARAIT.TTF", "GARABD.TTF"),
            ("constan.ttf", "constani.ttf", "constanb.ttf"), ("sylfaen.ttf",))
SIMBOLOS = (Path(r"C:\Python-Chess2\PyBoxEditor_Tkinter\assets\fonts\NotoSansSymbols2-Regular.ttf"),
            FONTES / "seguisym.ttf", FONTES / "segoeui.ttf")
LIVROS_PROIBIDOS = ("yusupov", "razuvaev", "rubinstein", "seirawan", "nunn", "attacking manual",
                    "chess evolution")
LIVRO_PERMITIDO_DO_AAGAARD = "matter of endgame technique"
FIGURINAS = {"K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘"}
SINAIS = ("!", "?", "!?", "?!", "!!", "")
AVALIACOES = ("±", "∓", "=", "∞", "+-", "-+", "⩲", "⩱")


# ----------------------------------------------------------------------
# Os textos
# ----------------------------------------------------------------------

def pdf_proibido(nome: str) -> bool:
    nome = nome.lower()
    if "aagaard" in nome and LIVRO_PERMITIDO_DO_AAGAARD not in nome:
        return True
    return any(livro in nome for livro in LIVROS_PROIBIDOS)


def linhas_de_prosa(pdfs: Sequence[Path], letras: str, maximo_por_livro: int = 4000,
                    semente: int = 0) -> List[str]:
    """As linhas da camada de texto dos PDFs permitidos, só com caracteres do alfabeto."""
    import fitz  # noqa: PLC0415

    permitidas = set(letras)
    gerador = random.Random(semente)
    saida = []
    for pdf in pdfs:
        if pdf_proibido(pdf.name):
            continue
        try:
            documento = fitz.open(pdf)
        except (RuntimeError, ValueError):
            continue
        boas = []
        for pagina in documento:
            for bruta in pagina.get_text().splitlines():
                texto = " ".join(bruta.split())
                if 12 <= len(texto) <= 90 and set(texto) <= permitidas and \
                        sum(c.isalpha() for c in texto) >= 0.6 * len(texto):
                    boas.append(texto)
        gerador.shuffle(boas)
        saida.extend(boas[:maximo_por_livro])
    return saida


def lance_em_texto(san: str) -> str:
    san = san.replace("O-O-O", "0-0-0").replace("O-O", "0-0")
    return FIGURINAS.get(san[0], "") + san[1:] if san[0] in FIGURINAS else san


def partida(gerador: random.Random, lances: int) -> List[str]:
    """Lances legais sorteados (capturas e xeques pesam mais), em texto com figurinas."""
    import chess  # noqa: PLC0415

    tabuleiro = chess.Board()
    saida = []
    for _ in range(lances):
        legais = list(tabuleiro.legal_moves)
        if not legais:
            break
        pesos = [3 if tabuleiro.is_capture(m) or tabuleiro.gives_check(m) else 1 for m in legais]
        lance = gerador.choices(legais, pesos)[0]
        saida.append(lance_em_texto(tabuleiro.san(lance)))
        tabuleiro.push(lance)
    return saida


def linha_de_lances(gerador: random.Random) -> str:
    """Um trecho de partida, numa das formas dos livros."""
    lances = partida(gerador, gerador.randint(6, 60))
    inicio = gerador.randrange(0, max(1, len(lances) - 2))
    numero = inicio // 2 + 1
    forma = gerador.random()
    if forma < 0.25:  # duas colunas: "24 ♘f5! ♗e7"
        par = lances[inicio - inicio % 2:inicio - inicio % 2 + 2]
        par[0] += gerador.choice(SINAIS) if gerador.random() < 0.3 else ""
        return f"{numero}   " + "   ".join(par)
    pedacos = []
    for i, lance in enumerate(lances[inicio:inicio + gerador.randint(2, 9)], start=inicio):
        marca = gerador.choice(SINAIS) if gerador.random() < 0.2 else ""
        if i % 2 == 0:
            pedacos.append(f"{i // 2 + 1}.{lance}{marca}")
        elif not pedacos:
            pedacos.append(f"{i // 2 + 1}...{lance}{marca}")
        else:
            pedacos.append(f"{lance}{marca}")
    texto = " ".join(pedacos)
    if gerador.random() < 0.15:
        texto += " " + gerador.choice(AVALIACOES)
    return texto


def linha_de_regua(gerador: random.Random) -> str:
    if gerador.random() < 0.6:
        return str(gerador.randint(1, 8))
    return gerador.choice(["a b c d e f g h", "abcdefgh", "a", "h"])


def misturar(prosa: str, gerador: random.Random) -> str:
    """A prosa com um lance no meio, como nos comentários."""
    palavras = prosa.split()
    if len(palavras) < 4:
        return prosa
    lance = next((p for p in linha_de_lances(gerador).split() if any(c.isalpha() for c in p)), "♘f3")
    palavras.insert(gerador.randrange(1, len(palavras)), lance)
    return " ".join(palavras)


def sortear_texto(gerador: random.Random, prosa: Sequence[str]) -> str:
    sorte = gerador.random()
    if sorte < 0.35 or not prosa:
        return linha_de_lances(gerador)
    if sorte < 0.42:
        return linha_de_regua(gerador)
    texto = gerador.choice(prosa)
    return misturar(texto, gerador) if gerador.random() < 0.2 else texto


# ----------------------------------------------------------------------
# O desenho
# ----------------------------------------------------------------------

@lru_cache(maxsize=256)
def fonte(caminho: str, corpo: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(caminho, corpo)


@lru_cache(maxsize=8192)
def tem(caminho: str, caractere: str) -> bool:
    """A fonte desenha o caractere (e não o glifo de falta)."""
    f = fonte(caminho, 32)
    falta = bytes(f.getmask("\U0010fffd"))
    mascara = f.getmask(caractere)
    return caractere.isspace() or (mascara.getbbox() is not None and bytes(mascara) != falta)


def pedacos(texto: str, principal: str) -> List[tuple]:
    """O texto em trechos (texto, fonte), trocando para a de símbolos onde a principal não tem."""
    saida: List[tuple] = []
    for c in texto:
        caminho = principal if tem(principal, c) else next(
            (str(s) for s in SIMBOLOS if s.exists() and tem(str(s), c)), principal)
        if saida and saida[-1][1] == caminho:
            saida[-1] = (saida[-1][0] + c, caminho)
        else:
            saida.append((c, caminho))
    return saida


class Colagem(NamedTuple):
    """O banco dos recortes reais, o sorteio próprio da colagem e a chance de a linha levar recortes."""

    banco: gc.Banco
    sorteio: random.Random
    chance: float


def dispor(trechos: Sequence[tuple], corpo: int, algarismo: float, colagem: Optional[Colagem]) -> List[tuple]:
    """(texto, fonte, glifo colado ou None), na ordem da linha. Sem colagem, os trechos como estão."""
    if colagem is None or colagem.sorteio.random() >= colagem.chance:
        return [(trecho, caminho, None) for trecho, caminho in trechos]
    estilo, saida = colagem.banco.sortear_estilo(colagem.sorteio), []
    for trecho, caminho in trechos:
        for de_xadrez, grupo in itertools.groupby(trecho, key=mc.de_xadrez):
            if not de_xadrez:
                saida.append(("".join(grupo), caminho, None))
                continue
            saida.extend((c, caminho, gc.preparar(colagem.banco, c, estilo, fonte(caminho, corpo), algarismo,
                                                  colagem.sorteio)) for c in grupo)
    return saida


def desenhar(texto: str, gerador: random.Random, colagem: Optional[Colagem] = None) -> tuple:
    """(imagem na altura do leitor, `[posição, x0, y0, x1, y1]` de cada glifo de xadrez)."""
    familia = gerador.choice([f for f in FAMILIAS if (FONTES / f[0]).exists()])
    principal = str(FONTES / gerador.choice([f for f in familia if (FONTES / f).exists()]))
    corpo = gerador.randint(26, 40)
    algarismo = gc.medida_da_fonte(fonte(principal, corpo), "8")[1]
    trechos = dispor(pedacos(texto, principal), corpo, algarismo, colagem)
    avancos = [g.avanco if g else fonte(c, corpo).getlength(t) for t, c, g in trechos]
    largura = int(sum(avancos)) + 2 * corpo
    altura = int(corpo * gerador.uniform(1.35, 1.8))
    imagem = Image.new("L", (max(32, largura), altura), gerador.randint(238, 255))
    desenho = ImageDraw.Draw(imagem)
    x, base = corpo // 2 + gerador.randint(0, 8), int(altura * gerador.uniform(0.72, 0.8))
    tinta = gerador.randint(0, 60)
    caixas, posicao = [], 0
    for (trecho, caminho, glifo), avanco in zip(trechos, avancos):
        f = fonte(caminho, corpo)
        if glifo is None:
            desenho.text((x, base), trecho, fill=tinta, font=f, anchor="ls")
            caixas.extend(caixas_de_xadrez(trecho, f, x, base, posicao))
        else:
            caixas.append([posicao, *colar(imagem, glifo, x, base, tinta)])
        x += avanco
        posicao += len(trecho)
    vizinhas(desenho, principal, corpo, base, altura, largura, tinta, gerador)
    return degradar(np.asarray(imagem), gerador, caixas)


def colar(imagem: Image.Image, glifo: gc.Colado, x: float, base: int, tinta: int) -> tuple:
    """Pinta a máscara do recorte com a tinta da linha; devolve a caixa dela."""
    x0, y0 = round(x) + glifo.antes, base + glifo.topo
    alto, largo = glifo.mascara.shape
    imagem.paste(tinta, (x0, y0, x0 + largo, y0 + alto), Image.fromarray(glifo.mascara))
    return x0, y0, x0 + largo, y0 + alto


def caixas_de_xadrez(trecho: str, f: ImageFont.FreeTypeFont, x: float, base: int, posicao: int) -> List[list]:
    """A caixa da tinta de cada glifo de xadrez do trecho desenhado em (x, base)."""
    saida = []
    for j, c in enumerate(trecho):
        if mc.de_xadrez(c):
            x0, y0, x1, y1 = f.getbbox(c, anchor="ls")
            dx = x + f.getlength(trecho[:j])
            saida.append([posicao + j, dx + x0, base + y0, dx + x1, base + y1])
    return saida


def vizinhas(desenho, principal: str, corpo: int, base: int, altura: int, largura: int, tinta: int,
             gerador: random.Random) -> None:
    """As pontas das linhas de cima e de baixo, que o recorte justo das reais também pega."""
    f = fonte(principal, corpo)
    entrelinha = altura * gerador.uniform(0.95, 1.15)
    texto = " ".join(gerador.choice(("gypsum", "quick jog", "the play", "Ag ff", "hold", "jump")) for _ in range(12))
    if gerador.random() < 0.5:
        desenho.text((gerador.randint(0, 20), base - entrelinha), texto, fill=tinta, font=f, anchor="ls")
    if gerador.random() < 0.35:
        desenho.text((gerador.randint(0, 20), base + entrelinha), texto, fill=tinta, font=f, anchor="ls")


def degradar(imagem: np.ndarray, gerador: random.Random, caixas: Sequence[list] = ()) -> tuple:
    """A imagem degradada na altura do leitor, e as caixas levadas junto (o giro e a escala)."""
    ruido = np.random.default_rng(gerador.randrange(2 ** 32))
    h, w = imagem.shape
    cantos = [np.array([[x0, y0], [x1, y0], [x0, y1], [x1, y1]], dtype=np.float64) for _k, x0, y0, x1, y1 in caixas]
    if gerador.random() < 0.5:
        m = cv2.getRotationMatrix2D((w / 2, h / 2), gerador.uniform(-1.2, 1.2), 1.0)
        imagem = cv2.warpAffine(imagem, m, (w, h), borderValue=int(imagem[0, 0]))
        cantos = [c @ m[:, :2].T + m[:, 2] for c in cantos]
    if gerador.random() < 0.5:
        imagem = cv2.GaussianBlur(imagem, (0, 0), gerador.uniform(0.3, 1.1))
    if gerador.random() < 0.3:
        nucleo = np.ones((2, 2), np.uint8)
        imagem = cv2.erode(imagem, nucleo) if gerador.random() < 0.5 else cv2.dilate(imagem, nucleo)
    f = imagem.astype(np.float32)
    f = (f - 128) * gerador.uniform(0.75, 1.2) + 128 + gerador.uniform(-20, 20)
    f += ruido.normal(0, gerador.uniform(0, 9), f.shape)
    imagem = ln.normalizar_imagem(np.clip(f, 0, 255).astype(np.uint8))
    retas = [(c[:, 0].min(), c[:, 1].min(), c[:, 0].max(), c[:, 1].max()) for c in cantos]
    escaladas = mc.escalar(retas, (h, w), imagem.shape)
    alto, largo = imagem.shape
    novas = [[k[0], max(0, x0), max(0, y0), min(largo, x1), min(alto, y1)]
             for k, (x0, y0, x1, y1) in zip(caixas, escaladas)]
    return imagem, [c for c in novas if c[3] > c[1] and c[4] > c[2]]


def gerar(n: int, prosa: Sequence[str], semente: int,
          progresso: Optional[Callable[[int], None]] = None, colagem: Optional[Colagem] = None) -> tuple:
    gerador = random.Random(semente)
    imagens, registros = [], []
    for i in range(n):
        texto = sortear_texto(gerador, prosa)
        imagem, caixas = desenhar(texto, gerador, colagem)
        imagens.append(imagem)
        registros.append({"texto": texto, "parte": "treino", "xadrez": caixas})
        if progresso and (i + 1) % 5000 == 0:
            progresso(i + 1)
    return imagens, registros


def banco_do_pacote(parte: str) -> gc.Banco:
    """O banco de glifos do pacote mais novo, sem os recusados da KC4 da mesma partição."""
    import empacotar as ep  # noqa: PLC0415

    base = ln.pasta_base()
    pacote = max((base / "dados").iterdir(), key=lambda p: (p / "pacote.json").stat().st_mtime)
    particao = json.loads((pacote / "pacote.json").read_text(encoding="utf-8"))["sha256_da_particao"]
    return gc.montar(pacote, ep.pasta_de_origem(), mc.GLIFOS_DE_XADREZ, parte=int(parte == "validacao"),
                     fora=gc.recusados(base / "kc4" / particao))


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--n", type=int, default=60_000)
    analisador.add_argument("--semente", type=int, default=0)
    analisador.add_argument("--pdfs", type=Path, nargs="*",
                            default=[Path(r"C:\Python-Chess2\ChessVisionOFF_Puro\PDF")])
    analisador.add_argument("--reais", type=Path, default=ln.pasta_base() / "linhas" / "reais")
    analisador.add_argument("--saida", type=Path, default=None)
    analisador.add_argument("--colar", type=float, default=0.0,
                            help="a chance de a linha levar recortes reais nas figurinas e nos sinais")
    analisador.add_argument("--parte-dos-glifos", choices=("treino", "validacao"), default="treino")
    args = analisador.parse_args(argv)
    letras = ln.ler_conjunto(args.reais)["alfabeto"]
    arquivos = sorted(p for pasta in args.pdfs for p in pasta.glob("*.pdf"))
    prosa = linhas_de_prosa(arquivos, letras, semente=args.semente)
    usados = sorted(p.name for p in arquivos if not pdf_proibido(p.name))
    colagem = None
    if args.colar > 0:
        colagem = Colagem(banco_do_pacote(args.parte_dos_glifos), random.Random(f"colagem-{args.semente}"), args.colar)
    imagens, registros = gerar(args.n, prosa, args.semente, lambda k: print(f"{k} linhas", flush=True), colagem)
    fora = sorted({c for r in registros for c in r["texto"]} - set(letras))
    saida = args.saida or ln.pasta_base() / "linhas" / ("sinteticas_coladas" if colagem else "sinteticas") / str(args.semente)
    extra = {"origem": "sintético", "semente": args.semente, "alfabeto": letras, "linhas_de_prosa": len(prosa),
             "pdfs_usados": len(usados), "pdfs_proibidos": sorted(p.name for p in arquivos if pdf_proibido(p.name)),
             "caracteres_fora_do_alfabeto": fora}
    if colagem:
        extra["colagem"] = {"chance": args.colar, "parte": args.parte_dos_glifos, **colagem.banco.resumo()}
    ln.gravar_conjunto(saida, imagens, registros, extra)
    print(json.dumps({k: v for k, v in extra.items() if k not in ("alfabeto",)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
