"""G-6 do `plans/plano-gemma.html`: perguntar ao Gemma só pelo trecho selecionado.

Os mesmos recortes, o mesmo alinhamento e as mesmas regras da página inteira, só que menos
recortes: os que tocam a seleção. Sempre com a imagem."""

from __future__ import annotations

import base64
import io
import json

from core import lexico

from abbychess import gemma

from tests.ajudantes_do_gemma import Falso, linha, livro, verificador


def _com_o_falso(monkeypatch, falso):
    monkeypatch.setattr(gemma, "ClienteDoOllama", lambda *a, **k: falso)
    monkeypatch.setattr(gemma, "ram_livre_mb", lambda: 64_000.0)    # o orçamento não é o teste


def _pagina(p, boxes, altura=500):
    import numpy as np

    imagem = np.full((altura, 600), 255, np.uint8)
    for b in boxes:                              # a tinta de cada glifo: recortes diferentes
        imagem[b.y1 + 5:b.y2 - 5, b.x1 + 3:b.x2 - 3] = 0
    p.matriz, p.boxes = imagem, boxes
    p.gids = [1000 + k for k in range(len(boxes))]
    p.paginas[0] = (imagem, boxes)


def _tres_recortes(tmp_path):
    """Três linhas longe uma da outra ("kingdom" em cada): três recortes de uma linha."""
    p = livro(tmp_path, 1, linhas=3)
    return p, [set(p.gids[7 * n:7 * n + 7]) for n in range(3)]


# ----------------------------------------------------------------------
# Os recortes da seleção
# ----------------------------------------------------------------------

def test_os_recortes_da_selecao_sao_os_da_pagina_que_a_tocam(tmp_path):
    p, linhas = _tres_recortes(tmp_path)
    todos = gemma.recortes(p.boxes)
    assert len(todos) == 3
    so_o_do_meio = gemma.recortes(p.boxes, selecao=linhas[1], gids=p.gids)
    assert so_o_do_meio == [todos[1]]             # o mesmo recorte: a mesma chave no gemma.json
    dois = gemma.recortes(p.boxes, selecao={min(linhas[0]), max(linhas[2])}, gids=p.gids)
    assert dois == [todos[0], todos[2]]
    assert gemma.recortes(p.boxes, selecao=set(), gids=p.gids) == []


# ----------------------------------------------------------------------
# CA-G6.1: só os recortes que tocam a seleção vão ao Ollama
# ----------------------------------------------------------------------

def test_so_os_recortes_da_selecao_vao_ao_ollama(tmp_path, monkeypatch):
    p, linhas = _tres_recortes(tmp_path)
    v, falso = verificador(p, Falso(leitura="kingdom"))
    _com_o_falso(monkeypatch, falso)
    v.lexico = lexico.Lexico(palavras={"kingdom"})
    v.perguntar_ao_gemma(selecao=linhas[1])
    assert falso.pedidos.count("ler") == 1
    assert "seleção" in p.avisos[-1]
    v.perguntar_ao_gemma()                       # a página: o do meio já está guardado
    assert falso.pedidos.count("ler") == 3


def test_so_as_palavras_da_selecao_recebem_opiniao(tmp_path, monkeypatch):
    """A seleção de uma palavra leva o recorte inteiro (as vizinhas dão contexto ao
    codificador), mas só ela recebe a opinião."""
    p = livro(tmp_path, 1)
    boxes = linha("the king", 40, 50) + linha("the queen", 40, 80)
    _pagina(p, boxes)
    v, falso = verificador(p, Falso(leitura="the kinx the queex"))
    _com_o_falso(monkeypatch, falso)
    v.lexico = lexico.Lexico(palavras={"the", "king", "queen", "kinx", "queex"})
    king = set(p.gids[3:7])
    v.perguntar_ao_gemma(selecao=king)
    assert falso.pedidos.count("ler") == 1
    palavras = v.o_gemma.do_gemma[0]
    assert [w.texto for w in palavras] == ["kinx"]
    assert [d.palavra for d in v.desconhecidas] == ["king"]


def test_a_selecao_soma_a_opiniao_que_a_pagina_ja_tinha(tmp_path, monkeypatch):
    p, linhas = _tres_recortes(tmp_path)
    v, falso = verificador(p, Falso(leitura="kingdon"))
    _com_o_falso(monkeypatch, falso)
    v.lexico = lexico.Lexico(palavras={"kingdom", "kingdon"})
    v.perguntar_ao_gemma(selecao=linhas[0])
    v.perguntar_ao_gemma(selecao=linhas[2])
    assert len(v.o_gemma.do_gemma[0]) == 2
    assert len([d for d in v.desconhecidas if d.motivo == gemma.MOTIVO]) == 2


# ----------------------------------------------------------------------
# CA-G6.2: a seleção só de lances
# ----------------------------------------------------------------------

def test_a_selecao_so_de_lances_nao_pergunta_e_diz_por_que(tmp_path, monkeypatch):
    p = livro(tmp_path, 1)
    lances = linha("1.e4 e5 2.Nf3", 40, 50)
    prosa = linha("the king", 40, 300)
    _pagina(p, lances + prosa)
    v, falso = verificador(p, Falso(leitura="the king"))
    _com_o_falso(monkeypatch, falso)
    v.lexico = lexico.Lexico(palavras={"the", "king"})
    v.perguntar_ao_gemma(selecao=set(p.gids[:len(lances)]))
    assert falso.pedidos == []
    assert "lance" in p.avisos[-1]


def test_sem_selecao_nao_pergunta_e_diz_o_que_fazer(tmp_path, monkeypatch):
    p, _ = _tres_recortes(tmp_path)
    v, falso = verificador(p, Falso())
    _com_o_falso(monkeypatch, falso)
    v.lexico = lexico.Lexico(palavras={"kingdom"})
    v.perguntar_ao_gemma(selecao=set())
    assert falso.pedidos == []
    assert "Selecione" in p.avisos[-1]


# ----------------------------------------------------------------------
# CA-G6.3: todo pedido leva a imagem
# ----------------------------------------------------------------------

class _Resposta(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def test_todo_pedido_da_selecao_leva_a_imagem(tmp_path, monkeypatch):
    p, linhas = _tres_recortes(tmp_path)
    corpos = []

    def urlopen(pedido, timeout=None):
        corpo = json.loads(pedido.data.decode("utf-8")) if pedido.data else None
        corpos.append((pedido.full_url, corpo))
        if pedido.full_url.endswith("/api/tags"):
            resposta = {"models": [{"name": gemma.MODELO, "digest": "sha256:a"}]}
        else:
            resposta = {"response": "kingdom"}
        return _Resposta(json.dumps(resposta).encode("utf-8"))

    monkeypatch.setattr(gemma.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(gemma, "ram_livre_mb", lambda: 64_000.0)
    v, _ = verificador(p)
    v.lexico = lexico.Lexico(palavras={"kingdom"})
    v.perguntar_ao_gemma(selecao=linhas[0] | linhas[2])
    leituras = [c for _, c in corpos if c and "prompt" in c]
    assert len(leituras) == 2
    for corpo in leituras:
        assert len(corpo["images"]) == 1
        assert base64.b64decode(corpo["images"][0]).startswith(b"\x89PNG")


# ----------------------------------------------------------------------
# As ações: o menu de contexto do Documento e o da Imagem
# ----------------------------------------------------------------------

def test_o_documento_pergunta_pela_selecao_dele(app, tmp_path, monkeypatch):
    from tests.ajudantes import _ler_a_mao

    from abbychess import pagina as pg
    from abbychess.app.janela import JanelaPrincipal
    from abbychess.leitor import LeitorDoLivro
    from abbychess.projeto import ProjetoDeLivro
    from tests.ajudantes import _pagina_sintetica

    projeto = ProjetoDeLivro.criar(tmp_path / "livros", "Teste",
                                   _pagina_sintetica(tmp_path / "pagina.png"))
    j = JanelaPrincipal()
    try:
        j.usar(projeto, pg.FonteDePaginas(projeto.fonte),
               LeitorDoLivro(projeto.pasta_de_padroes, limiares=projeto.dados.limiares))
        _ler_a_mao(app, j)
        j.pintar_texto()
        pedidas = []
        monkeypatch.setattr(j.verificador, "perguntar_ao_gemma",
                            lambda selecao=None: pedidas.append(selecao))
        gids = j.pagina.gids
        cursor = j.texto.textCursor()
        cursor.setPosition(j.texto.posicao_do_gid(gids[9]))
        cursor.setPosition(j.texto.posicao_do_gid(gids[14]) + 1, cursor.MoveMode.KeepAnchor)
        j.texto.setTextCursor(cursor)
        menu = j.texto.menu_de_contexto()
        assert j.acao_gemma_no_documento in menu.actions()
        j.acao_gemma_no_documento.trigger()
        assert pedidas == [set(gids[9:15])]
        # A Imagem: o menu do glifo pergunta pela seleção do modo de treino.
        assert j.acao_gemma_na_imagem in j.visor.menu_do_box(0, 0).actions()
        j.pagina.escolher(gids[0])
        j.pagina.selecao = {gids[1], gids[2]}
        j.acao_gemma_na_imagem.trigger()
        assert pedidas[-1] == set(gids[:3])
    finally:
        j.close()


# ----------------------------------------------------------------------
# O modelo fica 2 minutos na memória depois da seleção (decisão do usuário, 12/12)
# ----------------------------------------------------------------------

def _com_relogio(v, agora=1000.0):
    relogio = [agora]
    v.o_gemma.relogio = lambda: relogio[0]
    return relogio


def test_a_selecao_deixa_o_modelo_e_a_seguinte_nao_confere_a_ram(tmp_path, monkeypatch):
    """O modelo carregado ocupa a RAM: a segunda pergunta, dentro da janela, não confere o
    orçamento (senão ela se recusaria pela RAM que o próprio modelo ocupa)."""
    p, linhas = _tres_recortes(tmp_path)
    v, falso = verificador(p, Falso(leitura="kingdom"))
    ram = [64_000.0]
    monkeypatch.setattr(gemma, "ClienteDoOllama", lambda *a, **k: falso)
    monkeypatch.setattr(gemma, "ram_livre_mb", lambda: ram[0])
    relogio = _com_relogio(v)
    v.lexico = lexico.Lexico(palavras={"kingdom"})
    v.perguntar_ao_gemma(selecao=linhas[0])
    assert falso.pedidos == ["conferir", "ler"]          # sem descarregar
    assert v.o_gemma.modelo_na_memoria()
    ram[0] = 2_000.0                                     # o modelo ocupa a RAM agora
    relogio[0] += 60
    v.perguntar_ao_gemma(selecao=linhas[1])
    assert falso.pedidos == ["conferir", "ler", "conferir", "ler"]
    assert "seleção" in p.avisos[-1] and "RAM" not in p.avisos[-1]


def test_depois_da_janela_o_orcamento_volta(tmp_path, monkeypatch):
    p, linhas = _tres_recortes(tmp_path)
    v, falso = verificador(p, Falso(leitura="kingdom"))
    ram = [64_000.0]
    monkeypatch.setattr(gemma, "ClienteDoOllama", lambda *a, **k: falso)
    monkeypatch.setattr(gemma, "ram_livre_mb", lambda: ram[0])
    relogio = _com_relogio(v)
    v.lexico = lexico.Lexico(palavras={"kingdom"})
    v.perguntar_ao_gemma(selecao=linhas[0])
    relogio[0] += gemma.MANTER_S                  # o Ollama já o tirou
    assert not v.o_gemma.modelo_na_memoria()
    ram[0] = 2_000.0
    v.perguntar_ao_gemma(selecao=linhas[1])
    assert falso.pedidos.count("ler") == 1 and "RAM" in p.avisos[-1]


def test_a_pagina_inteira_aproveita_o_modelo_e_o_tira_no_fim(tmp_path, monkeypatch):
    p, linhas = _tres_recortes(tmp_path)
    v, falso = verificador(p, Falso(leitura="kingdom"))
    ram = [64_000.0]
    monkeypatch.setattr(gemma, "ClienteDoOllama", lambda *a, **k: falso)
    monkeypatch.setattr(gemma, "ram_livre_mb", lambda: ram[0])
    _com_relogio(v)
    v.lexico = lexico.Lexico(palavras={"kingdom"})
    v.perguntar_ao_gemma(selecao=linhas[0])
    ram[0] = 2_000.0
    v.perguntar_ao_gemma()
    assert falso.pedidos[-1] == "descarregar" and falso.pedidos.count("ler") == 3
    assert not v.o_gemma.modelo_na_memoria()


def test_trocar_de_projeto_tira_o_modelo_da_selecao(tmp_path, monkeypatch):
    p, linhas = _tres_recortes(tmp_path)
    v, falso = verificador(p, Falso(leitura="kingdom"))
    _com_o_falso(monkeypatch, falso)
    _com_relogio(v)
    v.lexico = lexico.Lexico(palavras={"kingdom"})
    v.perguntar_ao_gemma(selecao=linhas[0])
    v.esquecer_projeto()
    assert falso.pedidos[-1] == "descarregar" and not v.o_gemma.modelo_na_memoria()


def test_a_fila_aproveita_o_modelo_que_a_selecao_deixou(tmp_path, monkeypatch):
    """A fila começa logo depois da seleção: o modelo já está na memória, e a RAM que ele
    ocupa não a recusa; ele passa a ser da fila, que o tira no fim dela."""
    p = livro(tmp_path, 2, linhas=3)
    ram = [64_000.0]
    v, falso = verificador(p, Falso(leitura="kingdom"), ram=lambda: ram[0])
    monkeypatch.setattr(gemma, "ClienteDoOllama", lambda *a, **k: falso)
    monkeypatch.setattr(gemma, "ram_livre_mb", lambda: ram[0])
    _com_relogio(v)
    v.lexico = lexico.Lexico(palavras={"kingdom"})
    p.lote_rodando = True
    p.eventos.emitir("pagina_do_lote", 1)
    v.perguntar_ao_gemma(selecao=set(p.gids[:7]))
    ram[0] = 2_000.0
    p.lote_rodando = False
    p.eventos.emitir("lote_mudou")
    assert falso.pedidos.count("ler") == 1 + 3 and falso.pedidos[-1] == "descarregar"
    assert not v.o_gemma.modelo_na_memoria()
