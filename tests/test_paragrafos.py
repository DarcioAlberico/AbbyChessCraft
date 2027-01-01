"""Os parágrafos pela forma das linhas (o recuo e a linha curta) e o comando do Modo de Edição de
Texto que os leva à edição já feita, sem as quebras de linha do impresso."""

from __future__ import annotations

from dataclasses import dataclass

import pytest
from core.box_model import BoxEntry
from core.pagina import PaginaExtraida, Paragrafo

from abbychess import montagem as mo
from abbychess import paragrafos as pf
from abbychess import paragrafos_da_edicao as pde
from abbychess.app.edicao_texto_na_janela import CHAVE_DAS_LINHAS
from abbychess.modelo_editorial import (LINHAS_CORRIDAS, LINHAS_IMPRESSAS, ElementoEditorial,
                                        novo_documento)

from tests.ajudantes import _escrever, _esperar
from tests.fixturas_janela import janela  # noqa: F401

LETRA, ALTURA, PASSO = 10, 14, 24


def _linha(texto: str, n: int, x: int = 100, grupo=None) -> pf.LinhaImpressa:
    """A linha `n` da página, com letras de `LETRA` de largura."""
    y = 100 + n * PASSO
    boxes = [BoxEntry(c, x + k * LETRA, y, x + k * LETRA + LETRA - 2, y + ALTURA)
             for k, c in enumerate(texto) if c != " "]
    return pf.LinhaImpressa(tuple(boxes), texto, grupo)


def _comecos(*linhas, tabuleiros=()):
    """Os índices das linhas `(texto, x)` que começam parágrafo."""
    impressas = [_linha(t, n, x) for n, (t, x) in enumerate(linhas)]
    return [k for k, c in enumerate(pf.comecos(impressas, tabuleiros)) if c]


CHEIA = "uma linha cheia do livro aqui"          # 29 letras
CHEIA2 = "outra linha que enche a coluna"[:29]


# ---------------------------------------------------------------- a forma

def test_o_recuo_abre_paragrafo_mesmo_depois_da_linha_cheia():
    assert _comecos((CHEIA, 100), ("Este começa recuado e segue"[:27], 120),
                    (CHEIA2, 100)) == [1]


def test_a_linha_curta_acaba_o_paragrafo():
    """O lance sozinho na linha e o comentário (Aagaard, p. 28: "36...c5? / A common...")."""
    assert _comecos((CHEIA, 100), ("36...c5?", 100), ("A common mistake. When you ha", 100),
                    (CHEIA, 100)) == [2]


def test_a_linha_cheia_e_a_seguinte_na_margem_sao_o_mesmo_paragrafo():
    assert _comecos((CHEIA, 100), (CHEIA2, 100), ("fim.", 100)) == []


def test_a_palavra_partida_no_hifen_continua():
    assert _comecos((CHEIA, 100), ("hybrid-", 100), ("Zonal tournaments, providing", 100)) == []


def test_o_titulo_centrado_em_duas_linhas_nao_se_parte():
    assert 2 not in _comecos((CHEIA, 100), ("Cómo se defienden las", 140), ("piezas agredidas", 165))


def test_a_minuscula_mal_lida_segue_a_frase_e_o_lance_de_peao_nao():
    """Botvinnik, p. 181: "some hopes of / [sa]v1ng the game", sem as letras da margem."""
    assert _comecos((CHEIA, 100), ("v1ng the game. I was expec", 120), (CHEIA2, 100)) == []
    assert _comecos((CHEIA, 100), ("d5 seria melhor aqui e log", 120), (CHEIA2, 100)) == [1]


def test_o_texto_que_contorna_a_figura_nao_e_recuo():
    """As linhas ao lado do diagrama entram todas, e só a primeira parecia recuada."""
    assert _comecos((CHEIA, 100), ("ao lado do diagrama daqui", 140), ("segue ao lado do diagrama", 140),
                    (CHEIA2, 100)) == []


def test_a_linha_que_acaba_no_tabuleiro_esta_cheia():
    ao_lado = ("Texto que vai ate ele", 100)     # acaba em 308; o tabuleiro começa em 320
    linhas = (("Texto que vai ate ela", 100), ao_lado, (CHEIA.capitalize(), 100), (CHEIA2, 100))
    assert _comecos(*linhas) == [1, 2]
    assert _comecos(*linhas, tabuleiros=[(320, 90, 520, 146)]) == []


def test_o_grupo_que_muda_nao_se_compara():
    """A primeira linha da outra coluna não é recuo nem continua a linha curta de antes."""
    linhas = [_linha(CHEIA, 0, 100, "a"), _linha("fim.", 1, 100, "a"), _linha(CHEIA, 0, 500, "b")]
    assert pf.comecos(linhas) == [False, False, False]
    assert pf.comecos([]) == []


# A página do Botvinnik (*Best Games*): a linha principal em tabela, o comentário só com recuo.

def _tabela(numero, brancas, pretas, n, x=160):
    """A fila "24   Txd8   Txd8", com o branco largo entre as colunas dela."""
    partes = [(numero, x), (brancas, x + 50), (pretas, x + 130)]
    boxes = [b for t, onde in partes for b in _linha(t, n, onde).boxes]
    return pf.LinhaImpressa(tuple(boxes), " ".join(t for t, _x in partes if t))


def test_a_tabela_de_lances_e_um_paragrafo_e_o_comentario_outro():
    linhas = [_linha(CHEIA, 0), _tabela("24", "♖xd8", "♖xd8", 1), _tabela("25", "♗b6", "", 2),
              _tabela("25", ". . .", "♖a8", 3), _linha("Um lance sem ideia. A torre"[:26], 4, 120),
              _linha(CHEIA2, 5), _tabela("26", "f3", "♖a3", 6)]
    assert [k for k, c in enumerate(pf.comecos(linhas)) if c] == [1, 4, 6]


def test_a_variante_justificada_de_brancos_largos_nao_e_tabela():
    larga = [b for t, x in (("19.♘d5", 100), ("♘xd5", 200), ("20.♗xe7", 318))
             for b in _linha(t, 1, x).boxes]
    linhas = [_linha(CHEIA, 0), pf.LinhaImpressa(tuple(larga), "19.♘d5 ♘xd5 20.♗xe7"),
              _linha(CHEIA2, 2)]
    assert pf.comecos(linhas) == [False, False, False]


def test_o_comentario_antes_da_tabela_abre_pelo_recuo():
    """A linha de baixo é a tabela, ainda mais recuada: não é texto que contorna figura."""
    linhas = [_linha(CHEIA, 0), _linha("Um comentário de uma linha"[:27], 1, 120),
              _tabela("26", "f3", "♖a3", 2)]
    assert pf.comecos(linhas) == [False, True, True]


def test_o_negrito_separa_a_linha_principal_sem_recuo_nem_espaco():
    principal = pf.LinhaImpressa(_linha("24.♖xd8 ♖xd8 25.♗b6 ♖a8 26.f3", 1).boxes,
                                 "24.♖xd8 ♖xd8 25.♗b6 ♖a8 26.f3", None, 1.0)
    linhas = [_linha(CHEIA, 0), principal, _linha(CHEIA2, 2)]
    assert pf.comecos(linhas) == [False, True, True]
    comum = pf.LinhaImpressa(principal.boxes, principal.texto)
    assert pf.comecos([linhas[0], comum, linhas[2]]) == [False, False, False]


@dataclass
class _DaMontagem:
    indices: list
    texto: str
    trecho: tuple
    funcao: str = "texto"
    ordem: object = None
    negrito: tuple = ()
    paragrafo: bool = False
    continua: bool = False


def _duas_colunas(pe, topo, x_do_topo=600):
    """A coluna da esquerda acaba em `pe`; a da direita começa em `topo`."""
    recuada = "Um comentário que começa a"
    esquerda = [(CHEIA, 100), (recuada, 120), (CHEIA2, 100), (pe, 100)]
    direita = [(topo, x_do_topo), (CHEIA, 600), (recuada, 620), (CHEIA2, 600)]
    boxes, linhas = [], []
    for coluna, textos in enumerate((esquerda, direita)):
        for n, (texto, x) in enumerate(textos):
            novos = _linha(texto, n, x).boxes
            linhas.append(_DaMontagem(list(range(len(boxes), len(boxes) + len(novos))), texto,
                                      (0, coluna)))
            boxes += novos
    pf.marcar(linhas, boxes, [])
    return linhas[4]


def test_o_paragrafo_segue_na_coluna_seguinte():
    assert _duas_colunas(CHEIA, CHEIA2).continua                       # frase aberta
    assert _duas_colunas(CHEIA[:-1] + ".", CHEIA2.capitalize()).continua     # livro com recuo
    assert not _duas_colunas("fim.", CHEIA2).continua                  # a de cima acabou antes
    assert not _duas_colunas(CHEIA[:-1] + ".", "Outro que começa recuado"[:26], 620).continua


def test_o_recuo_depois_da_tabela_prova_que_o_livro_recua():
    """Botvinnik, p. 181: todo comentário vem depois da tabela, mais recuada do que ele."""
    recuada = "Um comentário que começa a"
    linhas = [_tabela("43", "♖a3", "", 0), _linha(recuada, 1, 120), _linha(CHEIA, 2),
              _tabela("44", "♖f3", "♖c7", 3), _linha(recuada, 4, 120), _linha(CHEIA2, 5)]
    assert pf.Pagina(linhas).recua_os_paragrafos
    assert not pf.Pagina(linhas[:4]).recua_os_paragrafos


def test_o_resto_da_linha_partida_pela_leitura_continua():
    linhas = [_linha(CHEIA, 0), _linha("de h4 daria", 1), _linha("uma vantagem", 1, 222),
              _linha(CHEIA2, 2)]
    pagina = pf.Pagina(linhas)
    assert [pagina.continua(k) for k in range(4)] == [False, False, True, False]


def test_o_peao_da_coluna_f_guarda_o_hifen():
    assert pf.e_hifen_de_quebra("the hybrid-", "zonal")
    assert not pf.e_hifen_de_quebra("queen the f-", "pawn")
    assert not pf.e_hifen_de_quebra("f-", "pawn")
    assert not pf.e_hifen_de_quebra("Concio-", "Tin")


def _boxes(*linhas):
    return [b for n, (t, x) in enumerate(linhas) for b in _linha(t, n, x).boxes]


def test_a_pagina_extraida_separa_pela_forma_e_a_opcao_desliga():
    boxes = _boxes((CHEIA, 100), ("36...c5?", 100), ("A common mistake. When you ha", 100),
                   (CHEIA2, 100))
    textos = [p.texto for p in mo.pagina_extraida(0, boxes).blocos]
    assert len(textos) == 2 and textos[1].startswith("A common")
    assert len(mo.pagina_extraida(0, boxes, reconhecer_paragrafos=False).blocos) == 1


# ---------------------------------------------------------------- na edição

LIDA = PaginaExtraida(numero=0, blocos=[
    Paragrafo("36...c5?"), Paragrafo("A common mis-\ntake of the f-\npawn."), Paragrafo("Outro.")])


def _e(texto, **props):
    return ElementoEditorial("paragraph", propriedades={"text": texto, **props},
                             origem={"pid": 0, "kind": "ocr"})


def test_o_paragrafo_emendado_se_parte_e_as_quebras_saem():
    antes = _e("36...c5?\nA common mis-\ntake of the f-\npawn.\nOutro.", negrito=[[0, 8]],
               italico=[[11, 27]], formatos=[[9, 10, {"cor": "#ff0000"}]])
    novos, conta = pde.reconhecer([antes], LIDA)
    assert [e.texto for e in novos] == ["36...c5?", "A common mistake of the f- pawn.", "Outro."]
    assert (conta.separados, conta.juntados, conta.quebras) == (2, 0, 2)
    assert novos[0].id == antes.id and novos[0].propriedades["negrito"] == [[0, 8]]
    corpo = novos[1].propriedades
    assert corpo["text"][slice(*corpo["italico"][0])] == "common mistake"
    assert corpo["formatos"] == [[0, 1, {"cor": "#ff0000"}]] and "negrito" not in corpo
    assert antes.texto.count("\n") == 4         # o recebido não muda
    assert len({e.id for e in novos}) == 3


def test_o_que_o_usuario_editou_fica():
    """A primeira palavra do parágrafo foi corrigida, e uma frase entrou: o corte acha o lugar."""
    novos, _conta = pde.reconhecer(
        [_e("36...c5?\nUm common mis-\ntake of the f-\npawn. E uma frase minha.\nOutro.")], LIDA)
    assert [e.texto for e in novos] == [
        "36...c5?", "Um common mistake of the f- pawn. E uma frase minha.", "Outro."]


def test_o_ja_corrido_tambem_se_parte_e_de_novo_nada_muda():
    novos, _ = pde.reconhecer([_e("36...c5? A common mistake of the f-pawn. Outro.")], LIDA)
    assert [e.texto for e in novos] == ["36...c5?", "A common mistake of the f-pawn.", "Outro."]
    iguais, conta = pde.reconhecer(novos, LIDA)
    assert not conta and [e.id for e in iguais] == [e.id for e in novos]


def test_o_paragrafo_que_a_leitura_emenda_se_junta_menos_o_que_o_usuario_partiu():
    lida = PaginaExtraida(numero=0, blocos=[Paragrafo("When you have an \" equal choice")])
    novos, conta = pde.reconhecer([_e("When you have an \""), _e("equal choice", negrito=[[0, 5]])],
                                  lida)
    assert [e.texto for e in novos] == ["When you have an \" equal choice"]
    assert conta.juntados == 1 and novos[0].propriedades["negrito"] == [[19, 24]]
    partido = ElementoEditorial("paragraph", propriedades={"text": "equal choice"})
    novos, conta = pde.reconhecer([_e("When you have an \""), partido], lida)
    assert len(novos) == 2 and not conta


def test_sem_leitura_so_as_quebras_saem_e_o_titulo_leva_a_secao():
    secao = ElementoEditorial("section", propriedades={"title": "Um\ntítulo"})
    titulo = ElementoEditorial("heading", propriedades={"text": "Um\ntítulo"})
    novos, conta = pde.reconhecer([secao, titulo], None)
    assert novos[0].propriedades["title"] == novos[1].texto == "Um título"
    assert conta.quebras == 1 and conta.separados == 0


def test_o_documento_passa_a_corrido_sem_tocar_no_corpo_que_o_usuario_mudou():
    documento = novo_documento("livro")
    pde.em_texto_corrido(documento)
    assert documento.linhas == LINHAS_CORRIDAS
    assert documento.styles["Corpo"]["align"] == "justify"
    mexido = novo_documento("livro")
    mexido.styles["Corpo"]["align"] = "right"
    pde.em_texto_corrido(mexido)
    assert mexido.styles["Corpo"]["align"] == "right"


def test_a_frase_conta_o_que_mudou():
    assert "já estavam" in pde.Contagem().frase()
    assert pde.Contagem(2, 1, 3).frase() == ("2 parágrafo(s) separado(s), 1 juntado(s), "
                                             "3 quebra(s) de linha tirada(s)")


# ---------------------------------------------------------------- na janela

@pytest.fixture
def edicao(app, janela):  # noqa: F811
    janela.pagina._gravar(_escrever(janela, "as brancas ga-", "nham o final"))
    janela.abrir_modo_edicao_texto()
    _esperar(app, janela)
    janela._janela_edicao_texto.workspace.acoes["reimportar_impresso"].trigger()
    _esperar(app, janela)
    yield janela._janela_edicao_texto
    janela.config.remove(CHAVE_DAS_LINHAS)      # a escolha lembrada é das outras janelas também
    if janela._janela_edicao_texto is not None:
        janela._janela_edicao_texto.workspace.sujo = False
        janela._janela_edicao_texto.close()


@pytest.mark.parametrize("acao, linhas", [("paragrafos_pagina", LINHAS_IMPRESSAS),
                                          ("paragrafos_livro", LINHAS_CORRIDAS)])
def test_o_comando_guarda_a_edicao_num_passo_so(app, janela, edicao, acao, linhas):  # noqa: F811
    ws = edicao.workspace
    cursor = ws.editor.textCursor()
    cursor.movePosition(cursor.MoveOperation.End)
    cursor.insertText(" meu")
    ws.acoes[acao].trigger()
    _esperar(app, janela)
    assert "as brancas ganham o final meu" in ws.editor.toPlainText()
    assert ws.documento.linhas == linhas and ws.sujo
    ws.aviso_de_origem.esquecer()
    ws.aviso_de_origem.conferir()
    _esperar(app, janela)
    assert ws.aviso_de_origem.isHidden()        # a leitura não mudou, só o modo dela
    ws.desfazer()
    assert "ga-\nnham o final meu" in ws.editor.toPlainText()
    assert ws.documento.linhas == LINHAS_IMPRESSAS


def test_sem_origem_no_livro_so_as_quebras_saem(app, janela, edicao):  # noqa: F811
    from abbychess.app.paragrafos_na_edicao import reconhecer_paragrafos

    edicao.projeto = None
    reconhecer_paragrafos(janela, edicao, 0)
    assert "as brancas ganham o final" in edicao.workspace.editor.toPlainText()


def test_a_edicao_de_antes_da_forma_nao_ganha_aviso(app, janela, edicao, monkeypatch):  # noqa: F811
    """A revisão gravada antes de haver os parágrafos pela forma ainda vale; a de outro texto, não."""
    from abbychess.app import edicao_texto_na_janela as etj

    ws = edicao.workspace
    pid = ws.pid_da_pagina(0)
    de_antes = PaginaExtraida(numero=pid, blocos=[Paragrafo("de antes")])
    lida = etj._pagina_da_leitura

    def ler(projeto, fonte, p, linhas, **outras):
        return (de_antes if outras.get("reconhecer_paragrafos") is False
                else lida(projeto, fonte, p, linhas, **outras))
    monkeypatch.setattr(etj, "_pagina_da_leitura", ler)
    ws.documento.source_revision[pid] = etj.revisao_da_leitura(de_antes)
    def revisao(gravada):
        return etj._revisao_da_leitura(janela.projeto, janela.fonte, pid, gravada,
                                       ws.documento.linhas)
    assert revisao(ws.documento.source_revision[pid]) == ws.documento.source_revision[pid]
    assert revisao("outra") not in ("outra", None)
