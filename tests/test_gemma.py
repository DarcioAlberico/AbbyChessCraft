"""A segunda opinião do Gemma no F7 (`abbychess/gemma.py`), com um Gemma de mentira: os
recortes só de prosa, o alinhamento que dá a caixa a cada palavra lida, o que já foi lido não
volta ao Ollama, e a opinião que só aponta, como a da camada do PDF."""

from __future__ import annotations

import json

import numpy as np
import pytest
from core import lexico
from core.box_model import BoxEntry

from abbychess import camada, gemma, verificacao as vf


def _linha(texto: str, x: int, y: int) -> list:
    boxes = []
    for c in texto:
        if c != " ":
            boxes.append(BoxEntry(c, x, y, x + 10, y + 20, 0.99, "neural"))
        x += 11
    return boxes


def _lex(*palavras):
    return lexico.Lexico(palavras=set(palavras))


class _Falso:
    """O Gemma de mentira: devolve as leituras em ordem e conta os pedidos."""

    modelo = "falso"
    versao = gemma.VERSAO_DO_PEDIDO

    def __init__(self, *leituras):
        self.leituras = list(leituras)
        self.pedidos = []

    def ler(self, png: bytes, caracteres: int = 400) -> str:
        self.pedidos.append(png)
        return self.leituras.pop(0)


# ----------------------------------------------------------------------
# Os recortes
# ----------------------------------------------------------------------

def test_a_linha_so_de_lances_nao_vai_ao_gemma_e_parte_os_recortes():
    boxes = (_linha("the king and pawn", 40, 100) + _linha("walk together", 40, 130)
             + _linha("1.e4 e5 2.♘f3", 40, 160) + _linha("a draw", 40, 190))
    recortes = gemma.recortes(boxes)
    assert [[p.texto for p in r.palavras] for r in recortes] == [
        ["the", "king", "and", "pawn", "walk", "together"], ["a", "draw"]]
    assert recortes[0].caixa == (40, 100, 40 + 11 * 16 + 10, 150)


def test_os_recortes_param_no_limite_de_linhas_e_na_outra_coluna():
    boxes = [b for k in range(5) for b in _linha("pawn", 40, 100 + 30 * k)]
    assert [len(r.palavras) for r in gemma.recortes(boxes, por_recorte=4)] == [4, 1]
    # A coluna da direita, na mesma altura, não junta com a da esquerda.
    duas = _linha("left", 40, 100) + _linha("right", 600, 130)
    assert len(gemma.recortes(duas)) == 2


def test_a_linha_que_junta_o_pe_do_paragrafo_ao_cabecalho_parte(monkeypatch):
    """Seirawan, p. 157: o Documento pôs o "vitorioso." do pé de um parágrafo (y 1480) na
    linha do cabeçalho (y 160); o recorte tinha 1853 x 1359 px, e ler a imagem levou a RAM
    livre de 11,9 GB a 0,8 GB. Onde a palavra não se sobrepõe à anterior na vertical, a
    linha parte."""
    rodape = gemma.PalavraDoOcr("vitorioso.", (464, 1480, 682, 1519))
    cabecalho = [gemma.PalavraDoOcr("XADREZ", (1640, 183, 1761, 216)),
                 gemma.PalavraDoOcr("VITORIOSO:", (1773, 182, 1949, 217))]
    monkeypatch.setattr(gemma, "_linhas", lambda boxes: [[rodape, *cabecalho]])
    recortes = gemma.recortes([])
    assert [[p.texto for p in r.palavras] for r in recortes] == [
        ["vitorioso."], ["XADREZ", "VITORIOSO:"]]
    assert max(r.caixa[3] - r.caixa[1] for r in recortes) < 50


def test_o_recorte_sai_em_png_com_folga_e_a_chave_depende_do_modelo():
    from PIL import Image
    import io

    imagem = np.full((300, 400), 255, np.uint8)
    png = gemma.png_do_recorte(imagem, (40, 100, 140, 120))
    assert Image.open(io.BytesIO(png)).size == (100 + 24, 20 + 24)
    assert gemma.chave(png, "a") != gemma.chave(png, "b")
    assert gemma.chave(png, "a") == gemma.chave(png, "a")


# ----------------------------------------------------------------------
# O alinhamento
# ----------------------------------------------------------------------

def _ocr(*textos):
    return [gemma.PalavraDoOcr(t, (100 * k, 0, 100 * k + 90, 20)) for k, t in enumerate(textos)]


def test_a_palavra_trocada_fica_com_a_caixa_da_do_ocr():
    lidas = gemma.alinhar(_ocr("the", "kings", "am", "vertical"), "the kings and vertical")
    assert [(p.texto, p.caixa) for p in lidas] == [
        ("the", (0, 0, 90, 20)), ("kings", (100, 0, 190, 20)), ("and", (200, 0, 290, 20)),
        ("vertical", (300, 0, 390, 20))]


def test_a_palavra_colada_parte_a_caixa_e_as_partidas_juntam():
    lidas = gemma.alinhar(_ocr("the", "distancebetween", "kings"), "the distance between kings")
    assert [p.texto for p in lidas] == ["the", "distance", "between", "kings"]
    distance, between = lidas[1].caixa, lidas[2].caixa
    assert distance[0] == 100 and between[2] == 190 and distance[2] == between[0]
    juntas = gemma.alinhar(_ocr("the", "dis", "tance", "here"), "the distance here")
    assert [(p.texto, p.caixa) for p in juntas][1] == ("distance", (100, 0, 290, 20))


def test_o_trecho_que_nao_fecha_fica_de_fora():
    """O Gemma inventou uma linha inteira: as palavras dela não ganham caixa de ninguém."""
    lidas = gemma.alinhar(_ocr("the", "king"), "the king walks to the corner of the board now")
    assert [p.texto for p in lidas] == ["the", "king"]
    assert gemma.alinhar(_ocr("a", "b"), "") == []


def test_a_troca_fica_no_lugar_dela_e_so_parte_o_que_e_quase_igual():
    """A troca de uma palavra por outra fica no lugar dela, entre as vizinhas, mesmo sem
    parentesco ("rook" e "bishop" é discordância para o usuário ver). Partir uma palavra em
    três só vale se as três juntas são quase ela: "bca" não vira "abc cab cab"."""
    lidas = gemma.alinhar(_ocr("the", "rook", "moves"), "the bishop moves")
    assert [(p.texto, p.caixa) for p in lidas] == [
        ("the", (0, 0, 90, 20)), ("bishop", (100, 0, 190, 20)), ("moves", (200, 0, 290, 20))]
    partida = gemma.alinhar(_ocr("x", "bca"), "x abc cab cab")
    assert all(p.caixa in {(0, 0, 90, 20), (100, 0, 190, 20)} for p in partida)
    assert len(partida) == 2


def test_a_palavra_colada_com_erro_de_letra_tambem_parte():
    """Seirawan, p. 21: "umjogad0r" colado e com 0 no lugar de o. Sem partir, o Gemma sugeria
    "jogador", e quem aceitasse perdia o "um"."""
    lidas = gemma.alinhar(_ocr("vencer", "umjogad0r", "muito"), "vencer um jogador muito")
    assert [p.texto for p in lidas] == ["vencer", "um", "jogador", "muito"]
    assert lidas[1].caixa[0] == 100 and lidas[2].caixa[2] == 190


def test_nao_junta_palavras_de_linhas_diferentes():
    """Seirawan, p. 17: o Gemma pulou o "de" do fim da linha, e "de" + "17...Dc5" (da linha de
    baixo) virava uma caixa da largura da página."""
    ocr = [gemma.PalavraDoOcr("depois", (2121, 3014, 2271, 3064)),
           gemma.PalavraDoOcr("de", (2299, 3013, 2352, 3052)),
           gemma.PalavraDoOcr("17...Dc5", (503, 3081, 687, 3120)),
           gemma.PalavraDoOcr("não", (724, 3079, 807, 3117))]
    lidas = gemma.alinhar(ocr, "depois 17...Dc5 não")
    assert [(p.texto, p.caixa) for p in lidas] == [
        ("depois", ocr[0].caixa), ("17...Dc5", ocr[2].caixa), ("não", ocr[3].caixa)]


def test_o_glifo_fora_do_lugar_nao_leva_a_sugestao_da_linha_de_cima():
    """Seirawan, p. 17: a vírgula de "reto,ma" com a caixa 40 px acima esticava a palavra até o
    "não" da linha de cima, e a sugestão saía "retoma não"."""
    lex = _lex("retoma", "não", "a")
    boxes = _linha("retxma a", 600, 3151)
    boxes[3] = BoxEntry("x", boxes[3].x1, 3112, boxes[3].x2, 3171, 0.9, "neural")
    marcadas = vf.desconhecidas(boxes, lex)
    assert [d.palavra for d in marcadas] == ["retxma"]
    palavras = [camada.PalavraDaCamada((600, 3151, 677, 3171), "retoma"),
                camada.PalavraDaCamada((640, 3079, 700, 3117), "não")]
    assert [d.sugestao for d in camada.opinioes(marcadas, boxes, palavras, lex)] == ["retoma"]


def _duas_linhas(primeira, segunda):
    """Palavras do OCR em duas linhas: a de cima em y 0, a de baixo em y 40."""
    return ([gemma.PalavraDoOcr(t, (100 * k, 0, 100 * k + 90, 20))
             for k, t in enumerate(primeira)]
            + [gemma.PalavraDoOcr(t, (100 * k, 40, 100 * k + 90, 60))
               for k, t in enumerate(segunda)])


def test_o_zero_do_ocr_nao_desloca_a_palavra():
    """Seirawan, p. 24: com o "0" diferente do "o", juntar "impede0" e partir "oataque" saía
    mais barato, e o "o" do Gemma ia para o primeiro "a" de "ataque"."""
    ocr = _ocr("impede", "0", "ataque", "das")
    lidas = gemma.alinhar(ocr, "impede o ataque das")
    assert [(p.texto, p.caixa) for p in lidas] == [
        (t, o.caixa) for t, o in zip(["impede", "o", "ataque", "das"], ocr)]


def test_a_palavra_partida_no_fim_da_linha_fica_partida():
    """Seirawan, p. 22 a 27: o Gemma lê inteira a palavra partida no fim da linha, ou a parte
    em outro lugar, e a palavra inteira ia para uma das metades ("bran" → "brancas")."""
    ocr = _duas_linhas(["pela", "predeter-"], ["minada.", "Isso"])
    lidas = gemma.alinhar(ocr, "pela predeterminada. Isso")
    assert [(p.texto, p.caixa) for p in lidas] == [
        (t, o.caixa) for t, o in zip(["pela", "predeter", "minada.", "Isso"], ocr)]
    outro_lugar = gemma.alinhar(_duas_linhas(["mobili-"], ["zado"]), "mobiliz- ado")
    assert [p.texto for p in outro_lugar] == ["mobili", "zado"]
    # O hífen lido como dois-pontos, e a metade de baixo mal lida.
    assert [p.texto for p in gemma.alinhar(_duas_linhas(["as", "bran:"], ["hcas"]),
                                           "as brancas")] == ["as", "bran", "cas"]


def test_sem_o_hifen_a_linha_de_baixo_nao_junta():
    """Sem o hífen no fim da linha, "de" e "Dc5" não são metades de "deDc5": o "de" fica sem
    par, e não ganha um pedaço da palavra de baixo."""
    ocr = _duas_linhas(["depois", "de"], ["Dc5"])
    lidas = gemma.alinhar(ocr, "depois deDc5")
    assert [(p.texto, p.caixa) for p in lidas] == [
        ("depois", ocr[0].caixa), ("deDc5", ocr[2].caixa)]


def test_a_palavra_partida_sem_o_hifen_fica_partida():
    """CA-G4.1, Seirawan, p. 33: o OCR não leu o hífen de "joga-" / "dora", e o Gemma leu
    "jogadora"; cada metade fica na caixa da sua, e nenhuma ganha a palavra inteira."""
    ocr = _duas_linhas(["a", "joga"], ["dora", "perdeu"])
    lidas = gemma.alinhar(ocr, "a jogadora perdeu")
    assert [(p.texto, p.caixa) for p in lidas] == [
        (t, o.caixa) for t, o in zip(["a", "joga", "dora", "perdeu"], ocr)]


def test_sem_o_hifen_so_junta_quando_o_gemma_junta():
    """CA-G4.2, Seirawan, p. 17: com o "de" e o "17...Dc5" lidos separados, cada palavra casa
    com a sua; e uma metade que sozinha já é a lida ("pode" / "ria" com "pode") não junta."""
    ocr = _duas_linhas(["depois", "de"], ["17...Dc5", "não"])
    lidas = gemma.alinhar(ocr, "depois de 17...Dc5 não")
    assert [(p.texto, p.caixa) for p in lidas] == [
        (t, o.caixa) for t, o in zip(["depois", "de", "17...Dc5", "não"], ocr)]
    perto = gemma.alinhar(_duas_linhas(["ele", "pode"], ["ria"]), "ele pode.")
    assert [(p.texto, p.caixa[1]) for p in perto] == [("ele", 0), ("pode.", 0)]


def test_os_pedacos_da_palavra_partida_juntam_mesmo_com_letra_perdida():
    """Seirawan, p. 25, 26 e 34: o OCR partiu a palavra e perdeu letras ("Jo am" de "Jogam",
    "acr ícios" de "sacrifícios", "e dente," de "evidente,"); juntos ficam abaixo de JUNTAR, e a
    palavra inteira ia para um dos pedaços, com o outro sem par ("Jo Jogam" ao aceitar)."""
    for pedacos, lida in ((["Jo", "am"], "Jogam"), (["acr", "ícios"], "sacrifícios"),
                          (["e", "dente,"], "evidente,")):
        ocr = _ocr("as", *pedacos, "brancas")
        lidas = gemma.alinhar(ocr, f"as {lida} brancas")
        assert [(p.texto, p.caixa) for p in lidas] == [
            ("as", ocr[0].caixa), (lida, (100, 0, 290, 20)), ("brancas", ocr[3].caixa)]


def test_a_palavra_colada_de_muitas_parte_em_todas():
    """Seirawan, p. 159: "apartidaparanã0ver27...Re7" é "a partida para não ver 27...Re7".
    Partindo em até 3, o "a" ia para "abandonam" ("abandonam a"), e a caixa partida punha o
    "a" em cima do "m"."""
    ocr = _ocr("pretas", "abandonam", "apartidaparanã0ver27...Re7", "28.Cxd5+")
    lidas = gemma.alinhar(ocr, "pretas abandonam a partida para não ver 27...Re7 28.Cxd5+")
    assert [p.texto for p in lidas] == [
        "pretas", "abandonam", "a", "partida", "para", "não", "ver", "27...Re7", "28.Cxd5+"]
    assert lidas[1].caixa == ocr[1].caixa


def test_a_palavra_inteira_seguida_de_outra_nao_vira_pedaco():
    """Os pedaços têm de caber em ordem na palavra lida: "vantagem e" não é "vantagem" (o "e"
    não cabe depois), nem "porque s" é "porque"."""
    ocr = _ocr("vantagem", "e", "dente,")
    lidas = gemma.alinhar(ocr, "vantagem evidente,")
    assert [p.texto for p in lidas] == ["vantagem", "evidente,"]
    assert lidas[0].caixa == ocr[0].caixa
    assert not gemma._pedacos("porque", "s", "porque")
    # Pedaços curtos demais para a palavra: "a" e "o" não são "amigo".
    assert not gemma._pedacos("a", "o", "amigo")


def test_o_trema_que_o_gemma_tira_volta():
    """O livro é de antes do Acordo: o Gemma escreve "tranquilo" onde se lê "tranqüilo"."""
    lidas = gemma.alinhar(_ocr("muito", "tranqüi1o", "tranqüilo"), "muito tranquilo tranquilo")
    assert [p.texto for p in lidas] == ["muito", "tranqüilo", "tranqüilo"]
    lex = _lex("muito", "tranquilo")
    boxes = _linha("muito tranqüi1o", 40, 100)
    palavras = [camada.PalavraDaCamada((40, 100, 95, 120), "muito"),
                camada.PalavraDaCamada((106, 100, 205, 120), "tranqüilo")]
    opinioes = camada.opinioes(vf.desconhecidas(boxes, lex), boxes, palavras, lex,
                               gemma.MOTIVO)
    assert [(d.palavra, d.sugestao) for d in opinioes] == [("tranqüi1o", "tranqüilo")]


def test_a_ultima_palavra_da_leitura_cortada_nao_opina():
    """Seirawan, p. 24: o Gemma parou em "considera", e a opinião era "considera" no lugar de
    "considerações". Com a leitura terminada em ponto, o que sobra do OCR não conta."""
    cortada = gemma.alinhar(_ocr("mais", "simples", "considerações", "materiais."),
                            "mais simples considera")
    assert [p.texto for p in cortada] == ["mais", "simples"]
    inteira = gemma.alinhar(_ocr("Jogam", "hranas", "as."), "Jogam brancas.")
    assert [p.texto for p in inteira] == ["Jogam", "brancas."]


def test_palavras_repetidas_nao_desalinham():
    """O difflib casava o "cab" do Gemma com o vizinho errado e partia "bca" em dois."""
    lidas = gemma.alinhar(_ocr("abc", "abc", "abc", "cab", "bca"), "abc abc cab cab cab")
    assert [p.texto for p in lidas] == ["abc", "abc", "cab", "cab", "cab"]
    assert [p.caixa[0] for p in lidas] == [0, 100, 200, 300, 400]


# ----------------------------------------------------------------------
# A página e a opinião
# ----------------------------------------------------------------------

def test_o_gemma_desmente_a_palavra_aceita_e_sugere_na_marcada():
    lex = _lex("distance", "between", "the", "kings", "and", "am")
    boxes = _linha("distancebetween the kings am", 40, 100)
    imagem = np.full((300, 600), 255, np.uint8)
    falso = _Falso("distance between the kings and")
    palavras, lidos = gemma.ler_a_pagina(imagem, boxes, falso, {})
    assert lidos == 1
    marcadas = vf.desconhecidas(boxes, lex)
    opinioes = camada.opinioes(marcadas, boxes, palavras, lex, gemma.MOTIVO)
    assert [(d.palavra, d.motivo, d.sugestao, d.quem_sugere) for d in opinioes] == [
        ("distancebetween", "fora-do-dicionario", "distance between", "gemma"),
        ("am", "gemma", "and", "gemma")]
    assert opinioes[1].explicacao == "o Gemma lê outra palavra"


def test_a_sugestao_da_camada_fica_por_cima_da_do_gemma():
    lex = _lex("distance", "between", "distant")
    boxes = _linha("distancebetween", 40, 100)
    caixa = (40, 100, 40 + 11 * 14 + 10, 120)
    marcadas = vf.desconhecidas(boxes, lex)
    do_gemma = [camada.PalavraDaCamada(caixa, "distant")]
    da_camada = [camada.PalavraDaCamada((40, 100, 120, 120), "distance"),
                 camada.PalavraDaCamada((120, 100, 205, 120), "between")]
    primeiro = camada.opinioes(marcadas, boxes, do_gemma, lex, gemma.MOTIVO)
    assert [(d.sugestao, d.quem_sugere) for d in primeiro] == [("distant", "gemma")]
    depois = camada.opinioes(primeiro, boxes, da_camada, lex)
    assert [(d.sugestao, d.quem_sugere) for d in depois] == [("distance between", "camada")]
    # Sem opinião da camada, a do Gemma fica.
    assert camada.opinioes(primeiro, boxes, [camada.PalavraDaCamada((0, 0, 1, 1), "x")],
                           lex)[0].sugestao == "distant"


def test_o_gemma_nao_opina_em_lance():
    lex = _lex("draw", "a")
    boxes = _linha("1.♔c5 a draw", 40, 100)
    imagem = np.full((300, 600), 255, np.uint8)
    palavras, _ = gemma.ler_a_pagina(imagem, boxes, _Falso("1.Kc5 a dmw"), {})
    assert camada.opinioes([], boxes, palavras, lex, gemma.MOTIVO) == []


def test_o_recorte_ja_lido_nao_volta_ao_gemma_e_fica_no_projeto(tmp_path):
    boxes = _linha("the king", 40, 100) + _linha("1.e4 e5", 40, 200) + _linha("a draw", 40, 300)
    imagem = np.full((400, 600), 255, np.uint8)
    imagem[300:320, 40:100] = 0                      # o segundo recorte é outra imagem
    guardadas = {}
    falso = _Falso("the king", "a draw")
    _, lidos = gemma.ler_a_pagina(imagem, boxes, falso, guardadas)
    assert lidos == 2 and len(falso.pedidos) == 2 and len(guardadas) == 2
    andou = []
    _, lidos = gemma.ler_a_pagina(imagem, boxes, _Falso(), guardadas,
                                  lambda feitos, total: andou.append((feitos, total)))
    assert lidos == 0 and andou[-1] == (2, 2)

    class _Projeto:
        pasta, somente_leitura = tmp_path, False
    gemma.gravar(_Projeto, guardadas)
    assert gemma.carregar(tmp_path) == guardadas
    assert gemma.carregar(tmp_path / "nada") == {} and gemma.carregar(None) == {}
    (tmp_path / gemma.ARQUIVO).write_text("[1, 2]", encoding="utf-8")
    assert gemma.carregar(tmp_path) == {}


# ----------------------------------------------------------------------
# O Ollama
# ----------------------------------------------------------------------

def test_sem_ollama_ou_sem_o_modelo_diz_o_que_fazer(monkeypatch):
    cliente = gemma.ClienteDoOllama("http://127.0.0.1:9", "gemma4:e4b-it-qat")
    with pytest.raises(gemma.GemmaIndisponivel, match="ollama serve"):
        cliente.conferir()
    monkeypatch.setattr(cliente, "_pedir", lambda *_a, **_k: {"models": [{"name": "outro"}]})
    with pytest.raises(gemma.GemmaIndisponivel, match="ollama pull gemma4:e4b-it-qat"):
        cliente.conferir()
    monkeypatch.setattr(cliente, "_pedir",
                        lambda *_a, **_k: {"models": [{"name": "gemma4:e4b-it-qat"}]})
    cliente.conferir()


def test_o_pedido_leva_a_imagem_sem_acaso_e_devolve_o_texto(monkeypatch):
    cliente = gemma.ClienteDoOllama()
    vistos = []

    def pedir(caminho, dados=None, tempo=None):
        vistos.append((caminho, dados))
        return {"response": "  the king \n"}
    monkeypatch.setattr(cliente, "_pedir", pedir)
    assert cliente.ler(b"png", 20) == "the king"
    caminho, dados = vistos[0]
    assert caminho == "/api/generate" and dados["images"] == ["cG5n"]
    assert dados["options"]["temperature"] == 0 and dados["stream"] is False
    assert dados["options"]["num_predict"] == 84
    json.dumps(dados)


def test_o_laco_de_repeticao_e_leitura_vazia_e_o_resto_da_erro(monkeypatch):
    """Seirawan, p. 8: o Gemma repetiu até o Ollama abortar ("token repeat limit reached")."""
    import io
    import urllib.error

    cliente = gemma.ClienteDoOllama()

    def recusar(texto):
        def pedir(*_a, **_k):
            raise urllib.error.HTTPError("u", 500, "x", {}, io.BytesIO(texto.encode()))
        return pedir
    monkeypatch.setattr(cliente, "_pedir",
                        recusar('{"error":"prediction aborted, token repeat limit reached"}'))
    assert cliente.ler(b"png") == ""
    monkeypatch.setattr(cliente, "_pedir", recusar('{"error":"model requires more memory"}'))
    with pytest.raises(gemma.GemmaIndisponivel, match="more memory"):
        cliente.ler(b"png")
