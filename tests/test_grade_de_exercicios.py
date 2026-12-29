"""A página de exercícios em grade (Aagaard, "Exercises to Chapter 1"): duas filas de três
diagramas, cada um com as estrelas em cima e a solução embaixo, e um snip em volta de cada
exercício, na ordem de leitura (por fila, da esquerda para a direita).

A página tem poucas linhas e é lida como uma coluna só: as estrelas da fila inteira formam uma
linha, e as soluções outra. Essa linha ia toda para a área da maioria, e o Documento mostrava
as estrelas juntas antes do primeiro diagrama e as soluções coladas depois dele. Ela se parte
pelas áreas ordenadas (`layout.partes_pelas_areas`): cada exercício sai estrelas, diagrama,
solução, no Documento e na exportação."""

from __future__ import annotations

from core.box_model import BoxEntry
from PIL import Image

from abbychess import montagem as mo
from abbychess import snip
from abbychess import texto as tx
from abbychess import zonas as zn
from abbychess.layout import partes_pelas_areas
from tests.ajudantes import _lido

#: As medidas da página 15 do Aagaard (2100 × 2700 px): a esquerda de cada coluna de diagramas e,
#: de cada fila, o topo das estrelas, o do tabuleiro e o da solução.
LARGURA, ALTURA = 2100, 2700
COLUNAS = (136, 776, 1424)
FILAS = ((1104, 1178, 1760), (1851, 1922, 2503))
#: O título e a tabela das estrelas, de largura inteira: a página não tem colunas.
TITULO = "Exercises to Chapter 1"
TABELA = ("Easy. Based on a simple idea", "Friendly Can be solved by most",
          "Mid-range. You need to think, but not too much",
          "Challenging. You will need to concentrate for these ones",
          "Brain crusher. After solving, see a neurologist...")
ESTRELAS = ("★★★☆☆", "★★★☆☆", "★★★★★", "★★★☆☆", "★★☆☆☆", "★★★★★")
#: A solução como o OCR a leu ("onpage34", sem o espaço): com duas palavras de cada lado, a
#: régua dos vãos (`layout.partir_nos_vaos`) não parte a linha das três.
SOLUCOES = tuple(f"Solution onpage{n}" for n in (30, 35, 38, 34, 37, 40))


def _linha(texto: str, x: int, y: int, passo: int = 20, largura: int = 18,
           altura: int = 31) -> list:
    return [BoxEntry(c, x + passo * k, y, x + largura + passo * k, y + altura, 0.9, "net")
            for k, c in enumerate(texto) if c != " "]


def _exercicios():
    """(os glifos, os diagramas, as áreas automáticas, os snips) da grade 2 × 3."""
    entries = _linha(TITULO, 522, 287, passo=48, largura=45, altura=165)
    for k, texto in enumerate(TABELA):
        entries += _linha(texto, 376, 606 + 75 * k, passo=22, largura=20, altura=40)
    zonas = [zn.Zona(zn.TEXTO, 483, 249, 1618, 465, id="titulo", automatica=True),
             zn.Zona(zn.TEXTO, 343, 573, 1817, 992, id="tabela", automatica=True)]
    diagramas, snips = [], []
    for fila, (y_estrelas, topo, y_solucao) in enumerate(FILAS):
        for coluna, x in enumerate(COLUNAS):
            k = 3 * fila + coluna
            entries += _linha(ESTRELAS[k], x + 61, y_estrelas, passo=74, largura=55, altura=53)
            entries += _linha(SOLUCOES[k], x + 89, y_solucao)
            diagramas.append(_lido(caixa=(x, topo, x + 500, topo + 512)))
            zonas.append(zn.Zona(zn.DIAGRAMA, x - 30, topo - 30, x + 530, topo + 540,
                                 id=f"tab{k}", automatica=True))
            snips.append((x - 60, y_estrelas - 40, x + 560, y_solucao + 60))
        zonas.append(zn.Zona(zn.TEXTO, 150, y_estrelas - 10, 1900, y_estrelas + 60,
                             id=f"estrelas{fila}", automatica=True))
        zonas.append(zn.Zona(zn.TEXTO, 150, y_solucao - 10, 1900, y_solucao + 40,
                             id=f"solucoes{fila}", automatica=True))
    return entries, diagramas, zonas, snips


def _com_os_snips():
    entries, diagramas, zonas, snips = _exercicios()
    numeros = tx.numeros_das_areas(tx.pagina_avulsa(entries, diagramas, zonas))
    novas = snip.aplicar(zonas, snips, entries, LARGURA, ALTURA, numeros)
    novas = zn.vincular_legendas(zn.com_ids(novas), diagramas)
    return tx.pagina_avulsa(entries, diagramas, novas)


def _esperado(figura) -> list:
    return [item for k in range(6) for item in (" ".join(ESTRELAS[k]), figura(k), SOLUCOES[k])]


def test_cada_exercicio_da_grade_sai_estrelas_diagrama_solucao_no_documento():
    pagina = _com_os_snips()
    doc = tx.montar(pagina)
    blocos = [b.diagrama_id or tx.texto_do_bloco(doc, b) for b in doc.blocos]
    ids = [d.id for d in sorted(pagina.diagramas, key=lambda d: (d.caixa[1], d.caixa[0]))]
    assert blocos[:2] == [TITULO, "\n".join(TABELA)]
    assert blocos[2:] == _esperado(lambda k: ids[k])


def test_cada_exercicio_da_grade_sai_estrelas_diagrama_solucao_na_exportacao():
    pagina = _com_os_snips()
    entries, estrutura = mo.Estrutura.da_pagina(pagina)
    extraida = mo.pagina_extraida(0, entries, [d.caixa for d in pagina.diagramas],
                                  Image.new("RGB", (LARGURA, ALTURA)), pagina.diagramas,
                                  estrutura=estrutura, desenhar_diagramas=False)
    blocos = ["figura" if isinstance(b, mo.Figura) else b.texto for b in extraida.blocos]
    # Cada linha da tabela é curta: um parágrafo por nível, e não os cinco emendados.
    assert blocos[0] == TITULO and blocos[-18:] == _esperado(lambda _k: "figura")
    assert " ".join(blocos[1:-18]) == " ".join(TABELA) and len(blocos[1:-18]) > 1


def test_sem_areas_ordenadas_a_linha_da_grade_fica_inteira():
    """Sem o snip (nenhuma área ordenada), a linha que atravessa as colunas não se parte."""
    entries, diagramas, zonas, _snips = _exercicios()
    doc = tx.montar(tx.pagina_avulsa(entries, diagramas, zonas))
    textos = [tx.texto_do_bloco(doc, b) for b in doc.blocos if b.diagrama_id is None]
    assert textos[2] == " ".join("".join(ESTRELAS[:3]))
    assert textos[3] == " ".join(SOLUCOES[:3])


def test_partes_pelas_areas():
    assert partes_pelas_areas([[2, 2], [4], [6, 6, None]]) == [[0], [1], [2]]
    # A palavra sem área fica com a anterior; a primeira, com a seguinte.
    assert partes_pelas_areas([[None], [2], [None], [4]]) == [[0, 1, 2], [3]]
    # Uma área só (ou nenhuma): a linha inteira.
    assert partes_pelas_areas([[2], [None], [2, 4, 2]]) == [[0, 1, 2]]
    assert partes_pelas_areas([]) == [[]]
