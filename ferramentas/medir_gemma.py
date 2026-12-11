r"""A régua do Gemma (G-0 do `plans/plano-gemma.html`): as opiniões que o código de hoje tira
das leituras guardadas, contra os julgamentos feitos na imagem.

    .venv\Scripts\python.exe ferramentas\medir_gemma.py --projeto <pasta do projeto>
        [--paginas 22-42,150-160] [--ajuste 22-42] [--validacao 150-160]
        [--julgamentos <json>] [--folhas <pasta>] [--lista <json>] [--gravar]
        [--filtro] [--versao v2-pt-antiga]

**Sem o Ollama.** A imagem de cada página é renderizada aqui, os recortes saem de
`gemma.recortes` e a leitura de cada um vem do `gemma.json` do projeto, pela chave do recorte.
O recorte sem leitura guardada fica sem opinião e é contado (`sem_leitura`): lê-lo é carga
pesada, fora desta régua. As opiniões são as do F7 (`camada.opinioes` com as palavras de
`gemma.alinhar` e as desconhecidas do léxico do projeto), só as que o Gemma deu.

**Os julgamentos** ficam fora do git, porque são texto do livro: `--julgamentos`, ou
`ABBY_JULGAMENTOS_GEMMA`, ou `%LOCALAPPDATA%\AbbyChessCraft\gemma\julgamentos.json`. Por
página, a lista de `{"lido", "gemma", "veredito"}`, com o veredito `certa`, `meio` ou
`errada`; cada julgamento vale para uma opinião igual (o lido e a leitura do Gemma). A opinião
sem julgamento **nunca conta como certa**: sai como `a_conferir`, e com `--folhas` cada uma
ganha o recorte da linha, com a palavra marcada, para conferir na imagem. O julgamento que
nenhuma opinião de hoje usa sai como `sumida`.

**Recorte com marca** é o que tem alguma palavra que o léxico marcou: a conta de quantas certas
caem fora deles responde se o Gemma pode ler só esses (Dec-G1 c).

Grava, com `--gravar`, `docs/medidas/AAAA-MM-DD-gemma-base.json`, só com números (CA-G0.4).

**O filtro (G-3).** As opiniões são as que o F7 mostra, já sem as que as regras ativas de
`filtro_do_gemma` calam. Com `--filtro`, as contas são de antes do filtro, sem nenhuma regra
ativa. Cada regra de `filtro_do_gemma.REGRAS` é medida sozinha, e depois todas juntas: quantas
certas, meio certas e erradas ela calaria no ajuste e na validação, e se entra pela CA-G3.2.
A regra `firmes` é medida também em vários cortes. Com `--gravar`, isso vai para
`docs/medidas/AAAA-MM-DD-gemma-filtro.json`.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "ferramentas"))

from comum import DADOS_DOS_LIVROS, destino_da_medida, estado_do_git  # noqa: E402

VEREDITOS = ("certa", "meio", "errada")
A_CONFERIR = "a_conferir"
JULGAMENTOS = Path(os.environ.get("ABBY_JULGAMENTOS_GEMMA",
                                  str(DADOS_DOS_LIVROS / "gemma" / "julgamentos.json")))


@dataclass(frozen=True)
class Opiniao:
    """Uma opinião do Gemma no F7: a palavra lida, a leitura dele, o motivo (`gemma` na
    palavra aceita que ele desmente, o do léxico na marcada), os boxes e o recorte dela."""
    lido: str
    gemma: str
    motivo: str
    indices: Tuple[int, ...]
    recorte: int
    #: Os glifos da palavra, para as regras do filtro (G-3).
    glifos: tuple = field(default=(), compare=False, repr=False)


@dataclass
class DaPagina:
    opinioes: List[Opiniao]
    recortes: int
    sem_leitura: int
    #: Os recortes com alguma palavra que o léxico marcou.
    com_marca: frozenset


# ----------------------------------------------------------------------
# As opiniões
# ----------------------------------------------------------------------

def _recorte_de(indices: Sequence[int], boxes, caixas: Sequence[Tuple[float, ...]]) -> int:
    """O recorte que contém o centro do primeiro box da palavra; -1 se nenhum."""
    b = boxes[indices[0]]
    cx, cy = (b.x1 + b.x2) / 2, (b.y1 + b.y2) / 2
    for k, (x1, y1, x2, y2) in enumerate(caixas):
        if x1 <= cx <= x2 and y1 <= cy <= y2:
            return k
    return -1


def opinioes_da_pagina(matriz, boxes, lexico, guardadas: Dict[str, str],
                       quebras: Iterable[int] = (), modelo: Optional[str] = None,
                       ativas: Optional[Iterable[str]] = None,
                       versao: Optional[str] = None) -> DaPagina:
    """As opiniões do Gemma na página, como o F7 as mostra, com as leituras de `guardadas`
    (nunca o Ollama). `ativas`: as regras do filtro (as do F7, se None); `versao`: a do
    pedido cujas leituras valem (a padrão, se None; G-7)."""
    from abbychess import camada, filtro_do_gemma, gemma
    from abbychess import verificacao as vf

    modelo = modelo or gemma.MODELO
    versao = versao or gemma.VERSAO_DO_PEDIDO
    recortes = gemma.recortes(boxes)
    palavras, sem_leitura = [], 0
    for recorte in recortes:
        leitura = guardadas.get(gemma.chave(gemma.png_do_recorte(matriz, recorte.caixa), modelo,
                                            versao))
        if leitura is None:
            sem_leitura += 1
            continue
        palavras += gemma.alinhar(recorte.palavras, leitura)
    marcadas = vf.desconhecidas(boxes, lexico, (), list(quebras))
    caixas = [r.caixa for r in recortes]
    com_marca = frozenset(_recorte_de(d.indices, boxes, caixas) for d in marcadas if d.indices)
    com_o_gemma = camada.opinioes(marcadas, boxes, palavras, lexico, gemma.MOTIVO)
    opinioes = [Opiniao(d.palavra, d.sugestao, d.motivo, tuple(d.indices),
                        _recorte_de(d.indices, boxes, caixas),
                        tuple(boxes[i] for i in d.indices))
                for d in filtro_do_gemma.filtrar(
                    com_o_gemma, boxes, gemma.MOTIVO,
                    filtro_do_gemma.ATIVAS if ativas is None else ativas)
                if d.quem_sugere == gemma.MOTIVO]
    return DaPagina(opinioes, len(recortes), sem_leitura, com_marca - {-1})


# ----------------------------------------------------------------------
# O julgamento
# ----------------------------------------------------------------------

def julgar(opinioes: Sequence[Opiniao], julgamentos: Sequence[dict]
           ) -> Tuple[List[Tuple[Opiniao, str]], List[dict]]:
    """Cada opinião com o veredito do julgamento igual (o lido e a leitura), um julgamento por
    opinião; sem julgamento, `a_conferir`. Devolve também os julgamentos que sobraram."""
    livres: Dict[Tuple[str, str], List[dict]] = defaultdict(list)
    for j in julgamentos:
        if j.get("veredito") not in VEREDITOS:
            raise ValueError(f"veredito desconhecido: {j!r}")
        livres[(j["lido"], j["gemma"])].append(j)
    saida = []
    for opiniao in opinioes:
        fila = livres.get((opiniao.lido, opiniao.gemma))
        saida.append((opiniao, fila.pop(0)["veredito"] if fila else A_CONFERIR))
    return saida, [j for fila in livres.values() for j in fila]


def contar(julgadas: Sequence[Tuple[Opiniao, str]]) -> Dict[str, int]:
    c = Counter(v for _, v in julgadas)
    return {"opinioes": len(julgadas), **{v: c[v] for v in VEREDITOS + (A_CONFERIR,)}}


def somar(contas: Iterable[Dict[str, int]]) -> Dict[str, int]:
    total: Counter = Counter()
    for conta in contas:
        total.update(conta)
    return dict(total)


def certas_fora_das_marcas(julgadas: Sequence[Tuple[Opiniao, str]], com_marca) -> int:
    """As opiniões certas em recorte sem palavra marcada: o que ler só os marcados perderia."""
    return sum(1 for o, v in julgadas if v == "certa" and o.recorte not in com_marca)


# ----------------------------------------------------------------------
# O filtro (G-3)
# ----------------------------------------------------------------------

#: A Dec-G2 b (10/12/2026): a regra entra se, na validação, tira ao menos 30 % das erradas e
#: perde no máximo 1 % das certas (as contas da régua inteira, não só das discordâncias).
TIRA_DAS_ERRADAS = 0.30
PERDE_DAS_CERTAS = 0.01
CORTES_FIRMES = (0.5, 0.7, 0.9, 0.95, 0.98, 0.99, 0.995, 0.999)


def caladas(julgadas: Sequence[Tuple[int, Opiniao, str]], cala) -> Dict[str, int]:
    """Quantas opiniões de cada veredito a regra `cala(opiniao)` calaria. Só a discordância em
    palavra aceita (motivo do Gemma) passa pelo filtro."""
    from abbychess import gemma

    c = Counter(v for _, o, v in julgadas if o.motivo == gemma.MOTIVO and cala(o))
    return {v: c[v] for v in VEREDITOS + (A_CONFERIR,)}


def entra(na_validacao: Dict[str, int], base: Dict[str, int]) -> bool:
    """CA-G3.2: na validação, tira ≥ `TIRA_DAS_ERRADAS` das erradas e perde ≤
    `PERDE_DAS_CERTAS` das certas da base."""
    return (na_validacao["errada"] >= TIRA_DAS_ERRADAS * base.get("errada", 0)
            and na_validacao["certa"] <= PERDE_DAS_CERTAS * base.get("certa", 0)
            and na_validacao["errada"] > 0)


def efeito_do_filtro(julgadas: Sequence[Tuple[int, Opiniao, str]], ajuste: Sequence[int],
                     validacao: Sequence[int], bases: Dict[str, Dict[str, int]]) -> dict:
    """Cada regra sozinha, todas juntas e os cortes de `firmes`, no ajuste e na validação."""
    from abbychess import filtro_do_gemma as fg

    blocos = {"ajuste": set(ajuste), "validacao": set(validacao)}

    def medir_uma(cala) -> dict:
        saida = {nome: caladas([j for j in julgadas if j[0] in paginas], cala)
                 for nome, paginas in blocos.items()}
        saida["entra"] = entra(saida["validacao"], bases["validacao"])
        return saida

    def pela(nome):
        return lambda o: bool(fg.calam(o.lido, o.gemma, o.glifos, (nome,)))

    regras = {nome: medir_uma(pela(nome)) for nome in fg.REGRAS}
    regras["todas"] = medir_uma(lambda o: bool(fg.calam(o.lido, o.gemma, o.glifos)))
    cortes = {str(corte): medir_uma(lambda o, c=corte: fg.glifos_firmes(o.lido, o.gemma,
                                                                         o.glifos, c))
              for corte in CORTES_FIRMES}
    return {"regras": regras, "firmes_por_corte": cortes,
            "discordancias": {nome: caladas([j for j in julgadas if j[0] in paginas],
                                            lambda o: True)
                              for nome, paginas in blocos.items()}}


def _linha_do_filtro(nome: str, e: dict) -> str:
    a, v = e["ajuste"], e["validacao"]
    return (f"{nome:>10}  ajuste {a['certa']:3} {a['meio']:3} {a['errada']:3}   "
            f"validação {v['certa']:3} {v['meio']:3} {v['errada']:3}   "
            f"{'entra' if e['entra'] else 'não entra'}")


def faixas(texto: str) -> List[int]:
    """'22-42,150-160' -> [22, ..., 42, 150, ..., 160] (páginas impressas, a partir de 1)."""
    saida: List[int] = []
    for parte in filter(None, (p.strip() for p in texto.split(","))):
        a, _, b = parte.partition("-")
        saida += range(int(a), int(b or a) + 1)
    return saida


def carregar_julgamentos(caminho: Path) -> Dict[int, List[dict]]:
    if not caminho.is_file():
        return {}
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    return {int(n): lista for n, lista in dados.get("paginas", {}).items()}


# ----------------------------------------------------------------------
# A folha do que falta conferir
# ----------------------------------------------------------------------

def _fonte(tamanho: int):
    from PIL import ImageFont

    for nome in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(nome, tamanho)
        except OSError:
            continue
    return ImageFont.load_default()


def folha(matriz, boxes, itens: Sequence[Tuple[int, Opiniao]], titulo: str):
    """Uma imagem com, por opinião, o número, "lido → gemma" e o recorte da linha em volta
    da palavra, com a palavra num retângulo."""
    from PIL import Image, ImageDraw

    from abbychess import verificacao as vf

    fonte = _fonte(22)
    altura, largura = matriz.shape[:2]
    pedacos = []
    for numero, opiniao in itens:
        x1, y1, x2, y2 = vf.caixa_da_palavra(boxes, opiniao.indices)
        h = max(y2 - y1, 20)
        cx1, cy1 = max(0, int(x1 - 6 * h)), max(0, int(y1 - 1.2 * h))
        cx2, cy2 = min(largura, int(x2 + 6 * h)), min(altura, int(y2 + 1.2 * h))
        pedaco = Image.fromarray(matriz[cy1:cy2, cx1:cx2]).convert("RGB")
        ImageDraw.Draw(pedaco).rectangle((x1 - cx1 - 3, y1 - cy1 - 3, x2 - cx1 + 3, y2 - cy1 + 3),
                                         outline=(220, 30, 30), width=3)
        rotulo = f"{numero}.  {opiniao.lido}  →  {opiniao.gemma}   ({opiniao.motivo})"
        pedacos.append((rotulo, pedaco))
    largura_da_folha = max([900] + [p.width + 20 for _, p in pedacos])
    total = 50 + sum(40 + p.height + 16 for _, p in pedacos)
    imagem = Image.new("RGB", (largura_da_folha, total), "white")
    desenho = ImageDraw.Draw(imagem)
    desenho.text((10, 10), titulo, fill="black", font=fonte)
    y = 50
    for rotulo, pedaco in pedacos:
        desenho.text((10, y), rotulo, fill=(20, 60, 160), font=fonte)
        imagem.paste(pedaco, (10, y + 36))
        y += 40 + pedaco.height + 16
    return imagem


# ----------------------------------------------------------------------
# O projeto
# ----------------------------------------------------------------------

def _lexico(projeto):
    from abbychess import verificacao as vf

    fonte = Path(projeto.fonte)
    extras = [fonte.with_name(fonte.stem + ".lexico.txt")]
    return vf.carregar_lexico(projeto.dados.idioma, projeto.arquivo_do_lexico, extras)


def _da_janela(projeto, indice: int):
    """Os boxes da página como a janela os tem (`ControladorDePagina.boxes`, na ordem de
    leitura) e os índices das quebras decididas (os de `recontar`)."""
    modelo = projeto.carregar_modelo(indice)
    if modelo is None:
        return [], []
    boxes = modelo.entries()
    decididas = modelo.decisoes.quebras
    return boxes, [i for i, b in enumerate(modelo.boxes) if b.gid in decididas]


def medir(pasta: Path, paginas: Sequence[int], julgamentos: Dict[int, List[dict]],
          folhas: Optional[Path] = None, ativas: Optional[Iterable[str]] = None,
          versao: Optional[str] = None) -> dict:
    """As contas por página (impressa, a partir de 1) e o que falta conferir."""
    from abbychess import gemma
    from abbychess import pagina as pg
    from abbychess.projeto import ProjetoDeLivro

    projeto = ProjetoDeLivro.abrir(pasta)
    try:
        cache = pg.CacheDePaginas(pg.fonte_do_projeto(projeto))
        lexico = _lexico(projeto)
        guardadas = gemma.carregar(projeto.pasta)
        versao = versao or gemma.versao_do_projeto(projeto.dados)
        resultado: dict = {"paginas": {}, "a_conferir": [], "sumidas": [], "julgadas": [],
                           "versao": versao}
        for numero in paginas:
            indice = numero - 1
            boxes, quebras = _da_janela(projeto, indice)
            if not boxes:
                resultado["paginas"][numero] = {"opinioes": 0, "recortes": 0, "sem_leitura": 0}
                continue
            _, matriz = cache.pagina(indice)
            da = opinioes_da_pagina(matriz, boxes, lexico, guardadas, quebras,
                                    ativas=ativas, versao=versao)
            julgadas, sobras = julgar(da.opinioes, julgamentos.get(numero, []))
            resultado["julgadas"] += [(numero, o, v) for o, v in julgadas]
            conta = contar(julgadas)
            conta.update(recortes=da.recortes, sem_leitura=da.sem_leitura,
                         recortes_com_marca=len(da.com_marca),
                         certas_fora_das_marcas=certas_fora_das_marcas(julgadas, da.com_marca))
            resultado["paginas"][numero] = conta
            faltam = [(k, o) for k, (o, v) in enumerate(julgadas, 1) if v == A_CONFERIR]
            resultado["a_conferir"] += [{"pagina": numero, "numero": k, "lido": o.lido,
                                         "gemma": o.gemma, "motivo": o.motivo} for k, o in faltam]
            resultado["sumidas"] += [{"pagina": numero, **j} for j in sobras]
            if folhas is not None and faltam:
                folhas.mkdir(parents=True, exist_ok=True)
                folha(matriz, boxes, faltam, f"p. {numero}: {len(faltam)} a conferir").save(
                    folhas / f"p{numero:03d}.png")
        return resultado
    finally:
        projeto.fechar()


def _bloco(resultado: dict, paginas: Sequence[int]) -> Dict[str, int]:
    return somar(resultado["paginas"][n] for n in paginas if n in resultado["paginas"])


def _linha(nome: str, c: Dict[str, int]) -> str:
    opinioes = c.get("opinioes", 0)
    pct = f"{100 * c.get('certa', 0) / opinioes:5.1f} %" if opinioes else "    —"
    return (f"{nome:>10} {opinioes:5} {c.get('certa', 0):6} {c.get('meio', 0):5} "
            f"{c.get('errada', 0):7} {c.get(A_CONFERIR, 0):10} {pct}  "
            f"{c.get('recortes', 0):4} rec. ({c.get('sem_leitura', 0)} sem leitura, "
            f"{c.get('recortes_com_marca', 0)} com marca)")


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--projeto", required=True, type=Path)
    ap.add_argument("--paginas", default="22-42,150-160")
    ap.add_argument("--ajuste", default="22-42")
    ap.add_argument("--validacao", default="150-160")
    ap.add_argument("--julgamentos", type=Path, default=JULGAMENTOS)
    ap.add_argument("--folhas", type=Path, help="pasta (fora do git) das folhas a conferir")
    ap.add_argument("--lista", type=Path, help="grava aqui (fora do git) as opiniões a conferir")
    ap.add_argument("--gravar", action="store_true", help="grava a medida em docs/medidas")
    ap.add_argument("--versao", help="a versão do pedido cujas leituras medir (G-7), como "
                                     "v1; sem ela, a do projeto")
    ap.add_argument("--filtro", action="store_true",
                    help="mede as regras do filtro do Gemma (G-3), cada uma e todas juntas")
    args = ap.parse_args(argv)

    inicio = time.perf_counter()
    paginas = faixas(args.paginas)
    resultado = medir(args.projeto, paginas, carregar_julgamentos(args.julgamentos), args.folhas,
                      ativas=() if args.filtro else None, versao=args.versao)
    segundos = round(time.perf_counter() - inicio, 1)

    print(f"{'página':>10} {'opin.':>5} {'certas':>6} {'meio':>5} {'erradas':>7} "
          f"{'a conferir':>10} {'certas':>7}")
    for n in paginas:
        print(_linha(f"p. {n}", resultado["paginas"][n]))
    blocos = {"ajuste": _bloco(resultado, faixas(args.ajuste)),
              "validacao": _bloco(resultado, faixas(args.validacao))}
    blocos["total"] = _bloco(resultado, paginas)
    for nome, conta in blocos.items():
        print(_linha(nome, conta))
    print(f"certas em recorte sem marca: {blocos['total'].get('certas_fora_das_marcas', 0)}; "
          f"julgamentos sem opinião hoje: {len(resultado['sumidas'])}; {segundos} s")
    filtro = None
    if args.filtro:
        filtro = efeito_do_filtro(resultado["julgadas"], faixas(args.ajuste),
                                  faixas(args.validacao), blocos)
        print("sem filtro; caladas (certas, meio, erradas):")
        from abbychess import filtro_do_gemma

        for nome, efeito in filtro["regras"].items():
            ativa = " (ativa no F7)" if nome in filtro_do_gemma.ATIVAS else ""
            print(_linha_do_filtro(nome, efeito) + ativa)
        for corte, efeito in filtro["firmes_por_corte"].items():
            print(_linha_do_filtro(f"firmes {corte}", efeito))
    if args.lista is not None:
        args.lista.write_text(json.dumps({"a_conferir": resultado["a_conferir"],
                                          "sumidas": resultado["sumidas"]},
                                         ensure_ascii=False, indent=1),
                              encoding="utf-8", newline="\n")
    if args.gravar:
        from abbychess import gemma

        hoje = datetime.date.today().isoformat()
        medida = {"medida": "gemma-base", "data": hoje, "git": estado_do_git(),
                  "modelo": gemma.MODELO, "segundos": segundos,
                  "versao_do_pedido": resultado["versao"],
                  "paginas": {str(n): resultado["paginas"][n] for n in paginas},
                  "blocos": {"ajuste": args.ajuste, "validacao": args.validacao},
                  "contas": blocos, "sumidas": len(resultado["sumidas"])}
        nome = "gemma-base" if not args.versao else f"gemma-{args.versao}"
        if filtro is not None:
            from abbychess import filtro_do_gemma

            nome = "gemma-filtro"
            medida.update(medida=nome, filtro=filtro, criterio={
                "tira_das_erradas": TIRA_DAS_ERRADAS, "perde_das_certas": PERDE_DAS_CERTAS},
                ativas=sorted(filtro_do_gemma.ATIVAS))
        destino = destino_da_medida(hoje, nome)
        destino.write_text(json.dumps(medida, ensure_ascii=False, indent=1) + "\n",
                           encoding="utf-8", newline="\n")
        print(f"gravada em {destino.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
