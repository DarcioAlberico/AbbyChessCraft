r"""KL-1 (SPEC-ocr-comite): o pacote das linhas reais para o leitor de linha (CRNN-CTC).

Roda no ambiente do app:

    .venv\Scripts\python.exe ferramentas\comite\linhas.py [--origem PASTA] [--saida PASTA] [--decisoes ARQUIVO]

**As linhas conferidas** (`training_data_linhas`, 1.301, `rec_gt.txt`) não dizem o livro: o nome
é `pagina_NNNN_linha_MMMMM`, e páginas de livros diferentes se misturam. Pelo texto e pelo PDF,
o que se identifica com segurança é *A Matter of Endgame Technique* (Aagaard, 2022), que não está
no teste nem na Seleção: as páginas 10–12, 121, 122, 450 e 600–610 batem com o texto do PDF na
mesma página. **As outras saem** (a spec manda: "linhas de livros da Seleção e do teste não
entram"):

- 19, 20 e 23: *Grandmaster Preparation – Calculation*, o livro da página de gabarito do Aagaard
  na Seleção (`corpus_v2/aagaard_calculation_p030`);
- 9: a abertura de capítulo dos livros do Yusupov ("Contents ✓ …"), no teste e na Seleção;
- 6: notação descritiva antiga em duas colunas, com cara do *Akiba Rubinstein* (teste);
- 5: uma chave de símbolos sem livro identificado.

**As decisões da grade** (`grade_de_linhas.py`, `linhas/grade/decisoes.jsonl`) entram se houver:
a linha `corrigida` leva o texto novo, a `descartar` sai, e cada registro diz como foi conferido
(`conferida`: `certa`, `corrigida` ou ausente, se a grade ainda não chegou nela).

**A validação interna** são páginas inteiras do mesmo livro (11, 122 e 606): mede o ajuste, não o
livro novo (esse é o da Seleção, CA-KL1.1).

**O marcador.** O alfabeto traz o caractere do marcador do glifo de xadrez (KL-1, §8.1). As caixas
dos glifos de xadrez nas linhas reais saem de `caixas_de_xadrez.py`, num `xadrez.json` ao lado do
pacote; o sintético grava as dele em cada linha.

**O formato** (o mesmo do sintético, `gravar_conjunto`): as imagens em cinza `uint8`, altura 48,
largura proporcional (até 1.280), postas lado a lado numa matriz só (`imagens.npy`), com
`inicio.npy` e `largura.npy`; e `linhas.json` com o texto, a parte e a página de cada uma, mais o
alfabeto: os caracteres das classes de glifo (as ligaduras viram os caracteres delas), o espaço
e os que as linhas trazem a mais. Fica em `%LOCALAPPDATA%\AbbyChessCraft\comite\linhas\reais`.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Sequence

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from abbychess.comite import marcador as mc  # noqa: E402

ALTURA = 48
LARGURA_MAXIMA = 1280
PAGINAS_DO_LIVRO_DE_FINAIS = frozenset({10, 11, 12, 121, 122, 450, *range(600, 611)})
PAGINAS_DE_VALIDACAO = frozenset({11, 122, 606})
MODELO_PADRAO = "kc8-colada-leve"


def pasta_base() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "AbbyChessCraft" / "comite"


def modelo_padrao() -> Path:
    """A CRNN de linha que as ferramentas usam sem `--modelo`."""
    return pasta_base() / "modelos" / MODELO_PADRAO


def pagina_do_nome(nome: str) -> int:
    """`images/pagina_0606_linha_00012.png` → 606."""
    return int(Path(nome).stem.split("_linha_", 1)[0].rsplit("_", 1)[1])


def ler_manifesto(pasta: Path) -> List[dict]:
    registros = []
    for bruta in (pasta / "rec_gt.txt").read_text(encoding="utf-8").splitlines():
        if "\t" not in bruta:
            continue
        nome, texto = bruta.split("\t", 1)
        texto = " ".join(texto.split())
        if texto and (pasta / nome).is_file():
            registros.append({"nome": nome, "texto": texto, "pagina": pagina_do_nome(nome)})
    return registros


def normalizar_imagem(imagem: np.ndarray, altura: int = ALTURA, largura_maxima: int = LARGURA_MAXIMA) -> np.ndarray:
    """A linha em cinza, na altura fixa, com a proporção (a largura limitada)."""
    if imagem.ndim == 3:
        imagem = cv2.cvtColor(imagem, cv2.COLOR_BGR2GRAY)
    h, w = imagem.shape
    largura = int(min(largura_maxima, max(16, round(w * altura / max(1, h)))))
    return cv2.resize(imagem, (largura, altura), interpolation=cv2.INTER_AREA if h > altura else cv2.INTER_LINEAR)


def alfabeto(idx_to_char: Dict[str, str], textos: Iterable[str]) -> str:
    """Os caracteres das classes (ligaduras expandidas), o espaço, o marcador do glifo de xadrez
    (`abbychess.comite.marcador`) e os que sobram nos textos."""
    caracteres = {c for valor in idx_to_char.values() for c in valor}
    caracteres.update((" ", mc.MARCADOR))
    for texto in textos:
        caracteres.update(texto)
    return "".join(sorted(caracteres))


def gravar_conjunto(pasta: Path, imagens: Sequence[np.ndarray], registros: Sequence[dict], extra: dict) -> None:
    """As imagens lado a lado (altura fixa) e o `linhas.json`."""
    pasta.mkdir(parents=True, exist_ok=True)
    larguras = np.array([img.shape[1] for img in imagens], dtype=np.int32)
    inicio = np.concatenate([[0], np.cumsum(larguras)[:-1]]).astype(np.int64)
    np.save(pasta / "imagens.npy", np.concatenate(imagens, axis=1) if len(imagens) else
            np.zeros((ALTURA, 0), dtype=np.uint8))
    np.save(pasta / "inicio.npy", inicio)
    np.save(pasta / "largura.npy", larguras)
    (pasta / "linhas.json").write_text(json.dumps({**extra, "linhas": list(registros)}, ensure_ascii=False,
                                                  indent=0) + "\n", encoding="utf-8", newline="\n")


def ler_conjunto(pasta: Path) -> dict:
    """O conjunto gravado. As caixas dos glifos de xadrez das linhas reais (`xadrez.json`, de
    `caixas_de_xadrez.py`) entram em cada linha como `xadrez`, se o texto ainda for o mesmo."""
    meta = json.loads((pasta / "linhas.json").read_text(encoding="utf-8"))
    caixas = pasta / "xadrez.json"
    if caixas.is_file():
        achadas = json.loads(caixas.read_text(encoding="utf-8"))
        for r in meta["linhas"]:
            a = achadas.get(r.get("nome", ""))
            if a and a["texto"] == r["texto"]:
                r["xadrez"] = a["caixas"]
    meta["imagens"] = np.load(pasta / "imagens.npy", mmap_mode="r")
    meta["inicio"] = np.load(pasta / "inicio.npy")
    meta["largura"] = np.load(pasta / "largura.npy")
    return meta


def imagem_do_conjunto(conjunto: dict, i: int) -> np.ndarray:
    a = int(conjunto["inicio"][i])
    return np.asarray(conjunto["imagens"][:, a:a + int(conjunto["largura"][i])])


def escolher(registros: Sequence[dict]) -> List[dict]:
    """Só as páginas do livro de finais; a parte de cada uma."""
    saida = []
    for r in registros:
        if r["pagina"] in PAGINAS_DO_LIVRO_DE_FINAIS:
            saida.append({**r, "parte": "validacao" if r["pagina"] in PAGINAS_DE_VALIDACAO else "treino"})
    return saida


def aplicar_decisoes(registros: Sequence[dict], decisoes: Dict[str, dict]) -> List[dict]:
    """O texto corrigido no lugar do gabarito, sem as descartadas, e como cada uma foi conferida."""
    saida = []
    for r in registros:
        d = decisoes.get(r["nome"])
        if d is None:
            saida.append(r)
        elif d["decisao"] == "corrigida":
            saida.append({**r, "texto": d["texto"], "conferida": "corrigida"})
        elif d["decisao"] == "certa":
            saida.append({**r, "conferida": "certa"})
    return saida


def ler_decisoes(caminho: Path) -> Dict[str, dict]:
    if not caminho.is_file():
        return {}
    return {d["nome"]: d for d in (json.loads(linha) for linha in caminho.read_text(encoding="utf-8").splitlines()
                                   if linha.strip())}


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--origem", type=Path, default=pasta_base() / "training_data" / "training_data_linhas")
    analisador.add_argument("--pacote", type=Path, default=None, help="o pacote de glifos (para o alfabeto)")
    analisador.add_argument("--saida", type=Path, default=pasta_base() / "linhas" / "reais")
    analisador.add_argument("--decisoes", type=Path, default=pasta_base() / "linhas" / "grade" / "decisoes.jsonl")
    args = analisador.parse_args(argv)
    todos = ler_manifesto(args.origem)
    decisoes = ler_decisoes(args.decisoes)
    escolhidos = aplicar_decisoes(escolher(todos), decisoes)
    pacotes = sorted((pasta_base() / "dados").glob("*/pacote.json"), key=lambda p: p.stat().st_mtime)
    pacote = json.loads((args.pacote / "pacote.json" if args.pacote else pacotes[-1]).read_text(encoding="utf-8"))
    imagens = []
    for r in escolhidos:
        bruta = cv2.imdecode(np.fromfile(str(args.origem / r["nome"]), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        imagens.append(normalizar_imagem(bruta))
    letras = alfabeto(pacote["idx_to_char"], (r["texto"] for r in escolhidos))
    paginas_fora = sorted({r["pagina"] for r in todos} - PAGINAS_DO_LIVRO_DE_FINAIS)
    extra = {"origem": "training_data_linhas, só o livro de finais do Aagaard", "alfabeto": letras,
             "classes_sha256": pacote["classes_sha256"], "lidas": len(todos), "escolhidas": len(escolhidos),
             "paginas_fora": paginas_fora,
             "decisoes_da_grade": {k: sum(d["decisao"] == k for d in decisoes.values())
                                   for k in ("certa", "corrigida", "descartar")},
             "treino": sum(r["parte"] == "treino" for r in escolhidos),
             "validacao": sum(r["parte"] == "validacao" for r in escolhidos)}
    gravar_conjunto(args.saida, imagens, escolhidos, extra)
    print(json.dumps({k: v for k, v in extra.items() if k != "alfabeto"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
