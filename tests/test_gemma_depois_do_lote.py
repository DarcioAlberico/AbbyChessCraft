"""O Gemma depois do lote (G-2 do `plans/plano-gemma.html`): a opção desligada não pede nada
(CA-G2.1), a fila anda só com o lote parado e com a página aberta na frente, a pausa por um
F5 ou um lote (CA-G2.2), o modelo que sai a cada 5 páginas (G2-f4), a opinião que some só dos
glifos editados (CA-G2.4), o ✕ e a gaveta. Sem Ollama: um cliente falso conta os pedidos."""

from __future__ import annotations

import json
import threading

import numpy as np
import pytest
from core.box_model import BoxEntry

from abbychess import carga, gemma
from abbychess import gemma_depois_do_lote as gl
from abbychess import pergunta_ao_gemma as pa
from abbychess.modelo import VERIFICADA

from tests.ajudantes import esperar
from tests.ajudantes_do_gemma import Falso, linha, livro, pagina_sintetica, verificador


def _marcas(tmp_path) -> dict:
    return json.loads((tmp_path / gemma.ARQUIVO).read_text(encoding="utf-8"))["paginas"]


# ----------------------------------------------------------------------
# CA-G2.1: desligada, nada
# ----------------------------------------------------------------------

def test_desligada_nenhum_pedido_sai_sem_o_botao(tmp_path):
    p = livro(tmp_path, ligada=False)
    v, falso = verificador(p)
    for i in range(3):
        p.eventos.emitir("pagina_do_lote", i)
    p.eventos.emitir("pagina_reconhecida", 1)
    p.eventos.emitir("lote_mudou")
    assert falso.pedidos == [] and v.o_gemma.fila.pendentes == []
    assert not (tmp_path / gemma.ARQUIVO).exists()


# ----------------------------------------------------------------------
# A fila: só com o lote parado, a aberta na frente, a verificada fora
# ----------------------------------------------------------------------

def test_a_fila_espera_o_lote_e_le_a_aberta_primeiro(tmp_path):
    p = livro(tmp_path, 3)
    p.indice = 2                                # a aberta é a última
    p.matriz, p.boxes = p.paginas[2]
    p.gids = [3000 + k for k in range(len(p.boxes))]
    v, falso = verificador(p)
    p.lote_rodando = True
    for i in range(3):
        p.eventos.emitir("pagina_do_lote", i)
    assert falso.pedidos == [] and v.o_gemma.fila.pendentes == [100, 101, 102]
    p.lote_rodando = False
    p.eventos.emitir("lote_mudou")
    assert falso.pedidos.count("ler") == 3
    assert p.lidos == [0, 1]                    # a aberta veio da janela, não do disco
    assert _marcas(tmp_path) == {str(100 + i): "v2-en" for i in range(3)}
    assert v.o_gemma.paginas_lidas_pelo_gemma() == {100, 101, 102}
    assert not v.o_gemma.fila.rodando and v.o_gemma.fila.pendentes == []


def test_a_verificada_nao_e_lida(tmp_path):
    p = livro(tmp_path, 3, estados={1: VERIFICADA})
    v, falso = verificador(p)
    p.lote_rodando = True
    for i in range(3):
        p.eventos.emitir("pagina_do_lote", i)
    p.lote_rodando = False
    p.eventos.emitir("lote_mudou")
    assert falso.pedidos.count("ler") == 2 and set(_marcas(tmp_path)) == {"100", "102"}


def test_ligar_a_opcao_traz_as_lidas_sem_opiniao(tmp_path):
    p = livro(tmp_path, 4, estados={3: VERIFICADA})
    v, falso = verificador(p)
    v.o_gemma._marcas()["101"] = "v2-en"        # já lida inteira
    v.gemma_depois_do_lote_mudou()
    assert falso.pedidos.count("ler") == 2 and set(_marcas(tmp_path)) == {"100", "101", "102"}
    assert "2 página(s)" in p.avisos[-1]


def test_a_pagina_lida_de_novo_perde_a_marca_e_volta_a_fila(tmp_path):
    p = livro(tmp_path, 1)
    v, falso = verificador(p)
    p.eventos.emitir("pagina_reconhecida", 0)
    assert _marcas(tmp_path) == {"100": "v2-en"} and falso.pedidos.count("ler") == 1
    p.eventos.emitir("pagina_reconhecida", 0)   # o F5 de novo: a imagem é a mesma
    assert _marcas(tmp_path) == {"100": "v2-en"} and falso.pedidos.count("ler") == 1


# ----------------------------------------------------------------------
# CA-G2.2: a pausa
# ----------------------------------------------------------------------

def test_um_f5_durante_o_recorte_pausa_antes_do_seguinte_e_retoma_sozinho(tmp_path):
    vez = carga.VezDaCarga()
    imagem, boxes = pagina_sintetica(0, linhas=3)
    ordem = []
    vez.ao_mudar = lambda quem, o_que: ordem.append(f"{quem}-{o_que}")

    def f5():                                   # o F5 pede a vez no meio do recorte 1
        vez.pegar_leitura()
        ordem.append("f5-leu")
        vez.soltar_leitura()

    leitor = []

    def ao_ler(n):
        if n == 1:
            leitor.append(threading.Thread(target=f5))
            leitor[0].start()
            assert esperar(vez.ha_leitura, 5)  # o F5 esperando a vez

    falso = Falso(ao_ler=ao_ler)
    fins = []
    pergunta = pa.PerguntaAoGemma(imagem, boxes, {}, ao_fim=fins.append, cliente=lambda: falso,
                                  ram_livre=lambda: 64_000.0, vez=vez, volta_do_vigia=0.01,
                                  pausar=vez.ha_leitura, volta_da_pausa=0.01)
    pergunta.rodar()
    leitor[0].join(2)
    assert falso.pedidos[:3] == ["conferir", "ler", "descarregar"]   # o modelo sai antes do F5
    assert falso.pedidos.count("ler") == 3 and fins[0].parou is None and fins[0].pausas == 1
    assert ordem.index("f5-leu") < ordem.index("gemma-pegou", ordem.index("leitura-pegou"))


def test_um_lote_pausa_a_pagina_e_ela_retoma_quando_ele_acaba(tmp_path):
    p = livro(tmp_path, 1, linhas=3)
    p.matriz, p.boxes = p.paginas[0]
    p.gids = [1000 + k for k in range(len(p.boxes))]

    def ao_ler(n):
        if n == 1:                              # um lote começa no meio da página
            p.lote_rodando = True
            threading.Timer(0.1, lambda: setattr(p, "lote_rodando", False)).start()

    v, falso = verificador(p, Falso(ao_ler=ao_ler))
    p.eventos.emitir("pagina_reconhecida", 0)
    assert falso.pedidos == ["conferir", "ler", "descarregar", "ler", "ler", "descarregar"]
    assert _marcas(tmp_path) == {"100": "v2-en"}


# ----------------------------------------------------------------------
# G2-f4: o modelo sai a cada 5 páginas
# ----------------------------------------------------------------------

def test_o_modelo_sai_a_cada_cinco_paginas_e_no_fim(tmp_path):
    p = livro(tmp_path, 7)
    olhadas = []

    def ram():
        olhadas.append(1)
        return 64_000.0

    v, falso = verificador(p, ram=ram)
    v.gemma_depois_do_lote_mudou()
    lidos = [k for k, x in enumerate(falso.pedidos) if x == "ler"]
    descargas = [k for k, x in enumerate(falso.pedidos) if x == "descarregar"]
    assert len(lidos) == 7 and len(descargas) == 2
    assert lidos[4] < descargas[0] < lidos[5] and descargas[1] > lidos[6]


def test_o_orcamento_so_se_confere_com_o_modelo_fora(tmp_path):
    p = livro(tmp_path, 7)
    sem_ram = {"agora": False}

    def ram():
        return 100.0 if sem_ram["agora"] else 64_000.0

    def ao_ler(n):
        sem_ram["agora"] = n >= 2               # o modelo carregado come a RAM livre

    v, falso = verificador(p, Falso(ao_ler=ao_ler), ram=ram)
    v.o_gemma.fila.da_pergunta["ram_livre"] = ram
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(gemma, "RAM_MINIMA_MB", 50)  # o vigia não para nos 100 MB
        v.gemma_depois_do_lote_mudou()
    assert falso.pedidos.count("ler") == 5      # na sexta, sem o modelo, o orçamento não cabe
    fila = v.o_gemma.fila
    assert fila.parada and fila.pendentes == [105, 106]


# ----------------------------------------------------------------------
# CA-G2.4: a página editada depois da opinião
# ----------------------------------------------------------------------

def test_a_opiniao_some_so_dos_glifos_editados_pelos_gids(tmp_path):
    imagem = np.full((300, 600), 255, np.uint8)
    boxes = linha("the kinq am", 40, 100)
    gids = [10 + k for k in range(len(boxes))]
    falso = Falso(leitura="the king and")
    guardadas, assinaturas = {}, {}
    pergunta = pa.PerguntaAoGemma(imagem, boxes, guardadas, ao_fim=lambda f: None,
                                  cliente=lambda: falso, ram_livre=lambda: 64_000.0,
                                  vez=carga.VezDaCarga(), gids=gids, assinaturas=assinaturas)
    pergunta.rodar()
    versao = gemma.VERSAO_DO_PEDIDO

    def opiniao(bs, gs):
        return {p.texto for p in gemma.palavras_guardadas(imagem, bs, guardadas, versao=versao,
                                                          gids=gs, assinaturas=assinaturas)}

    assert opiniao(boxes, gids) == {"the", "king", "and"}
    editados = list(boxes)                      # "am" → "an": o mesmo lugar, outro texto
    editados[-1] = BoxEntry("n", *[getattr(boxes[-1], c) for c in ("x1", "y1", "x2", "y2")],
                            1.0, "manual")
    assert opiniao(editados, gids) == {"the", "king"}
    trocado = list(gids)                        # o "q" apagado e escrito de novo: outro gid
    trocado[6] = 99
    assert opiniao(boxes, trocado) == {"the", "and"}
    # Mudar a ordem dos boxes (os índices) sem mudar os glifos não tira nada.
    ordem = [0, 1, 2, 4, 3, 5, 6, 7, 8]
    assert opiniao([boxes[i] for i in ordem], [gids[i] for i in ordem]) \
        == {"the", "king", "and"}


def test_a_leitura_de_antes_do_g2_sem_assinatura_vale_inteira(tmp_path):
    imagem = np.full((300, 600), 255, np.uint8)
    boxes = linha("the kinq am", 40, 100)
    guardadas = {}
    gemma.ler_a_pagina(imagem, boxes, Falso(leitura="the king and"), guardadas)
    palavras = gemma.palavras_guardadas(imagem, boxes, guardadas, gids=list(range(9)),
                                        assinaturas={})
    assert {p.texto for p in palavras} == {"the", "king", "and"}


def test_a_pagina_lida_pela_metade_mostra_os_recortes_lidos(tmp_path):
    imagem, boxes = pagina_sintetica(0, linhas=2)
    guardadas = {}
    gemma.ler_a_pagina(imagem, boxes[:7], Falso(leitura="kingdom"), guardadas)  # 1ª linha
    palavras = gemma.palavras_guardadas(imagem, boxes, guardadas)
    assert palavras is not None and [p.texto for p in palavras] == ["kingdom"]
    assert gemma.palavras_guardadas(imagem, boxes, {}) is None


# ----------------------------------------------------------------------
# O ✕, o botão e a troca de projeto
# ----------------------------------------------------------------------

def test_o_x_para_a_fila_e_a_proxima_pagina_lida_a_faz_andar(tmp_path):
    p = livro(tmp_path, 3, linhas=2)
    v = None

    def ao_ler(n):
        if n == 1:
            v.cancelar_gemma()

    v, falso = verificador(p, Falso(ao_ler=ao_ler))
    v.gemma_depois_do_lote_mudou()
    fila = v.o_gemma.fila
    assert falso.pedidos == ["conferir", "ler", "descarregar"] and fila.parada
    assert fila.pendentes == [100, 101, 102] and not fila.rodando
    falso.ao_ler = None
    p.eventos.emitir("pagina_do_lote", 2)
    assert falso.pedidos.count("ler") == 6 and set(_marcas(tmp_path)) == {"100", "101", "102"}


def test_o_x_no_ultimo_recorte_tira_o_modelo_que_ficaria_para_a_proxima(tmp_path):
    p = livro(tmp_path, 3)
    v = None

    def ao_ler(n):
        if n == 1:
            v.cancelar_gemma()

    v, falso = verificador(p, Falso(ao_ler=ao_ler))
    v.gemma_depois_do_lote_mudou()
    assert falso.pedidos == ["conferir", "ler", "descarregar"]
    assert v.o_gemma.fila.parada and v.o_gemma.fila.pendentes == [101, 102]


def test_o_botao_com_a_fila_rodando_poe_a_aberta_na_frente(tmp_path):
    p = livro(tmp_path, 3)
    p.indice = 2
    v, _ = verificador(p)
    v.lexico = object()
    fila = v.o_gemma.fila
    fila.pergunta, fila.pid_em_curso, fila.pendentes = object(), 100, [101, 102]
    v.perguntar_ao_gemma()
    assert fila.pendentes == [102, 101] and "vai na frente" in p.avisos[-1]
    p.indice = 0
    v.perguntar_ao_gemma()
    assert "já está lendo esta página" in p.avisos[-1]


def test_trocar_de_projeto_no_meio_da_fila_nao_grava_nem_segue(tmp_path):
    p = livro(tmp_path, 3)
    v = None

    def ao_ler(n):
        if n == 1:
            p.geracao += 1
            v.esquecer_projeto()

    v, falso = verificador(p, Falso(ao_ler=ao_ler))
    v.gemma_depois_do_lote_mudou()
    assert falso.pedidos.count("ler") == 1 and not (tmp_path / gemma.ARQUIVO).exists()
    assert v.o_gemma.fila.pendentes == [] and not v.o_gemma.fila.rodando


def test_desligar_a_opcao_esvazia_a_fila(tmp_path):
    p = livro(tmp_path, 3)
    v, falso = verificador(p)
    p.lote_rodando = True
    for i in range(3):
        p.eventos.emitir("pagina_do_lote", i)
    p.projeto.dados.gemma_depois_do_lote = False
    v.gemma_depois_do_lote_mudou()
    p.lote_rodando = False
    p.eventos.emitir("lote_mudou")
    assert falso.pedidos == [] and v.o_gemma.fila.pendentes == []


def test_o_projeto_json_guarda_a_opcao(tmp_path):
    from abbychess.dados_do_projeto import TIPOS_DO_PROJETO, Projeto

    assert TIPOS_DO_PROJETO["gemma_depois_do_lote"] is bool
    assert Projeto.__dataclass_fields__["gemma_depois_do_lote"].default is False
    assert gl.PAGINAS_POR_CARGA == 5


if __name__ == "__main__":
    pytest.main([__file__])
