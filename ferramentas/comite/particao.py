"""A partição do comitê (spec KD-2 e KD-6): os livros de cada parte, o sorteio das páginas do teste
congelado e a leitura delas uma vez só, em T0.

**Os livros.** Cada um tem um papel (`LIVROS`), decidido pelo usuário em 16/12/2026:

- **teste**: livros que nunca entraram na pasta de recortes. O Razuvaev (escaneado, figurinas,
  algébrica longa) e o Yusupov Complete sem o Chess Evolution 1, que está no `corpus_v2` e vai à
  Seleção, e sem as páginas 12 e 13 (recortes de diagrama no treino de diagramas).
- **selecao**: o gabarito que já existe (Seirawan, Aagaard *Calculation*, Nunn, Yusupov CE1).
- **visto**: o Attacking Manual I. Duas caixas do PyBoxEditor de 05/08 batem com 1.885 e 2.122
  recortes gravados na mesma hora; é a Seleção "provisória" e o controle positivo da CA-KD2.3.

**O sorteio** (KD-6): dentro de cada livro do teste, um **reservatório** de páginas sem vizinhas
(a menos de `DISTANCIA` uma da outra), pela `SEMENTE`; o reservatório é lido **uma vez, em T0**,
num projeto novo (padrões do livro vazios) em `%LOCALAPPDATA%\\AbbyChessCraft\\verdade\\comite\\`,
e o instantâneo de cada página (as palavras lidas, os gids e as marcas fortes) vai para `t0/`.
Das páginas com texto, as do teste saem **estratificadas pela contagem de lances** (quartis do
reservatório), e a ordem de conferência é sorteada.

**Só o que não é texto de livro** vai para `docs/medidas/comite-particao.json`: livros, `sha256`
dos PDF, índices, contagens, semente e o `sha256` de cada instantâneo.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "ferramentas"))

from comum import PASTA_DOS_PDFS  # noqa: E402

SEMENTE = 20261216
#: Páginas sorteadas a menos disto uma da outra são vizinhas (KD-6: "sem vizinhas").
DISTANCIA = 5
#: O reservatório é tantas vezes o alvo: sobra para as páginas sem texto e para os estratos.
RESERVATORIO = 3
#: Páginas do teste por livro (CA-KD6.1 pede ~1.500 lances: ~38 por página, 40 páginas).
ALVO_POR_LIVRO = 20
#: Abaixo disto de palavras lidas, a página não tem texto para medir (capa, diagrama só, índice).
PALAVRAS_MINIMAS = 40
ESTRATOS = 4
TESTE, SELECAO, VISTO = "teste", "selecao", "visto"
LETRAS_DAS_FIGURINAS = "KQRBN"


@dataclass(frozen=True)
class Livro:
    nome: str
    pdf: str                      # relativo a PASTA_DOS_PDFS
    papel: str
    letras: str = LETRAS_DAS_FIGURINAS
    #: O idioma da prosa: o léxico do app. Não muda a leitura nem as marcas fortes (que vão pelas
    #: letras); a T0 de 16/12 rodou com o "pt" padrão, e as cópias de conferência foram para "en".
    idioma: str = "en"
    #: Intervalos de índices (0-based, inclusivos) fora do sorteio.
    excluir: Tuple[Tuple[int, int], ...] = ()


LIVROS = (
    Livro("razuvaev", "Razuvaev Y., Murakhveri V. Akiba Rubinstein/"
          "📚Razuvaev Y., Murakhveri V. Akiba Rubinstein.pdf", TESTE,
          excluir=((0, 9), (585, 603))),
    # Os volumes começam nas páginas 4, 270, 556, 862, 1128, 1415, 1721 (o CE1), 1985 e 2290 do
    # sumário (1-based); o CE1 sai inteiro, e as páginas 12-13 com a vizinhança.
    Livro("yusupov-complete", "Yusupov_Artur_Complete/Yusupov_Artur_Complete.pdf", TESTE,
          excluir=((0, 17), (1720, 1983), (2611, 2611))),
    Livro("attacking-manual", "Jacob Aagaard - Attacking Manual I (Quality chess 2008) - editable/"
          "Jacob Aagaard - Attacking Manual I (Quality chess 2008) - editable.pdf", VISTO),
)
#: O gabarito que já existe, na Seleção (KD-6): `verdade/xv/` e o `corpus_v2` do core.
SELECAO_DO_GABARITO = ("seirawan", "aagaard", "nunn", "yusupov")


def pasta_da_verdade() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "AbbyChessCraft" / "verdade" / "comite"


def sha256(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def permitidas(total: int, excluir: Sequence[Tuple[int, int]]) -> List[int]:
    fora = {i for a, b in excluir for i in range(a, b + 1)}
    return [i for i in range(total) if i not in fora]


def sortear_reservatorio(candidatas: Sequence[int], n: int, semente: int,
                         distancia: int = DISTANCIA) -> List[int]:
    """`n` páginas de `candidatas`, nenhuma a menos de `distancia` de outra, em ordem."""
    rng = np.random.default_rng(semente)
    escolhidas: List[int] = []
    for i in rng.permutation(list(candidatas)):
        if all(abs(int(i) - j) >= distancia for j in escolhidas):
            escolhidas.append(int(i))
            if len(escolhidas) == n:
                break
    return sorted(escolhidas)


def estratificar(lances: Dict[int, int], palavras: Dict[int, int], alvo: int, semente: int,
                 estratos: int = ESTRATOS) -> List[int]:
    """Das páginas com texto, `alvo` páginas pelos quartis da contagem de lances, o mesmo número
    de cada estrato (o resto, dos primeiros); em ordem."""
    com_texto = sorted((i for i in lances if palavras[i] >= PALAVRAS_MINIMAS),
                       key=lambda i: (lances[i], i))
    if len(com_texto) <= alvo:
        return sorted(com_texto)
    rng = np.random.default_rng(semente)
    faixas = np.array_split(np.array(com_texto), estratos)
    sobra = set(rng.choice(estratos, size=alvo % estratos, replace=False).tolist())
    quantos = [alvo // estratos + (k in sobra) for k in range(estratos)]
    escolhidas = [int(i) for faixa, q in zip(faixas, quantos)
                  for i in rng.choice(faixa, size=min(q, len(faixa)), replace=False)]
    return sorted(escolhidas)


def contar(leitura, letras: str) -> Tuple[int, int]:
    """(palavras lidas, lances lidos) de uma `Leitura` da régua."""
    import medir_motores as mm
    from abbychess import tokens as tk

    palavras = mm.palavras_lidas(leitura, letras)
    lances = sum(tk.classe_da_verdade(p[0], letras) == tk.LANCE for p in palavras)
    return len(palavras), lances


def instantaneo(livro: Livro, indice: int, leitura) -> dict:
    return {"livro": livro.nome, "indice": indice, "fortes": sorted(leitura.fortes),
            "linhas": [[[texto, list(gids)] for texto, gids in linha] for linha in leitura.linhas]}


def ler_em_t0(livro: Livro, indices: Sequence[int], destino: Path) -> Dict[int, Path]:
    """Lê as páginas **uma vez**, num projeto novo do livro em `destino`, e grava o instantâneo de
    cada uma em `destino/t0/<livro>/iNNNN.json`. Recusa se o projeto já existe (T0 é uma vez só)."""
    import medir_motores as mm
    from abbychess import diagramas as dg
    from abbychess import evidencia as ev
    from abbychess import livro as lv
    from abbychess import pagina as pg
    from abbychess import texto as tx
    from abbychess.leitor import LeitorDoLivro
    from abbychess.projeto import ProjetoDeLivro

    pasta_t0 = destino / "t0" / livro.nome
    pasta_t0.mkdir(parents=True, exist_ok=True)
    projeto = ProjetoDeLivro.criar(destino / "projetos", livro.nome, PASTA_DOS_PDFS / livro.pdf)
    try:
        projeto.dados.letras_das_pecas = livro.letras
        projeto.dados.idioma = livro.idioma
        projeto.salvar()
        chave = projeto.dados.chave_das_pecas
        leitor = LeitorDoLivro.com_modelos_globais(projeto.pasta_de_padroes,
                                                   limiares=projeto.dados.limiares)
        lv.reconhecer_paginas(projeto, pg.fonte_do_projeto(projeto), leitor, list(indices))
        saida = {}
        for i in indices:
            modelo = projeto.carregar_modelo(i)
            documento = tx.montar(modelo)
            fortes = ev.da_pagina(modelo, documento, dg.com_ids(list(modelo.diagramas)), chave)
            leitura = mm.leitura_do_documento(documento, fortes.fortes, chave)
            caminho = pasta_t0 / f"i{i:04d}.json"
            caminho.write_text(json.dumps(instantaneo(livro, i, leitura), ensure_ascii=False),
                               encoding="utf-8")
            saida[i] = caminho
    finally:
        projeto.fechar()
    return saida


def leitura_do_instantaneo(caminho: Path):
    import medir_motores as mm

    dados = json.loads(caminho.read_text(encoding="utf-8"))
    linhas = tuple(tuple((texto, tuple(gids)) for texto, gids in linha) for linha in dados["linhas"])
    return mm.Leitura(linhas, frozenset(dados["fortes"]))


def ordem_de_conferencia(por_livro: Dict[str, List[int]], semente: int) -> List[List]:
    """A ordem sorteada em que o usuário confere as páginas, alternando os livros: as duas primeiras
    (uma de cada livro) medem o tempo da Dec-K5."""
    rng = np.random.default_rng(semente + 1)
    filas = {nome: [int(i) for i in rng.permutation(paginas)] for nome, paginas in por_livro.items()}
    ordem = []
    while any(filas.values()):
        for nome in sorted(filas):
            if filas[nome]:
                ordem.append([nome, filas[nome].pop(0)])
    return ordem


def sortear_o_teste(destino: Path, alvo: int = ALVO_POR_LIVRO, semente: int = SEMENTE) -> dict:
    """O reservatório de cada livro do teste, lido em T0, e as páginas escolhidas."""
    import fitz

    livros = {}
    for n, livro in enumerate(b for b in LIVROS if b.papel == TESTE):
        pdf = PASTA_DOS_PDFS / livro.pdf
        with fitz.open(pdf) as documento:
            total = len(documento)
        reservatorio = sortear_reservatorio(permitidas(total, livro.excluir),
                                            alvo * RESERVATORIO, semente + n)
        caminhos = ler_em_t0(livro, reservatorio, destino)
        contagens = {i: contar(leitura_do_instantaneo(c), livro.letras) for i, c in caminhos.items()}
        palavras = {i: c[0] for i, c in contagens.items()}
        lances = {i: c[1] for i, c in contagens.items()}
        livros[livro.nome] = {
            "pdf": livro.pdf, "pdf_sha256": sha256(pdf), "paginas_no_pdf": total,
            "excluir": [list(x) for x in livro.excluir], "letras": livro.letras,
            "reservatorio": reservatorio,
            "contagens": {f"i{i:04d}": {"palavras": palavras[i], "lances": lances[i]}
                          for i in reservatorio},
            "t0_sha256": {f"i{i:04d}": sha256(c) for i, c in caminhos.items()},
            "escolhidas": estratificar(lances, palavras, alvo, semente + n)}
    return livros


def particao(livros_do_teste: dict, semente: int = SEMENTE) -> dict:
    return {"esquema": "abbychess.comite-particao/v1", "semente": semente,
            "distancia_entre_paginas": DISTANCIA, "palavras_minimas": PALAVRAS_MINIMAS,
            "estratos": ESTRATOS,
            "teste": livros_do_teste,
            "selecao": {"gabarito": list(SELECAO_DO_GABARITO),
                        "provisoria": [b.nome for b in LIVROS if b.papel == VISTO]},
            "vistos": {b.nome: {"pdf": b.pdf, "pdf_sha256": sha256(PASTA_DOS_PDFS / b.pdf)}
                       for b in LIVROS if b.papel == VISTO},
            "ordem_de_conferencia": ordem_de_conferencia(
                {nome: v["escolhidas"] for nome, v in livros_do_teste.items()}, semente)}


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    analisador.add_argument("--destino", type=Path, default=pasta_da_verdade())
    analisador.add_argument("--saida", type=Path,
                            default=RAIZ / "docs" / "medidas" / "comite-particao.json")
    analisador.add_argument("--alvo", type=int, default=ALVO_POR_LIVRO)
    args = analisador.parse_args(argv)
    if args.saida.exists():
        print(f"{args.saida} já existe: o sorteio é antes de ler e uma vez só.", file=sys.stderr)
        return 1
    resultado = particao(sortear_o_teste(args.destino, args.alvo))
    args.saida.write_text(json.dumps(resultado, ensure_ascii=False, indent=1) + "\n",
                          encoding="utf-8", newline="\n")
    for nome, v in resultado["teste"].items():
        print(nome, "escolhidas", len(v["escolhidas"]), "lances",
              sum(v["contagens"][f"i{i:04d}"]["lances"] for i in v["escolhidas"]))
    print("primeiras:", resultado["ordem_de_conferencia"][:2])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
