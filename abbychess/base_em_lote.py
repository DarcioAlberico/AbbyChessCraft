"""A base global consultada por vários glifos de uma vez (R4 do `plans/plano-russo.md`).

O glifo que a rede não reconhece é comparado com todas as amostras da base (`CharacterLearner`,
~700 MB). Um por um, cada glifo varre a memória inteira: 30 ms, e metade do tempo da página russa,
em que a rede não conhece a letra. Em lote, a varredura é uma só. As respostas são as do próprio
`CharacterLearner`: aqui só muda quem calcula as distâncias."""

from __future__ import annotations

from typing import Callable, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from core.learner import DISTANCIA_MAXIMA, LADO, CharacterLearner

#: Quantos glifos esperam pela varredura. Medido: 4,1 ms por glifo com 32, 1,9 com 128 e o mesmo
#: com 256. As contas de um lote ocupam 100 MB.
GLIFOS_POR_VEZ = 128


class Adiado(Exception):
    """O glifo precisa da base: fica para a varredura do lote."""


class SoDepois:
    """No lugar da base, na primeira passada: quem a consulta é adiado."""

    def predict_e_margem(self, _recorte):
        raise Adiado


def serve(base) -> bool:
    """Se a base é a do core, com a matriz das amostras; a dos testes é lida uma por uma."""
    return isinstance(base, CharacterLearner) and base.total > 0


def primeira_passada(base) -> Optional[SoDepois]:
    return SoDepois() if serve(base) else None


class BaseDoLote(CharacterLearner):
    """A base que já sabe as distâncias dos `recortes` (os mesmos objetos). Divide as amostras
    com a `base`, sem copiá-las, e só serve para consultar."""

    #: Quem chegou aqui já passou pela rede, e ela não o reconheceu: `leitor` não pergunta de novo.
    depois_da_rede = True

    def __init__(self, base: CharacterLearner, recortes: Sequence[np.ndarray]):
        self.__dict__.update(vars(base))
        alvos = np.stack([_alvo(r) for r in recortes])
        produtos = alvos @ self._X.T
        self._contas = {id(r): (p, float(a @ a)) for r, a, p in zip(recortes, alvos, produtos)}
        self._por_classe = np.argsort(self._ids, kind="stable")
        ids = self._ids[self._por_classe]
        self._inicios = np.flatnonzero(np.r_[True, ids[1:] != ids[:-1]])

    def _quadrados_ate(self, crop_np: np.ndarray) -> np.ndarray:
        produtos, norma = self._contas[id(crop_np)]
        return self._normas - 2.0 * produtos + norma

    def candidatas(self, crop_np: np.ndarray, n: int = 5) -> List[Tuple[str, float]]:
        """As do core, sem ordenar a base toda: só as amostras até a distância da `n`-ésima
        classe, na mesma ordem, e por isso com a mesma resposta e os mesmos empates."""
        d2 = self._quadrados_ate(crop_np)
        menores = np.minimum.reduceat(d2[self._por_classe], self._inicios)
        n = min(max(1, n), len(menores))
        perto = np.flatnonzero(d2 <= np.partition(menores, n - 1)[n - 1])
        ordem = perto[np.argsort(d2[perto], kind="stable")]
        _classes, primeiro = np.unique(self._ids[ordem], return_index=True)
        return [(self._chars[i], _confianca(float(d2[i])))
                for i in ordem[np.sort(primeiro)[:n]]]


def _confianca(quadrado: float) -> float:
    return max(0.0, 1.0 - float(np.sqrt(max(quadrado, 0.0))) / DISTANCIA_MAXIMA)


def _alvo(recorte: np.ndarray) -> np.ndarray:
    """O recorte como o `CharacterLearner._quadrados_ate` o compara."""
    cinza = cv2.cvtColor(recorte, cv2.COLOR_RGB2GRAY) if recorte.ndim == 3 else recorte
    return cv2.resize(cinza, (LADO, LADO)).reshape(-1).astype(np.float32)


def ler_os_adiados(adiados: Sequence[tuple], leitor, referencia: Optional[float],
                   por: Callable) -> None:
    """Lê pela cadeia toda os `(box, recorte)` adiados, e `por(box, leitura)` guarda cada uma."""
    if adiados:
        base = BaseDoLote(leitor.base, [recorte for _box, recorte in adiados])
        for box, recorte in adiados:
            por(box, leitor.ler(recorte, altura_de_referencia=referencia, base=base))
