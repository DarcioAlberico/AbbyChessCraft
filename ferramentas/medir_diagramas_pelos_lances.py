r"""O que os lances dizem dos diagramas de um livro (plano dos lances, etapa 4), pelo caminho do programa.

    python ferramentas\medir_diagramas_pelos_lances.py --projeto <pasta do projeto> --letras en

Para cada página com diagrama, a mesma conta do editor (`juizos_na_pagina.calcular`, com as vizinhas)
sobre as páginas gravadas, com a rede perguntada na imagem do livro. Só lê: a imagem sai de uma cópia do
`projeto.json`, e o projeto não é aberto. Sai a conta e, uma por linha, cada proposta: quem as julga é
a imagem, porque o livro não traz gabarito dos diagramas. Nada é gravado. Quatro processos.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "ferramentas"))

import folha_de_lances as fl  # noqa: E402
from medir_lances import PROCESSOS, arquivos_das_paginas  # noqa: E402

from abbychess import diagrama_pelos_lances as dp  # noqa: E402
from abbychess import diagramas as dg  # noqa: E402
from abbychess import juizos_na_pagina as jp  # noqa: E402

CONFIRMADO, LADO, PECA, GIRADO, NADA = ("confirmado", "confirmado, com outro lado ou o lado que faltava",
                                       "peca", "girado", "nada")


class SoAsPaginas:
    """O que `juizos_na_pagina.calcular` pede do projeto: as páginas gravadas, pelo lugar no livro."""

    def __init__(self, paginas: Path):
        self.arquivos = list(arquivos_das_paginas(paginas).values())

    def ler_sem_migrar(self, indice: int):
        import json

        from abbychess.pagina_em_json import pagina_de_json

        if not 0 <= indice < len(self.arquivos):
            return None
        bruto = json.loads(self.arquivos[indice].read_text(encoding="utf-8"))
        return pagina_de_json(bruto.get("pagina", bruto))


def da_pagina(pedido: Tuple[str, int, str]) -> List[Tuple[str, str]]:
    """[(o que os lances dizem, a linha da proposta)] dos diagramas de uma página."""
    paginas, indice, letras = pedido
    projeto = SoAsPaginas(Path(paginas))
    pagina = projeto.ler_sem_migrar(indice)
    lidos = [d for d in pagina.diagramas if d.lido]
    if not lidos:
        return []
    juizos = jp.calcular(projeto, indice, pagina, letras, _a_rede(projeto.arquivos[indice], lidos))
    return [_resumo(indice, d, juizos.get(tuple(d.caixa), dp.Juizo())) for d in lidos]


def _a_rede(arquivo: Path, diagramas: Sequence) -> Dict[tuple, list]:
    duvidosos = [tuple(d.caixa) for d in diagramas if not d.conferido and dp.ha_duvida(d)]
    fonte, posicao = fl._FONTE
    pid = int(arquivo.stem[1:])
    if not duvidosos or pid not in posicao:
        return {}
    imagem = fonte.pagina(posicao[pid])
    return {caixa: dg.o_que_a_rede_ve(imagem, caixa) for caixa in duvidosos}


def _resumo(indice: int, diagrama, juizo: dp.Juizo) -> Tuple[str, str]:
    oferta = dp.oferta(juizo, diagrama.fen, diagrama.fen, diagrama.lado or "", diagrama.lado_origem)
    if oferta is None:
        return NADA, ""
    linha = f"p. {indice + 1}, {diagrama.id or 'diagrama'}: {oferta.rotulo} (posição {juizo.trecho})"
    if oferta.confirma:
        return (LADO, linha) if oferta.rotulo else (CONFIRMADO, "")
    return (GIRADO if oferta.girar else PECA), linha


def main(argv: Optional[Sequence[str]] = None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--projeto", type=Path, required=True)
    analisador.add_argument("--letras", default="en", help="o idioma do livro, ou as letras das peças")
    args = analisador.parse_args(argv)
    paginas = args.projeto / "paginas"
    quantas = len(arquivos_das_paginas(paginas))
    conta: Counter = Counter()
    with tempfile.TemporaryDirectory() as pasta:
        with ProcessPoolExecutor(PROCESSOS, initializer=fl._abrir,
                                 initargs=(str(args.projeto), pasta)) as processos:
            pedidos = [(str(paginas), i, args.letras) for i in range(quantas)]
            for da_vez in processos.map(da_pagina, pedidos, chunksize=4):
                for tipo, linha in da_vez:
                    conta[tipo] += 1
                    if tipo in (PECA, GIRADO):
                        print(linha)
    total = sum(conta.values())
    for tipo in (CONFIRMADO, LADO, PECA, GIRADO, NADA):
        print(f"{tipo}: {conta[tipo]} de {total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
