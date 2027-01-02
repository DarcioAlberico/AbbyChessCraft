"""Uma linha de livro russo de mentira: os boxes da rede e o que o leitor de linha leria. Usada
pelos testes da prosa (`test_prosa_russa`) e dos lances (`test_lances_russos`)."""

from __future__ import annotations

from PIL import Image

from core.box_model import BoxEntry

from abbychess import escrita as es
from abbychess import italico_pela_linha as il
from abbychess.leitor_de_linha import Letra

RUSSO = es.do_idioma("ru")
PASSO, LARGURA = 14, 12


def _boxes(texto: str, altura=None) -> list:
    """Uma linha; "□" é o glifo sem leitura. `altura` diz a de cada letra (20 sem ela)."""
    boxes = []
    for k, c in enumerate(texto):
        if c != " ":
            h = (altura or {}).get(k, 20)
            boxes.append(BoxEntry("" if c == "□" else c, 10 + k * PASSO, 60 - h,
                                  10 + k * PASSO + LARGURA, 60, 0.9, "neural"))
    return boxes


def _letras(texto: str, primeira: int = 10) -> list:
    """O que o modelo leria: cada caractere no meio do lugar dele, na coluna da tira."""
    return [Letra(c, 0.99, 10 + k * PASSO + LARGURA / 2 - primeira) for k, c in enumerate(texto)]


def _ler(da_rede: str, da_linha: str, escrita=RUSSO, altura=None, mudar=None, fora=()) -> list:
    boxes = _boxes(da_rede, altura)
    if mudar:
        mudar(boxes)
    imagem = Image.new("L", (40 + PASSO * len(da_rede), 90), 255)
    comeco = boxes[0].x1 - round(il.MARGEM * LARGURA)
    il.encaixar(imagem, boxes, [False] * len(boxes), [],
                lambda tira: _letras(da_linha, comeco), lambda linhas: lambda p: None,
                {id(boxes[i]) for i in fora}, escrita)
    return boxes


def _texto(boxes) -> str:
    return "".join(b.char or "□" for b in boxes)
