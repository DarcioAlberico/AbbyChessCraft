"""O Snip: o usuário desenha, na ordem de leitura, os pedaços da página, e o Documento passa a ler
nessa ordem (para o layout complexo em que a ordem automática erra)."""

from __future__ import annotations

from core.box_model import BoxEntry

from abbychess import snip
from abbychess import texto as tx
from abbychess import zonas as zn
from tests.ajudantes import _lido

LARGURA, ALTURA = 1000, 1200


def _linha(texto: str, x: int, y: int) -> list:
    return [BoxEntry(c, x + 22 * k, y, x + 20 + 22 * k, y + 30, 0.9, "net")
            for k, c in enumerate(texto) if c != " "]


def _documento(entries, zonas, diagramas=()) -> list:
    doc = tx.montar(tx.pagina_avulsa(entries, list(diagramas), zonas))
    return [b.diagrama_id or tx.texto_do_bloco(doc, b) for b in doc.blocos]


def _numeros(entries, zonas, diagramas=()) -> dict:
    return tx.numeros_das_areas(tx.pagina_avulsa(entries, list(diagramas), zonas))


def _aplicar(entries, zonas, caixas, diagramas=()):
    novas = snip.aplicar(zonas, caixas, entries, LARGURA, ALTURA,
                         _numeros(entries, zonas, diagramas))
    return zn.vincular_legendas(zn.com_ids(novas), list(diagramas))


# Três blocos que a ordem automática lê de cima para baixo; o livro os lê baixo, cima, meio.
BLOCOS = _linha("alfa", 100, 100) + _linha("beta", 100, 400) + _linha("gama", 100, 700)
TRES = [zn.Zona(zn.TEXTO, 50, 50, 950, 200, id="a", automatica=True),
        zn.Zona(zn.TEXTO, 50, 350, 950, 500, id="b", automatica=True),
        zn.Zona(zn.TEXTO, 50, 650, 950, 800, id="c", automatica=True)]
ALFA, BETA, GAMA = (60, 90, 400, 140), (60, 390, 400, 440), (60, 690, 400, 740)


def test_a_ordem_automatica_e_de_cima_para_baixo():
    assert _documento(BLOCOS, TRES) == ["alfa", "beta", "gama"]


def test_os_snips_leem_na_ordem_do_desenho():
    zonas = _aplicar(BLOCOS, TRES, [GAMA, ALFA, BETA])
    assert _documento(BLOCOS, zonas) == ["gama", "alfa", "beta"]
    assert all(not z.automatica for z in zonas)        # a do usuário: o layout não a divide


def test_a_area_sem_glifo_fora_dos_snips_sai():
    """A área inteira coberta pelos snips não fica vazia na lista (nem com número)."""
    zonas = _aplicar(BLOCOS, TRES, [GAMA, ALFA, BETA])
    assert len(zonas) == 3 and not any(z.automatica for z in zonas)


def test_um_snip_que_pega_duas_areas_as_le_juntas():
    zonas = _aplicar(BLOCOS, TRES, [GAMA, (60, 90, 400, 440)])
    assert _documento(BLOCOS, zonas) == ["gama", "alfa\nbeta"]     # um bloco, duas linhas


def test_o_que_ficou_fora_mantem_o_lugar():
    """O cabeçalho antes e o rodapé depois: só o miolo marcado muda de ordem."""
    entries = _linha("topo", 100, 20) + BLOCOS + _linha("pe", 100, 1000)
    zonas = [zn.Zona(zn.TEXTO, 50, 10, 950, 60, id="cab", funcao="cabecalho", automatica=True),
             *TRES,
             zn.Zona(zn.TEXTO, 50, 950, 950, 1100, id="pe", automatica=True)]
    novas = _aplicar(entries, zonas, [GAMA, ALFA, BETA])
    assert _documento(entries, novas) == ["topo", "gama", "alfa", "beta", "pe"]


def test_a_area_que_guardou_glifos_fica_depois_do_grupo_no_lugar_dela():
    novas = _aplicar(BLOCOS, TRES, [BETA])
    assert _documento(BLOCOS, novas) == ["alfa", "beta", "gama"]
    novas = _aplicar(BLOCOS, TRES, [GAMA, BETA])
    assert _documento(BLOCOS, novas) == ["alfa", "gama", "beta"]


def test_o_snip_herda_a_funcao_da_area_que_cobre():
    entries = _linha("titulo", 100, 100)
    zonas = [zn.Zona(zn.TEXTO, 50, 50, 950, 200, id="z0", funcao="titulo", automatica=True)]
    novas = _aplicar(entries, zonas, [(60, 90, 400, 180)])
    assert [z.funcao for z in novas] == ["titulo"]


def test_o_diagrama_dentro_do_snip_entra_logo_depois_do_texto_dele():
    """O diagrama não vira texto: fica a área dele, na vez do snip que o contém."""
    caixa = (100, 300, 500, 700)
    entries = _linha("antes", 100, 100) + _linha("depois", 100, 800)
    zonas = [zn.Zona(zn.TEXTO, 50, 50, 950, 200, id="a", automatica=True),
             zn.Zona(zn.DIAGRAMA, 90, 290, 510, 710, id="tab", automatica=True),
             zn.Zona(zn.TEXTO, 50, 750, 950, 900, id="b", automatica=True)]
    diagramas = [_lido(caixa=caixa)]
    assert _documento(entries, zonas, diagramas) == ["antes", "d0", "depois"]
    # O texto de baixo primeiro; depois o de cima com o diagrama no mesmo snip.
    novas = _aplicar(entries, zonas, [(60, 780, 900, 850), (60, 90, 900, 720)], diagramas)
    assert _documento(entries, novas, diagramas) == ["depois", "antes", "d0"]
    assert [z.funcao for z in novas if z.tipo == zn.DIAGRAMA] == ["diagrama"]


def test_o_diagrama_no_meio_do_snip_fica_entre_as_linhas_dele():
    """Estrelas, diagrama, solução: a página de exercícios. Um snip só em volta das três não
    joga o diagrama para depois da solução (o Documento ordena pela área, e a do diagrama vinha
    depois da do snip)."""
    caixa = (100, 300, 500, 700)
    entries = _linha("estrelas", 100, 200) + _linha("solucao", 100, 750)
    zonas = [zn.Zona(zn.TEXTO, 50, 150, 950, 250, id="a", automatica=True),
             zn.Zona(zn.DIAGRAMA, 90, 290, 510, 710, id="tab", automatica=True),
             zn.Zona(zn.TEXTO, 50, 740, 950, 800, id="b", automatica=True)]
    diagramas = [_lido(caixa=caixa)]
    assert _documento(entries, zonas, diagramas) == ["estrelas", "d0", "solucao"]
    novas = _aplicar(entries, zonas, [(60, 150, 900, 820)], diagramas)
    assert _documento(entries, novas, diagramas) == ["estrelas", "d0", "solucao"]


def test_refazer_o_snip_troca_as_areas_do_anterior():
    """O Snip de novo por cima de um Snip: as áreas do anterior são do usuário e menores, e
    ganhavam os glifos de volta; os snips novos ficavam vazios e a ordem, misturada."""
    primeiro = _aplicar(BLOCOS, TRES, [GAMA, ALFA, BETA])
    assert _documento(BLOCOS, primeiro) == ["gama", "alfa", "beta"]
    maior = [(x1 - 5, y1 - 5, x2 + 5, y2 + 5) for x1, y1, x2, y2 in (ALFA, BETA, GAMA)]
    segundo = _aplicar(BLOCOS, primeiro, maior)
    assert _documento(BLOCOS, segundo) == ["alfa", "beta", "gama"]
    assert len(segundo) == 3                    # as do primeiro saíram


def test_sem_areas_os_snips_bastam():
    zonas = _aplicar(BLOCOS, [], [GAMA, ALFA, BETA])
    assert _documento(BLOCOS, zonas) == ["gama", "alfa", "beta"]


def test_snip_pequeno_demais_e_recusado():
    import pytest

    with pytest.raises(ValueError):
        snip.aplicar(TRES, [(10, 10, 12, 12)], BLOCOS, LARGURA, ALTURA, {})


def test_o_snip_de_imagem_vira_area_de_imagem_no_lugar_da_antiga():
    """A capa com o título e o logotipo: o pedaço marcado como imagem é uma área de imagem (a
    figura do Documento), toma o lugar da imagem automática que ele cobre e leva os glifos da
    área de texto que estava ali."""
    figura = (60, 370, 950, 470)                  # beta e a imagem automática
    zonas = TRES + [zn.Zona(zn.IMAGEM, 500, 380, 900, 460, id="fig", automatica=True)]
    novas = zn.vincular_legendas(zn.com_ids(snip.aplicar(
        zonas, [GAMA, figura], BLOCOS, LARGURA, ALTURA, _numeros(BLOCOS, zonas),
        [None, "figura"])), [])
    snips = [z for z in novas if z.snip]
    assert [(z.tipo, z.funcao) for z in snips] == [(zn.TEXTO, "texto"), (zn.IMAGEM, "figura")]
    assert [z.caixa for z in novas if z.tipo == zn.IMAGEM] == [figura]     # uma só figura
    assert not {"b", "fig"} & {z.id for z in novas}
    sem_beta = _linha("alfa", 100, 100) + _linha("gama", 100, 700)   # a janela os tira
    doc = tx.montar(tx.pagina_avulsa(sem_beta, [], novas))
    assert [(b.funcao, tx.texto_do_bloco(doc, b)) for b in doc.blocos] == [
        ("texto", "alfa"), ("texto", "gama"), ("figura", "")]


def test_o_snip_de_diagrama_vence_a_figura_automatica_e_vira_tabuleiro_na_releitura():
    """O tabuleiro que a segmentação tomou por figura: a imagem tem prioridade sobre o diagrama
    (`zonas.PRIORIDADE`), e a automática, ficando, o deixaria perdido na releitura."""
    marcado = (60, 370, 950, 470)
    zonas = TRES + [zn.Zona(zn.IMAGEM, 0, 300, 1000, 640, id="fig", automatica=True)]
    novas = zn.com_ids(snip.aplicar(zonas, [marcado], BLOCOS, LARGURA, ALTURA,
                                    _numeros(BLOCOS, zonas), ["diagrama"]))
    assert not {"b", "fig"} & {z.id for z in novas}
    assert [(z.tipo, z.funcao) for z in novas if z.snip] == [(zn.DIAGRAMA, "diagrama")]
    texto, tabuleiros = zn.filtrar(BLOCOS, [], novas)
    assert tabuleiros == [marcado]
    assert "".join(b.char for b in texto) == "alfagama"
    assert [z.caixa for z in snip.diagramas_a_ler(novas, [])] == [marcado]
    assert snip.diagramas_a_ler(novas, [(400, 380, 600, 460)]) == []       # já tem o dele


def test_o_snip_de_diagrama_dentro_do_de_texto_fica_entre_as_linhas_dele():
    caixa = (100, 300, 500, 700)
    entries = _linha("antes", 100, 200) + _linha("depois", 100, 750)
    zonas = zn.com_ids(snip.aplicar([], [(60, 150, 900, 820), caixa], entries, LARGURA, ALTURA,
                                    {}, [None, "diagrama"]))
    assert _documento(entries, zonas, [_lido(caixa=caixa)]) == ["antes", "d0", "depois"]


def test_o_snip_de_ignorar_tira_a_figura_e_o_diagrama_e_a_releitura_nao_os_traz():
    marcado = (60, 370, 950, 470)
    zonas = TRES + [zn.Zona(zn.IMAGEM, 500, 380, 900, 460, id="fig", automatica=True),
                    zn.Zona(zn.DIAGRAMA, 400, 380, 480, 460, id="tab", automatica=True)]
    novas = zn.com_ids(snip.aplicar(zonas, [marcado], BLOCOS, LARGURA, ALTURA,
                                    _numeros(BLOCOS, zonas), ["ignorar"]))
    assert not {"b", "fig", "tab"} & {z.id for z in novas}
    texto, tabuleiros = zn.filtrar(BLOCOS, [(400, 380, 480, 460)], novas)
    assert "".join(b.char for b in texto) == "alfagama" and tabuleiros == []


def test_limpar_snips_preserva_automaticas_diagramas_e_margens():
    zonas = [
        zn.Zona(zn.TEXTO, 0, 0, 10, 10, id="auto", automatica=True),
        zn.Zona(zn.TEXTO, 0, 10, 10, 20, id="cab", funcao="cabecalho"),
        zn.Zona(zn.TEXTO, 0, 20, 10, 30, id="snip", funcao="texto"),
        zn.Zona(zn.DIAGRAMA, 0, 30, 10, 40, id="diag", funcao="diagrama"),
    ]
    restantes = snip.sem_snips(zonas)
    assert [z.id for z in restantes] == ["auto", "cab", "diag"]


def test_diagrama_detectado_depois_do_snip_fica_entre_estrelas_e_solucao():
    caixa = (100, 300, 500, 700)
    entries = _linha("estrelas", 100, 200) + _linha("solucao", 100, 750)
    zonas = zn.com_ids(snip.aplicar([], [(60, 150, 900, 820)], entries,
                                    LARGURA, ALTURA, {}))
    assert _documento(entries, zonas, [_lido(caixa=caixa)]) == ["estrelas", "d0", "solucao"]
    assert zn.ordem_do_tabuleiro(zonas, caixa) == zonas[0].ordem


def test_snip_reconhece_tabuleiro_sem_desrespeitar_area_ignorada():
    caixa = (100, 300, 500, 700)
    zona = zn.Zona(zn.TEXTO, 50, 100, 900, 800, snip=True)
    dentro = BoxEntry("x", 200, 400, 210, 420)
    fora = BoxEntry("a", 100, 200, 110, 220)
    assert zn.filtrar([dentro, fora], [caixa], [zona]) == ([fora], [caixa])
    ignorada = zn.Zona(zn.IGNORAR, 90, 290, 510, 710)
    assert zn.filtrar([dentro, fora], [caixa], [zona, ignorada]) == ([fora], [])
