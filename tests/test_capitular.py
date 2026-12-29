"""A capitular (a letra enorme que abre o capítulo) e o risco da borda do scan.

Suba, *The Hedgehog*, p. 9: o "T" de seis linhas sumia na segmentação e o parágrafo começava
por "he complex defence"; o risco da borda entrava na primeira linha da outra coluna."""

from __future__ import annotations

import numpy as np
import pytest
from PIL import Image
from core.box_model import BoxEntry

from abbychess import capitular as cp
from abbychess import montagem as mo
from abbychess import texto as tx
from abbychess.fios import apagar_fios

PASSO, ALTURA = 44, 30


def _linha(texto: str, n: int, x: int) -> list:
    """A linha `n`: letras de 20 px a cada 24, de topo em 100 + n × `PASSO`."""
    y = 100 + n * PASSO
    return [BoxEntry(c, x + 24 * k, y, x + 24 * k + 20, y + ALTURA, 0.9, "net")
            for k, c in enumerate(texto) if c != " "]


def _pagina(letra: str, primeira: str, largura: int = 120, ao_lado: int = 3) -> list:
    """A capitular de `ao_lado` linhas em x 100, o texto à direita dela e depois embaixo."""
    x = 100 + largura + 12
    entries = [BoxEntry(letra, 100, 100, 100 + largura, 100 + (ao_lado - 1) * PASSO + ALTURA,
                        0.9, "net")]
    for n, texto in enumerate([primeira, "known under the generic", "name of this opening"][:ao_lado]):
        entries += _linha(texto, n, x)
    for n, texto in enumerate(["brated its anniversary yet up", "to now there has been no study"]):
        entries += _linha(texto, ao_lado + n, 100)
    return entries


def _exportado(entries) -> list:
    return [p.texto for p in mo.pagina_extraida(0, entries).blocos]


# ---------------------------------------------------------------- as linhas

@pytest.mark.parametrize("ao_lado", (2, 3))
def test_a_capitular_abre_a_primeira_palavra_e_o_paragrafo_e_um_so(ao_lado):
    entries = _pagina("T", "he complex defence here", 40 * ao_lado, ao_lado)
    [texto] = _exportado(entries)
    assert texto.startswith("The complex defence here known under")
    assert "brated its anniversary" in texto


def test_o_documento_le_como_a_exportacao_e_o_box_nao_muda():
    entries = _pagina("T", "he complex defence here")
    estados = [b.as_state() for b in entries]
    pagina = tx.pagina_avulsa(entries)
    por_gid = {b.gid: b.entry.char for b in pagina.boxes}
    primeira = tx.linhas_dos_gids(pagina)[0]
    assert "".join(por_gid[g] for g in primeira[0]) == "The"
    assert [b.as_state() for b in entries] == estados


@pytest.mark.parametrize("letra, resto, sai", (
    ("A", "s a supplement to the", "As a supplement"), ("A", "fter the opening moves", "After the"),
    ("A", "game of great beauty", "A game of"), ("O", "livro que o autor deu", "O livro que"),
    ("I", "MADE my acquaintance with", "I MADE my"), ("I", "t was in the spring", "It was in"),
    ("T", "game of great beauty", "Tgame of")))
def test_a_letra_que_e_palavra_se_separa_pelo_lexico(letra, resto, sai):
    assert _exportado(_pagina(letra, resto))[0].startswith(sai)


def test_o_que_nao_e_capitular_fica():
    """O algarismo, o fio e a letra com texto dos dois lados não mudam."""
    for char, largura in (("3", 120), ("|", 6)):
        assert not cp.achar(_pagina(char, "he complex defence here", largura))
    entries = _pagina("T", "he complex defence here")
    assert len(cp.achar(entries)) == 1
    assert not cp.achar(entries + _linha("ab", 1, 45))
    assert not cp.achar(_linha("uma linha comum do livro", 0, 100) + _linha("e mais outra", 1, 100))


# ---------------------------------------------------------------- a segmentação

def _binaria(boxes, *manchas) -> np.ndarray:
    tinta = np.zeros((600, 1000), np.uint8)
    for b in boxes:
        tinta[b.y1:b.y2, b.x1:b.x2] = 255
    for x1, y1, x2, y2 in manchas:
        tinta[y1:y2, x1:x2] = 255
    return tinta


def _caixa(b) -> tuple:
    return b.x1, b.y1, b.x2, b.y2


def test_a_capitular_descartada_volta_e_a_partida_se_refaz():
    entries = _pagina("T", "he complex defence here")
    letra, resto = entries[0], entries[1:]
    binaria = _binaria(entries)
    volta = cp.devolver(resto, binaria)
    assert _caixa(volta[-1]) == _caixa(letra) and volta[:-1] == resto
    metades = [BoxEntry("", 100, 100, 220, 150), BoxEntry("", 100, 152, 220, letra.y2)]
    volta = cp.devolver(metades + resto, binaria)
    assert [_caixa(b) for b in volta] == [_caixa(b) for b in resto + [letra]]
    assert cp.devolver(resto, binaria, [(90, 90, 300, 300)]) == resto        # é do tabuleiro


def test_as_letras_coladas_de_duas_linhas_continuam_partidas():
    """Suba, p. 91: o cavalo encosta no bispo da linha de baixo, no começo das duas."""
    entries = _pagina("", "xd5 and Black has it", largura=35, ao_lado=2)
    resto = entries[1:]
    partes = [BoxEntry("♘", 100, 100, 135, 134), BoxEntry("♗", 100, 135, 135, 174)]
    assert cp.devolver(partes + resto, _binaria(entries)) == partes + resto


def test_o_desenho_que_ninguem_leu_sai_e_a_letra_ornada_fica():
    figura = _pagina("", "He complex defence here")
    assert cp.sem_as_figuras(figura) == figura[1:]
    ornada = _pagina("", "he complex defence here")
    assert cp.sem_as_figuras(ornada) == ornada


def test_o_risco_da_borda_sai_e_o_do_meio_fica():
    matriz = np.full((2463, 1534), 255, np.uint8)
    matriz[:, 1531:1533] = 0                       # o risco do scan
    matriz[200:2200, 760:763] = 0                  # a régua entre duas colunas
    matriz[100:900, 1525:1529] = 0                 # curto demais para ser o risco
    limpa = np.asarray(apagar_fios(Image.fromarray(matriz)))
    assert (limpa[:, 1531:1533] == 255).all()
    assert (limpa[200:2200, 760:763] == 0).all() and (limpa[100:900, 1525:1529] == 0).all()
