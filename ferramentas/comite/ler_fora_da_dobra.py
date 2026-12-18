r"""KL-1 (SPEC-ocr-comite): a leitura das linhas reais por uma CRNN que não as viu, para a grade.

    <venv-treino>\Scripts\python.exe ferramentas\comite\ler_fora_da_dobra.py [--epocas 6] [--forcar]

A CRNN treinada com todas as linhas decora o erro da verdade (leu `rwo` porque o treino tem
`rwo`). Para a grade das linhas sugerir uma leitura honesta, as páginas de treino se dividem em
duas dobras de tamanho parecido; cada dobra é lida por uma CRNN leve (24-48-96) treinada com a
outra e com as sintéticas. As linhas de validação, que nenhum treino viu, vêm da leitura que o
`exportar_linha.py` gravou (`treinos/linha_crnn_leve/lidas_validacao.json`), se houver.

Grava `linhas/grade/leituras.json`: para cada linha, a leitura gulosa, a menor confiança de
caractere e a dobra. Fica em `%LOCALAPPDATA%`, fora do git (é texto de livro).

Se o vigia parar (outra carga tomou a RAM ou a VRAM), a dobra espera a carga baixar e retoma
da última época gravada, até `--tentativas` vezes; rodar de novo também retoma.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Sequence

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(RAIZ))

import linhas as ln  # noqa: E402
import treinar_linhas as tl  # noqa: E402
import trava  # noqa: E402

LARGURAS_LEVES = (24, 48, 96)
#: A CRNN leve reserva menos de 0,5 GB nas linhas mais largas (lote 16): o teto deixa a placa
#: para quem mais a usa (o llama-server de uma tradução, em 18/12).
FRACAO_DA_VRAM = 0.15


def dobras(registros: Sequence[dict], n: int = 2) -> List[set]:
    """As páginas de treino em `n` dobras de tamanho parecido (a maior primeiro na menor dobra)."""
    contagem: Dict[int, int] = {}
    for r in registros:
        if r["parte"] == "treino":
            contagem[r["pagina"]] = contagem.get(r["pagina"], 0) + 1
    saida = [set() for _ in range(n)]
    tamanhos = [0] * n
    for pagina, quantas in sorted(contagem.items(), key=lambda kv: (-kv[1], kv[0])):
        k = tamanhos.index(min(tamanhos))
        saida[k].add(pagina)
        tamanhos[k] += quantas
    return saida


def sem_a_dobra(reais: dict, paginas: set) -> dict:
    """O conjunto com as linhas de treino da dobra marcadas como `dobra` (o treino as ignora)."""
    linhas = [{**r, "parte": "dobra"} if r["parte"] == "treino" and r["pagina"] in paginas else r
              for r in reais["linhas"]]
    return {**reais, "linhas": linhas}


def ler_com_confianca(modelo, dados: "tl.Linhas", itens, alfabeto: str, dispositivo: str) -> List[tuple]:
    import torch  # noqa: PLC0415

    from abbychess.comite import ctc  # noqa: PLC0415

    modelo.eval()
    saida = []
    with torch.no_grad():
        for i in range(0, len(itens), 32):
            x, _a, de_entrada, _t, _textos = tl.montar_lote(dados, itens[i:i + 32])
            logp = modelo(x.to(dispositivo)).float().cpu().numpy()
            for j, n in enumerate(de_entrada.tolist()):
                texto, confiancas = ctc.gulosa(logp[j, :n], alfabeto)
                saida.append((texto, round(min(confiancas), 4) if confiancas else 0.0))
    return saida


class ParadoPeloVigia(RuntimeError):
    pass


def esperar_a_carga_baixar(base: Path, espera: float = 60.0, teto: float = 3600.0, aviso=print) -> bool:
    """Espera até `podem_comecar` não ter motivo (no máximo `teto` segundos)."""
    inicio = time.monotonic()
    while time.monotonic() - inicio < teto:
        motivos = trava.podem_comecar(base, com_gpu=True)
        if not motivos:
            return True
        aviso(f"esperando: {'; '.join(motivos)}")
        time.sleep(espera)
    return False


def ler_a_dobra_com_vigia(reais, sinteticas, paginas, saida, epocas, base, tentativas, teto=3600.0,
                          aviso=print):
    for tentativa in range(tentativas):
        vigia = trava.Vigia(lambda: trava.medir(base))
        vigia.start()
        try:
            return ler_a_dobra(reais, sinteticas, paginas, saida, epocas, "cuda", parar=vigia.parar)
        except ParadoPeloVigia:
            aviso(f"parado pelo vigia ({vigia.motivo}); tentativa {tentativa + 1} de {tentativas}")
        finally:
            vigia.encerrar()
        if not esperar_a_carga_baixar(base, teto=teto, aviso=aviso):
            break
    raise ParadoPeloVigia("a carga não baixou; rodar de novo retoma")


def ler_a_dobra(reais: dict, sinteticas, paginas: set, saida: Path, epocas: int, dispositivo: str,
                parar=None) -> Dict[str, dict]:
    import torch  # noqa: PLC0415

    conjunto = sem_a_dobra(reais, paginas)
    resumo = tl.treinar(conjunto, sinteticas, saida, dispositivo, epocas=epocas, larguras=LARGURAS_LEVES,
                        parar=parar, retomar=True)
    if resumo["interrompido"]:
        raise ParadoPeloVigia()
    melhor = torch.load(saida / "melhor.pt", map_location="cpu", weights_only=False)
    modelo = tl.Crnn(len(melhor["alfabeto"]) + 1, melhor["larguras"]).to(dispositivo)
    modelo.load_state_dict(melhor["modelo"])
    dados = tl.Linhas([conjunto], melhor["alfabeto"], "dobra")
    lidas = ler_com_confianca(modelo, dados, dados.itens, melhor["alfabeto"], dispositivo)
    return {conjunto["linhas"][i]["nome"]: {"leitura": t, "confianca_minima": c}
            for (_k, i), (t, c) in zip(dados.itens, lidas)}


def gravar(leituras: Dict[str, dict], saida: Path) -> None:
    saida.parent.mkdir(parents=True, exist_ok=True)
    temporario = saida.with_suffix(".tmp")
    temporario.write_text(json.dumps(leituras, ensure_ascii=False, indent=0) + "\n", encoding="utf-8", newline="\n")
    temporario.replace(saida)


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    base = ln.pasta_base()
    analisador.add_argument("--reais", type=Path, default=base / "linhas" / "reais")
    analisador.add_argument("--saida", type=Path, default=base / "linhas" / "grade" / "leituras.json")
    analisador.add_argument("--epocas", type=int, default=6)
    analisador.add_argument("--forcar", action="store_true")
    analisador.add_argument("--tentativas", type=int, default=20)
    analisador.add_argument("--esperar-horas", type=float, default=1.0,
                            help="quanto esperar a carga baixar a cada parada do vigia")
    args = analisador.parse_args(argv)
    reais = ln.ler_conjunto(args.reais)
    # O que já foi lido fica: a grade abre com as leituras que houver, e uma dobra lida não se treina de novo.
    leituras: Dict[str, dict] = json.loads(args.saida.read_text(encoding="utf-8")) if args.saida.is_file() else {}
    validacao = base / "treinos" / "linha_crnn_leve" / "lidas_validacao.json"
    if validacao.is_file():
        for r in json.loads(validacao.read_text(encoding="utf-8"))["linhas"]:
            leituras[r["nome"]] = {"leitura": r["gulosa"], "confianca_minima": None, "dobra": "validacao"}
        gravar(leituras, args.saida)
    motivos = trava.podem_comecar(base, com_gpu=True)
    if motivos and not args.forcar:
        print("não começo:\n  " + "\n  ".join(motivos), file=sys.stderr)
        return 1
    sinteticas = [ln.ler_conjunto(p) for p in sorted((base / "linhas" / "sinteticas").glob("*"))]
    with trava.tomar("treino"):
        tl.torch.cuda.set_per_process_memory_fraction(FRACAO_DA_VRAM)
        for k, paginas in enumerate(dobras(reais["linhas"])):
            nomes = {r["nome"] for r in reais["linhas"] if r["pagina"] in paginas and r.get("parte") == "treino"}
            if nomes and all(leituras.get(n, {}).get("dobra") == k for n in nomes):
                print(f"dobra {k}: já lida", flush=True)
                continue
            lidas = ler_a_dobra_com_vigia(reais, sinteticas, paginas, base / "treinos" / f"linha_dobra_{k}",
                                          args.epocas, base, args.tentativas, teto=args.esperar_horas * 3600)
            leituras.update({nome: {**v, "dobra": k} for nome, v in lidas.items()})
            gravar(leituras, args.saida)
            print(f"dobra {k}: páginas {sorted(paginas)}, {len(lidas)} linhas lidas", flush=True)
    print(f"{len(leituras)} leituras; {args.saida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
