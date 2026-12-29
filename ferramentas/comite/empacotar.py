r"""KD-5 (SPEC-ocr-comite): os recortes normalizados uma vez, por receita, fora do git.

    python ferramentas\comite\empacotar.py [--inventario PASTA] [--origem PASTA] [--saida PASTA]
                                           [--processos 4] [--quarentena ARQUIVO]

Lê o `manifesto.jsonl` do inventário (`inventario.py`), divide os recortes em treino e validação
interna (`partes.py`, por grupo) e grava, em `--saida` (padrão:
`%LOCALAPPDATA%\AbbyChessCraft\comite\dados\<sha256 do manifesto>\`):

- `r32e.npy` e `r32b.npy`: (N, 32, 32) `uint8`, pela receita de `abbychess.comite.entrada`, a
  mesma do app (CA-KD5.2). O PNG é lido como o core lê a base (`cv2.imdecode`, cinza), não o
  cache de pixels do inventário, que reduz pelo Pillow;
- `rotulos.npy` (`int16`), `parte.npy` (0 treino, 1 validação), `grupo.npy`, `esticado.npy`;
- `caminhos.txt`, um recorte por linha, na ordem dos arrays;
- `pacote.json`: as classes (`idx_to_char` na forma do core, `classes_sha256`), a contagem por
  classe e parte, a divisão e o `sha256` do manifesto e da partição.

Entram só os recortes únicos (sem `copia_de`): a cópia exata é a sobreamostragem gravada em
disco e não acrescenta nada ao treino. A **quarentena** (`quarentena.jsonl`, KD-3: `caminho`,
`decisao` = `descartar` ou `trocar`, e `classe` na troca) vale **só no treino**: o descartado sai,
o trocado muda de classe; a validação fica como está.

**Dec-K6 (a, o padrão):** a ligadura com menos de 20 recortes únicos (`LIGADURA_RARA`) sai do
pacote; a classe deixa de existir, e as letras que a compõem são lidas como letras. O
`pacote.json` lista as desfeitas em `ligaduras_desfeitas`. `--manter-ligaduras-raras` é a Dec-K6 b.

O relatório vai a `docs/medidas/AAAA-MM-DD-comite-pacote.json`, sem caminho nem texto de livro.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import sys
import time
from collections import Counter
from multiprocessing import Pool
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "ferramentas"))
sys.path.insert(0, str(RAIZ / "ferramentas" / "comite"))
sys.path.insert(0, str(RAIZ))

from abbychess.comite import entrada  # noqa: E402
from abbychess.comite.cartao import impressao_das_classes  # noqa: E402
from comum import destino_da_medida, estado_do_git  # noqa: E402
import partes as pt  # noqa: E402

RECEITAS = ("r32e", "r32b")
LIGADURA_RARA = 20
PREFIXO_DA_LIGADURA = "ligature_"
PARTE_COD = {pt.TREINO: 0, pt.VALIDACAO: 1}


def pasta_base() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "AbbyChessCraft" / "comite"


def pasta_de_origem() -> Path:
    import core

    return Path(core.__file__).resolve().parent.parent / "training_data"


def caractere_da_pasta(pasta: str) -> str:
    """O caractere de uma classe, como o core (`core.learner.folder_to_char`)."""
    from core.learner import folder_to_char

    return folder_to_char(pasta)


def ler_manifesto(inventario: Path) -> Tuple[List[dict], str]:
    dados = (inventario / "manifesto.jsonl").read_bytes()
    registros = [json.loads(linha) for linha in dados.decode("utf-8").splitlines() if linha]
    return registros, hashlib.sha256(dados).hexdigest()


def ler_quarentena(caminho: Optional[Path]) -> Dict[str, dict]:
    if caminho is None:
        return {}
    decisoes = {}
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        if linha.strip():
            d = json.loads(linha)
            if d.get("decisao") not in ("descartar", "trocar", "confirmar"):
                raise ValueError(f"decisão desconhecida na quarentena: {d!r}")
            decisoes[d["caminho"]] = d
    return decisoes


def receitas_do_recorte(args: Tuple[str, str]) -> Tuple[bytes, bytes]:
    """As receitas de um recorte, em bytes (para o processo filho)."""
    origem, caminho = args
    cinza = entrada.cinza_do_png(Path(origem, caminho).read_bytes())
    return tuple(entrada.aplicar(receita, cinza).tobytes() for receita in RECEITAS)


def escolher(registros: Sequence[dict], partes: Sequence[str],
             quarentena: Dict[str, dict]) -> List[Tuple[int, str, str]]:
    """(índice no manifesto, classe, parte) de cada recorte que entra, na ordem do manifesto."""
    escolhidos = []
    for k, r in enumerate(registros):
        if r.get("copia_de") is not None or r["classe"].startswith("_"):
            continue
        classe, decisao = r["classe"], quarentena.get(r["caminho"])
        if decisao is not None and partes[k] == pt.TREINO:
            if decisao["decisao"] == "descartar":
                continue
            if decisao["decisao"] == "trocar":
                classe = decisao["classe"]
        escolhidos.append((k, classe, partes[k]))
    return escolhidos


def desfazer_ligaduras_raras(escolhidos: Sequence[Tuple[int, str, str]],
                             minimo: int = LIGADURA_RARA
                             ) -> Tuple[List[Tuple[int, str, str]], Dict[str, int]]:
    """Dec-K6 a: tira as ligaduras com menos de `minimo` recortes (contados depois da quarentena,
    treino e validação juntos). Devolve o que fica e as desfeitas com a contagem."""
    contagem = Counter(classe for _k, classe, _p in escolhidos)
    desfeitas = {c: n for c, n in sorted(contagem.items())
                 if c.startswith(PREFIXO_DA_LIGADURA) and n < minimo}
    return [e for e in escolhidos if e[1] not in desfeitas], desfeitas


def classes_do_pacote(escolhidos: Sequence[Tuple[int, str, str]],
                      caractere=caractere_da_pasta) -> Tuple[List[str], Dict[str, str]]:
    """As pastas em ordem de texto, como o core numera (`sorted` das pastas com amostra)."""
    pastas = sorted({classe for _k, classe, _p in escolhidos})
    return pastas, {str(i): caractere(p) for i, p in enumerate(pastas)}


def empacotar(registros: Sequence[dict], sha_do_manifesto: str, origem: Path, saida: Path,
              processos: int = 4, quarentena: Optional[Dict[str, dict]] = None,
              caractere=caractere_da_pasta, desfazer_ligaduras: bool = True) -> dict:
    inicio = time.perf_counter()
    if saida.resolve().is_relative_to(RAIZ.resolve()):
        raise ValueError(f"o pacote não pode ficar sob o repositório (CA-KD5.3): {saida}")
    divisao = pt.dividir(registros)
    escolhidos = escolher(registros, divisao["partes"], quarentena or {})
    desfeitas: Dict[str, int] = {}
    if desfazer_ligaduras:
        escolhidos, desfeitas = desfazer_ligaduras_raras(escolhidos)
    pastas, idx_to_char = classes_do_pacote(escolhidos, caractere)
    indice_da_pasta = {p: i for i, p in enumerate(pastas)}
    n = len(escolhidos)
    arrays = {receita: np.empty((n, entrada.LADO, entrada.LADO), dtype=np.uint8)
              for receita in RECEITAS}
    tarefas = [(str(origem), registros[k]["caminho"]) for k, _c, _p in escolhidos]
    if processos > 1 and n > 1000:
        with Pool(processos) as pool:
            resultados = pool.imap(receitas_do_recorte, tarefas, chunksize=256)
            _encher(arrays, resultados)
    else:
        _encher(arrays, map(receitas_do_recorte, tarefas))
    rotulos = np.array([indice_da_pasta[c] for _k, c, _p in escolhidos], dtype=np.int16)
    parte = np.array([PARTE_COD[p] for _k, _c, p in escolhidos], dtype=np.uint8)
    grupo = np.array([int(registros[k]["grupo"]) for k, _c, _p in escolhidos], dtype=np.int16)
    esticado = np.array([bool(registros[k]["esticado"]) for k, _c, _p in escolhidos], dtype=bool)
    caminhos = [registros[k]["caminho"] for k, _c, _p in escolhidos]
    sha_da_particao = hashlib.sha256(
        "".join(f"{c}\t{p}\n" for c, p in zip(caminhos, parte.tolist())).encode("utf-8")
    ).hexdigest()
    contagem = _contagem(pastas, rotulos, parte)
    pacote = {"versao": 1, "sha256_do_manifesto": sha_do_manifesto,
              "sha256_da_particao": sha_da_particao, "recortes": n, "receitas": list(RECEITAS),
              "pastas": pastas, "idx_to_char": idx_to_char,
              "classes_sha256": impressao_das_classes(idx_to_char), "num_classes": len(pastas),
              "por_classe": contagem, "divisao": divisao["resumo"],
              "grupos_da_validacao": divisao["grupos_da_validacao"],
              "quarentena": dict(Counter(d["decisao"] for d in (quarentena or {}).values())),
              "ligaduras_desfeitas": desfeitas,
              "esticado": round(float(esticado.mean()), 4) if n else None}
    _gravar(saida, arrays, rotulos, parte, grupo, esticado, caminhos, pacote)
    pacote["segundos"] = round(time.perf_counter() - inicio, 1)
    return pacote


def _encher(arrays: dict, resultados) -> None:
    for i, blocos in enumerate(resultados):
        for receita, bloco in zip(RECEITAS, blocos):
            arrays[receita][i] = np.frombuffer(bloco, dtype=np.uint8).reshape(entrada.LADO,
                                                                              entrada.LADO)


def _contagem(pastas: Sequence[str], rotulos: np.ndarray, parte: np.ndarray) -> dict:
    treino = np.bincount(rotulos[parte == 0], minlength=len(pastas))
    validacao = np.bincount(rotulos[parte == 1], minlength=len(pastas))
    return {p: [int(t), int(v)] for p, t, v in zip(pastas, treino, validacao)}


def _gravar(saida: Path, arrays, rotulos, parte, grupo, esticado, caminhos, pacote) -> None:
    """Tudo por arquivo temporário; o `pacote.json` por último, porque é ele que diz que o pacote
    está completo."""
    saida.mkdir(parents=True, exist_ok=True)
    (saida / "pacote.json").unlink(missing_ok=True)
    blocos = {**{f"{r}.npy": a for r, a in arrays.items()}, "rotulos.npy": rotulos,
              "parte.npy": parte, "grupo.npy": grupo, "esticado.npy": esticado}
    for nome, array in blocos.items():
        with open(saida / f"{nome}.tmp", "wb") as f:
            np.save(f, array)
        os.replace(saida / f"{nome}.tmp", saida / nome)
    (saida / "caminhos.txt").write_text("".join(c + "\n" for c in caminhos), encoding="utf-8",
                                        newline="\n")
    (saida / "pacote.json").write_text(json.dumps(pacote, ensure_ascii=False, indent=1) + "\n",
                                       encoding="utf-8", newline="\n")


def carregar(pasta: Path) -> dict:
    """O pacote gravado: o `pacote.json` e os arrays (para o treino e os testes)."""
    pacote = json.loads((pasta / "pacote.json").read_text(encoding="utf-8"))
    for nome in (*pacote["receitas"], "rotulos", "parte", "grupo", "esticado"):
        pacote[nome] = np.load(pasta / f"{nome}.npy")
    return pacote


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--inventario", type=Path, default=None)
    analisador.add_argument("--origem", type=Path, default=None)
    analisador.add_argument("--saida", type=Path, default=None)
    analisador.add_argument("--processos", type=int, default=4)
    analisador.add_argument("--quarentena", type=Path, default=None)
    analisador.add_argument("--manter-ligaduras-raras", action="store_true",
                            help="Dec-K6 b: as ligaduras com menos de 20 recortes ficam")
    analisador.add_argument("--sem-relatorio", action="store_true")
    args = analisador.parse_args(argv)
    inventario = args.inventario or pasta_base() / "inventario"
    registros, sha = ler_manifesto(inventario)
    saida = args.saida or pasta_base() / "dados" / sha
    pacote = empacotar(registros, sha, args.origem or pasta_de_origem(), saida, args.processos,
                       ler_quarentena(args.quarentena),
                       desfazer_ligaduras=not args.manter_ligaduras_raras)
    print(json.dumps({c: pacote[c] for c in ("recortes", "num_classes", "esticado", "segundos")}
                     | {"treino": pacote["divisao"]["treino"],
                        "validacao": pacote["divisao"]["validacao"], "saida": str(saida)},
                     ensure_ascii=False, indent=1))
    if not args.sem_relatorio:
        data = datetime.date.today().isoformat()
        relatorio = {"data": data, **estado_do_git(),
                     **{c: v for c, v in pacote.items() if c != "idx_to_char"}}
        destino = destino_da_medida(data, "comite-pacote")
        destino.write_text(json.dumps(relatorio, ensure_ascii=False, indent=1) + "\n",
                           encoding="utf-8", newline="\n")
        print(destino.relative_to(RAIZ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
