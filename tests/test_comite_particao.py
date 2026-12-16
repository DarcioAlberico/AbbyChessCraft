"""A partição do comitê (KD-2, KD-6): o sorteio das páginas, sem livro nem PDF."""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "ferramentas" / "comite"))

import particao as pt  # noqa: E402


def test_o_reservatorio_nao_tem_vizinhas_e_repete_pela_semente():
    candidatas = pt.permitidas(300, ((0, 9), (100, 199)))
    a = pt.sortear_reservatorio(candidatas, 30, semente=7)
    assert a == pt.sortear_reservatorio(candidatas, 30, semente=7)
    assert a != pt.sortear_reservatorio(candidatas, 30, semente=8)
    assert len(a) == 30 and all(i not in range(100, 200) and i >= 10 for i in a)
    assert all(b - a_ >= pt.DISTANCIA for a_, b in zip(a, a[1:]))


def test_estratificar_tira_as_paginas_sem_texto_e_cobre_os_quartis():
    lances = {i: i for i in range(40)}
    palavras = {i: 10 if i % 10 == 0 else 100 for i in range(40)}
    escolhidas = pt.estratificar(lances, palavras, 8, semente=1)
    assert len(escolhidas) == 8 and not any(i % 10 == 0 for i in escolhidas)
    com_texto = sorted(i for i in range(40) if i % 10)
    quartis = [com_texto[k * 9:(k + 1) * 9] for k in range(4)]
    assert [sum(i in q for i in escolhidas) for q in quartis] == [2, 2, 2, 2]


def test_estratificar_com_poucas_paginas_devolve_todas_as_com_texto():
    assert pt.estratificar({1: 3, 2: 0, 3: 9}, {1: 50, 2: 5, 3: 80}, 10, semente=0) == [1, 3]


def test_a_ordem_alterna_os_livros_e_comeca_por_um_de_cada():
    ordem = pt.ordem_de_conferencia({"b": [5, 9, 30], "a": [1, 2]}, semente=3)
    assert {ordem[0][0], ordem[1][0]} == {"a", "b"}
    assert sorted(p for _l, p in ordem) == [1, 2, 5, 9, 30]


def test_os_papeis_dos_livros():
    """A decisão do usuário (16/12): o CE1 e as páginas 12-13 fora do Yusupov Complete; o
    Attacking Manual é livro visto."""
    papeis = {b.nome: b for b in pt.LIVROS}
    assert papeis["attacking-manual"].papel == pt.VISTO
    assert {n for n, b in papeis.items() if b.papel == pt.TESTE} == {"razuvaev", "yusupov-complete"}
    fora = set(range(2612)) - set(pt.permitidas(2612, papeis["yusupov-complete"].excluir))
    assert set(range(1720, 1984)) <= fora and {11, 12} <= fora
