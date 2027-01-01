"""O que a camada de texto de um PDF já respondeu, enquanto o arquivo é o mesmo.

Ler uma página do livro pergunta ao PDF o idioma dele e se a camada da página é a tipografia do
livro. São décimos de segundo numa chamada só do PyMuPDF, que prende a tela mesmo fora da thread
dela, e a resposta não depende do que se corrige no projeto. A chave leva o tamanho e a data do
arquivo: o PDF trocado é perguntado de novo."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterable, Optional, Sequence

#: Quantos arquivos ficam lembrados (o livro aberto e os que se abriram antes dele).
ARQUIVOS = 8

_idiomas: dict = {}
_recusadas: dict = {}


def _foto(caminho) -> Optional[tuple]:
    try:
        estado = Path(caminho).stat()
    except OSError:
        return None
    return str(caminho), estado.st_size, estado.st_mtime_ns


def _guardar(memoria: dict, foto, valor) -> None:
    while len(memoria) >= ARQUIVOS and foto not in memoria:
        memoria.pop(next(iter(memoria)), None)
    memoria[foto] = valor


def idioma(caminho, perguntar: Callable[[], Optional[str]]) -> Optional[str]:
    """`perguntar()`, uma vez por arquivo."""
    foto = _foto(caminho)
    if foto is None:
        return perguntar()
    if foto not in _idiomas:
        _guardar(_idiomas, foto, perguntar())
    return _idiomas[foto]


def todas_recusadas(caminho, paginas: Iterable[int]) -> bool:
    """Se a régua da camada já recusou todas estas páginas do PDF: elas saem dos boxes."""
    return set(paginas) <= _recusadas.get(_foto(caminho), frozenset())


def lembrar_as_recusadas(caminho, vereditos: Sequence) -> None:
    """Guarda as páginas que a régua do core recusou. As que falharam (o motivo o diz) ficam de
    fora: a falha pode passar, e o log a diz outra vez."""
    foto = _foto(caminho)
    novas = {v.numero for v in vereditos if not v.aceita and "falhou" not in v.motivo}
    if foto is not None and novas:
        _guardar(_recusadas, foto, _recusadas.get(foto, frozenset()) | novas)
