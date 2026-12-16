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

A classe vem só da verdade, por `tokens.classificar_token`, e a normalização e o alinhamento são os
de `tokens` (CA-R1.7): a fila, o F-3, `medir_sincronia` e a régua não discordam. Nesta versão o
erro conta na classe do token inteiro, não na do subtoken (§1); o motor é só o `programa`.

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
from typing import Dict, FrozenSet, Iterable, List, Sequence, Tuple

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
            medida.classes[tk.classificar_token(palavra, letras).classe].n += 1
    return medida


def medir_pagina(verdade: Sequence[str], leitura: Leitura, letras: str) -> Medida:
    """A verdade (as linhas da página, em ordem) contra a leitura, alinhadas na página inteira:
    as quebras de linha da referência nem sempre são as do livro (como em `medir_sincronia`)."""
    palavras = palavras_lidas(leitura, letras)
    lida = " ".join(p[0] for p in palavras)
    dono = [k for k, (texto, _g, _n) in enumerate(palavras) for _c in texto + " "][:len(lida)]
    marcada = [bool(set(gids) & leitura.fortes) for _t, gids, _n in palavras]
    avaliados = tk.avaliar_a_linha(" ".join(verdade), lida, letras)
    alinhadas = [{dono[j] for j in a.indices_lidos} for a in avaliados]
    medida = Medida(lidos=len(palavras), marcados=sum(marcada))
    for k, a in enumerate(avaliados):
        vizinhas = alinhadas[k] or _vizinhas(alinhadas, k)
        _somar(medida.classes[a.token.classe], a, any(marcada[w] for w in vizinhas), letras)
    tocadas = set().union(*alinhadas) if alinhadas else set()
    sobras = [w for w in range(len(palavras)) if w not in tocadas]
    medida.inventados = len(sobras)
    medida.inventados_marcados = sum(marcada[w] for w in sobras)
    return medida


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
    if a.token.classe == tk.LANCE and tk.classificar_token(a.lido, letras).classe == tk.LANCE:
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


def medir(corpus: Path, ler: bool) -> Dict[str, dict]:
    """{livro: a régua}, e "todos": a soma, só para dizer "nestes livros" (§1)."""
    por_livro: Dict[str, dict] = {}
    total = Medida()
    for livro, (paginas, letras) in paginas_do_gabarito(corpus).items():
        medida = Medida()
        if ler:
            for pagina, leitura in zip(paginas, _leituras(livro, paginas, letras, corpus)):
                medida.somar(medir_pagina(pagina.linhas, leitura, letras))
        else:
            for pagina in paginas:
                medida.somar(contar_verdade(pagina.linhas, letras))
        total.somar(medida)
        por_livro[livro] = {"paginas": len(paginas), "letras": letras, **medida.relatorio()}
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
    args = analisador.parse_args(argv)
    import core

    corpus = Path(core.__file__).resolve().parent.parent / "benchmarks" / "corpus_v2"
    data = datetime.date.today().isoformat()
    resultado = {"data": data, "ambiente": ambiente(),
                 "por_motor": {MOTOR: medir(corpus, ler=not args.so_gabarito)},
                 "so_gabarito": args.so_gabarito,
                 "alinhamento": "sequencial, na página inteira: exploratório (sem caixa de linha, "
                                "a §1 pede a comparação flexível)",
                 "exploratorio": "Seirawan já visto; corpus_v2 sem auditoria: não aprova alvo"}
    destino = destino_da_medida(data, "motores-gabarito" if args.so_gabarito else "motores")
    destino.write_text(json.dumps(resultado, ensure_ascii=False, indent=1) + "\n",
                       encoding="utf-8", newline="\n")
    todos = resultado["por_motor"][MOTOR]
    print(json.dumps({livro: v["classes"][tk.LANCE] for livro, v in todos.items()},
                     ensure_ascii=False, indent=1))
    print(destino.relative_to(RAIZ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
