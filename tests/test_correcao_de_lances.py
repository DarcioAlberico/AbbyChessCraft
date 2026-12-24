"""O lance quebrado que se corrige sozinho (plano dos lances, etapa 5): a regra, a troca letra por
letra, e o livro inteiro num passo só do desfazer."""

from __future__ import annotations

import re
import threading

import pytest

from abbychess import busca_de_lances as bl
from abbychess import correcao_de_lances as cl
from abbychess import edicao as ed
from abbychess import passos_de_lances as pl
from abbychess import servidor_de_leitura as sv
from abbychess import sugestao_de_lances as sg
from abbychess.leitor import FONTE_LANCES
from abbychess.projeto import ProjetoDeLivro
from tests import servidor_falso
from tests.ajudantes import _abrir, _escrever, _pagina_sintetica, esperar

#: Só 2.Nf3 e 2.Ne2 deixam jogar 4.Nxd4, e o ?3 só pode ser Nf3.
LINHA = "1.e4 e5 2.N?3 Nc6 3.d4 exd4 4.Nxd4 Nf6"
#: As brancas tomam em g6 com o peão f ou com o h; o que vem depois não separa.
DOIS = "4k3/8/6p1/5P1P/8/8/8/4K3 w - - 0 1"


def _passo(texto: str, gids=None):
    return pl.da_palavra(0, texto, tuple(gids or range(len(texto))), "en", ())


def _do_texto(texto: str):
    passos = [_passo(t) for t in texto.split()]
    [caso] = sg.casos(passos, bl.Busca().por_passo(passos))
    return caso


def _corrigir(caso, visto, impresso=None, decididos=()):
    """A correção com um glifo por letra; `visto` é {posição no lance: o que a rede vê nela}."""
    impressao = sg.Impressao.dos_passos([_passo(t) for t in (impresso or "Nf3 O-O").split()], "en")
    chars = dict(zip(caso.gids_do_lance, caso.lido))
    vistas = {g: [visto.get(i, {})] for i, g in enumerate(caso.gids_do_lance)}
    return cl.corrigir(caso, cl.candidatos(caso), impressao, chars, vistas, decididos)


# ------------------------------------------------------------ a regra
def test_corrige_quando_a_posicao_a_linha_e_a_imagem_concordam():
    caso = _do_texto(LINHA.replace("N?3", "Nl3"))
    assert cl.candidatos(caso) == ["Nf3"]
    feita = _corrigir(caso, {1: {"l": 0.9, "f": 0.05}})
    assert (feita.san, feita.lido, feita.certo) == ("Nf3", "2.Nl3", "2.Nf3")
    assert [t[1:] for t in feita.trocas] == [("l", "f")]


def test_sem_a_imagem_nao_corrige():
    caso = _do_texto(LINHA.replace("N?3", "Nl3"))
    assert _corrigir(caso, {}) is None
    assert _corrigir(caso, {1: {"l": 1.0, "f": cl.CHANCE / 2}}) is None


def test_o_lance_de_forma_valida_nunca_muda():
    # Ne3 é ilegal ali, e Nf3 seria legal: o livro pode ter erro de impressão (CA-L4.2).
    passo = _passo("2.Ne3")
    assert not passo.quebrado
    fen = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"
    assert cl.candidatos(sg.Caso(passo, fen, ("Nc6",))) == []


def test_sem_lance_seguinte_nao_ha_prova():
    caso = _do_texto(LINHA.replace("N?3", "Nl3"))
    assert cl.candidatos(sg.Caso(caso.passo, caso.fen, ())) == []


def test_o_seguinte_que_nao_se_joga_desmente():
    caso = _do_texto(LINHA.replace("N?3", "Nl3"))
    assert cl.candidatos(sg.Caso(caso.passo, caso.fen, ("Nc6", "Qh8"))) == []


def test_duas_letras_erradas_ficam_para_a_pessoa():
    caso = _do_texto(LINHA.replace("N?3", "Nl3"))
    assert cl.candidatos(sg.Caso(_passo("2.Bl3"), caso.fen, caso.seguintes)) == []


def test_entre_dois_lances_a_imagem_precisa_ter_certeza():
    caso = sg.Caso(_passo("1.Exg6"), DOIS, ("Kf8",))
    assert sorted(cl.candidatos(caso)) == ["fxg6", "hxg6"]
    assert _corrigir(caso, {0: {"E": 0.5, "h": 0.4, "f": 0.001}}) is None
    assert _corrigir(caso, {0: {"h": 0.97, "f": 0.01}}).san == "hxg6"


def test_o_roque_sai_como_o_livro_o_imprime_e_o_traco_fica():
    fen = "r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/2N2N2/PPPP1PPP/R1BQK2R w KQkq - 6 5"
    caso = sg.Caso(_passo("5.o—o"), fen, ("d6",))
    zero = {i: {"o": 0.6, "O": 0.4} for i in (0, 2)}
    vista = {g: [zero.get(i, {})] for i, g in enumerate(caso.gids_do_lance)}
    impressao = sg.Impressao.dos_passos([_passo("0-0") for _ in range(3)], "en")
    feita = cl.corrigir(caso, cl.candidatos(caso), impressao,
                        dict(zip(caso.gids_do_lance, "o—o")), vista)
    assert (feita.san, feita.certo) == ("O-O", "5.0—0") and len(feita.trocas) == 2


def test_o_glifo_colado_troca_inteiro():
    caso = sg.Caso(_passo("1.Exg6", (0, 1, 2, 2, 3, 4)), DOIS, ("Kf8",))
    assert caso.gids_do_lance == (2, 2, 3, 4)
    chars = {2: "Ex", 3: "g", 4: "6"}
    vistas = {2: [{"h": 0.99}, {"x": 0.99}], 3: [{}], 4: [{}]}
    impressao = sg.Impressao.dos_passos([_passo("Nf3")], "en")
    feita = cl.corrigir(caso, cl.candidatos(caso), impressao, chars, vistas)
    assert feita.trocas == ((2, "Ex", "hx"),) and feita.certo == "1.hxg6"
    # Sem a visão de cada letra do glifo, ou com o glifo que não é da página, nada.
    assert cl.corrigir(caso, ["hxg6"], impressao, chars, {**vistas, 2: [{"Ex": 1.0}]}) is None
    assert cl.corrigir(caso, ["hxg6"], impressao, {3: "g", 4: "6"}, vistas) is None


def test_o_glifo_decidido_por_alguem_nao_muda():
    caso = _do_texto(LINHA.replace("N?3", "Nl3"))
    visto, [_, errado, _] = {1: {"f": 0.5}}, caso.gids_do_lance
    assert _corrigir(caso, visto, decididos={errado}) is None
    assert _corrigir(caso, visto, decididos=set(caso.gids_do_lance) - {errado}) is not None


# ------------------------------------------------------------ o livro, na janela
def _a_rede_ve(monkeypatch, visto):
    monkeypatch.setattr(sv, "alternativas_dos_recortes", lambda itens, _leitor: [dict(visto) for _ in itens])


@pytest.fixture
def janela(app, tmp_path):
    projeto = ProjetoDeLivro.criar(tmp_path, "Livro", _pagina_sintetica(tmp_path / "p.png"))
    projeto.dados.letras_das_pecas = "KQRBN"
    j = _abrir(projeto)
    yield j
    j.close()


@pytest.fixture
def livro(app, janela, monkeypatch):
    """A página aberta com um lance quebrado, gravada, e a rede que admite o f."""
    _a_rede_ve(monkeypatch, {"l": 0.9, "f": 0.05})
    _escrever(janela, "1.e4 e5 2.Nl3 Nc6 3.d4 exd4 4.Nxd4 Nf6")
    p = janela.pagina
    p.projeto.salvar_modelo(p.modelo)
    return janela


def _rodar(app, janela):
    """O comando até o fim: a procura, na thread, e a troca, na fila."""
    janela.acao_corrigir_lances.trigger()
    _esperar(app, janela)


def _esperar(app, janela):
    assert esperar(lambda: not janela.correcao._procurando), "a procura não terminou"
    janela.executor.esperar()
    app.processEvents()


def _texto(janela) -> str:
    return "".join(b.entry.char for b in janela.pagina.modelo.boxes)


def _lista(janela):
    lista = janela.resultados.resultados
    return [lista.item(k).text() for k in range(lista.count())]


def test_corrige_mostra_e_um_ctrl_z_desfaz(app, livro):
    antes = list(livro.pagina.modelo.boxes)
    _rodar(app, livro)
    assert "2.Nf3" in _texto(livro)
    [(velho, novo)] = [(a, b) for a, b in zip(antes, livro.pagina.modelo.boxes) if a.entry != b.entry]
    assert (novo.entry.source, novo.revisado, novo.amostra) == (FONTE_LANCES, False, None)
    assert (novo.gid, novo.entry.confidence) == (velho.gid, velho.entry.confidence)
    cabecalho, linha = _lista(livro)
    assert cabecalho.startswith("Lances corrigidos: 1 em 1 página(s)") and "2.Nl3 → 2.Nf3" in linha
    assert "Corrigir 1 lance(s)" in livro.acao_desfazer.text()
    livro.desfazer()
    assert [b.entry for b in livro.pagina.modelo.boxes] == [b.entry for b in antes]


def test_pelo_servidor_da_no_mesmo(app, livro):
    p = livro.pagina
    p.servidor = servidor_falso.ServidorFalso(p.projeto.pasta_de_padroes, p.projeto.dados.limiares)
    _rodar(app, livro)
    assert "2.Nf3" in _texto(livro)
    assert "alternativas_dos_recortes" in [q.operacao for q in p.servidor.pedidos]


@pytest.mark.parametrize("quem", ["revisado", "verificada", "rede"])
def test_nao_mexe_no_que_alguem_viu_nem_no_que_a_rede_nega(app, livro, monkeypatch, quem):
    p = livro.pagina
    if quem == "revisado":
        ed.revisar(p.modelo, p.gids)
    elif quem == "verificada":
        p.modelo.estado = "verificada"
    else:
        _a_rede_ve(monkeypatch, {"l": 1.0})
    antes = list(p.modelo.boxes)
    _rodar(app, livro)
    assert p.modelo.boxes == antes
    assert livro.statusBar().currentMessage().startswith("Nenhum lance quebrado com prova")


def test_so_leitura_nao_corrige(app, livro, monkeypatch):
    monkeypatch.setattr(livro.projeto, "somente_leitura", True)
    antes = _texto(livro)
    _rodar(app, livro)
    assert _texto(livro) == antes and "só para leitura" in livro.statusBar().currentMessage()


def test_a_pagina_que_mudou_no_caminho_fica_de_fora(app, livro):
    correcoes, falhas = [], []
    livro.eventos.ligar("lances_corrigidos", lambda c, f: (correcoes.append(c), falhas.append(f)))
    aplicar = livro.correcao._aplicar

    def com_uma_edicao_antes(previas, achadas):
        [caso] = achadas
        ed.trocar_varios(livro.pagina.modelo, [(caso.trocas[0][0], "l", "t")], "manual")
        aplicar(previas, achadas)

    livro.correcao._aplicar = com_uma_edicao_antes
    _rodar(app, livro)
    assert "2.Nt3" in _texto(livro)
    assert correcoes == [[]] and "mudaram" in falhas[0][0]


def test_sem_a_imagem_da_pagina_nada_muda(app, livro, monkeypatch, caplog):
    def falha(_indice):
        raise OSError("sem o arquivo")

    monkeypatch.setattr(livro.pagina.fonte, "pagina", falha)
    antes = _texto(livro)
    _rodar(app, livro)
    assert _texto(livro) == antes
    assert "sem a imagem da página 1" in caplog.text


def test_a_troca_e_toda_ou_nenhuma(livro):
    m = livro.pagina.modelo
    a, b = (q.gid for q in m.boxes[:2])
    antes = list(m.boxes)
    with pytest.raises(ValueError, match="já não é"):
        ed.trocar_varios(m, [(a, m.boxes[0].entry.char, "z"), (b, "§", "z")], FONTE_LANCES)
    assert list(m.boxes) == antes


def test_as_paginas_se_leem_uma_vez_cada(app, livro, monkeypatch):
    """As vizinhas dão a posição: cada página é montada uma vez, e não uma por vizinha."""
    from abbychess import percurso_do_livro as cd

    vistas = []
    de_verdade = cd.passos_do_modelo
    monkeypatch.setattr(cd, "passos_do_modelo",
                        lambda i, *resto: (vistas.append(i), de_verdade(i, *resto))[1])
    _rodar(app, livro)
    assert vistas == [0]


def test_com_a_procura_rodando_a_edicao_nao_espera_e_o_comando_nao_repete(app, livro, monkeypatch):
    solta, chamadas = threading.Event(), []

    def devagar(itens, _leitor):
        chamadas.append(len(itens))
        solta.wait(20)
        return [{"f": 0.5} for _ in itens]

    monkeypatch.setattr(sv, "alternativas_dos_recortes", devagar)
    livro.acao_corrigir_lances.trigger()
    assert not livro.executor.ocupado
    livro.acao_corrigir_lances.trigger()
    assert "já estão sendo procurados" in livro.statusBar().currentMessage()
    solta.set()
    _esperar(app, livro)
    assert "2.Nf3" in _texto(livro) and len(chamadas) == 1


def test_o_projeto_trocado_no_caminho_nao_recebe_nada(app, livro):
    antes = _texto(livro)
    livro.correcao._procurando = True
    livro.correcao._chegou(livro.pagina.geracao - 1, ({}, ["de outro"]), "", None)
    assert _texto(livro) == antes and not livro.correcao._procurando


@pytest.mark.erro_esperado
def test_a_falha_da_rede_vira_aviso(app, livro, monkeypatch):
    def cai(_itens, _leitor):
        raise RuntimeError("a rede caiu")

    falhas = []
    monkeypatch.setattr(livro.eventos, "emitir", _com_a_falha(livro.eventos.emitir, falhas))
    monkeypatch.setattr(sv, "alternativas_dos_recortes", cai)
    antes = _texto(livro)
    _rodar(app, livro)
    assert falhas == [("Corrigir os lances", "a rede caiu")] and _texto(livro) == antes


def _com_a_falha(emitir, falhas):
    """O `emitir` que guarda a falha em vez de abrir o diálogo."""
    def novo(evento, *resto):
        if evento == "falha":
            falhas.append(resto)
        else:
            emitir(evento, *resto)
    return novo


def test_a_fonte_propria_tem_nome_e_grupo_na_busca():
    from abbychess import busca as bs
    from abbychess.app.busca_na_janela import NOMES_DAS_FONTES
    from abbychess.app.painel_treino import NOMES_DAS_FONTES as NO_TREINO

    assert bs.grupo_da_fonte(FONTE_LANCES) == bs.LANCES
    assert re.search("lances", NO_TREINO[FONTE_LANCES]) and NOMES_DAS_FONTES[bs.LANCES] == "Lances"
