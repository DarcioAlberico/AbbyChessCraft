r"""KL-1 e KL-2 (SPEC-ocr-comite): a CRNN de linha contra o Tesseract, nas linhas de validação.

Roda no ambiente do app (a régua de tokens pede o python-chess):

    .venv\Scripts\python.exe ferramentas\comite\medir_linhas.py [--lidas ARQUIVO] [--medida ARQUIVO]

- **A CRNN:** o que o `exportar_linha.py` leu pelo ONNX (`lidas_validacao.json`): o guloso e o
  primeiro do feixe.
- **O Tesseract** (L2), localizado como a L-2 manda (`ABBY_TESSERACT`, `PATH`, `Program Files`),
  lê a mesma linha, no recorte original, como linha única (`--psm 7`, `eng`).
- **As medidas:** o CER (distância de edição por caractere da verdade), também só nas linhas sem
  figurina (o Tesseract não as tem), e a taxa de token errado por classe (Prosa, Lance, Sinal)
  pela régua de `abbychess.tokens` (a mesma da KC1), com IC95 de Wilson.

**A verdade das linhas tem erros** (`fo r`, `recom mend`, `mis is`, vírgulas que faltam): com
`--correcoes` (padrão: `linhas/correcoes_validacao.json`, fora do git), cada leitor é medido
também contra a verdade corrigida. A correção só reviu as linhas em que a CRNN discordou; onde
leitor e verdade erram igual, o erro fica (a favor de quem concorda com a verdade).

**Isto não é a CA-KL1.1:** as linhas de validação são páginas inteiras do livro do treino (a
CRNN conhece a fonte); a CA pede a Seleção, com livros que ela nunca viu.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(RAIZ))

import linhas as ln  # noqa: E402
from abbychess import tokens  # noqa: E402

FIGURINAS = set("♔♕♖♗♘♙♚♛♜♝♞♟")


def tesseract() -> Optional[str]:
    """`ABBY_TESSERACT`, o `PATH` ou o `Program Files` (a ordem da L-2)."""
    candidatos = [os.environ.get("ABBY_TESSERACT"), shutil.which("tesseract"),
                  str(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tesseract-OCR" / "tesseract.exe")]
    return next((c for c in candidatos if c and Path(c).is_file()), None)


def ler_com_tesseract(executavel: str, imagem: Path) -> str:
    saida = subprocess.run([executavel, str(imagem), "stdout", "--psm", "7", "-l", "eng"],
                           capture_output=True, timeout=60)
    return " ".join(saida.stdout.decode("utf-8", errors="replace").split())


def distancia(a: str, b: str) -> int:
    linha = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        nova = [i]
        for j, cb in enumerate(b, 1):
            nova.append(min(nova[-1] + 1, linha[j] + 1, linha[j - 1] + (ca != cb)))
        linha = nova
    return linha[-1]


def wilson(erros: int, n: int, z: float = 1.96) -> List[Optional[float]]:
    if n == 0:
        return [None, None]
    p = erros / n
    centro = (p + z * z / (2 * n)) / (1 + z * z / n)
    meia = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / (1 + z * z / n)
    return [round(max(0.0, centro - meia), 4), round(min(1.0, centro + meia), 4)]


def medir(lidos: Sequence[str], verdades: Sequence[str]) -> dict:
    """CER, CER sem as linhas com figurina e o token errado por classe."""
    sem = [i for i, v in enumerate(verdades) if not set(v) & FIGURINAS]

    def taxa(indices):
        erros = sum(distancia(lidos[i], verdades[i]) for i in indices)
        return round(erros / max(1, sum(len(verdades[i]) for i in indices)), 5)

    por_classe: Dict[str, list] = defaultdict(lambda: [0, 0])
    for lido, verdade in zip(lidos, verdades):
        for avaliado in tokens.avaliar_a_linha(verdade, lido, letras="en"):
            par = por_classe[avaliado.token.classe]
            par[0] += not avaliado.certo
            par[1] += 1
    return {"cer": taxa(range(len(verdades))), "cer_sem_figurina": taxa(sem), "linhas_sem_figurina": len(sem),
            "linha_exata": round(sum(a == b for a, b in zip(lidos, verdades)) / max(1, len(verdades)), 4),
            "token_errado": {classe: {"erros": e, "n": n, "taxa": round(e / n, 4), "ic95": wilson(e, n)}
                             for classe, (e, n) in sorted(por_classe.items())}}


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--lidas", type=Path,
                            default=ln.pasta_base() / "treinos" / "linha_crnn" / "lidas_validacao.json")
    analisador.add_argument("--origem", type=Path,
                            default=ln.pasta_base() / "training_data" / "training_data_linhas")
    analisador.add_argument("--medida", type=Path, default=None)
    analisador.add_argument("--correcoes", type=Path, default=ln.pasta_base() / "linhas" / "correcoes_validacao.json")
    args = analisador.parse_args(argv)
    lidas = json.loads(args.lidas.read_text(encoding="utf-8"))
    linhas = lidas["linhas"]
    verdades = [" ".join(r["verdade"].split()) for r in linhas]
    correcoes = {}
    if args.correcoes and args.correcoes.is_file():
        correcoes = json.loads(args.correcoes.read_text(encoding="utf-8"))["correcoes"]
    corrigidas = [correcoes[r["nome"]]["corrigida"] if r["nome"] in correcoes else v for r, v in zip(linhas, verdades)]
    leituras = {"crnn_gulosa": [r["gulosa"] for r in linhas],
                "crnn_feixe": [r["feixe"][0][0] if r["feixe"] else "" for r in linhas]}
    executavel = tesseract()
    if executavel:
        leituras["tesseract"] = [ler_com_tesseract(executavel, args.origem / r["nome"]) for r in linhas]
    resultado = {"linhas": len(linhas), "paginas": sorted({r["pagina"] for r in linhas}),
                 "linhas_com_a_verdade_corrigida": sum(r["nome"] in correcoes for r in linhas),
                 "crnn_ms_por_linha": lidas.get("ms_por_linha_mediana")}
    for nome, lido in leituras.items():
        resultado[nome] = medir(lido, verdades)
        if correcoes:
            resultado[nome + "_verdade_corrigida"] = medir(lido, corrigidas)
    if executavel:
        lido = leituras["tesseract"]
        resultado["exemplos"] = [{"verdade": v, "crnn": r["feixe"][0][0] if r["feixe"] else "", "tesseract": t}
                                 for v, r, t in list(zip(verdades, linhas, lido))[::12]]
    else:
        resultado["tesseract"] = "não achado (ABBY_TESSERACT, PATH, Program Files)"
    texto = json.dumps(resultado, ensure_ascii=False, indent=1) + "\n"
    print(texto)
    if args.medida:
        args.medida.write_text(texto, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
