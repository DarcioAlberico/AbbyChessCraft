"""O `X` da captura: nenhum lance se escreve com ele, e o desenho é o do `x`.

A troca vale para o glifo de qualquer fonte, e também na página lida antes da regra, que chega
com o `x` ao ser carregada (`corrigir_a_pagina`).

Em "♖Xh7", "eXd5" e "TXT" é a palavra, e não a altura do glifo, que diz que o `X` é o `x`. A
leitura já o troca (`montagem.corrigir_a_caixa_na_leitura`), e a exportação também; na página
lida antes disso ele é improvável, com a sugestão `x`, e o resto do lance é julgado com ela
(`contexto.julgar_palavra`): sem isso, o `7` de "♖Xh7" é que parecia errado.
"""

from __future__ import annotations

import re
from typing import Callable, Collection, List, Optional, Sequence

from abbychess.modelo import LETRAS_DAS_PECAS

#: O `X` que só pode ser a captura: antes de uma casa ("♖Xf2", "eXd5", "Xh7" com a peça noutra
#: palavra) ou depois de uma figurina ("♖X", com a casa noutra palavra).
_CAPTURA = re.compile(r"X(?=[a-h][1-8])|(?<=[♔♕♖♗♘♙♚♛♜♝♞♟])X")
#: Uma ou duas letras de peça, dos idiomas dos livros e com o peão ("P", "TR", "Kt").
_PECAS = rf"(?:Kt|[{LETRAS_DAS_PECAS}P]){{1,2}}"
#: A troca de peças e a captura descritiva ("NXN", "PXP", "BXPB", "DXC3T+!", "7.PXPch").
#: O número romano não é troca de peças: "CXC" é 190.
_ENTRE_PECAS = re.compile(rf"^(?!\W*[IVXLCDM]+\W*$)\W*(?:\d+\W+)?{_PECAS}X{_PECAS}"
                          r"(?:$|\W|\d|ch|dis)")


def maiusculas(chars: Sequence[str]) -> List[int]:
    """As posições dos `X` da palavra que são o `x` da captura."""
    if "X" not in chars:
        return []
    palavra = "".join(chars)
    if _ENTRE_PECAS.match(palavra):
        return [k for k, c in enumerate(chars) if c == "X"]
    inicios = {m.start() for m in _CAPTURA.finditer(palavra)}
    # Um glifo pode valer mais de um caractere ("fi"): a posição dele não é a da palavra.
    return [k for k, c in enumerate(chars)
            if c == "X" and len("".join(chars[:k])) in inicios]


def _com_o_x(chars: Sequence[str], posicoes: Collection[int]) -> List[str]:
    return ["x" if k in posicoes else c for k, c in enumerate(chars)]


def corrigida(palavra: str) -> str:
    """A palavra com a captura em minúscula: `♖Xf2` é `♖xf2`."""
    return "".join(_com_o_x(palavra, maiusculas(palavra)))


def julgar(chars: Sequence[str], posicoes: Sequence[int],
           julgar_palavra: Callable[[Sequence[str]], List[Optional[str]]]
           ) -> List[Optional[str]]:
    """O juízo da palavra com o `x` no lugar dos `X` das `posicoes`, e neles a sugestão `x`."""
    julgada = julgar_palavra(_com_o_x(chars, posicoes))
    return ["x" if k in posicoes else s for k, s in enumerate(julgada)]


def corrigir(palavra: Sequence) -> int:
    """Nos `BoxEntry` da palavra, o `X` da captura vira `x`, de qualquer fonte: nenhum lance se
    escreve com `X`, nem o confirmado pelo usuário nem o da camada do PDF. Devolve quantos."""
    posicoes = maiusculas([b.char for b in palavra])
    for k in posicoes:
        palavra[k].char = "x"
    return len(posicoes)


def corrigir_a_pagina(boxes: Sequence, tabuleiros: Sequence = ()) -> int:
    """O `X` da captura vira `x` em toda a página, palavra a palavra pela ordem de leitura: é
    o que a página lida antes da regra recebe ao ser carregada. Devolve quantos trocou."""
    from abbychess.layout import OrdemDeLeitura

    lidos = [b for b in boxes if b.char]
    if not any(b.char == "X" for b in lidos):
        return 0
    leitura = OrdemDeLeitura.da_pagina(lidos, tabuleiros)
    return sum(corrigir([lidos[trecho[s.indice]] for s in palavra.simbolos])
               for _chave, trecho in leitura.trechos(lidos)
               for linha in leitura.linhas_do_trecho(trecho, lidos)
               for palavra in linha)
