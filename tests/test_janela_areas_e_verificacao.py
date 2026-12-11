"""O editor de áreas e a verificação de texto na janela, sem tela.

Mesma janela de `test_janela`: leitor sem a rede global, página sintética
"abc abc abc" / "cab bca", e as tarefas em segundo plano de verdade.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF

from core import lexico

from abbychess import zonas as zn
from abbychess.leitor import FONTE_MANUAL

from tests.ajudantes import _esperar  # noqa: E402,F401,F811
from tests.fixturas_janela import janela  # noqa: E402,F401,F811
from tests.janela_util import atual, boxes, fila, mostrar, pulados, selecao  # noqa: E402,F401
from tests.ajudantes import _ler_a_mao  # noqa: E402,F401,F811


# ----------------------------------------------------------------------
# Editor de áreas
# ----------------------------------------------------------------------

def test_ferramentas_tem_o_editor_de_areas_e_a_verificacao(janela):  # noqa: F811
    textos = [a.text() for a in janela.menu_ferramentas.actions()]
    assert any("Editor de áreas" in t for t in textos)
    assert any("Verificação de texto" in t for t in textos)
    assert janela.acao_ciclar_fila.shortcut().toString() == "F7"      # a fila de palavras é um modo


def test_editor_de_areas_e_modo_de_treino_se_excluem(janela):  # noqa: F811
    janela.acao_modo_treino.setChecked(True)
    janela.modo_treino(True)
    janela.acao_areas.setChecked(True)
    janela.modo_areas(True)
    assert janela.visor.modo_areas and not janela.visor.modo_treino
    assert not janela.acao_modo_treino.isChecked()

    janela.acao_modo_treino.setChecked(True)
    janela.modo_treino(True)
    assert janela.visor.modo_treino and not janela.visor.modo_areas
    assert not janela.acao_areas.isChecked()


def test_ligar_o_editor_numa_pagina_nova_acha_as_areas(app, janela):  # noqa: F811
    janela.acao_areas.setChecked(True)
    janela.modo_areas(True)
    _esperar(app, janela)
    assert janela.areas.zonas and all(z.tipo == zn.TEXTO for z in janela.areas.zonas)
    assert janela.projeto.carregar_zonas(0) == janela.areas.zonas
    assert boxes(janela) == []  # achar as áreas não reconhece a página


def test_desenhar_tipar_e_reconhecer_pelas_areas(app, janela):  # noqa: F811
    janela.acao_areas.setChecked(True)
    janela.modo_areas(True)
    _esperar(app, janela)
    largura, altura = janela.pagina.imagem.size
    # Arraste no visor fora de qualquer área: uma área nova na metade de baixo.
    for _ in list(janela.areas.zonas):
        janela.areas.apagar(0)
    visor = janela.visor
    visor.apertar_no_editor_de_areas(QPointF(0, 0))
    visor.soltar_area(QPointF(0, 0), QPointF(largura - 1, altura - 1))
    assert len(janela.areas.zonas) == 1 and janela.areas.zonas[0].tipo == zn.TEXTO
    visor.apertar_no_editor_de_areas(QPointF(5, altura // 2 + 5))  # fora: nada escolhido
    visor.soltar_area(QPointF(5, 125), QPointF(largura - 5, altura - 5))
    assert len(janela.areas.zonas) == 2 and janela.areas.atual == 1
    janela.areas.trocar_tipo(1, zn.IGNORAR)  # a tecla 4

    janela.reconhecer()
    _esperar(app, janela)
    assert len(boxes(janela)) == 9  # só a primeira linha; a segunda está em "ignorar"
    assert janela.projeto.carregar_zonas(0)[1].tipo == zn.IGNORAR

    janela.areas.apagar(1)
    janela.reconhecer()
    _esperar(app, janela)
    assert len(boxes(janela)) == 15


def test_arrastar_a_area_move_e_grava(app, janela):  # noqa: F811
    janela.acao_areas.setChecked(True)
    janela.modo_areas(True)
    _esperar(app, janela)
    antes = janela.areas.zonas[0]
    janela.visor.apertar_no_editor_de_areas(QPointF((antes.x1 + antes.x2) / 2,
                                                    (antes.y1 + antes.y2) / 2))
    assert janela.areas.atual == 0
    janela.visor.soltar_arraste(QPointF((antes.x1 + antes.x2) / 2 + 10,
                                        (antes.y1 + antes.y2) / 2 + 5))
    depois = janela.projeto.carregar_zonas(0)[0]
    assert (depois.x1, depois.y1) == (antes.x1 + 10, antes.y1 + 5)


def test_o_menu_da_area_tem_imagem_e_ela_vira_imagem(app, janela):  # noqa: F811
    janela.acao_areas.setChecked(True)
    janela.modo_areas(True)
    _esperar(app, janela)
    acoes = {a.text().split("\t")[0]: a for a in janela.visor.menu_da_zona(0).actions()}
    assert acoes["Imagem"].text() == "Imagem\tI"
    acoes["Imagem"].trigger()
    z = janela.projeto.carregar_zonas(0)[0]
    assert (z.tipo, z.funcao) == (zn.IMAGEM, "figura")
    assert janela.acoes_das_funcoes[-3].shortcut().toString() == "I"


def test_o_menu_da_area_tem_tabela_e_ela_e_lida_como_texto(app, janela):  # noqa: F811
    janela.acao_areas.setChecked(True)
    janela.modo_areas(True)
    _esperar(app, janela)
    acoes = {a.text().split("\t")[0]: a for a in janela.visor.menu_da_zona(0).actions()}
    assert acoes["Tabela"].text() == "Tabela\tB"
    acoes["Tabela"].trigger()
    z = janela.projeto.carregar_zonas(0)[0]
    assert (z.tipo, z.funcao) == (zn.TEXTO, "tabela")
    assert janela.acoes_das_funcoes[-2].shortcut().toString() == "B"
    assert janela.editor_de_area.campo.findData("tabela") >= 0


def test_funcao_e_ordem_das_areas_atualizam_o_documento_e_desfazem(app, janela):  # noqa: F811
    _ler_a_mao(app, janela)
    largura, altura = janela.pagina.imagem.size
    janela.pagina.modelo.zonas = [
        zn.Zona(zn.TEXTO, 0, 0, largura, altura // 2, id="z0"),
        zn.Zona(zn.TEXTO, 0, altura // 2, largura, altura, id="z1"),
    ]
    janela.areas.escolher(0)
    janela.areas.trocar_funcao_atual("titulo")
    assert janela.pagina.documento().blocos[0].funcao == "titulo"
    janela.pagina.desfazedor.desfazer()
    assert janela.areas.zonas[0].funcao == "texto"

    janela.areas.iniciar_ordenacao()
    janela.areas.escolher(1)
    janela.areas.escolher(0)
    assert [z.ordem for z in janela.areas.zonas] == [1, 0]
    assert [b.zona_id for b in janela.pagina.documento().blocos] == ["z1", "z0"]


def test_esc_cancela_a_ordenacao_sem_mudar_as_areas(app, janela):  # noqa: F811
    """O Esc de verdade, com o foco no visor: a ação global do Esc o leva antes do visor, e
    cancelava outra coisa (CA-5.5)."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    janela.acao_areas.setChecked(True)
    janela.modo_areas(True)
    _esperar(app, janela)
    antes = list(janela.areas.zonas)
    janela.areas.iniciar_ordenacao()
    janela.areas.escolher(0)
    janela.visor.setFocus()
    QTest.keyClick(janela.visor, Qt.Key.Key_Escape)
    assert not janela.areas.ordenando
    assert janela.areas.zonas == antes


def test_ca_5_5_ordenar_quatro_areas_na_ordem_inversa(app, janela):  # noqa: F811
    """Quatro zonas clicadas da última à primeira: o Documento sai nessa ordem, e o Ctrl+Z
    a desfaz num passo."""
    _ler_a_mao(app, janela)
    largura, altura = janela.pagina.imagem.size
    quarto = altura // 4
    janela.pagina.modelo.zonas = [zn.Zona(zn.TEXTO, 0, k * quarto, largura, (k + 1) * quarto,
                                          id=f"z{k}") for k in range(4)]
    janela.areas.iniciar_ordenacao()
    for k in (3, 2, 1, 0):
        janela.areas.escolher(k)
    assert not janela.areas.ordenando
    assert [z.ordem for z in janela.areas.zonas] == [3, 2, 1, 0]
    ids = [b.zona_id for b in janela.pagina.documento().blocos if b.zona_id]
    assert ids == sorted(ids, reverse=True)
    janela.pagina.desfazedor.desfazer()
    assert all(z.ordem is None for z in janela.areas.zonas)


def test_apagar_no_meio_do_ordenar_cancela_a_ordenacao(app, janela):  # noqa: F811
    _ler_a_mao(app, janela)
    largura, altura = janela.pagina.imagem.size
    quarto = altura // 4
    janela.pagina.modelo.zonas = [zn.Zona(zn.TEXTO, 0, k * quarto, largura, (k + 1) * quarto,
                                          id=f"z{k}") for k in range(4)]
    janela.areas.iniciar_ordenacao()
    janela.areas.escolher(3)
    janela.areas.escolher(1)
    janela.areas.apagar(0)
    assert not janela.areas.ordenando
    janela.areas.escolher(0)                    # um clique comum, sem ValueError
    assert janela.areas.atual == 0


def test_ca_5_4_o_modelo_vai_so_as_impares_e_aparece_na_pagina_aberta(app, janela):  # noqa: F811
    """O modelo de áreas aplicado às ímpares de um intervalo: as zonas só nelas, num passo
    do desfazer; a página aberta, ainda não lida, já mostra as zonas."""
    largura, altura = janela.pagina.imagem.size
    janela.pagina.modelo = None
    janela.areas.modelo = zn.ModeloDeAreas(
        largura, altura, (zn.Zona(zn.TEXTO, 10, 10, largura - 10, altura - 10, id="z0"),))
    total = janela.fonte.total
    impares = [i for i in range(total) if (i + 1) % 2 == 1]
    janela.areas.aplicar_modelo(impares)
    for i in range(total):
        tem = bool(janela.projeto.carregar_zonas(i))
        assert tem == (i in impares), i
    assert janela.pagina.indice in impares and janela.areas.zonas
    janela.pagina.desfazedor.desfazer()
    assert not any(janela.projeto.carregar_zonas(i) for i in range(total))


def test_reconhecer_so_a_zona_preserva_boxes_de_fora(app, janela):  # noqa: F811
    _ler_a_mao(app, janela)
    pagina = janela.pagina
    primeira = min(b.y1 for b in pagina.boxes)
    alvo = zn.Zona(zn.TEXTO, 0, primeira - 5, pagina.imagem.width, primeira + 40, id="z0")
    fora = next(b for b in pagina.modelo.boxes if b.entry.y1 > alvo.y2)
    pagina.escolher(fora.gid)
    pagina.corrigir("Z")

    pagina.leitura.reconhecer_zona(alvo)
    _esperar(app, janela)

    assert pagina.modelo.box(fora.gid).entry.char == "Z"
    assert pagina.modelo.box(fora.gid).entry.source == FONTE_MANUAL


# ----------------------------------------------------------------------
# Verificação de texto
# ----------------------------------------------------------------------

def test_verificar_anda_pelas_desconhecidas_e_corrige(app, janela):  # noqa: F811
    _ler_a_mao(app, janela)
    janela.verificador.lexico = lexico.Lexico(palavras={"abc", "cab"})
    janela.verificar_texto()
    assert janela.inspetor.atual() == "palavra"
    assert [d.palavra for d in janela.verificador.desconhecidas] == ["bca"]
    assert janela.verificacao.campo.text() == "bca"
    assert not janela.verificacao.recorte.pixmap().isNull()

    janela.verificacao.campo.setText("abc")
    janela.verificacao.pedir_corrigir()
    assert janela.verificador.desconhecidas == []
    assert "Nenhuma" in janela.verificacao.posicao.text()
    assert [b.char for b in boxes(janela)[-3:]] == ["a", "b", "c"]
    assert boxes(janela)[-3].source == FONTE_MANUAL
    assert janela.projeto.carregar_pagina(0)[-3].char == "a"


def test_corrigir_e_ensinar_grava_o_padrao(app, janela):  # noqa: F811
    _ler_a_mao(app, janela)
    janela.verificador.lexico = lexico.Lexico(palavras={"abc", "cab"})
    janela.verificar_texto()
    janela.verificacao.campo.setText("aca")
    janela.verificacao.pedir_ensinar()
    _esperar(app, janela)
    assert "a" in janela.leitor.padroes_por_caractere()


def test_letras_de_mais_nao_mexem_na_pagina(app, janela):  # noqa: F811
    _ler_a_mao(app, janela)
    janela.verificador.lexico = lexico.Lexico(palavras={"abc", "cab"})
    janela.verificar_texto()
    janela.verificador.corrigir("bcaa")
    assert "Divida ou junte" in janela.statusBar().currentMessage()
    assert [b.char for b in boxes(janela)[-3:]] == ["b", "c", "a"]


def test_adicionar_e_ignorar_todas(app, janela):  # noqa: F811
    _ler_a_mao(app, janela)
    janela.verificador.lexico = lexico.Lexico(palavras={"abc", "cab"})
    janela.verificar_texto()
    janela.verificador.ignorar_todas()
    assert janela.verificador.desconhecidas == []
    janela.verificador.ignoradas = set()
    janela.verificador.recontar(0)
    janela._adicionar_palavra()
    assert janela.verificador.desconhecidas == []
    assert janela.projeto.arquivo_do_lexico.read_text(encoding="utf-8") == "bca\n"


def test_clique_no_glifo_abre_o_treino(app, janela):  # noqa: F811
    _ler_a_mao(app, janela)
    janela.verificador.lexico = lexico.Lexico(palavras={"abc", "cab"})
    janela.verificar_texto()
    palavra = janela.verificador.desconhecidas[0]
    _, x1, x2 = janela.verificacao._glifos[1]
    assert janela.verificacao.glifo_em((x1 + x2) / 2) == palavra.indices[1]
    janela.verificacao._clicar((x1 + x2) / 2, 0)
    assert janela.inspetor.atual() == "glifo"
    assert atual(janela) == palavra.indices[1]


def test_o_clique_no_recorte_da_palavra_abre_o_glifo_no_treino(app, janela):  # noqa: F811
    """O clique de verdade no recorte ampliado (centrado no painel): o botão esquerdo no
    glifo do meio o abre no Glifo; o direito não."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    _ler_a_mao(app, janela)
    janela.resize(1366, 768)
    janela.show()
    janela.verificador.lexico = lexico.Lexico(palavras={"abc", "cab"})
    janela.verificar_texto()
    app.processEvents()
    painel = janela.verificacao
    recorte, palavra = painel.recorte, janela.verificador.desconhecidas[0]
    imagem = recorte.pixmap()
    colunas = [x for x in range(imagem.width()) if painel.glifo_em(x) == palavra.indices[1]]
    assert 0 < colunas[0] and colunas[-1] < imagem.width() - 1      # o do meio, entre dois
    ponto = QPoint(int((recorte.width() - imagem.width()) / 2 + (colunas[0] + colunas[-1]) / 2),
                   recorte.height() // 2)
    QTest.mouseClick(recorte, Qt.MouseButton.RightButton, pos=ponto)
    assert janela.inspetor.atual() == "palavra"
    QTest.mouseClick(recorte, Qt.MouseButton.LeftButton, pos=ponto)
    assert janela.inspetor.atual() == "glifo"
    assert atual(janela) == palavra.indices[1]


def test_o_texto_noutro_idioma_avisa_uma_vez(app, janela, monkeypatch):  # noqa: F811
    """Mirkovic, em inglês num projeto em português: a verificação diz que o dicionário é o
    errado, e onde trocar; só uma vez por página."""
    from abbychess import idioma

    _ler_a_mao(app, janela)
    janela.projeto.dados.idioma = "pt"
    monkeypatch.setattr(idioma, "provavel", lambda texto: "en")
    janela.verificador.lexico = lexico.Lexico(palavras={"abc", "cab"})
    janela.verificar_texto()
    mensagem = janela.statusBar().currentMessage()
    assert "parece em inglês" in mensagem and "português" in mensagem and "Opções" in mensagem
    janela.statusBar().clearMessage()
    janela.verificador.recontar(0)
    assert "parece em" not in janela.statusBar().currentMessage()
    # Trocar o idioma nas opções esquece o léxico (o do idioma novo vem no próximo F7).
    opcoes = janela.pagina.padroes_do_livro
    assert opcoes.definir_idioma("en") and not opcoes.definir_idioma("en")


def test_a_camada_do_pdf_sugere_no_campo(app, janela, monkeypatch):  # noqa: F811
    """A palavra marcada chega com a leitura da camada de texto do PDF no campo, quando o
    léxico a conhece (`camada.opinioes`)."""
    from abbychess import camada

    _ler_a_mao(app, janela)
    ultimos = boxes(janela)[-3:]
    caixa = (min(b.x1 for b in ultimos), min(b.y1 for b in ultimos),
             max(b.x2 for b in ultimos), max(b.y2 for b in ultimos))
    monkeypatch.setattr(camada, "da_pagina", lambda *_a: [camada.PalavraDaCamada(caixa, "cab")])
    janela.verificador.lexico = lexico.Lexico(palavras={"abc", "cab"})
    janela.verificar_texto()
    assert [(d.palavra, d.sugestao) for d in janela.verificador.desconhecidas] == [("bca", "cab")]
    assert janela.verificacao.campo.text() == "cab"
    assert "camada do PDF" in janela.verificacao.lido.text()


def test_o_gemma_relê_a_pagina_e_so_aponta(app, janela, monkeypatch):  # noqa: F811
    """O botão do F7 manda a prosa ao Gemma (de mentira) numa thread dele (G-1): ele sugere na
    palavra marcada e desmente uma aceita, e nenhum glifo muda. O recorte lido fica no projeto
    e não volta ao Ollama, e o modelo é descarregado no fim da página."""
    from abbychess import gemma
    from tests.ajudantes import esperar

    pedidos = []

    class _Falso(gemma.ClienteDoOllama):
        def conferir(self):
            pass

        def ler(self, png, caracteres=400):
            pedidos.append(png)
            return "abc abc cab cab cab"

        def descarregar(self):
            descarregados.append(1)

    descarregados = []
    monkeypatch.setattr(gemma, "ClienteDoOllama", _Falso)
    monkeypatch.setattr(gemma, "ram_livre_mb", lambda: 64_000.0)    # o orçamento não é o teste
    _ler_a_mao(app, janela)
    antes = [b.char for b in boxes(janela)]
    janela.verificador.lexico = lexico.Lexico(palavras={"abc", "cab"})
    janela.verificar_texto()
    assert [d.palavra for d in janela.verificador.desconhecidas] == ["bca"]
    janela.verificacao.botao_gemma.click()
    assert esperar(lambda: janela.verificador.o_gemma.pergunta is None)
    _esperar(app, janela)
    assert descarregados == [1]
    assert [(d.palavra, d.motivo, d.sugestao) for d in janela.verificador.desconhecidas] == [
        ("abc", "gemma", "cab"), ("bca", "fora-do-dicionario", "cab")]
    assert "o Gemma lê" in janela.verificacao.lido.text()
    assert "O Gemma leu a página" in janela.statusBar().currentMessage()
    assert [b.char for b in boxes(janela)] == antes
    assert (janela.projeto.pasta / gemma.ARQUIVO).exists()
    n = len(pedidos)
    janela.verificador.esquecer_projeto()
    janela.verificador.lexico = lexico.Lexico(palavras={"abc", "cab"})
    janela.verificacao.botao_gemma.click()
    assert esperar(lambda: janela.verificador.o_gemma.pergunta is None)
    _esperar(app, janela)
    assert len(pedidos) == n and len(janela.verificador.desconhecidas) == 2
