"""O Gemma como carga (G-1 do `plans/plano-gemma.html`): a chave com a versão do pedido, a
opinião guardada sem o Ollama, o orçamento de RAM, o vigia, a vez da carga com o F5, a troca
de projeto, a guarda de altura e o digest. Sem Ollama: um cliente falso conta os pedidos."""

from __future__ import annotations

import json
import threading
from types import SimpleNamespace

import numpy as np
import pytest
from core import lexico
from core.box_model import BoxEntry

from abbychess import carga, gemma
from abbychess import pergunta_ao_gemma as pa
from abbychess.controlador import Eventos, ExecutorSincrono
from abbychess.controladores import ControladorDeVerificacao

from tests.ajudantes import esperar


def _linha(texto: str, x: int, y: int, altura: int = 20) -> list:
    boxes = []
    for c in texto:
        if c != " ":
            boxes.append(BoxEntry(c, x, y, x + 10, y + altura, 0.99, "neural"))
        x += 11
    return boxes


def _cinco_recortes():
    """Cinco linhas longe uma da outra: cinco recortes, cada um uma imagem diferente."""
    boxes, imagem = [], np.full((1100, 600), 255, np.uint8)
    for k, palavra in enumerate(("alfa", "beta", "gama", "delta", "omega")):
        y = 100 + 200 * k
        boxes += _linha(f"the {palavra} king", 40, y)
        imagem[y:y + 20, 40 + 30 * k:60 + 30 * k] = 0
    return imagem, boxes


class _Falso:
    """O cliente do Ollama de mentira: lê o texto da linha e conta tudo o que pedem."""

    def __init__(self, leituras=None, ao_ler=None, digest="sha256:a"):
        self.modelo, self.versao = gemma.MODELO, gemma.VERSAO_DO_PEDIDO
        self.leituras = list(leituras or [])
        self.ao_ler = ao_ler
        self.digest = digest
        self.pedidos = []

    def conferir(self):
        self.pedidos.append("conferir")
        return self.digest

    def ler(self, png, caracteres=400):
        self.pedidos.append("ler")
        if self.ao_ler is not None:
            self.ao_ler(len([p for p in self.pedidos if p == "ler"]))
        return self.leituras.pop(0) if self.leituras else "the king"

    def descarregar(self):
        self.pedidos.append("descarregar")


def _pergunta(imagem, boxes, guardadas=None, *, falso=None, ram=lambda: 64_000.0, **k):
    fins = []
    falso = falso or _Falso()
    pergunta = pa.PerguntaAoGemma(imagem, boxes, {} if guardadas is None else guardadas,
                                  ao_fim=fins.append, cliente=lambda: falso, ram_livre=ram,
                                  vez=k.pop("vez", carga.VezDaCarga()), volta_do_vigia=0.01, **k)
    return pergunta, falso, fins


# ----------------------------------------------------------------------
# CA-G1.1: a chave
# ----------------------------------------------------------------------

def test_a_chave_do_pedido_v1_e_a_de_antes_e_outro_pedido_muda():
    assert gemma.chave(b"png-fixo", "gemma4:e2b-it-qat") == \
        "d2a73de008281e56fed9fa774ee3dec986a7aa3f"
    assert gemma.chave(b"png-fixo", "gemma4:e2b-it-qat", "v1") == \
        "d2a73de008281e56fed9fa774ee3dec986a7aa3f"
    assert gemma.chave(b"png-fixo", "gemma4:e2b-it-qat", "v2") != \
        "d2a73de008281e56fed9fa774ee3dec986a7aa3f"


@pytest.mark.parametrize("idioma, lingua", [("pt", "Brazilian Portuguese"), ("en", "English"),
                                            ("es", "Spanish")])
def test_o_pedido_v2_leva_a_lingua_do_projeto(monkeypatch, idioma, lingua):
    """CA-G7.3: o projeto em inglês ou espanhol recebe o pedido da língua dele; a grafia de
    antes do Acordo só entra quando o projeto a pede."""
    enviados = []
    cliente = gemma.ClienteDoOllama("http://127.0.0.1:9", versao=gemma.versao_v2(idioma))
    monkeypatch.setattr(cliente, "_pedir", lambda caminho, dados=None, tempo=None:
                        enviados.append(dados["prompt"]) or {"response": "x"})
    cliente.ler(b"png")
    cliente.versao = gemma.versao_v2(idioma, ortografia_antiga=True)
    cliente.ler(b"png")
    assert f"printed {lingua} text" in enviados[0] and "1990" not in enviados[0]
    assert "1990" in enviados[1] and "tranqüilo" in enviados[1]


def test_as_leituras_v1_ficam_e_voltar_ao_v1_nao_pede_nada():
    """CA-G7.1: o v2 tem outra chave; as leituras do v1 seguem no gemma.json, e a pergunta
    com o v1 de novo não vai ao Ollama."""
    imagem, boxes = _cinco_recortes()
    guardadas = {}
    pergunta, falso, _ = _pergunta(imagem, boxes, guardadas)
    pergunta.rodar()
    v1 = dict(guardadas)
    pergunta, falso, _ = _pergunta(imagem, boxes, guardadas, versao="v2-pt-antiga")
    pergunta.rodar()
    assert falso.pedidos.count("ler") == 5 and len(guardadas) == 10
    assert all(guardadas[k] == v for k, v in v1.items())
    pergunta, falso, fins = _pergunta(imagem, boxes, guardadas)
    pergunta.rodar()
    assert falso.pedidos == [] and fins[0].palavras


def test_o_padrao_e_o_v2_da_lingua_do_projeto():
    """A decisão do G-7: o programa pergunta com o v2 do idioma do projeto, e as palavras
    guardadas do v1 não valem por ele."""
    from types import SimpleNamespace

    assert gemma.versao_do_projeto(SimpleNamespace(idioma="en")) == "v2-en"
    assert gemma.versao_do_projeto(SimpleNamespace(idioma="pt", ortografia_antiga=True)) == \
        "v2-pt-antiga"
    assert gemma.versao_do_projeto(None) == "v2-pt"
    imagem, boxes = _cinco_recortes()
    guardadas = {}
    pergunta, _, _ = _pergunta(imagem, boxes, guardadas)
    pergunta.rodar()
    assert gemma.palavras_guardadas(imagem, boxes, guardadas) is not None
    assert gemma.palavras_guardadas(imagem, boxes, guardadas, versao="v2-pt") is None


def test_o_pedido_vai_pela_versao(monkeypatch):
    enviados = []
    cliente = gemma.ClienteDoOllama("http://127.0.0.1:9", versao="v1")
    monkeypatch.setattr(cliente, "_pedir", lambda caminho, dados=None, tempo=None:
                        enviados.append(dados) or {"response": "x"})
    monkeypatch.setitem(gemma.PEDIDOS, "v9", "outro pedido")
    cliente.ler(b"png")
    cliente.versao = "v9"
    cliente.ler(b"png")
    assert [d["prompt"] for d in enviados] == [gemma.PEDIDO, "outro pedido"]


# ----------------------------------------------------------------------
# G1-f2: só o que falta vai ao Ollama
# ----------------------------------------------------------------------

def test_com_a_pagina_toda_guardada_nao_ha_pedido_nenhum():
    imagem, boxes = _cinco_recortes()
    guardadas = {}
    pergunta, falso, fins = _pergunta(imagem, boxes, guardadas)
    pergunta.rodar()
    assert falso.pedidos.count("ler") == 5 and fins[0].parou is None
    pergunta, falso, fins = _pergunta(imagem, boxes, guardadas)
    pergunta.rodar()
    assert falso.pedidos == [] and fins[0].lidos == 0 and fins[0].palavras


# ----------------------------------------------------------------------
# CA-G1.3: o orçamento
# ----------------------------------------------------------------------

def test_sem_ram_para_o_pico_nenhum_pedido_sai_e_o_motivo_tem_os_numeros():
    imagem, boxes = _cinco_recortes()
    pouco = gemma.pico() + gemma.FOLGA_MB - 1
    criados = []
    fins = []
    pergunta = pa.PerguntaAoGemma(imagem, boxes, {}, ao_fim=fins.append,
                                  cliente=lambda: criados.append(1) or _Falso(),
                                  ram_livre=lambda: pouco, vez=carga.VezDaCarga())
    pergunta.rodar()
    assert criados == []                                   # nem o conferir
    assert fins[0].parou == pa.SEM_RAM and fins[0].lidos == 0
    assert f"{pouco / 1024:.1f} GB" in fins[0].detalhe
    assert str(gemma.pico()) in fins[0].detalhe


# ----------------------------------------------------------------------
# CA-G1.4: o vigia
# ----------------------------------------------------------------------

def test_o_vigia_no_segundo_recorte_para_grava_os_dois_e_descarrega():
    imagem, boxes = _cinco_recortes()
    ram = {"livre": 64_000.0}

    def ao_ler(n):
        if n == 2:
            ram["livre"] = 500.0                           # o segundo recorte esgota a RAM

    gravados = []
    falso = _Falso(ao_ler=ao_ler)
    pergunta, _, fins = _pergunta(imagem, boxes, falso=falso, ram=lambda: ram["livre"],
                                  ao_gravar=lambda leituras, _d: gravados.append(dict(leituras)))
    pergunta.rodar()
    fim = fins[0]
    assert fim.parou == pa.VIGIA and fim.lidos == 2 and fim.faltavam == 5
    assert len(gravados[-1]) == 2                          # o 1.º e o 2.º no gemma.json
    assert falso.pedidos.count("ler") == 2
    assert falso.pedidos[-1] == "descarregar"
    assert "0.5 GB" in fim.detalhe


def test_cancelar_para_no_fim_do_recorte_em_curso_com_ele_gravado():
    imagem, boxes = _cinco_recortes()
    gravados = []
    pergunta = None

    def ao_ler(n):
        if n == 1:
            pergunta.cancelar()                            # o ✕ no meio do primeiro

    falso = _Falso(ao_ler=ao_ler)
    pergunta, _, fins = _pergunta(imagem, boxes, falso=falso,
                                  ao_gravar=lambda leituras, _d: gravados.append(dict(leituras)))
    pergunta.rodar()
    assert fins[0].parou == pa.CANCELADA and fins[0].lidos == 1
    assert len(gravados[-1]) == 1 and falso.pedidos[-1] == "descarregar"


def test_o_fim_da_pagina_descarrega_o_modelo():
    imagem, boxes = _cinco_recortes()
    pergunta, falso, fins = _pergunta(imagem, boxes)
    pergunta.rodar()
    assert falso.pedidos[0] == "conferir" and falso.pedidos[-1] == "descarregar"


# ----------------------------------------------------------------------
# CA-G1.5: a vez da carga
# ----------------------------------------------------------------------

def test_o_f5_pedido_durante_o_recorte_comeca_depois_dele_e_antes_do_seguinte():
    imagem, boxes = _cinco_recortes()
    vez = carga.VezDaCarga()
    ordem = []
    vez.ao_mudar = lambda quem, o_que: ordem.append(f"{quem} {o_que}")
    lendo, pode_seguir = threading.Event(), threading.Event()

    def ao_ler(n):
        if n == 1:
            lendo.set()
            assert pode_seguir.wait(5)

    pergunta, _, fins = _pergunta(imagem, boxes, falso=_Falso(ao_ler=ao_ler), vez=vez)
    pergunta.comecar()
    assert lendo.wait(5)

    def f5():
        with vez.leitura():
            ordem.append("F5 lendo")
    leitura = threading.Thread(target=f5)
    leitura.start()
    assert esperar(lambda: vez._esperando_leitura)         # o F5 está esperando a vez
    assert "F5 lendo" not in ordem
    pode_seguir.set()
    leitura.join(5)
    pergunta.thread.join(5)
    assert fins and fins[0].parou is None
    assert ordem[:5] == ["gemma pegou", "gemma soltou", "leitura pegou", "F5 lendo",
                         "leitura soltou"]
    assert ordem.count("gemma pegou") == 5


def test_a_leitura_interativa_entra_junto_da_do_lote_mesmo_com_o_gemma_esperando():
    vez = carga.VezDaCarga()
    vez.pegar_leitura(interativa=False)                    # a página do lote
    entrou = threading.Event()

    def gemma_espera():
        with vez.do_gemma():
            entrou.set()
    t = threading.Thread(target=gemma_espera)
    t.start()
    assert esperar(lambda: vez._esperando_gemma)
    vez.pegar_leitura(interativa=True)                     # o F5 não espera o Gemma
    assert vez.leituras == 2 and not entrou.is_set()
    vez.soltar_leitura()
    vez.soltar_leitura()
    t.join(5)
    assert entrou.is_set()


def test_o_pedido_pesado_ao_servidor_pega_e_solta_a_vez(monkeypatch):
    from abbychess import servidor_de_leitura as sl

    vez = carga.VezDaCarga()
    monkeypatch.setattr(carga, "VEZ", vez)
    servidor = sl.ServidorDeLeitura.__new__(sl.ServidorDeLeitura)
    servidor._ids, servidor._pendentes = iter(range(1, 99)), {}
    servidor._trava, servidor.desistiu = threading.RLock(), False
    servidor._entrada = SimpleNamespace(put=lambda _m: None)
    pesado = servidor.pedir("ler_pagina", ())
    leve = servidor.pedir("ler_recortes", ())
    assert pesado.vez and not leve.vez and vez.leituras == 1
    servidor._concluir(pesado, True, None)
    servidor._concluir(pesado, True, None)                 # duas vezes: solta uma
    assert vez.leituras == 0


# ----------------------------------------------------------------------
# G1-f6: a guarda de altura
# ----------------------------------------------------------------------

def test_o_recorte_alto_demais_para_as_linhas_dele_nao_vai():
    boxes = _linha("the king", 40, 100) + _linha("a draw", 40, 400) + _linha("ends", 40, 700)
    boxes.append(BoxEntry("l", 120, 380, 130, 640, 0.99, "neural"))   # 260 px numa linha de 20
    altos = []
    recortes = gemma.recortes(boxes, altos=altos)
    assert len(altos) == 1 and altos[0].caixa[3] - altos[0].caixa[1] >= 260
    assert len(recortes) == 3                              # o "a draw" vai, sem o traço
    assert all(r.caixa[3] - r.caixa[1] <= 20 for r in recortes)


# ----------------------------------------------------------------------
# O controlador: CA-G1.2 (a opinião guardada) e CA-G1.6 (a troca de projeto)
# ----------------------------------------------------------------------

def _pagina(tmp_path, imagem, boxes):
    eventos = Eventos()
    avisos = []
    p = SimpleNamespace(eventos=eventos, executar=ExecutorSincrono(), projeto=SimpleNamespace(
        pasta=tmp_path, somente_leitura=False, fonte=tmp_path / "livro.pdf",
        dados=SimpleNamespace(idioma="en")), matriz=imagem, boxes=boxes, indice=0, geracao=1,
        modelo=None, gids=[], fonte=None, _avisar=lambda texto, ms=0: avisos.append(texto))
    p.avisos = avisos
    return p


def _verificador(p):
    v = ControladorDeVerificacao(p)
    v.lexico = lexico.Lexico(palavras={"the", "king", "and", "a", "draw"})
    v.o_gemma.em_thread = False
    return v


def test_com_a_pagina_no_gemma_json_o_f7_mostra_a_opiniao_sem_ollama(tmp_path, monkeypatch):
    boxes = _linha("the king am", 40, 100)
    imagem = np.full((300, 600), 255, np.uint8)
    guardadas = {}
    falso = _Falso(["the king and"])
    falso.versao = "v2-en"           # o pedido do projeto em inglês
    gemma.ler_a_pagina(imagem, boxes, falso, guardadas)
    gemma.gravar(SimpleNamespace(pasta=tmp_path, somente_leitura=False), guardadas)

    def _sem_ollama(*_a, **_k):
        raise AssertionError("sem pedido HTTP")
    monkeypatch.setattr(gemma.ClienteDoOllama, "_pedir", _sem_ollama)

    v = _verificador(_pagina(tmp_path, imagem, boxes))
    v.recontar()                     # sem HTTP nem modelo: o ≤ 1 s da CA-G1.2 é disso
    assert [(d.palavra, d.sugestao) for d in v.desconhecidas] == [("am", "and")]


def test_trocar_de_projeto_no_meio_da_pergunta_nao_grava_nem_mostra_nada(tmp_path):
    imagem, boxes = _cinco_recortes()
    p = _pagina(tmp_path, imagem, boxes)
    v = _verificador(p)
    mostrados = []
    p.eventos.ligar("gemma_progresso", lambda *a: mostrados.append(a))
    falso = _Falso()

    def ao_ler(n):
        if n == 1:                                         # outro projeto abre no meio
            p.geracao += 1
            v.esquecer_projeto()
    falso.ao_ler = ao_ler
    import abbychess.pergunta_ao_gemma as modulo
    original = modulo.PerguntaAoGemma.__init__

    def com_o_falso(self, *a, **k):
        original(self, *a, **{**k, "cliente": lambda: falso, "ram_livre": lambda: 64_000.0,
                              "vez": carga.VezDaCarga()})
    modulo.PerguntaAoGemma.__init__ = com_o_falso
    try:
        v.perguntar_ao_gemma()
    finally:
        modulo.PerguntaAoGemma.__init__ = original
    assert not (tmp_path / gemma.ARQUIVO).exists()
    assert mostrados == [] and v.o_gemma.do_gemma == {} and v.o_gemma.pergunta is None
    assert falso.pedidos.count("ler") == 1                # parou no fim do recorte em curso


# ----------------------------------------------------------------------
# G1-f8: o digest
# ----------------------------------------------------------------------

def test_o_digest_fica_no_gemma_json_e_a_troca_de_modelo_avisa_uma_vez(tmp_path):
    imagem, boxes = _cinco_recortes()
    p = _pagina(tmp_path, imagem, boxes)
    v = _verificador(p)
    avisos = []
    p.eventos.ligar("aviso", lambda titulo, texto: avisos.append(texto))
    falsos = iter([_Falso(digest="sha256:a"), _Falso(digest="sha256:b"),
                   _Falso(digest="sha256:c")])
    import abbychess.pergunta_ao_gemma as modulo
    original = modulo.PerguntaAoGemma.__init__

    def com_o_falso(self, *a, **k):
        falso = next(falsos)
        original(self, *a, **{**k, "cliente": lambda: falso, "ram_livre": lambda: 64_000.0,
                              "vez": carga.VezDaCarga()})
    modulo.PerguntaAoGemma.__init__ = com_o_falso
    try:
        v.perguntar_ao_gemma()
        dados = json.loads((tmp_path / gemma.ARQUIVO).read_text(encoding="utf-8"))
        assert dados["digests"] == {gemma.MODELO: "sha256:a"} and len(dados["leituras"]) == 5
        for indice, linha in ((1, "xx"), (2, "yyy")):             # páginas novas, outro digest
            p.indice, p.boxes = indice, _linha(f"the {linha} king", 40, 100)
            v.perguntar_ao_gemma()
    finally:
        modulo.PerguntaAoGemma.__init__ = original
    assert sum("trocou o modelo" in a for a in avisos) == 1
    assert gemma.carregar_digests(tmp_path) == {gemma.MODELO: "sha256:c"}


def test_o_gemma_json_de_antes_da_versao_2_ainda_abre(tmp_path):
    (tmp_path / gemma.ARQUIVO).write_text(json.dumps({"abc": "the king"}), encoding="utf-8")
    assert gemma.carregar(tmp_path) == {"abc": "the king"}
    assert gemma.carregar_digests(tmp_path) == {}


if __name__ == "__main__":
    pytest.main([__file__])
