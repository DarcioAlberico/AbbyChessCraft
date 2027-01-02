r"""A régua dos lances suspeitos (plano dos lances, etapa 7).

    python ferramentas\medir_suspeitos.py --paginas <projeto>\paginas --motor <stockfish.exe> --livro X

Num livro de texto **já certo** (corrigido, ou PDF digital), mede `lances_suspeitos` de dois lados:

- **alarme:** os lances do livro, como estão, que ele acusa. Cada um é falso, ou um erro que sobrou;
- **trocas:** uma parte dos lances, cada um trocado por um vizinho legal que a posição e a continuação
  também aceitam (o erro que hoje passa calado): quantos ele acusa, e em quantos o certo volta.

A troca é sorteada entre os vizinhos, e não pelos enganos reais da leitura. Uma thread. Para no fim de
`--segundos`; `--resto` e `--modulo` escolhem as páginas. O JSON não leva texto de livro.
"""

from __future__ import annotations

import argparse
import datetime
import json
import random
import sys
import time
from collections import Counter
from functools import partial
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "ferramentas"))

from comum import destino_da_medida, estado_do_git  # noqa: E402

from abbychess import busca_de_lances as bl  # noqa: E402
from abbychess import lances_suspeitos as ls  # noqa: E402
from abbychess import motor_de_xadrez as mx  # noqa: E402
from medir_lances import arquivos_das_paginas, ler_a_pagina  # noqa: E402

#: A fração dos candidatos que se troca, e a semente do sorteio.
TROCADOS, SEMENTE = 0.35, 7


def da_pagina(ordem: int, arquivos: dict, letras: str):
    """(quantos lances a página tem, os candidatos dela), com as vizinhas que o programa usa."""
    indices, passos = list(arquivos), []
    for i in indices[max(0, ordem - 2):ordem + 2]:
        passos += ler_a_pagina(str(arquivos[i]), i, letras)[0]
    pagina = indices[ordem]
    lances = sum(p.e_lance and p.pagina == pagina for p in passos)
    return lances, ls.candidatos(pagina, passos, bl.Busca().por_passo(passos))


def trocar(candidato: ls.Candidato, sorteio: random.Random) -> ls.Candidato:
    """O candidato como se a leitura tivesse trocado uma letra dele."""
    outro = sorteio.choice(candidato.vizinhos)
    return candidato._replace(san=outro, vizinhos=ls.vizinhos(candidato.caso, outro))


def medir(arquivos: dict, letras: str, resto: int, modulo: int, segundos: float, motor: mx.Motor):
    """(a conta, os alarmes como (página, palavra, opções))."""
    conta: Counter = Counter()
    alarmes, sorteio = [], random.Random(SEMENTE)
    valor, comeco = partial(ls.Avaliador().valor, motor), time.monotonic()
    for ordem in range(resto, len(arquivos), modulo):
        if time.monotonic() - comeco > segundos:
            break
        lances, achados = da_pagina(ordem, arquivos, letras)
        conta.update(paginas=1, lances=lances, candidatos=len(achados))
        for c in achados:
            antes = time.monotonic()
            if sans := ls.melhores(c, valor):
                conta["alarmes"] += 1
                alarmes.append((c.caso.passo.pagina + 1, c.caso.passo.token.texto, sans))
            conta["ms_do_livro"] += round(1000 * (time.monotonic() - antes))
            if sorteio.random() < TROCADOS:
                sans = ls.melhores(trocar(c, sorteio), valor)
                conta.update(trocas=1, acusadas=bool(sans), certa_em_primeiro=sans[:1] == (c.san,),
                             certa_entre_as_opcoes=c.san in sans)
    return dict(conta), alarmes


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--paginas", type=Path, required=True, help="a pasta `paginas` do projeto")
    analisador.add_argument("--motor", required=True)
    analisador.add_argument("--livro", required=True)
    analisador.add_argument("--letras", default="en")
    analisador.add_argument("--resto", type=int, default=0)
    analisador.add_argument("--modulo", type=int, default=10)
    analisador.add_argument("--segundos", type=float, default=60)
    args = analisador.parse_args(argv)
    with mx.Motor(args.motor) as motor:
        nome = motor.nome()
        conta, alarmes = medir(arquivos_das_paginas(args.paginas), args.letras, args.resto, args.modulo,
                               args.segundos, motor)
    resultado = {"livro": args.livro, "motor": nome, "resto": args.resto, "modulo": args.modulo, **conta,
                 "data": datetime.date.today().isoformat(), **estado_do_git()}
    destino = destino_da_medida(resultado["data"], f"suspeitos-{args.livro}")
    destino.write_text(json.dumps(resultado, ensure_ascii=False, indent=1) + "\n",
                       encoding="utf-8", newline="\n")
    print(json.dumps(resultado, ensure_ascii=False))
    for pagina, palavra, sans in alarmes:       # só na tela
        print(f"  p. {pagina}: {palavra} -> {', '.join(sans)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
