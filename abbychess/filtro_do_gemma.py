"""O filtro dos erros do próprio Gemma (G-3 do `plans/plano-gemma.html`).

A opinião mais perigosa do Gemma é a **discordância em palavra aceita** (motivo `gemma`): o
léxico conhece o que o OCR leu, o Gemma lê outra palavra conhecida, e a caixa do painel vem
com a sugestão dele. Quando ele moderniza, tira acento ou troca o tempo do verbo, um Enter
grava o erro. Cada regra daqui diz, olhando o lido, a leitura e os glifos, se essa
discordância deve ficar calada.

Só a discordância em palavra aceita passa pelo filtro. A sugestão na palavra que o léxico
marcou nunca muda (CA-G3.3).

Uma regra só entra em `ATIVAS` se passa na régua (`ferramentas/medir_gemma.py --filtro`): na
validação, tira o limiar da Dec-G2 das erradas e perde no máximo o das certas (CA-G3.2).
"""

from __future__ import annotations

import unicodedata
from typing import Callable, Dict, FrozenSet, Iterable, List, Sequence, Tuple

from core.box_model import BoxEntry

#: A pontuação que fica fora da palavra (como em `camada._limpa`).
_BORDA = ".,;:!?\"'()[]«»“”‘’…"

#: A fonte de glifo que não vale como firme: o box sem leitura.
FONTES_FRACAS = frozenset({"none", ""})

#: O corte da regra `firmes`. Nenhum corte passou na régua (10/12/2026); este é o de melhor
#: razão no ajuste, guardado para a régua repetir a medida depois de um treino grande.
CORTE_FIRME = 0.99


def _limpa(texto: str) -> str:
    return texto.strip(_BORDA)


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto)
                   if unicodedata.category(c) != "Mn")


def _subsequencia(curta: str, longa: str) -> bool:
    """Se as letras de `curta` aparecem em `longa`, na ordem, com outras no meio ou não."""
    resto = iter(longa)
    return all(c in resto for c in curta)


def acento_tirado(lido: str, leitura: str, glifos: Sequence[BoxEntry] = ()) -> bool:
    """(a) O Gemma tirou o acento que o OCR leu: idéia → ideia, ESTRATÉGIAS → ESTRATEGIAS.
    Só vale quando o OCR tem o acento e o Gemma não; o trema devolvido (tranquilo →
    tranqüilo) não é isto."""
    lido, leitura = _limpa(lido), _limpa(leitura)
    sem = _sem_acento(lido)
    return lido != leitura and sem != lido and sem == leitura


def glifos_firmes(lido: str, leitura: str, glifos: Sequence[BoxEntry] = (),
                  corte: float = CORTE_FIRME) -> bool:
    """(b) Todos os glifos da palavra estão firmes: confiança ≥ `corte` e nenhum sem
    leitura. Aí o OCR está seguro, e a discordância cala."""
    return bool(glifos) and all(g.confidence >= corte and g.source not in FONTES_FRACAS
                                for g in glifos)


def silaba_inserida(lido: str, leitura: str, glifos: Sequence[BoxEntry] = ()) -> bool:
    """(c) A leitura é o OCR com letras acrescentadas no meio, com as pontas iguais:
    resolveram → resolveriam, poriam → piorariam."""
    lido, leitura = _limpa(lido), _limpa(leitura)
    return (len(leitura) > len(lido) >= 2 and lido[0] == leitura[0]
            and lido[-1] == leitura[-1] and _subsequencia(lido, leitura))


def letras_tiradas(lido: str, leitura: str, glifos: Sequence[BoxEntry] = ()) -> bool:
    """(d) A leitura é o OCR com letras a menos, sem nenhuma nova: Veremos → Vemos,
    Mais → Mas, Reis → Rei. O OCR leu uma letra que está na imagem; o Gemma a pulou. Achada
    nos dados do G-3, fora das três do plano."""
    lido, leitura = _limpa(lido), _limpa(leitura)
    return 0 < len(leitura) < len(lido) and _subsequencia(leitura, lido)


Regra = Callable[[str, str, Sequence[BoxEntry]], bool]

#: As regras medidas, pelo nome que a régua mostra.
REGRAS: Dict[str, Regra] = {"acento": acento_tirado, "firmes": glifos_firmes,
                            "silaba": silaba_inserida, "letras": letras_tiradas}

#: As que valem no F7. Nenhuma das três do plano passou na validação com a Dec-G2 b
#: (10/12/2026). A `letras` calou 7 erradas e nenhuma certa na validação, ou 29 % das 24
#: erradas, abaixo dos 30 %, e 37 % das 19 que o filtro alcança. Entrou por decisão do usuário
#: em 10/12/2026.
ATIVAS: FrozenSet[str] = frozenset({"letras"})


def calam(lido: str, leitura: str, glifos: Sequence[BoxEntry],
          regras: Iterable[str] = REGRAS) -> Tuple[str, ...]:
    """Os nomes das regras de `regras` que calam esta discordância."""
    return tuple(nome for nome in regras if REGRAS[nome](lido, leitura, glifos))


def filtrar(desconhecidas: Sequence, boxes: Sequence[BoxEntry], motivo: str,
            ativas: Iterable[str] = ATIVAS) -> List:
    """As desconhecidas sem as discordâncias de `motivo` que alguma regra ativa cala. A
    palavra marcada (outro motivo) passa como veio, com a sugestão (CA-G3.3)."""
    ativas = tuple(ativas)
    if not ativas:
        return list(desconhecidas)
    return [d for d in desconhecidas
            if d.motivo != motivo
            or not calam(d.palavra, d.sugestao, [boxes[i] for i in d.indices], ativas)]
