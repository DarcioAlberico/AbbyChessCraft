r"""A leitura de um livro russo contra a camada de um PDF digital (R0 do `plans/plano-russo.md`).

    .venv\Scripts\python.exe ferramentas\medir_russo.py ler --pdf "<livro.pdf>" --livro kasparov1
        --conjunto ajuste --paginas 60,146,291,430 [--perfis limpo,escaneado]
    .venv\Scripts\python.exe ferramentas\medir_russo.py medir [--modelo PASTA] [--gravar]
    .venv\Scripts\python.exe ferramentas\medir_russo.py folha --pdf "<escaneado.pdf>" ...

`ler` é a parte lenta (perto de um minuto por página) e guarda cada página lida, sem o leitor de
linha, em `%LOCALAPPDATA%\AbbyChessCraft\russo` (texto de livro: fora do git). `medir` confere as
páginas guardadas, em segundos; com `--modelo`, lê também cada linha com o leitor de linha daquela
pasta, sozinho, para dizer até onde o encaixe pode chegar. `folha` sorteia linhas de livros
escaneados, já com a leitura do modelo, numa página HTML para o usuário conferir; `conferir` faz
as contas do JSON que ela baixa.

**As contas**, por linha impressa e separadas em `prosa` e `lances` (a linha com a fonte dos
lances): `cer`, os erros de caractere sem contar os espaços, as figurinas e os sinais de avaliação;
`gemeas`, quantos deles são só a letra do outro alfabeto com o mesmo desenho (`с` e `c`);
`espacos`, os espaços perdidos ou a mais sobre os impressos; `figurinas`, as certas e o total; e
`perfeitas`, as linhas sem erro nenhum.
"""

from __future__ import annotations

import argparse
import base64
import datetime
import html
import io
import json
import pickle
import random
import re
import sys
import tempfile
import time
from collections import Counter, defaultdict
from dataclasses import astuple, dataclass
from pathlib import Path

import numpy as np
from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "ferramentas"))

from comum import DADOS_DOS_LIVROS, destino_da_medida, estado_do_git  # noqa: E402

CACHE = DADOS_DOS_LIVROS / "russo"
#: A figurina de cada código da fonte `ChessHBNormal`; `Q` e `R` nela são sinais (+−, −+).
FONTE_DAS_FIGURINAS = {"K": "♔", "I": "♕", "G": "♖", "E": "♗", "C": "♘"}
#: O sinal de avaliação: casa com até dois caracteres quaisquer, e não conta.
SINAL = "¤"
FIGURINAS = "♔♕♖♗♘♙"
_BRANCAS = str.maketrans("♚♛♜♝♞♟", FIGURINAS)
#: O lance com a letra da peça ("Крe8", "Фc3–c7+"), do livro sem figurinas (R7).
LANCE_COM_LETRA = re.compile(r"(?<!\w)(?:Кр|[ФЛСК])[a-h]?[1-8]?[:x×]?[a-h][1-8]")
_IGUAIS = str.maketrans({"×": "x", "\xad": "-", "–": "-", "—": "-", "…": "...", "“": '"', "”": '"',
                         "„": '"', "’": "'", "‘": "'"})
#: As letras cirílicas com o desenho de uma latina.
_GEMEAS = str.maketrans("аеорсухАВЕКМНОРСТУХ", "aeopcyxABEKMHOPCTYX")


def normal(texto: str) -> str:
    """Traços, reticências e aspas num desenho só, as figurinas brancas e um espaço por vão."""
    return " ".join(texto.translate(_IGUAIS).translate(_BRANCAS).split())


def alinhar(certo: str, lido: str) -> list:
    """Os pares `(do certo, do lido)` do alinhamento de menor custo; "" onde falta um lado. O
    sinal engole de graça até dois caracteres."""
    n, m = len(certo), len(lido)
    custo = np.zeros((n + 1, m + 1), int)
    custo[0] = np.arange(m + 1)
    for i, c in enumerate(certo, 1):
        sinal = c == SINAL
        for j in range(m + 1):
            opcoes = [custo[i - 1, j] + (not sinal)]
            if j:
                opcoes += [custo[i, j - 1] + 1,
                           custo[i - 1, j - 1] + (not sinal and c != lido[j - 1])]
            if sinal and j > 1:
                opcoes.append(custo[i - 1, j - 2])
            custo[i, j] = min(opcoes)
    return _voltar(custo, certo, lido)


def _voltar(custo, certo: str, lido: str) -> list:
    i, j, pares = len(certo), len(lido), []
    while i or j:
        c = certo[i - 1] if i else ""
        sinal = c == SINAL
        if i and j and custo[i, j] == custo[i - 1, j - 1] + (not sinal and c != lido[j - 1]):
            pares.append((c, lido[j - 1]))
            i, j = i - 1, j - 1
        elif sinal and j > 1 and custo[i, j] == custo[i - 1, j - 2]:
            pares.append((c, lido[j - 2:j]))
            i, j = i - 1, j - 2
        elif i and custo[i, j] == custo[i - 1, j] + (not sinal):
            pares.append((c, ""))
            i -= 1
        else:
            pares.append(("", lido[j - 1]))
            j -= 1
    return pares[::-1]


# ------------------------------------------------------------------ o gabarito

@dataclass
class Linha:
    """Uma linha impressa: o texto com as figurinas, a caixa em pontos e se é de lances."""

    texto: str
    caixa: tuple
    lances: bool


def linhas_da_camada(page) -> list:
    """As linhas da página, sem os diagramas. Os pedaços da mesma linha na mesma coluna se
    juntam: o PDF parte a linha justificada nos vãos."""
    meio, linhas = page.rect.width / 2, []
    for bloco in page.get_text("dict")["blocks"]:
        for pedaco in bloco.get("lines", []):
            if any("Diagram" in s["font"] for s in pedaco["spans"]):
                continue
            texto = "".join(_do_trecho(s) for s in pedaco["spans"])
            if texto.strip():
                lances = (any(s["font"].startswith("Chess") for s in pedaco["spans"])
                          or LANCE_COM_LETRA.search(texto) is not None)
                _juntar(linhas, (pedaco["bbox"][0] + pedaco["bbox"][2]) / 2 > meio,
                        pedaco["bbox"], texto, lances)
    return [Linha(" ".join(t for _x, t in sorted(g["partes"])), tuple(g["caixa"]), g["lances"])
            for g in linhas]


def _do_trecho(span) -> str:
    if span["font"] != "ChessHBNormal":
        return span["text"]
    return "".join(FONTE_DAS_FIGURINAS.get(c, c if c.isspace() else SINAL) for c in span["text"])


def _juntar(linhas: list, direita: bool, caixa, texto: str, lances: bool) -> None:
    x1, y1, x2, y2 = caixa
    for g in linhas:
        if g["direita"] is direita and abs(g["caixa"][1] - y1) < 3:
            a = g["caixa"]
            g["caixa"] = [min(a[0], x1), min(a[1], y1), max(a[2], x2), max(a[3], y2)]
            g["partes"].append((x1, texto))
            g["lances"] |= lances
            return
    linhas.append({"direita": direita, "caixa": [x1, y1, x2, y2], "partes": [(x1, texto)],
                   "lances": lances})


# ------------------------------------------------------------------ ler

def ler(args) -> int:
    import fitz

    from abbychess import pagina as pg, servidor_de_leitura as sl, trama
    from abbychess.leitor import LeitorDoLivro
    from medir_efeitos import PERFIS, degradar

    CACHE.mkdir(parents=True, exist_ok=True)
    doc, fonte = fitz.open(args.pdf), pg.FonteDePaginas(args.pdf)
    leitor = LeitorDoLivro.com_modelos_globais(tempfile.mkdtemp())
    leitor.linha = None                             # quem encaixa a linha é o `medir`
    sl.uma_thread_na_rede()
    for perfil in args.perfis.split(","):
        for numero in map(int, args.paginas.split(",")):
            arquivo = CACHE / f"{args.livro}-{perfil}-{numero:04d}.pkl"
            if arquivo.exists():
                continue
            inteira = fonte.pagina(numero - 1)
            imagem, inversa = degradar(inteira, PERFIS[perfil], semente=numero)
            t0 = time.perf_counter()
            lida = sl.ler_pagina(imagem.convert("L"), [], [], leitor)
            segundos = time.perf_counter() - t0
            arquivo.write_bytes(pickle.dumps({
                "livro": args.livro, "conjunto": args.conjunto, "perfil": perfil,
                "pagina": numero, "segundos": segundos, "boxes": lida.boxes,
                "espacos": lida.espacos, "italicos": lida.italicos, "negritos": lida.negritos,
                "imagem": np.asarray(trama.sem_trama(imagem.convert("L"))), "inversa": inversa,
                "escala": inteira.width / doc[numero - 1].rect.width,
                "linhas": [astuple(x) for x in linhas_da_camada(doc[numero - 1])]}))
            print(arquivo.name, len(lida.boxes), "boxes", f"{segundos:.0f} s", flush=True)
    return 0


# ------------------------------------------------------------------ medir

def texto_das_linhas(dados: dict) -> list:
    """O que o programa leu em cada linha do gabarito, com os espaços dele."""
    from medir_leitura_do_italico import centros

    boxes, c = dados["boxes"], centros(dados["boxes"], dados["inversa"], dados["escala"])
    comecos = _comecos_de_palavra(boxes, dados["espacos"])
    saida = []
    for linha in dados["linhas"]:
        x1, y1, x2, y2 = linha.caixa
        dela = sorted(np.nonzero((c[:, 0] >= x1 - 1) & (c[:, 0] <= x2 + 1)
                                 & (c[:, 1] >= y1) & (c[:, 1] <= y2))[0], key=lambda i: c[i][0])
        saida.append("".join((" " if i in comecos else "") + (boxes[i].char or "□")
                             for i in dela))
    return saida


def _comecos_de_palavra(boxes, espacos) -> set:
    """Os índices dos boxes que começam uma palavra no texto do programa."""
    from abbychess import texto as tx

    pagina = tx.pagina_avulsa(list(boxes))
    onde = {b.gid: i for i, b in enumerate(pagina.boxes)}
    pagina.espacos = frozenset(pagina.boxes[i].gid for i in espacos)
    return {onde[palavra[0]] for linha in tx.linhas_dos_gids(pagina) for palavra in linha
            if palavra}


def conferir_linha(certo: str, lido: str) -> Counter:
    """As contas de uma linha."""
    certo, lido = normal(certo), normal(lido)
    juntos = [t.replace(" ", "") for t in (certo, lido)]
    conta = Counter(linhas=1, impressos=certo.count(" "))
    for c, x in alinhar(*juntos):
        if c and c in FIGURINAS:
            conta["figurinas"] += 1
            conta["figurinas_certas"] += c == x
        elif c != SINAL:
            conta["letras"] += bool(c)
            conta["erros"] += c != x
            conta["gemeas"] += c != x and c.translate(_GEMEAS) == x.translate(_GEMEAS)
            conta["figurinas_falsas"] += bool(x) and x in FIGURINAS
    conta["espacos"] = len(_vaos(certo, lido))
    conta["perfeitas"] = not (conta["erros"] or conta["espacos"]
                              or conta["figurinas"] != conta["figurinas_certas"])
    return conta


def _vaos(certo: str, lido: str) -> set:
    """Os vãos com espaço num lado só, pelo lugar entre as letras que casaram."""
    def depois_de(texto):
        letras, vaos = 0, set()
        for c in texto:
            if c == " ":
                vaos.add(letras)
            else:
                letras += 1
        return vaos

    no_certo, no_lido, i, j, traducao = depois_de(certo), depois_de(lido), 0, 0, {0: 0}
    for c, x in alinhar(certo.replace(" ", ""), lido.replace(" ", "")):
        i, j = i + len(c), j + len(x)
        if x:
            traducao[j] = i
    return no_certo ^ {traducao.get(k, -k) for k in no_lido}


def resumo(contas: list) -> dict:
    """As taxas da soma das contas, sem texto de livro."""
    t = sum(contas, Counter())
    return {"linhas": t["linhas"], "letras": t["letras"],
            "cer": round(t["erros"] / max(1, t["letras"]), 4),
            "cer_com_espacos": round((t["erros"] + t["espacos"])
                                     / max(1, t["letras"] + t["impressos"]), 4),
            "gemeas": round(t["gemeas"] / max(1, t["letras"]), 4),
            "espacos": round(t["espacos"] / max(1, t["impressos"]), 4),
            "figurinas": [t["figurinas_certas"], t["figurinas"]],
            "figurinas_falsas": t["figurinas_falsas"],
            "perfeitas": round(t["perfeitas"] / max(1, t["linhas"]), 4)}


def _pelo_modelo(dados: dict, leitor) -> list:
    """O que o leitor de linha lê em cada linha do gabarito, recortada da página."""
    import cv2

    direta = cv2.invertAffineTransform(np.asarray(dados["inversa"]))
    saida = []
    for linha in dados["linhas"]:
        x1, y1, x2, y2 = (v * dados["escala"] for v in linha.caixa)
        cantos = np.array([[x, y, 1.0] for x in (x1 - 6, x2 + 6) for y in (y1, y2)]) @ direta.T
        (a, b), (c, d) = cantos.min(0).round().astype(int), cantos.max(0).round().astype(int)
        saida.append("".join(x.char for x in leitor.ler(
            dados["imagem"][max(0, b):d, max(0, a):c])))
    return saida


def _rede():
    """A rede de glifos, para ler as figurinas que o encaixe separa."""
    from abbychess.leitor import LeitorDoLivro

    if not _REDE:
        _REDE.append(LeitorDoLivro.com_modelos_globais(tempfile.mkdtemp()))
    return _REDE[0]


_REDE: list = []


def encaixada(dados: dict, leitor) -> dict:
    """A página guardada com a prosa lida pela linha, pelo mesmo caminho do servidor."""
    from types import SimpleNamespace

    rede = _rede()
    rede.linha, rede.linhas = leitor, {"ru": leitor}
    from abbychess import efeitos as ef, letra_pela_palavra as lp, servidor_de_leitura as sl

    boxes, imagem = list(dados["boxes"]), Image.fromarray(dados["imagem"])
    efeitos = SimpleNamespace(italicos=list(dados["italicos"]), negritos=list(dados["negritos"]))
    da_linha = sl._ler_o_italico(imagem, boxes, efeitos, rede, [], "ru")
    return {**dados, "boxes": boxes, "encaixe": da_linha, "espacos": sl._espacos(
        ef, lp, imagem, boxes, efeitos.italicos, da_linha.espacos)}


def medir(args) -> int:
    leitores = {"programa": texto_das_linhas}
    if args.modelo:
        from abbychess.leitor_de_linha import LeitorDeLinha

        modelo = LeitorDeLinha(args.modelo)
        leitores["modelo"] = lambda dados: _pelo_modelo(dados, modelo)
        leitores["encaixe"] = lambda dados: texto_das_linhas(encaixada(dados, modelo))
    grupos, segundos = defaultdict(list), []
    for arquivo in sorted(CACHE.glob(f"{args.filtro}.pkl")):
        dados = pickle.loads(arquivo.read_bytes())
        dados["linhas"] = [Linha(*x) for x in dados["linhas"]]
        segundos.append(dados["segundos"])
        for quem, ler_linhas in leitores.items():
            for linha, lido in zip(dados["linhas"], ler_linhas(dados)):
                tipo = "lances" if linha.lances else "prosa"
                grupos[dados["conjunto"], dados["perfil"], quem, tipo].append(
                    conferir_linha(linha.texto, lido))
    if not grupos:
        print(f"nenhuma página lida em {CACHE}: rode `ler` antes")
        return 1
    saida = {"data": datetime.date.today().isoformat(), "git": estado_do_git(),
             "paginas": len(segundos), "segundos_por_pagina_p50": round(float(np.median(segundos)), 1),
             "grupos": {"/".join(chave): resumo(g) for chave, g in sorted(grupos.items())}}
    for nome, r in saida["grupos"].items():
        print(f"{nome:36s} {r['linhas']:4d} linhas  cer {r['cer']:6.2%} (gêmeas {r['gemeas']:.2%},"
              f" com espaços {r['cer_com_espacos']:.2%})"
              f"  espaços {r['espacos']:6.2%}  figurinas {r['figurinas'][0]}/{r['figurinas'][1]}"
              f" (falsas {r['figurinas_falsas']})  perfeitas {r['perfeitas']:.0%}")
    if args.gravar:
        destino = destino_da_medida(saida["data"], args.nome)
        destino.write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n",
                           encoding="utf-8", newline="\n")
        print(destino)
    return 0


# ------------------------------------------------------------------ a folha

def linhas_do_escaneado(tons: np.ndarray) -> list:
    """As caixas das linhas de texto da página, coluna por coluna, pela tinta: fora os diagramas
    e o que tem altura de outra coisa."""
    tinta, caixas = tons < 128, []
    for x1, x2 in _colunas(tinta):
        faixas = _faixas(tinta[:, x1:x2].any(1))
        if not faixas:
            continue
        altura = np.median([b - a for a, b in faixas])
        for a, b in faixas:
            xs = np.nonzero(tinta[a:b, x1:x2].any(0))[0]
            if 0.7 * altura <= b - a <= 1.5 * altura and xs[-1] - xs[0] > 0.5 * (x2 - x1):
                caixas.append((x1 + int(xs[0]), a, x1 + int(xs[-1]) + 1, b))
    return caixas


def _colunas(tinta) -> list:
    """As duas colunas, partidas no vão mais limpo perto do meio; uma só, se ele não há."""
    largura = tinta.shape[1]
    meio = tinta[:, int(0.42 * largura):int(0.58 * largura)].sum(0)
    if meio.min() > 0.01 * tinta.shape[0]:
        return [(0, largura)]
    limpos = np.nonzero(meio == meio.min())[0]
    corte = int(0.42 * largura) + int(np.median(limpos))
    return [(0, corte), (corte, largura)]


def _faixas(com_tinta) -> list:
    """`(começo, fim)` de cada trecho seguido com tinta, sem os de poucos pixels."""
    bordas = np.flatnonzero(np.diff(np.concatenate([[0], com_tinta.astype(int), [0]])))
    return [(int(a), int(b)) for a, b in zip(bordas[::2], bordas[1::2]) if b - a >= 12]


def folha(args) -> int:
    from abbychess import pagina as pg
    from abbychess.leitor_de_linha import LeitorDeLinha

    leitor, sorteio, linhas = LeitorDeLinha(args.modelo), random.Random(7), []
    por_livro = args.linhas // len(args.pdf)
    for caminho in args.pdf:
        fonte, dele = pg.FonteDePaginas(caminho), []
        for indice in sorted(sorteio.sample(range(20, fonte.total - 20), args.paginas)):
            tons = np.asarray(fonte.pagina(indice).convert("L"))
            dele += [(indice, tons, caixa) for caixa in linhas_do_escaneado(tons)]
        for indice, tons, (x1, y1, x2, y2) in sorteio.sample(dele, min(por_livro, len(dele))):
            recorte = np.ascontiguousarray(tons[max(0, y1 - 8):y2 + 8, max(0, x1 - 8):x2 + 8])
            imagem = io.BytesIO()
            Image.fromarray(recorte).save(imagem, "PNG")
            linhas.append({"livro": Path(caminho).stem, "pagina": indice, "caixa": [x1, y1, x2, y2],
                           "lido": "".join(x.char for x in leitor.ler(recorte)),
                           "imagem": base64.b64encode(imagem.getvalue()).decode("ascii")})
    CACHE.mkdir(parents=True, exist_ok=True)
    destino = CACHE / "folha.html"
    destino.write_text(montar_folha(linhas), encoding="utf-8", newline="\n")
    print(destino, len(linhas), "linhas")
    return 0


def montar_folha(linhas: list) -> str:
    """A página HTML, com as imagens dentro, na forma da folha do itálico."""
    from folha_do_italico import _FOLHA

    corpo = "".join(
        f'<section><p>{k} · {html.escape(x["livro"])}, p. {x["pagina"] + 1}</p>'
        f'<img alt="" src="data:image/png;base64,{x["imagem"]}">'
        f'<input data-k="{k}" value="{html.escape(x["lido"], quote=True)}" lang="ru" '
        f'aria-label="Texto da linha {k}" spellcheck="false"></section>'
        for k, x in enumerate(linhas, 1))
    dados = json.dumps([{c: x[c] for c in ("livro", "pagina", "caixa", "lido")} for x in linhas],
                       ensure_ascii=False).replace("</", "<\\/")
    comeco, resto = _FOLHA.split("<p>Em cada linha", 1)
    instrucao = ("<p>Em cada linha, corrija o campo até ficar <b>igual ao impresso</b>. Ele já vem "
                 "com a leitura do modelo. Não precisa escrever as figurinas. Tab passa à linha "
                 "seguinte, e o que você digita fica guardado neste navegador.</p>")
    return ((comeco + instrucao + resto.split("</p>", 1)[1])
            .replace("Folha do itálico", "Folha do russo").replace("folha-do-italico", "folha-do-russo")
            .replace("@CORPO@", corpo).replace("@DADOS@", dados).replace("@TOTAL@", str(len(linhas))))


def conferir(args) -> int:
    """As contas da folha conferida: o modelo contra o que o usuário deixou."""
    linhas = json.loads(args.resposta.read_text(encoding="utf-8"))
    grupos = defaultdict(list)
    for x in linhas:
        for nome in (x["livro"], "todos"):
            grupos[nome].append(conferir_linha(x["certo"], x["lido"]))
    print(json.dumps({nome: resumo(g) for nome, g in grupos.items()}, ensure_ascii=False, indent=1))
    return 0


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    partes = analisador.add_subparsers(dest="parte", required=True)
    p = partes.add_parser("ler", help="lê as páginas e guarda (lento)")
    p.add_argument("--pdf", type=Path, required=True)
    p.add_argument("--livro", required=True, help="o apelido, no nome do arquivo e na medida")
    p.add_argument("--conjunto", choices=("ajuste", "validacao"), required=True)
    p.add_argument("--paginas", required=True, help="as páginas do PDF, de 1 em diante")
    p.add_argument("--perfis", default="limpo,escaneado")
    p = partes.add_parser("medir", help="confere as páginas guardadas")
    p.add_argument("--filtro", default="*", help="o padrão do nome das páginas guardadas")
    p.add_argument("--modelo", type=Path, help="a pasta do leitor de linha a medir sozinho")
    p.add_argument("--gravar", action="store_true", help="grava em docs/medidas")
    p.add_argument("--nome", default="leitura-do-russo", help="o nome-base do JSON")
    p = partes.add_parser("folha", help="a folha HTML com linhas de livros escaneados")
    p.add_argument("--pdf", type=Path, action="append", required=True)
    p.add_argument("--modelo", type=Path, required=True)
    p.add_argument("--linhas", type=int, default=100)
    p.add_argument("--paginas", type=int, default=6, help="quantas páginas sortear de cada livro")
    p = partes.add_parser("conferir", help="as contas da folha conferida")
    p.add_argument("--resposta", type=Path, required=True)
    args = analisador.parse_args(argv)
    return {"ler": ler, "medir": medir, "folha": folha, "conferir": conferir}[args.parte](args)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
