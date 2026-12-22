r"""A régua R-1 (SPEC da página perfeita, §1 e §3.1; SPEC-ocr-comite, KM-0).

    python ferramentas\medir_motores.py                 # lê as páginas do gabarito e mede
    python ferramentas\medir_motores.py --so-gabarito   # sem ler: só o N de cada classe

Por classe, por livro e por motor, os números da §1:

- **erro bruto,** por tipo: troca, falta, espaço, sumiu; e o lance errado de **forma válida** à
  parte, como gravidade máxima (CA-R1.3);
- **erro silencioso:** token da verdade errado e não sinalizado, ÷ os tokens da classe. É a
  métrica primária, e nunca sai sem o `m` do mesmo sinal;
- **trabalho:** `m` = tokens lidos com marca forte ÷ tokens lidos, e a precisão das marcas.

**Token sinalizado:** um token lido alinhado a ele tem um glifo com **marca forte**
(`evidencia.da_pagina`: □, palavra que desmente, lance ilegal). O realce de hoje (confiança
abaixo de 0,90) não é marca forte. No `sumiu`, valem os tokens lidos dos vizinhos.

A classe vem só da verdade, por `tokens.classe_da_verdade` (a de `classificar_token`, mais o lance
longo, que a leitura ainda não aceita), e a normalização e o alinhamento são os
de `tokens` (CA-R1.7): a fila, o F-3, `medir_sincronia` e a régua não discordam. Nesta versão o
erro conta na classe do token inteiro, não na do subtoken (§1); o motor é só o `programa`.

**Alinhamento (§1):** a comparação flexível (FCA) por padrão: cada linha da verdade casa com o
trecho lido que mais se parece com ela, em qualquer ordem (`casar_linhas`). `--alinhamento
sequencial` alinha a página inteira numa sequência só, como `medir_sincronia` (exploratório). O
JSON diz qual foi. Casar pela caixa (o Seirawan tem `caixa_rel`) fica para depois.

Os gabaritos são os de `medir_sincronia`: as 7 páginas do Seirawan (`verdade/xv`) e as 4 do
`corpus_v2` do core (Aagaard, Nunn, Yusupov). O JSON não leva texto de livro (CA-R1.4: leva o
ambiente). **Exploratório:** o Seirawan já foi visto, e o `corpus_v2` não foi auditado.
Carga: uma leitura das 11 páginas.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, FrozenSet, Iterable, List, Optional, Sequence, Tuple

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "ferramentas"))

import medir_sincronia as ms  # noqa: E402
from comum import VERDADE, destino_da_medida, estado_do_git  # noqa: E402

from abbychess import decodificador_de_lances as dl  # noqa: E402
from abbychess import tokens as tk  # noqa: E402

CLASSES = (tk.LANCE, tk.NUMERO, tk.SINAL, tk.FIGURINA, tk.PROSA)
TIPOS = ("troca", "falta", "espaco", "sumiu")
MOTOR = "programa"

#: Uma palavra lida: o texto normalizado (semântica), os gids e a linha.
Palavra = Tuple[str, Tuple[int, ...], int]


@dataclass(frozen=True)
class Leitura:
    """A leitura de uma página para a régua: as palavras de cada linha, com os gids, e os gids
    com marca forte."""

    linhas: Tuple[Tuple[Tuple[str, Tuple[int, ...]], ...], ...]
    fortes: FrozenSet[int] = frozenset()


@dataclass
class Contagem:
    """Os números de uma classe, somáveis entre páginas e livros."""

    n: int = 0
    errados: Dict[str, int] = field(default_factory=lambda: dict.fromkeys(TIPOS, 0))
    silenciosos: int = 0
    sinalizados: int = 0
    errados_sinalizados: int = 0
    forma_valida: int = 0
    forma_valida_silenciosos: int = 0

    def somar(self, outra: "Contagem") -> None:
        self.n += outra.n
        for tipo in TIPOS:
            self.errados[tipo] += outra.errados[tipo]
        for nome in ("silenciosos", "sinalizados", "errados_sinalizados", "forma_valida",
                     "forma_valida_silenciosos"):
            setattr(self, nome, getattr(self, nome) + getattr(outra, nome))

    def relatorio(self) -> dict:
        errados = sum(self.errados.values())
        return {"n": self.n, "errados": errados, "por_tipo": dict(self.errados),
                "bruto": _razao(errados, self.n), "silenciosos": self.silenciosos,
                "silencioso": _razao(self.silenciosos, self.n), "sinalizados": self.sinalizados,
                "precisao": _razao(self.errados_sinalizados, self.sinalizados),
                "forma_valida": self.forma_valida,
                "forma_valida_silenciosos": self.forma_valida_silenciosos}


@dataclass
class Medida:
    """A régua de uma página, de um livro ou de todos: por classe, mais o trabalho."""

    classes: Dict[str, Contagem] = field(default_factory=lambda: {c: Contagem() for c in CLASSES})
    lidos: int = 0
    marcados: int = 0
    inventados: int = 0
    inventados_marcados: int = 0

    def somar(self, outra: "Medida") -> None:
        for classe in CLASSES:
            self.classes[classe].somar(outra.classes[classe])
        self.lidos += outra.lidos
        self.marcados += outra.marcados
        self.inventados += outra.inventados
        self.inventados_marcados += outra.inventados_marcados

    def relatorio(self) -> dict:
        return {"classes": {c: k.relatorio() for c, k in self.classes.items()},
                "tokens_lidos": self.lidos, "marcados": self.marcados,
                "m": _razao(self.marcados, self.lidos),
                "estrutura": {"inventados": self.inventados,
                              "inventados_marcados": self.inventados_marcados}}


def _razao(a: int, b: int):
    return round(a / b, 4) if b else None


def palavras_lidas(leitura: Leitura, letras: str) -> List[Palavra]:
    """As palavras da leitura, normalizadas como a verdade (semântica)."""
    saida = []
    for n, linha in enumerate(leitura.linhas):
        for texto, gids in linha:
            for parte in tk.normalizar(texto, tk.SEMANTICA, letras).split():
                saida.append((parte, gids, n))
    return saida


def contar_verdade(verdade: Sequence[str], letras: str) -> Medida:
    """Só o N de cada classe, sem leitura (CA-KM0.1)."""
    medida = Medida()
    for linha in verdade:
        for palavra in tk.normalizar(linha, tk.SEMANTICA, letras).split():
            medida.classes[tk.classe_da_verdade(palavra, letras)].n += 1
    return medida


SEQUENCIAL, FCA = "sequencial", "fca"
#: Um trecho lido entra na linha da verdade se casa pelo menos isto dos caracteres do menor dos
#: dois (como na FCA): a linha da referência pode ser um parágrafo inteiro, e a lida, um pedaço.
CASAMENTO_MINIMO = 0.5
#: Os blocos casados menores que isto não ordenam nem cobrem: são acaso.
BLOCO_MINIMO = 3
#: As passadas da FCA: a segunda casa o que sobrou das linhas lidas com o que falta da verdade.
PASSADAS = 3


def medir_pagina(verdade: Sequence[str], leitura: Leitura, letras: str,
                 modo: str = FCA) -> Medida:
    """A verdade (as linhas da página, em ordem) contra a leitura.

    **FCA** (o padrão): cada linha da verdade é casada com os trechos de palavras lidas que mais
    se parecem com ela, em qualquer linha lida e em qualquer ordem; uma linha da verdade (às vezes
    um parágrafo) pode juntar muitos trechos, e uma lida pode servir a mais de uma linha da verdade.
    A ordem não conta aqui (ela é só o Kendall, §1). **Sequencial:** a página
    inteira numa sequência só, como em `medir_sincronia` (exploratório)."""
    palavras = palavras_lidas(leitura, letras)
    marcada = [bool(set(gids) & leitura.fortes) for _t, gids, _n in palavras]
    medida = Medida(lidos=len(palavras), marcados=sum(marcada))
    if modo == SEQUENCIAL:
        trechos = [(" ".join(verdade), list(range(len(palavras))))]
    else:
        normais = [tk.normalizar(ln, tk.SEMANTICA, letras) for ln in verdade]
        trechos = list(zip(normais, casar_linhas(normais, palavras)))
    tocadas: set = set()
    for texto, indices in trechos:
        tocadas |= _avaliar_trecho(texto, indices, palavras, marcada, letras, medida)
    sobras = [w for w in range(len(palavras)) if w not in tocadas]
    medida.inventados = len(sobras)
    medida.inventados_marcados = sum(marcada[w] for w in sobras)
    return medida


def _avaliar_trecho(texto: str, indices: Sequence[int], palavras: List[Palavra], marcada,
                    letras: str, medida: Medida) -> set:
    """Os tokens de `texto` (verdade) contra as palavras lidas `indices`; as tocadas."""
    lida = " ".join(palavras[w][0] for w in indices)
    dono = [w for w in indices for _c in palavras[w][0] + " "][:len(lida)]
    avaliados = tk.avaliar_a_linha(texto, lida, letras)
    alinhadas = [{dono[j] for j in a.indices_lidos} for a in avaliados]
    for k, a in enumerate(avaliados):
        vizinhas = alinhadas[k] or _vizinhas(alinhadas, k)
        _somar(medida.classes[tk.classe_da_verdade(a.token.texto, letras)], a,
               any(marcada[w] for w in vizinhas), letras)
    return set().union(*alinhadas) if alinhadas else set()


def _linhas_lidas(palavras: List[Palavra]) -> List[List[int]]:
    linhas: Dict[int, List[int]] = {}
    for w, (_t, _g, n) in enumerate(palavras):
        linhas.setdefault(n, []).append(w)
    return list(linhas.values())


def _donos_das_letras(texto: str) -> List[Optional[int]]:
    """De cada caractere, o índice da palavra dele; None nos espaços."""
    donos: List[Optional[int]] = []
    n = 0
    for c in texto:
        if c == " ":
            donos.append(None)
            n += 1
        else:
            donos.append(n)
    return donos


def _corridas_livres(palavras: List[Palavra], livres: set) -> List[List[int]]:
    """As sequências de palavras livres seguidas, dentro de cada linha lida."""
    corridas = []
    for linha in _linhas_lidas(palavras):
        atual: List[int] = []
        for w in linha:
            if w in livres:
                atual.append(w)
            elif atual:
                corridas.append(atual)
                atual = []
        if atual:
            corridas.append(atual)
    return corridas


def _candidatos(verdade: Sequence[str], palavras: List[Palavra], linhas: List[List[int]]):
    """(cobertura, linha da verdade, palavras do trecho lido, palavras da verdade cobertas), de
    cada par (linha da verdade, linha lida) que casa caracteres. O casamento é por caractere,
    não por palavra: uma linha de lances com erro em todo token ainda casa."""
    import difflib

    saida = []
    for t, alvo in enumerate(verdade):
        if not alvo:
            continue
        donos_v = _donos_das_letras(alvo)
        for linha in linhas:
            lida = " ".join(palavras[w][0] for w in linha)
            dono = [w for w in linha for _c in palavras[w][0] + " "][:len(lida)]
            blocos = [b for b in difflib.SequenceMatcher(None, alvo, lida, autojunk=False)
                      .get_matching_blocks() if b.size]
            if not blocos:
                continue
            letras_v = {b.a + i for b in blocos for i in range(b.size)}
            fortes = [b for b in blocos if b.size >= BLOCO_MINIMO] or blocos
            cobertas = {donos_v[b.a + i] for b in fortes for i in range(b.size)} - {None}
            maior = max(fortes, key=lambda b: b.size)
            de = max(0, blocos[0].b - blocos[0].a)
            ate = min(len(lida), blocos[-1].b + blocos[-1].size + len(alvo)
                      - blocos[-1].a - blocos[-1].size)
            trecho = sorted({dono[j] for j in range(de, ate) if lida[j] != " "},
                            key=linha.index)
            cobertura = len(letras_v) / min(len(alvo), len(lida))
            saida.append((cobertura, t, trecho, cobertas, maior.a))
    return sorted(saida, key=lambda c: (-c[0], c[1], c[2][0] if c[2] else -1))


def casar_linhas(verdade: Sequence[str], palavras: List[Palavra]) -> List[List[int]]:
    """A FCA, gulosa: os melhores pares primeiro; uma palavra lida entra numa linha só, e uma
    linha da verdade aceita outro trecho se ele cobre palavras dela ainda não cobertas. As palavras
    de cada linha da verdade, com os trechos na ordem em que caem nela."""
    livres = set(range(len(palavras)))
    trechos: List[List[Tuple[int, List[int]]]] = [[] for _ in verdade]
    cobertas: List[set] = [set() for _ in verdade]
    for _passada in range(PASSADAS):
        corridas = _corridas_livres(palavras, livres)
        antes = len(livres)
        for cobertura, t, trecho, cobre, posicao in _candidatos(verdade, palavras, corridas):
            if cobertura < CASAMENTO_MINIMO or not cobre - cobertas[t] or not trecho:
                continue
            if not set(trecho) <= livres:
                continue
            livres -= set(trecho)
            cobertas[t] |= cobre
            trechos[t].append((posicao, trecho))
        if len(livres) == antes:
            break
    return [[w for _p, trecho in sorted(ts) for w in trecho] for ts in trechos]


def _vizinhas(alinhadas: List[set], k: int) -> set:
    """No `sumiu`, os tokens lidos dos vizinhos da verdade (o anterior e o seguinte)."""
    antes = next((alinhadas[i] for i in range(k - 1, -1, -1) if alinhadas[i]), set())
    depois = next((alinhadas[i] for i in range(k + 1, len(alinhadas)) if alinhadas[i]), set())
    return set(antes) | set(depois)


def _somar(contagem: Contagem, a, sinalizado: bool, letras: str) -> None:
    contagem.n += 1
    contagem.sinalizados += sinalizado
    if a.certo:
        return
    contagem.errados[a.erro] += 1
    contagem.errados_sinalizados += sinalizado
    contagem.silenciosos += not sinalizado
    if tk.classe_da_verdade(a.token.texto, letras) == tk.LANCE and \
            tk.classe_da_verdade(a.lido, letras) == tk.LANCE:
        contagem.forma_valida += 1
        contagem.forma_valida_silenciosos += not sinalizado


def leitura_do_documento(documento, fortes: Iterable[int] = (), chave: str = "en") -> Leitura:
    """A `Leitura` de um `Documento` montado (`texto.montar`): o texto corrido, como na fila."""
    linhas = tuple(tuple((p.token.texto, tuple(p.gids)) for p in palavras)
                   for _b, _l, palavras in dl.palavras_de_texto(documento, chave))
    return Leitura(linhas, frozenset(fortes))


def _ler(fonte: Path, indices: Sequence[int], letras: str) -> List[Leitura]:
    """Lê as páginas num projeto temporário, com os modelos globais, e devolve a leitura de cada
    uma com as marcas fortes de hoje (`evidencia.da_pagina`)."""
    from abbychess import diagramas as dg
    from abbychess import evidencia as ev
    from abbychess import livro as lv
    from abbychess import pagina as pg
    from abbychess import texto as tx
    from abbychess.leitor import LeitorDoLivro
    from abbychess.projeto import ProjetoDeLivro

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
        projeto = ProjetoDeLivro.criar(pasta, "regua", fonte)
        projeto.dados.letras_das_pecas = letras if len(letras) == 5 else ""
        chave = projeto.dados.chave_das_pecas
        leitor = LeitorDoLivro.com_modelos_globais(projeto.pasta_de_padroes,
                                                   limiares=projeto.dados.limiares)
        lv.reconhecer_paginas(projeto, pg.fonte_do_projeto(projeto), leitor, indices)
        saida = []
        for i in indices:
            modelo = projeto.carregar_modelo(i)
            documento = tx.montar(modelo)
            fortes = ev.da_pagina(modelo, documento, dg.com_ids(list(modelo.diagramas)), chave)
            saida.append(leitura_do_documento(documento, fortes.fortes, chave))
        projeto.fechar()
    return saida


def paginas_do_gabarito(corpus: Path) -> Dict[str, Tuple[List[ms.PaginaDaVerdade], str]]:
    """{livro: (as páginas da verdade, as letras das peças)}, como em `medir_sincronia`."""
    livros = {"seirawan": ([ms.pagina_do_gabarito(json.loads(
        (VERDADE / "xv" / f"i{i:03d}.json").read_text(encoding="utf-8")), f"i{i:03d}")
        for i in ms.INDICES_DO_SEIRAWAN], ms.LETRAS_DO_SEIRAWAN)}
    for livro, (nomes, letras) in ms.CORPUS.items():
        livros[livro] = ([ms.pagina_de_referencia(
            (corpus / "references" / f"{n}.txt").read_text(encoding="utf-8"), n) for n in nomes],
            letras)
    return livros


def _leituras(livro: str, paginas, letras: str, corpus: Path) -> List[Leitura]:
    if livro == "seirawan":
        from rotular import PASTA_DOS_PDFS

        pdf_do_xv = json.loads((VERDADE / "xv" / f"i{ms.INDICES_DO_SEIRAWAN[0]:03d}.json")
                               .read_text(encoding="utf-8"))["pdf"]
        return _ler(next(PASTA_DOS_PDFS.rglob(pdf_do_xv)), ms.INDICES_DO_SEIRAWAN, letras)
    return [_ler(corpus / "images" / f"{p.nome}.png", [0], letras)[0] for p in paginas]


def medir(corpus: Path, ler: bool, modo: str = FCA) -> Dict[str, dict]:
    """{livro: a régua}, e "todos": a soma, só para dizer "nestes livros" (§1)."""
    por_livro: Dict[str, dict] = {}
    total = Medida()
    for livro, (paginas, letras) in paginas_do_gabarito(corpus).items():
        medida = Medida()
        if ler:
            for pagina, leitura in zip(paginas, _leituras(livro, paginas, letras, corpus)):
                medida.somar(medir_pagina(pagina.linhas, leitura, letras, modo))
        else:
            for pagina in paginas:
                medida.somar(contar_verdade(pagina.linhas, letras))
        total.somar(medida)
        por_livro[livro] = {"paginas": len(paginas), "letras": letras, "alinhamento": modo,
                            **medida.relatorio()}
    por_livro["todos"] = total.relatorio()
    return por_livro


def _sha256(arquivo: Path):
    if not arquivo.is_file():
        return None
    digest = hashlib.sha256()
    with arquivo.open("rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            digest.update(bloco)
    return digest.hexdigest()


def _git_do_core(raiz: Path, *args) -> str:
    return subprocess.run(["git", *args], cwd=raiz, capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout.strip()


def ambiente() -> dict:
    """CA-R1.4: o commit do programa, o commit e o estado sujo do core, o SHA-256 do modelo e as
    versões dos motores."""
    import core
    import torch

    raiz = Path(core.__file__).resolve().parent.parent
    return {**estado_do_git(), "commit_do_core": _git_do_core(raiz, "rev-parse", "HEAD") or None,
            "core_sujo": bool(_git_do_core(raiz, "status", "--porcelain")),
            "modelo_sha256": _sha256(raiz / "custom_model.pth"),
            "versoes": {"python": sys.version.split()[0], "torch": torch.__version__},
            "motores": [MOTOR], "programa": "modelos globais, padrões do livro vazios"}


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--so-gabarito", action="store_true",
                            help="sem ler: só o N de cada classe (CA-KM0.1)")
    analisador.add_argument("--alinhamento", choices=[FCA, SEQUENCIAL], default=FCA)
    args = analisador.parse_args(argv)
    import core

    corpus = Path(core.__file__).resolve().parent.parent / "benchmarks" / "corpus_v2"
    data = datetime.date.today().isoformat()
    resultado = {"data": data, "ambiente": ambiente(),
                 "por_motor": {MOTOR: medir(corpus, not args.so_gabarito, args.alinhamento)},
                 "so_gabarito": args.so_gabarito,
                 "alinhamento": args.alinhamento,
                 "exploratorio": "Seirawan já visto; corpus_v2 sem auditoria: não aprova alvo"}
    base = "motores-gabarito" if args.so_gabarito else "motores"
    destino = destino_da_medida(data, base if args.alinhamento == FCA else f"{base}-sequencial")
    destino.write_text(json.dumps(resultado, ensure_ascii=False, indent=1) + "\n",
                       encoding="utf-8", newline="\n")
    todos = resultado["por_motor"][MOTOR]
    print(json.dumps({livro: v["classes"][tk.LANCE] for livro, v in todos.items()},
                     ensure_ascii=False, indent=1))
    print(destino.relative_to(RAIZ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
