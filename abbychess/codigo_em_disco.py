"""O código que mudou no disco com o programa aberto (31/12).

O programa roda da pasta do repositório, e o core também. Uma atualização (um `git merge`)
com a janela aberta troca os arquivos por baixo dela: o que já foi importado continua na
versão antiga, o que ainda não foi vem da nova, e as duas não combinam ("cannot import name
'FONTE_LINHA' from 'abbychess.leitor'"). Nada conserta isso com o programa aberto; o que se
pode fazer é dizer.

`guardar()`, na entrada do programa, anota o tamanho e a data de cada `.py`; `mudou()` compara
com os de agora; `explicar(mensagem)` põe o aviso no erro de uma tarefa. Sem o `guardar()` (a
CLI, os testes) nada muda.
"""

from __future__ import annotations

import importlib.util
import os
import re
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

AVISO = ("O programa foi atualizado com esta janela aberta, e as duas versões não funcionam "
         "juntas. Salve o trabalho, feche o AbbyChessCraft e abra de novo.")
#: Os erros que a mistura das versões causa: o rastro deles não ajuda, e fica só no log. Os
#: outros (o disco cheio, o arquivo aberto noutro programa) podem não ter nada com isso.
_DA_MISTURA = re.compile(
    r"^(ImportError|ModuleNotFoundError|AttributeError|NameError|TypeError)\b", re.MULTILINE)

Foto = Dict[str, Tuple[int, int]]
_pastas: List[Path] = []
_no_comeco: Optional[Foto] = None


def pastas_do_codigo() -> List[Path]:
    """A pasta do programa e a do core instalado (que pode ser a de outro repositório)."""
    pastas = [Path(__file__).resolve().parent]
    core = importlib.util.find_spec("core")
    if core is not None:
        pastas += [Path(p) for p in core.submodule_search_locations or ()]
    return pastas


def _fotografar(pastas: Iterable[Path]) -> Foto:
    foto = {}
    for raiz in pastas:
        for pasta, _, _ in os.walk(raiz):
            try:
                with os.scandir(pasta) as itens:
                    for item in itens:
                        if item.name.endswith(".py"):
                            dados = item.stat()
                            foto[item.path] = (dados.st_size, dados.st_mtime_ns)
            except OSError:         # o arquivo ou a pasta saiu no meio: ele falta na foto
                continue
    return foto


def guardar(pastas: Optional[Iterable[Path]] = None) -> None:
    """Anota o código de agora como o que o programa está rodando."""
    global _pastas, _no_comeco
    _pastas = list(pastas_do_codigo() if pastas is None else pastas)
    _no_comeco = _fotografar(_pastas)


def esquecer() -> None:
    global _no_comeco
    _no_comeco = None


def mudou() -> bool:
    """Algum `.py` foi trocado, criado ou apagado desde o `guardar()`."""
    return _no_comeco is not None and _fotografar(_pastas) != _no_comeco


def explicar(mensagem: str) -> str:
    """A mensagem do erro, com o aviso se o código mudou: no lugar dela, se o erro é dos que a
    mistura das versões causa; depois dela, nos outros."""
    if not mudou():
        return mensagem
    if _DA_MISTURA.search(mensagem):
        return AVISO
    return f"{mensagem.rstrip()}\n\n{AVISO}"
