r"""O itálico lido e o itálico marcado, com a leitura de verdade, em páginas de PDFs nascidos
digitais degradadas como escaneadas (I0 do `plans/plano-italico.md`).

    .venv\Scripts\python.exe ferramentas\medir_leitura_do_italico.py ler --livro ulf
        --pdf "<Ulf.pdf>" --conjunto ajuste [--perfis escaneado,binario,ruim] [--ensinar 2]
    .venv\Scripts\python.exe ferramentas\medir_leitura_do_italico.py medir [--linha] [--gravar]

O `medir_italico.py` e o `medir_efeitos.py` dão ao glifo o caractere da camada, e a régua do
itálico só olha as letras: medem a régua com a leitura perfeita. Aqui o glifo tem o caractere
que o programa leu, e o itálico mal lido aparece.

`ler` é a parte lenta (perto de 40 s por página) e guarda cada página lida em
`%LOCALAPPDATA%\AbbyChessCraft\italico` (texto de livro: fora do git). `medir` refaz só a medida
dos efeitos sobre as páginas guardadas, em segundos: é com ela que se muda a régua. Com
`--ensinar N`, o livro aprende antes N páginas que não são medidas (os glifos da camada, como
se o usuário as tivesse corrigido).

**As páginas** de cada livro: as `--italicas` com mais palavras itálicas e as `--sorteadas`
entre as outras com texto, espalhadas pelo livro (as retas dos falsos itálicos).

**As contas:** `cer`, os erros de caractere da prosa (distância de edição por palavra);
`marcadas`, as palavras de prosa itálicas com mais da metade dos glifos marcada; `falsos`, as
retas marcadas; `falsos_fora_da_prosa`, os lances e números retos marcados. Grava, sem texto
de livro, `docs/medidas/AAAA-MM-DD-leitura-do-italico.json`.
"""

from __future__ import annotations

import argparse
import datetime
import json
import pickle
import re
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "ferramentas"))

from comum import DADOS_DOS_LIVROS, destino_da_medida, estado_do_git  # noqa: E402
from medir_efeitos import PERFIS, degradar  # noqa: E402

CACHE = DADOS_DOS_LIVROS / "italico"
_ITALICO_NO_NOME = re.compile(r"(italic|oblique|kursiv|[-_,](bold|semibold|medium)?it(mt)?$)")
_IGUAIS = str.maketrans({"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl",
                         "’": "'", "‘": "'", "`": "'", "–": "-", "—": "-"})
_PONTUACAO = ".,;:!?\"'()[]“”‘’"


def normal(texto: str) -> str:
    """As ligaduras abertas e os apóstrofos e traços iguais: não contam como erro."""
    return texto.translate(_IGUAIS)


def distancia(a: str, b: str) -> int:
    """A distância de edição."""
    anterior = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        atual = [i]
        for j, y in enumerate(b, 1):
            atual.append(min(anterior[j] + 1, atual[j - 1] + 1, anterior[j - 1] + (x != y)))
        anterior = atual
    return anterior[-1]


# ------------------------------------------------------------------ a camada

def palavras_da_camada(page) -> list:
    """As palavras da camada: `{texto, caixa, italico, prosa}`, a caixa em pontos, com a altura
    da linha pelo corpo da fonte. Prosa: só letras latinas (com hífen e apóstrofo). A palavra
    de itálico misturado fica fora."""
    saida = []
    for bloco in page.get_text("rawdict")["blocks"]:
        for linha in bloco.get("lines", []):
            if tuple(linha["dir"]) == (1.0, 0.0):
                saida.extend(_palavras_da_linha(linha))
    return saida


def _palavras_da_linha(linha) -> list:
    grupos, atual = [], []
    for span in linha["spans"]:
        italico = bool(span["flags"] & 2 or _ITALICO_NO_NOME.search(span["font"].lower()))
        for c in span["chars"]:
            if c["c"].strip():
                atual.append((c, italico, span["size"]))
            elif atual:
                grupos.append(atual)
                atual = []
    grupos.append(atual)
    return [p for p in map(_palavra, grupos) if p is not None]


def _palavra(glifos: list):
    while glifos and glifos[0][0]["c"] in _PONTUACAO:
        glifos = glifos[1:]
    while glifos and glifos[-1][0]["c"] in _PONTUACAO:
        glifos = glifos[:-1]
    if not glifos or len({italico for _c, italico, _t in glifos}) != 1:
        return None
    texto = "".join(c["c"] for c, _i, _t in glifos)
    corpo, base = max(t for _c, _i, t in glifos), glifos[0][0]["origin"][1]
    caixa = (min(c["bbox"][0] for c, _i, _t in glifos), base - 0.95 * corpo,
             max(c["bbox"][2] for c, _i, _t in glifos), base + 0.35 * corpo)
    return {"texto": normal(texto), "caixa": caixa, "italico": glifos[0][1],
            "prosa": bool(re.fullmatch(r"[^\W\d_]['\-A-Za-zÀ-ɏ]*", normal(texto)))}


def escolher_paginas(doc, italicas: int, sorteadas: int, ensinar: int) -> tuple:
    """`(medidas, de ensinar)`: as com mais prosa itálica, e outras com texto a passos iguais."""
    conta = []
    for i in range(8, len(doc)):
        prosa = [p for p in palavras_da_camada(doc[i]) if p["prosa"]]
        conta.append((sum(p["italico"] for p in prosa), len(prosa), i))
    ordem = [i for n, _t, i in sorted(conta, key=lambda c: (-c[0], c[2])) if n]
    medidas = ordem[:italicas]
    resto = [i for _n, total, i in conta if total >= 80 and i not in medidas]
    passo = max(1, len(resto) // max(1, sorteadas))
    medidas = medidas + resto[passo // 2::passo][:sorteadas]
    # As ensinadas não mudam as medidas: com e sem padrões, as páginas são as mesmas.
    com_italico = [i for i in ordem if i not in medidas][:(ensinar + 1) // 2]
    outras = [i for i in resto[::max(1, len(resto) // 7)] if i not in medidas + com_italico]
    return medidas, com_italico + outras[1:1 + ensinar // 2]


# ------------------------------------------------------------------ ler

def ler(args) -> int:
    import fitz
    import torch

    from abbychess import pagina as pg
    from abbychess import servidor_de_leitura as sl, trama
    from abbychess.leitor import LeitorDoLivro

    torch.set_num_threads(args.threads)
    CACHE.mkdir(parents=True, exist_ok=True)
    doc, fonte = fitz.open(args.pdf), pg.FonteDePaginas(args.pdf)
    medidas, de_ensinar = escolher_paginas(doc, args.italicas, args.sorteadas, args.ensinar)
    for perfil in args.perfis.split(","):
        leitor = LeitorDoLivro.com_modelos_globais(tempfile.mkdtemp())
        for i in de_ensinar if args.ensinar else []:
            _ensinar(leitor, fonte, doc, i, perfil)
        for i in medidas:
            nome = f"{args.livro}-{'ensinado' if args.ensinar else 'global'}-{perfil}-{i:04d}.pkl"
            if (CACHE / nome).exists():
                continue
            t0 = time.perf_counter()
            imagem, inversa, escala = _degradada(fonte, doc, i, perfil)
            leitor.linha = None                 # `medir --linha` a encaixa depois
            lida = sl.ler_pagina(imagem, [], [], leitor)
            dados = {"livro": args.livro, "conjunto": args.conjunto, "perfil": perfil,
                     "ensinado": bool(args.ensinar), "pagina": i,
                     "imagem": np.asarray(trama.sem_trama(imagem)),      # a que a leitura mede
                     "boxes": lida.boxes, "inversa": inversa, "escala": escala,
                     "palavras": palavras_da_camada(doc[i])}
            (CACHE / nome).write_bytes(pickle.dumps(dados))
            print(nome, len(lida.boxes), f"{time.perf_counter() - t0:.0f} s", flush=True)
    return 0


def _degradada(fonte, doc, i: int, perfil: str) -> tuple:
    renderizada = fonte.pagina(i)
    imagem, inversa = degradar(renderizada, PERFIS[perfil], semente=i)
    return imagem.convert("L"), inversa, renderizada.width / doc[i].rect.width


def _ensinar(leitor, fonte, doc, i: int, perfil: str) -> None:
    """Ensina os glifos da página pela camada: só o box que cobre um glifo e nada mais."""
    from abbychess import pagina as pg
    from abbychess.modelo import Estilo
    from core import proporcao, vertical
    from medir_efeitos import _glifos_da_camada

    imagem, inversa, escala = _degradada(fonte, doc, i, perfil)
    boxes, tons = pg.segmentar(imagem), np.asarray(imagem)
    referencia, glifos = proporcao.altura_de_referencia(boxes), _glifos_da_camada(doc[i])
    pedidos = []
    for box, (x, y) in zip(boxes, centros(boxes, inversa, escala)):
        meia = (box.x2 - box.x1) / 2 / escala
        dentro = [g for g in glifos if g[1] <= y <= g[3]
                  and x - meia < (g[0] + g[2]) / 2 < x + meia]
        if len(dentro) == 1 and len(normal(dentro[0][4])) == 1:
            _x1, _y1, _x2, _y2, char, italico, negrito = dentro[0]
            pedidos.append((vertical.recorte_de_pe(tons, box), normal(char), referencia,
                            f"p{i}-{len(pedidos)}", Estilo(negrito, italico)))
    leitor.ensinar_varios(pedidos)
    print("ensinada", i, len(pedidos), "glifos", flush=True)


# ------------------------------------------------------------------ medir

def centros(boxes, inversa, escala: float) -> np.ndarray:
    """O centro de cada box nos pontos da camada, com o giro do perfil desfeito."""
    if not boxes:
        return np.zeros((0, 2))
    c = np.array([[(b.x1 + b.x2) / 2, (b.y1 + b.y2) / 2, 1.0] for b in boxes])
    return (np.asarray(inversa) @ c.T).T / escala


def palavras_medidas(dados: dict, italicos) -> list:
    """Uma linha por palavra da camada que tem box: o lido, o certo e se saiu marcada."""
    boxes = dados["boxes"]
    c = centros(boxes, dados["inversa"], dados["escala"])
    saida = []
    for p in dados["palavras"]:
        x1, y1, x2, y2 = p["caixa"]
        dentro = np.nonzero((c[:, 0] >= x1) & (c[:, 0] <= x2) & (c[:, 1] >= y1)
                            & (c[:, 1] <= y2))[0]
        if not len(dentro):
            continue
        indices = sorted(dentro, key=lambda i: c[i][0])
        lido = normal("".join(boxes[i].char or "□" for i in indices)).strip(_PONTUACAO)
        marcados = sum(italicos[i] is True for i in indices)
        saida.append({"livro": dados["livro"], "conjunto": dados["conjunto"],
                      "perfil": dados["perfil"], "ensinado": dados["ensinado"],
                      "pagina": dados["pagina"], "certo": p["texto"], "lido": lido,
                      "italico": p["italico"], "prosa": p["prosa"],
                      "marcada": marcados * 2 > len(indices), "indices": indices})
    return saida


def resumo(palavras: list) -> dict:
    """As contas de um grupo de palavras, sem texto."""
    prosa = [p for p in palavras if p["prosa"]]
    saida = {}
    for nome, italico in (("italico", True), ("redondo", False)):
        grupo = [p for p in prosa if p["italico"] is italico]
        if not grupo:
            continue
        erros = [min(distancia(p["certo"], p["lido"]), len(p["certo"])) for p in grupo]
        marcadas = sum(p["marcada"] for p in grupo)
        saida[nome] = {"palavras": len(grupo),
                       "cer": round(sum(erros) / sum(len(p["certo"]) for p in grupo), 4),
                       "palavras_com_erro": round(sum(map(bool, erros)) / len(grupo), 4),
                       "marcadas": marcadas, "taxa_marcada": round(marcadas / len(grupo), 5)}
        if italico:
            for rotulo, curtas in (("ate_2_letras", True), ("3_letras_ou_mais", False)):
                parte = [p for p in grupo if (len(p["certo"]) <= 2) is curtas]
                saida[nome][rotulo] = [sum(p["marcada"] for p in parte), len(parte)]
    fora = [p for p in palavras if not p["prosa"] and not p["italico"]]
    saida["falsos_fora_da_prosa"] = [sum(p["marcada"] for p in fora), len(fora)]
    return saida


def medir_cache(filtro: str = "*", linha: bool = False) -> tuple:
    """`(palavras, ms por página)`: os efeitos medidos agora sobre as páginas guardadas; com
    `linha`, também a leitura da linha encaixada nos boxes, e o tempo é a soma dos dois."""
    from abbychess import efeitos as ef

    encaixar = _encaixador() if linha else None
    palavras, tempos = [], []
    for arquivo in sorted(CACHE.glob(f"{filtro}.pkl")):
        dados = pickle.loads(arquivo.read_bytes())
        t0 = time.perf_counter()
        negritos, italicos = ef.efeitos_da_pagina(dados["imagem"], dados["boxes"])
        if encaixar:
            encaixar(dados["imagem"], dados["boxes"], italicos, negritos)
        tempos.append((time.perf_counter() - t0) * 1000)
        palavras += palavras_medidas(dados, italicos)
    return palavras, tempos


def _encaixador():
    from abbychess import italico_pela_linha as il, leitor_de_linha as ll
    from abbychess.letra_pela_palavra import dicionario_do_texto

    leitor = ll.carregar()
    if leitor is None:
        raise SystemExit(f"falta {ll.falta()}: rode ferramentas/instalar_modelos.py")
    return lambda imagem, boxes, italicos, negritos: il.encaixar(
        Image.fromarray(imagem), boxes, italicos, [negritos], leitor.ler,
        lambda linhas: dicionario_do_texto(linhas, boxes))


def medir(args) -> int:
    palavras, tempos = medir_cache(args.filtro, args.linha)
    if not palavras:
        print(f"nenhuma página lida em {CACHE}: rode `ler` antes")
        return 1
    grupos = defaultdict(list)
    for p in palavras:
        leitura = "ensinado" if p["ensinado"] else "global"
        for livro in (p["livro"], "todos"):
            grupos[p["conjunto"], leitura, p["perfil"], livro].append(p)
    resultado = {"data": datetime.date.today().isoformat(), "git": estado_do_git(),
                 "ms_dos_efeitos_por_pagina_p50": round(float(np.median(tempos)), 1),
                 "paginas": len(tempos), "grupos": {}}
    for chave, grupo in sorted(grupos.items()):
        r = resultado["grupos"]["/".join(chave)] = resumo(grupo)
        i, reto = r.get("italico"), r.get("redondo")
        print(f"{'/'.join(chave):38s}"
              + (f" itál {i['palavras']:4d} cer {i['cer']:.1%} marc {i['taxa_marcada']:.1%} "
                 f"(≤2: {i['ate_2_letras']}, 3+: {i['3_letras_ou_mais']})" if i else "")
              + (f" | reto {reto['palavras']:5d} cer {reto['cer']:.1%} falsos {reto['marcadas']} "
                 f"({reto['taxa_marcada']:.2%})" if reto else "")
              + f" | fora da prosa {r['falsos_fora_da_prosa']}")
    print(f"efeitos: {resultado['ms_dos_efeitos_por_pagina_p50']} ms por página")
    if args.gravar:
        destino = destino_da_medida(resultado["data"], args.nome)
        destino.write_text(json.dumps(resultado, ensure_ascii=False, indent=1) + "\n",
                           encoding="utf-8", newline="\n")
        print(destino)
    return 0


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    partes = analisador.add_subparsers(dest="parte", required=True)
    p = partes.add_parser("ler", help="lê as páginas e guarda (lento)")
    p.add_argument("--livro", required=True, help="o apelido, no nome do arquivo e na medida")
    p.add_argument("--pdf", type=Path, required=True)
    p.add_argument("--conjunto", choices=("ajuste", "validacao"), required=True)
    p.add_argument("--perfis", default="escaneado,binario,ruim")
    p.add_argument("--italicas", type=int, default=2)
    p.add_argument("--sorteadas", type=int, default=3)
    p.add_argument("--ensinar", type=int, default=0, help="quantas páginas ensinar antes")
    p.add_argument("--threads", type=int, default=3)
    p = partes.add_parser("medir", help="mede os efeitos sobre as páginas guardadas")
    p.add_argument("--filtro", default="*", help="o padrão do nome das páginas guardadas")
    p.add_argument("--linha", action="store_true", help="com a leitura da linha (I3)")
    p.add_argument("--gravar", action="store_true", help="grava em docs/medidas")
    p.add_argument("--nome", default="leitura-do-italico", help="o nome-base do JSON")
    args = analisador.parse_args(argv)
    return ler(args) if args.parte == "ler" else medir(args)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
