"""O diagrama contra os lances do texto: a peça lida errada, a orientação e o lado (plano dos lances,
etapa 4; X-2)."""

from __future__ import annotations

import logging

import pytest

from abbychess import busca_de_lances as bl
from abbychess import diagrama_pelos_lances as dp
from abbychess import diagramas as dg
from abbychess import juizos_na_pagina as jp
from abbychess import lances as lc
from abbychess import passos_de_lances as pl
from abbychess import servidor_de_leitura as sv
from abbychess.projeto import ProjetoDeLivro
from tests import servidor_falso
from tests.ajudantes import _abrir, _escrever, _lido, _pagina_sintetica

#: Depois de 1.e4 e5 2.Nf3 Nc6: a certa, e a com o cavalo de c6 lido como bispo.
CERTA = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R"
ERRADA = CERTA.replace("/2n5/", "/2b5/")
C6 = 18
LINHA = "1.e4 e5 2.Nf3 Nc6"


def _posicoes(texto: str, k: int | None = None, fen: str = "") -> dp.Posicoes:
    """As posições de perto do diagrama que vem depois da palavra `k` (depois de todas, sem ela)."""
    passos = [pl.da_palavra(0, t, (), "en", ()) for t in texto.split()]
    k = len(passos) if k is None else k
    passos.insert(k, pl.Passo(pl.DIAGRAMA, 0, fen=fen))
    return dp.Posicoes(passos, bl.Busca().por_passo(passos), k)


def _vista(fen: str, **outras):
    """O que a rede vê: a peça lida em cada casa e, em `outras` (`c6="n"`), um pouco de outra."""
    vista = [{c: 0.99} for c in dp.em_casas(fen)]
    for casa, peca in outras.items():
        vista["abcdefgh".index(casa[0]) + 8 * (8 - int(casa[1]))][peca] = 0.01
    return vista


def _linha(texto: str):
    return lc.primeira_linha(texto, "en")


# ------------------------------------------------------------ a regra
def test_a_posicao_dos_lances_confirma_e_diz_o_lado():
    juizo = dp.julgar(CERTA, _posicoes(LINHA), ())
    assert juizo == dp.Juizo(True, de=dp.ANTES, trecho="depois de Nc6", lado="w")


def test_a_peca_trocada_precisa_da_rede():
    posicoes = _posicoes(LINHA)
    assert dp.julgar(ERRADA, posicoes, ()) == dp.Juizo()
    assert dp.julgar(ERRADA, posicoes, (), _vista(ERRADA, d6="n")) == dp.Juizo()
    juizo = dp.julgar(ERRADA, posicoes, (), _vista(ERRADA, c6="n"))
    assert juizo.trocas == (dp.Troca(C6, "b", "n"),) and juizo.trocas[0].nome == "c6"
    assert juizo.conserta and not juizo.confirmado and juizo.lado == "w"


def test_o_que_a_rede_da_por_impossivel_nao_e_conserto():
    vista = _vista(ERRADA)
    vista[C6]["n"] = dp.CHANCE / 2
    assert not dp.julgar(ERRADA, _posicoes(LINHA), (), vista).conserta


def test_os_lances_depois_do_diagrama_tambem_dao_a_posicao():
    # O diagrama vem antes dos lances que chegam a ele, e o texto recomeça a partida.
    juizo = dp.julgar(ERRADA, _posicoes(LINHA, 0), (), _vista(ERRADA, c6="n"))
    assert juizo.de == dp.DEPOIS and juizo.trocas[0].dita == "n"


def test_a_posicao_a_um_lance_nao_lido():
    juizo = dp.julgar(ERRADA, _posicoes("1.e4 e5 2.Nf3"), (), _vista(ERRADA, c6="n"))
    assert juizo.trecho == "um lance depois de 2.Nf3" and juizo.lado == "w"


def test_a_posicao_dos_lances_de_depois_nao_confirma_o_proprio_diagrama():
    # A busca abriu a linha do diagrama: que ela chegue a ele não prova nada.
    assert not dp.julgar(CERTA, _posicoes("3.Bb5 a6 4.Ba4", 0, CERTA), ()).confirmado


def test_a_linha_que_so_se_joga_no_conserto():
    # Sem os lances de antes: 3.Bxc6 captura a peça, mas só o cavalo de c6 pula para d4.
    vista, vazias = _vista(ERRADA, c6="n"), _posicoes("prosa")
    juizo = dp.julgar(ERRADA, vazias, _linha("3.d4 Nxd4 4.Nxd4"), vista)
    assert (juizo.de, juizo.lances, juizo.lado) == (dp.LINHA, 3, "w") and juizo.trocas[0].dita == "n"
    assert not dp.julgar(ERRADA, vazias, _linha("3.d4"), vista).conserta          # joga-se nas duas
    assert not dp.julgar(ERRADA, vazias, _linha("3.d4 Nxd4 4.Qa8"), vista).conserta


def test_dois_consertos_que_servem_a_linha_nao_dizem_qual():
    # A torre ou a dama em d1: 1.Kf1 não distingue.
    lida, linha = "4k3/8/8/8/8/8/8/3kK3", _linha("1.Kf1 Ke7")
    vista = _vista(lida, d1="R")
    assert dp.julgar(lida, _posicoes("prosa"), linha, vista).trocas == (dp.Troca(59, "k", "R"),)
    vista[59]["Q"] = 0.01
    assert not dp.julgar(lida, _posicoes("prosa"), linha, vista).conserta


def test_o_tabuleiro_girado():
    virada = dp.em_fen(dp.em_casas(CERTA)[::-1])
    juizo = dp.julgar(virada, _posicoes(LINHA), ())
    assert juizo.girado and juizo.lado == "w" and not juizo.trocas
    linha = _linha("3.Bb5 a6 4.Ba4")
    assert dp.julgar(virada, _posicoes("prosa"), linha).girado
    assert not dp.julgar(virada, _posicoes("prosa"), linha, orientacao_confirmada=True).conserta


def test_o_conferido_so_se_confirma():
    vista = _vista(ERRADA, c6="n")
    assert dp.julgar(ERRADA, _posicoes(LINHA), (), vista, conferido=True) == dp.Juizo()
    assert dp.julgar(CERTA, _posicoes(LINHA), (), conferido=True).confirmado


def test_os_consertos_tem_um_rei_de_cada_cor_e_vem_dos_mais_provaveis():
    lida = "4k3/8/8/8/8/8/8/3QK3"
    vista = _vista(lida, d1="R", e1="N", a1="B")
    vista[59]["B"], vista[56]["B"] = 0.2, 0.005
    trocas = [t for _, t in dp.consertos(dp.em_casas(lida), vista)]
    assert [t[0].dita for t in trocas if len(t) == 1] == ["B", "R", "B"]
    assert all(x.nome != "e1" for t in trocas for x in t) and max(map(len, trocas)) == 2


# ------------------------------------------------------------ a oferta
TROCA = dp.Juizo(trocas=(dp.Troca(C6, "b", "n"),), de=dp.ANTES, trecho="depois de Nc6", lado="w")


def test_a_oferta_segue_o_que_esta_no_editor():
    primeira = dp.oferta(TROCA, ERRADA, ERRADA)
    assert primeira.rotulo == "Pôr ♞ em c6" and primeira.trocas == TROCA.trocas
    assert "em c6, ♞ e não ♝" in primeira.texto and not primeira.confirma
    aceita = dp.oferta(TROCA, ERRADA, CERTA)
    assert aceita.confirma and (aceita.lado, aceita.rotulo) == ("w", "Jogam as brancas")
    assert dp.oferta(TROCA, ERRADA, "4k3/8/8/8/8/8/8/4K3") is None       # a pessoa pôs outra coisa
    assert dp.oferta(dp.Juizo(), ERRADA, ERRADA) is None


@pytest.mark.parametrize("lado, origem, oferece", [
    ("", "convencao", True), ("b", "lances", True), ("w", "lances", False),
    ("b", "legenda", False), ("b", "usuario", False)])
def test_o_lado_impresso_ou_dito_nao_e_contestado(lado, origem, oferece):
    oferta = dp.oferta(dp.julgar(CERTA, _posicoes(LINHA), ()), CERTA, CERTA, lado, origem)
    assert oferta.confirma and bool(oferta.rotulo) == oferece


def test_a_oferta_de_varias_casas_da_vazia_e_da_linha():
    duas = dp.Juizo(trocas=(dp.Troca(0, "r", "."), dp.Troca(1, "n", "b")), de=dp.LINHA,
                    trecho="1.e4", lances=4)
    oferta = dp.oferta(duas, CERTA, CERTA)
    assert oferta.rotulo == "Trocar as 2 casas" and "em a8, casa vazia e não ♜" in oferta.texto
    assert "os 4 lances do texto a partir de 1.e4 são legais" in oferta.texto
    so_uma = dp.oferta(dp.Juizo(trocas=duas.trocas[:1], de=dp.ANTES), CERTA, CERTA)
    assert so_uma.rotulo == "Esvaziar a8"


# ------------------------------------------------------------ a rede dos diagramas
def test_o_que_a_rede_ve_e_o_tabuleiro(monkeypatch):
    from core import diagrama

    vistas = {(0, 0): (("r", 0.9), ("", 0.1))}
    monkeypatch.setattr(diagrama, "pontuacoes_de_casas", lambda *_a, **_k: vistas)
    vista = dg.o_que_a_rede_ve(_branca(), (0, 0, 8, 8))
    assert len(vista) == 64 and vista[0] == {"r": 0.9, ".": 0.1} and vista[1] == {}

    def ausente(*_a, **_k):
        raise diagrama.ModeloAusente("sem modelo")

    monkeypatch.setattr(diagrama, "pontuacoes_de_casas", ausente)
    assert dg.o_que_a_rede_ve(_branca(), (0, 0, 8, 8)) == []


def test_a_rede_de_verdade_ve_a_posicao_desenhada():
    import io

    from PIL import Image
    from core import render_diagrama

    png, _, _ = render_diagrama.desenhar(CERTA, lado_px=480, moldura="simples")
    imagem = Image.open(io.BytesIO(png)).convert("L")
    vista = dg.o_que_a_rede_ve(imagem, (0, 0, *imagem.size))
    if not vista:
        pytest.skip("o modelo dos diagramas não está nesta máquina")
    assert [len(v) for v in vista] == [13] * 64
    assert sum(max(v, key=v.get) == c for v, c in zip(vista, dp.em_casas(CERTA))) >= 60


def _branca():
    from PIL import Image

    return Image.new("L", (8, 8), 255)


def test_so_a_leitura_que_hesitou_pergunta_a_rede():
    firme = _lido(CERTA)
    for c in firme.casas:
        c.confianca, c.confianca_ocupacao = 1.0 if c.simbolo else 0.0, 1.0
    assert not dp.ha_duvida(firme)
    firme.casas[C6].confianca = 0.99
    assert dp.ha_duvida(firme)
    firme.casas[C6].corrigida = True
    assert not dp.ha_duvida(firme)


# ------------------------------------------------------------ o editor na janela
CAIXA = (20, 90, 220, 290)


@pytest.fixture
def janela(app, tmp_path, monkeypatch):
    monkeypatch.setattr(sv, "alternativas_das_casas",
                        lambda _imagem, caixas: [_vista(ERRADA, c6="n") for _ in caixas])
    projeto = ProjetoDeLivro.criar(tmp_path, "Livro", _pagina_sintetica(tmp_path / "p.png"))
    projeto.dados.letras_das_pecas = "KQRBN"
    j = _abrir(projeto)
    yield j
    j.close()


def _conferir(app, j, diagrama, texto=LINHA):
    pagina = _escrever(j, texto)
    pagina.tabuleiros, pagina.diagramas = [CAIXA], dg.com_ids([diagrama])
    j.pagina.ir_para(0)
    j.conferencia.conferir(0)
    _esperar(app, j)
    return j.editor_diagrama


def _esperar(app, j):
    from PySide6.QtTest import QTest

    for _ in range(500):
        app.processEvents()
        if not j.conferencia.juizos.calculando:
            return
        QTest.qWait(10)
    pytest.fail("o juízo não chegou")


def _pecas(editor) -> str:
    return editor.tabuleiro().fen().split()[0]


def test_a_peca_dos_lances_entra_no_editor_e_so_o_conferido_grava(app, janela):
    editor = _conferir(app, janela, _lido(ERRADA, caixa=CAIXA))
    quadro = editor.pelos_lances
    assert quadro.isVisible() and quadro.botao.text() == "Pôr ♞ em c6"
    assert _pecas(editor) == ERRADA                         # nada muda sozinho
    janela.acao_aceitar_dos_lances.trigger()
    assert _pecas(editor) == CERTA and editor.tabuleiro().corrigidas == 1
    assert janela.pagina.diagramas[0].fen.split()[0] == ERRADA
    assert quadro.botao.text() == "Jogam as brancas"
    quadro.botao.click()
    assert editor.tabuleiro().lado_origem == "usuario" and not quadro.botao.isVisible()
    assert quadro.rotulo.text().startswith("Confirmado pelos lances: as 64 casas")
    editor.confirmar()
    [gravado] = janela.pagina.diagramas
    assert gravado.conferido and gravado.fen.split()[:2] == [CERTA, "w"]


def test_desfazer_no_editor_devolve_a_oferta(app, janela):
    editor = _conferir(app, janela, _lido(ERRADA, caixa=CAIXA))
    editor.pelos_lances.aceitar()
    editor.desfazer()
    assert _pecas(editor) == ERRADA and editor.pelos_lances.botao.text() == "Pôr ♞ em c6"
    editor.refazer()
    assert _pecas(editor) == CERTA


def test_o_tabuleiro_girado_vira_na_pagina_num_passo_do_desfazer(app, janela):
    virada = dp.em_fen(dp.em_casas(CERTA)[::-1])
    editor = _conferir(app, janela, _lido(virada, caixa=CAIXA))
    assert editor.pelos_lances.botao.text() == "Girar o tabuleiro"
    editor.pelos_lances.aceitar()
    _esperar(app, janela)
    [d] = janela.pagina.diagramas
    assert (d.fen.split()[0], d.orientacao, d.orientacao_confirmada) == (CERTA, "preta", True)
    assert not d.conferido and _pecas(editor) == CERTA and editor.posicao.orientacao == "preta"
    assert editor.pelos_lances.oferta.confirma
    janela.pagina.desfazedor.desfazer()
    [d] = janela.pagina.diagramas
    assert (d.fen.split()[0], d.orientacao) == (virada, "branca")


def test_a_linha_ilegal_num_diagrama_confirmado_nao_acusa_a_posicao(app, janela):
    editor = _conferir(app, janela, _lido(CERTA, caixa=CAIXA))
    assert editor.pelos_lances.oferta.confirma
    assert "Orientação não confirmada" not in editor.avisos.text()
    ilegal = lc.validar(CERTA, _linha("3.Qh8"))
    from abbychess.app import editor_diagrama as modulo

    assert "A posição está certa" in modulo._avisos_dos_lances(ilegal, True)[0]
    assert "A posição está certa" not in modulo._avisos_dos_lances(ilegal, False)[0]


def test_sem_lances_por_perto_nao_ha_quadro(app, janela):
    editor = _conferir(app, janela, _lido(ERRADA, caixa=CAIXA), "prosa sem lance")
    assert editor.pelos_lances.isHidden()
    editor.pelos_lances.aceitar()                           # a tecla sem oferta não faz nada
    assert _pecas(editor) == ERRADA
    editor.fechar()
    assert editor.pelos_lances.oferta is None


def test_o_projeto_so_leitura_nao_gira(app, janela):
    _conferir(app, janela, _lido(CERTA, caixa=CAIXA))
    janela.pagina.projeto.somente_leitura = True
    assert not janela.conferencia.girar(CAIXA) and not janela.conferencia.girar((0, 0, 1, 1))
    janela.pagina.projeto.somente_leitura = False


@pytest.mark.parametrize("cai", [False, True])
def test_com_o_servidor_a_rede_e_perguntada_la(app, janela, tmp_path, monkeypatch, cai):
    servidor = servidor_falso.ServidorFalso(tmp_path / "padroes", janela.projeto.dados.limiares)
    if cai:
        monkeypatch.setattr(sv, "alternativas_das_casas", None)     # a resposta é a falha
    na_interface = servidor_falso.ligar(janela.pagina, servidor)
    pagina = _escrever(janela, LINHA)
    pagina.tabuleiros, pagina.diagramas = [CAIXA], dg.com_ids([_lido(ERRADA, caixa=CAIXA)])
    janela.pagina.ir_para(0)
    janela.conferencia.conferir(0)
    for _ in range(2):                                      # a resposta da rede e a conta
        servidor_falso.entregar(na_interface, esperar_por=1)
    assert "alternativas_das_casas" in [p.operacao for p in servidor.pedidos]
    quadro = janela.editor_diagrama.pelos_lances
    assert quadro.isHidden() if cai else quadro.botao.text() == "Pôr ♞ em c6"
    servidor.fechar()


@pytest.mark.erro_esperado
def test_a_conta_que_falha_fica_no_log_e_o_editor_segue(app, janela, monkeypatch, caplog):
    def falha(*_a):
        raise RuntimeError("quebrou")

    monkeypatch.setattr(jp, "calcular", falha)
    with caplog.at_level(logging.ERROR):
        editor = _conferir(app, janela, _lido(ERRADA, caixa=CAIXA))
    assert "quebrou" in caplog.text and editor.pelos_lances.isHidden() and _pecas(editor) == ERRADA


def test_o_que_a_rede_ve_vira_com_o_diagrama_e_poupa_a_casa_corrigida():
    d = _lido(CERTA, caixa=CAIXA).girado()
    d.casas[1].corrigida = True
    vista = jp._da_posicao(d, [{str(k): 1.0} for k in range(64)])
    assert vista[0] == {"63": 1.0} and vista[1] == {} and vista[63] == {"0": 1.0}
