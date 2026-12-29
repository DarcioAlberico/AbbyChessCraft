"""A caixa que cobre duas linhas não parte a linha de cima (p. 105 do Aagaard, *A Matter of
Endgame Technique*).

O "g" de "g5" encosta no rei da linha de baixo e os dois saem num box só. Ele tem o topo das
letras baixas e o meio na outra linha: abria uma linha nova, que levava o "e" e os pontos da de
cima ("53 5 ♕ 4+ 54 ♔h3" e, embaixo, ". □ e .")."""

from __future__ import annotations

from core.box_model import BoxEntry

from abbychess import texto as tx
from abbychess.layout import _os_de_duas_linhas

BAIXAS = "acegmnorsuvwxz."


def _linha(texto: str, y: int, x0: int = 100) -> list:
    """Os glifos com o pé em `y + 32`: as letras baixas com 19 px, o ponto com 7, as outras 32."""
    alto = {c: 13 for c in BAIXAS} | {".": 25}
    return [BoxEntry(c, x0 + 24 * k, y + alto.get(c, 0), x0 + 24 * k + 20, y + 32, 0.9, "net")
            for k, c in enumerate(texto) if c != " "]


def _textos(entries) -> list:
    pagina = tx.pagina_avulsa(entries)
    por_gid = {b.gid: b.entry.char or tx.NAO_LIDO for b in pagina.boxes}
    return [" ".join("".join(por_gid[g] for g in p) for p in ln)
            for ln in tx.linhas_dos_gids(pagina)]


def _pagina(prosa: int = 0) -> list:
    entries = []
    for k in range(prosa):                                # a mediana vira a da letra baixa
        entries += _linha("the reason is that our moves are", 600 + 60 * k)
    entries += _linha("53.g5 Qe4+ 54.Kh3 Qe3+", 100) + _linha("56.Kh3 Qe3+ 57.Kh2 Qe2+", 152)
    k = next(k for k, b in enumerate(entries) if b.char == "g")
    g = entries[k]
    entries[k] = BoxEntry("", g.x1, g.y1, g.x2 + 14, 184, 0.0, "none")
    return entries


def test_a_linha_de_lances_fica_inteira():
    for prosa in (0, 8):
        textos = _textos(_pagina(prosa))
        assert textos[0] == "53.□5 Qe4+ 54.Kh3 Qe3+", prosa
        assert textos[1] == "56.Kh3 Qe3+ 57.Kh2 Qe2+", prosa


def test_a_figurina_fica_na_linha_de_baixo():
    """O "g" de cima com o rei de baixo lidos como o rei (Grau, "2...♔d7")."""
    entries = _linha("the king is not", 100) + _linha("no 2...Kd7 and", 152)
    k = next(k for k, b in enumerate(entries) if b.char == "K")
    rei = entries[k]
    entries[k] = BoxEntry("♔", rei.x1, 113, rei.x2, rei.y2, 0.9, "net")
    assert _textos(entries) == ["the king is not", "no 2...♔d7 and"]


def test_o_box_da_pagina_nao_muda():
    entries = _pagina()
    estados = [b.as_state() for b in entries]
    _textos(entries)
    assert [b.as_state() for b in entries] == estados


def test_a_capitular_nao_e_cortada():
    """Ela cobre duas linhas, mas não tem texto à esquerda."""
    entries = [BoxEntry("W", 60, 100, 130, 184, 0.9, "net")]
    entries += _linha("hite has a small edge", 100, 140) + _linha("and can press for long", 152, 140)
    assert not _os_de_duas_linhas(entries)


def test_o_diagrama_ou_a_figura_alta_ao_lado_do_texto_nao_e_cortada():
    entries = _linha("White has a small edge", 100) + _linha("and can press for long", 152)
    entries += _linha("without any risk at all", 204)
    entries.append(BoxEntry("|", 700, 100, 704, 236, 0.9, "net"))
    antes = _textos([b for b in entries if b.char != "|"])
    assert [t.replace("|", "").strip() for t in _textos(entries)][:3] == antes
