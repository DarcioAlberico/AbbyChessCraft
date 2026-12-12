"""G-5 do `plans/plano-gemma.html`: a opinião do Gemma (e a da camada) no Documento.

A página sintética da janela de teste é "abc abc abc" / "cab bca", e o léxico conhece "abc" e
"cab". O Gemma de mentira lê "abc" no lugar de "bca" (a sugestão na palavra marcada) e, quando
pedido, "abc" no lugar de "cab" (a palavra aceita pelo léxico e desmentida por ele).
"""

from __future__ import annotations

from core import lexico

from abbychess import camada, gemma
from abbychess import verificacao as vf
from abbychess.app import estilo

from tests.ajudantes import _esperar, _ler_a_mao  # noqa: E402,F401,F811
from tests.fixturas_janela import janela  # noqa: E402,F401,F811
from tests.janela_util import boxes  # noqa: E402,F401

#: Os índices das palavras da segunda linha.
CAB, BCA = [9, 10, 11], [12, 13, 14]


def _caixa(j, indices):
    escolhidos = [j.pagina.boxes[i] for i in indices]
    return (min(b.x1 for b in escolhidos), min(b.y1 for b in escolhidos),
            max(b.x2 for b in escolhidos), max(b.y2 for b in escolhidos))


def _lida(app, j) -> None:
    """A página lida à mão. A evidência guardada é a de antes das letras (o `_ler_a_mao` muda os
    glifos no lugar): ela é calculada de novo, como a janela faria depois de uma edição."""
    j.show()                                    # a Linha só se desenha visível
    _ler_a_mao(app, j)
    j.pagina.evidencia._chave_atual = None


def _com_o_gemma(app, j, *, lidas=((BCA, "abc"),)):
    """A página lida à mão, a opinião do Gemma guardada na sessão e o F7 contado."""
    _lida(app, j)
    j.verificador.lexico = lexico.Lexico(palavras={"abc", "cab"})
    j.verificador.o_gemma.do_gemma[j.pagina.indice] = [
        camada.PalavraDaCamada(_caixa(j, indices), texto) for indices, texto in lidas]
    j.verificar_texto()
    j.pintar_texto()


def _sem_o_gemma(app, j):
    _lida(app, j)
    j.verificador.lexico = lexico.Lexico(palavras={"abc", "cab"})
    j.verificar_texto()
    j.pintar_texto()


def _cursor_em(j, indice: int) -> int:
    gid = j.pagina.gids[indice]
    cursor = j.texto.textCursor()
    cursor.setPosition(j.texto.posicao_do_gid(gid) + 1)
    j.texto.setTextCursor(cursor)
    return gid


def _formatos(j) -> list:
    """O texto do Documento e, de cada caractere, o sublinhado, a cor dele e o fundo."""
    doc = j.texto.document()
    saida = [doc.toPlainText()]
    bloco = doc.begin()
    while bloco.isValid():
        it = bloco.begin()
        while not it.atEnd():
            f = it.fragment()
            fmt = f.charFormat()
            saida.append((f.position(), f.length(), fmt.underlineStyle().value,
                          fmt.underlineColor().name(), fmt.background().color().name(),
                          fmt.background().style() != 0))
            it += 1
        bloco = bloco.next()
    return saida


def _trocar(j, novos: dict) -> None:
    """Muda as letras dos glifos `novos` ({gid: letra}) como uma edição de fora da verificação
    faria: a página trocada e agendada, sem contar as palavras de novo."""
    from dataclasses import replace

    projeto = j.projeto
    pagina = projeto.carregar_modelo(j.pagina.indice)
    trocados = []
    for b in pagina.boxes:
        e = replace(b.entry)
        if b.gid in novos:
            e.char = novos[b.gid]
        trocados.append(replace(b, entry=e))
    pagina.boxes = trocados
    projeto.paginas_em_memoria.agendar(pagina)
    j.pagina.eventos.emitir("glifos_mudaram", None)


def _estado(j) -> list:
    """Os boxes da página e as marcas de revisado: o que uma correção grava."""
    modelo = j.pagina.modelo
    return [(b.char, b.source, round(b.confidence, 3), m.revisado)
            for b, m in zip(boxes(j), modelo.boxes)]


# ----------------------------------------------------------------------
# G5-f1: a Linha diz quem lê o quê
# ----------------------------------------------------------------------

def test_o_cursor_na_palavra_com_opiniao_mostra_na_linha_quem_le_o_que(app, janela):  # noqa: F811
    _com_o_gemma(app, janela)
    _cursor_em(janela, BCA[1])
    assert "o Gemma lê: abc" in janela.linha.sugestao
    assert janela.acao_aceitar_sugestao.shortcut().toString() in janela.linha.sugestao


def test_o_cursor_na_palavra_sem_opiniao_nao_mostra_nada(app, janela):  # noqa: F811
    _com_o_gemma(app, janela)
    _cursor_em(janela, 0)                       # "abc", que ninguém desmente
    assert janela.linha.sugestao == ""
    _cursor_em(janela, BCA[0])
    assert janela.linha.sugestao
    _cursor_em(janela, CAB[0])
    assert janela.linha.sugestao == ""


def test_a_opiniao_da_camada_diz_que_e_a_camada(app, janela):  # noqa: F811
    _com_o_gemma(app, janela)
    v = janela.verificador
    v.desconhecidas = [vf.Desconhecida("bca", list(BCA), sugestao="abc",
                                       quem_sugere=camada.MOTIVO)]
    v.no_documento.esquecer()
    _cursor_em(janela, BCA[0])
    assert "a camada do PDF lê: abc" in janela.linha.sugestao


# ----------------------------------------------------------------------
# CA-G5.1: sem opinião, o Documento de hoje
# ----------------------------------------------------------------------

def test_sem_opiniao_o_documento_e_o_mesmo(app, janela):  # noqa: F811
    _sem_o_gemma(app, janela)
    antes = _formatos(janela)
    for i in range(len(janela.pagina.gids)):
        assert janela.verificador.no_documento.no_gid(janela.pagina.gids[i]) is None
    _cursor_em(janela, BCA[0])
    assert janela.linha.sugestao == ""
    janela.pintar_texto()
    assert _formatos(janela) == antes


def test_a_opiniao_que_sai_devolve_o_documento_de_antes(app, janela):  # noqa: F811
    _sem_o_gemma(app, janela)
    antes = _formatos(janela)
    janela.verificador.o_gemma.do_gemma[janela.pagina.indice] = [
        camada.PalavraDaCamada(_caixa(janela, CAB), "abc")]
    janela.verificador.recontar(0)
    janela.pintar_texto()
    assert _formatos(janela) != antes            # a desmentida aparece
    janela.verificador.o_gemma.do_gemma.pop(janela.pagina.indice)
    janela.verificador.recontar(0)
    janela.pintar_texto()
    assert _formatos(janela) == antes


# ----------------------------------------------------------------------
# G5-f3: a aceita pelo léxico e desmentida pelo Gemma, com o realce forte de F-2
# ----------------------------------------------------------------------

def test_a_palavra_desmentida_pelo_gemma_usa_o_realce_forte(app, janela):  # noqa: F811
    _com_o_gemma(app, janela, lidas=((CAB, "abc"),))
    assert any(d.motivo == gemma.MOTIVO for d in janela.verificador.desconhecidas)
    for i in CAB:
        posicao = janela.texto.posicao_do_gid(janela.pagina.gids[i])
        cursor = janela.texto.textCursor()
        cursor.setPosition(posicao + 1)
        fmt = cursor.charFormat()
        assert fmt.background().color() == estilo.FUNDO_FORTE
    posicao = janela.texto.posicao_do_gid(janela.pagina.gids[0])
    cursor = janela.texto.textCursor()
    cursor.setPosition(posicao + 1)
    assert cursor.charFormat().background().color() != estilo.FUNDO_FORTE


# ----------------------------------------------------------------------
# CA-G5.2: aceitar pelo Documento é aceitar pelo F7
# ----------------------------------------------------------------------

def test_aceitar_pelo_documento_da_os_boxes_do_f7_e_o_ctrl_z_desfaz(app, janela):  # noqa: F811
    _com_o_gemma(app, janela)
    v = janela.verificador
    original = _estado(janela)
    # Pelo F7: a palavra mostrada e a sugestão no campo.
    v.mostrar(next(k for k, d in enumerate(v.desconhecidas) if d.indices == BCA))
    v.corrigir(v.atual().sugestao)
    _esperar(app, janela)
    pelo_f7 = _estado(janela)
    assert [b.char for b in boxes(janela)[12:15]] == ["a", "b", "c"]
    janela.pagina.desfazedor.desfazer()
    _esperar(app, janela)
    assert _estado(janela) == original
    v.recontar(0)
    janela.pintar_texto()
    # Pelo Documento: o cursor na palavra e a tecla.
    janela.texto.setFocus()
    _cursor_em(janela, BCA[1])
    janela.acao_aceitar_sugestao.trigger()
    _esperar(app, janela)
    assert _estado(janela) == pelo_f7
    janela.pagina.desfazedor.desfazer()         # um passo só
    _esperar(app, janela)
    assert _estado(janela) == original


def test_a_tecla_e_o_menu_de_contexto_usam_a_mesma_acao(app, janela):  # noqa: F811
    _com_o_gemma(app, janela)
    _cursor_em(janela, BCA[0])
    menu = janela.texto.menu_de_contexto()
    assert janela.acao_aceitar_sugestao in menu.actions()
    assert janela.acao_aceitar_sugestao.isEnabled()
    assert "abc" in janela.acao_aceitar_sugestao.text()


def test_sem_opiniao_a_tecla_avisa_e_nao_muda_nada(app, janela):  # noqa: F811
    _sem_o_gemma(app, janela)
    original = _estado(janela)
    _cursor_em(janela, BCA[0])
    janela.acao_aceitar_sugestao.trigger()
    _esperar(app, janela)
    assert _estado(janela) == original
    assert "sugestão" in janela.statusBar().currentMessage()


# ----------------------------------------------------------------------
# CA-G5.3: a palavra editada depois da opinião
# ----------------------------------------------------------------------

def test_a_palavra_editada_depois_nao_recebe_a_sugestao_velha(app, janela):  # noqa: F811
    _com_o_gemma(app, janela)
    gid = janela.pagina.gids[BCA[1]]
    _trocar(janela, {gid: "x"})
    _esperar(app, janela)
    editado = _estado(janela)
    assert [b.char for b in boxes(janela)[12:15]] == ["b", "x", "a"]
    assert janela.verificador.no_documento.no_gid(gid) is None
    _cursor_em(janela, BCA[0])
    assert janela.linha.sugestao == ""
    janela.acao_aceitar_sugestao.trigger()
    _esperar(app, janela)
    assert _estado(janela) == editado
    assert "mudou" in janela.statusBar().currentMessage()


# ----------------------------------------------------------------------
# CA-G5.4: palavra com glifo de lance
# ----------------------------------------------------------------------

def test_a_palavra_com_glifo_de_lance_nao_mostra_nem_aceita(app, janela):  # noqa: F811
    _com_o_gemma(app, janela)
    gids = [janela.pagina.gids[i] for i in BCA]
    _trocar(janela, dict(zip(gids, "♘c3")))
    _esperar(app, janela)
    v = janela.verificador
    v.recontar(0)
    v.desconhecidas = [vf.Desconhecida("♘c3", list(BCA), gemma.MOTIVO, "Nc3",
                                       quem_sugere=gemma.MOTIVO)]
    v.no_documento.esquecer()
    antes = _estado(janela)
    assert v.no_documento.no_gid(gids[0]) is None
    _cursor_em(janela, BCA[0])
    assert janela.linha.sugestao == ""
    janela.acao_aceitar_sugestao.trigger()
    _esperar(app, janela)
    assert _estado(janela) == antes
