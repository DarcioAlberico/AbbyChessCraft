"""As palavras que uma página leu inteiras: o que completa o glifo sem leitura
(`letra_pela_palavra.completar_os_nao_lidos`, CA-6.14) na página e, pelo resumo do livro
(`ResumoDoLivro.vocabulario_do_livro`), nas outras. Não importa nada do programa: o resumo e
a letra pela palavra o usam sem entrar no ciclo de imports um do outro."""

from __future__ import annotations

from collections import Counter
from typing import Dict, List, Sequence

#: A pontuação em volta da palavra, que o dicionário e o vocabulário não trazem.
PONTUACAO = ".,;:!?…()[]{}\"'“”‘’«»–—-"


def nucleo(palavra: Sequence[int], char: Dict[int, str]) -> str:
    """O texto da palavra (gids), sem a pontuação em volta."""
    return "".join(char.get(g, "") for g in palavra).strip(PONTUACAO)


def contadas(palavras: Sequence[Sequence[int]], char: Dict[int, str]) -> Counter:
    """Quantas vezes cada palavra sem glifo sem leitura aparece (pelo `nucleo`)."""
    return Counter(nucleo(p, char) for p in palavras if all(char.get(g) for g in p))


def da_pagina(linhas: Sequence[Sequence[Sequence[int]]], char: Dict[int, str]) -> List[str]:
    """As palavras de letras (3 ou mais) que a página leu inteiras, sem repetir, das `linhas`
    dela (`texto.linhas_dos_gids`): o que ela guarda no resumo do livro (`palavras`)."""
    palavras = [p for linha in linhas for p in linha]
    return sorted(w for w in contadas(palavras, char) if len(w) >= 3 and w.isalpha())
