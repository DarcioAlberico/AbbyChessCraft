"""A leitura improvável pela palavra (`abbychess.contexto`): a regra e onde ela vale."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pytest
from core.box_model import BoxEntry

from abbychess import contexto
from abbychess import resumo_do_livro as rl
from abbychess import pagina as pg
from abbychess.leitor import FONTE_LIVRO, FONTE_MANUAL, FONTE_NATIVA
from abbychess.projeto import Limiares, pendentes_pelo_histograma, resumo_das_confiancas


def _marcados(palavra: str) -> str:
    return "".join(c if m else "." for c, m in zip(palavra, contexto.improvaveis_na_palavra(
        list(palavra))))


@pytest.mark.parametrize("palavra, marcados", [
    ("c0l0ca", ".0.0.."),               # algarismo entre letras
    ("dific11ltar", ".....11...."),     # a série inteira
    ("1ibera", "1....."),               # no começo, antes de duas letras
    ("muit0", "....0"),                 # no fim, depois de duas letras
    ("anteS", "....S"),                 # maiúscula depois de minúscula
    ("CavaIo", "....I."),
    ("VITORlOSO", ".....l..."),         # minúscula entre maiúsculas
])
def test_o_que_a_palavra_desmente(palavra, marcados):
    assert _marcados(palavra) == marcados


@pytest.mark.parametrize("palavra", [
    "Tae1+", "Cxh2", "12.h3+", "1.e4", "2...Cf6", "4.Bc4?", "0-0", "Bxd6++", "(1.Dc3",
    "e4-e5", "Bispo-c8)", "1º", "2ª", "1890", "Inicialmente", "Diagrama", "PEÇAS", "f7",
    "NxN", "QxQ+", "DxD", "TxT", "♘gf3", "1.♘gf3", "♕xf7+", "exd6e.p.", "a8=D", "0-0-0",
])
def test_lance_numero_e_palavra_comum_passam(palavra):
    assert _marcados(palavra) == "." * len(palavra)


@pytest.mark.parametrize("palavra", [
    "R6T", "C4B+", "P5T+", "R4D;", "T2C", "4.T4B+!", "R3R+desc.", "C6R+!desc.", "BxPB",
    "DxC3T+!", "P4BR", "C3BD", "TRxP", "P-4R", "4BR.", "P8R=D",
    "A4A", "C3AR", "CxPA", "DxPC", "A2R", "P4AD",       # o espanhol, com o A do alfil (Grau)
    "C3FR", "F4D", "P4FD", "FxC", "F5CR+",              # o francês, com o F do fou
    "P-K4", "N-KB3", "Q-R5ch", "KtxP", "QBPxP", "B-N5ch!", "PxPe.p.", "Kt-KB3", "QxRP+",
    "N(Q2)-B4", "R(1)-K1", "P-K8=Q", "KR-Q1", "1.P-K4", "N-B6dis.ch", "Q-R7mate",  # o inglês
])
def test_o_lance_descritivo_passa(palavra):
    """A notação descritiva dos livros em português (Xadrez Básico, p. 253): a fileira antes
    da coluna, e o "x" minúsculo entre as peças; nem o algarismo nem o "x" são engano."""
    assert _marcados(palavra) == "." * len(palavra)


@pytest.mark.parametrize("palavra, marcados", [
    ("BÁS1CO", "...1.."),               # a palavra do título não vira casa descritiva
    ("p5C", ".5."),                     # o peão em minúscula segue engano
    ("C0R", ".0."),                     # não há fileira 0
    ("Q-R5cb", "...5.."),               # o "ch" do xeque inglês, e não outra coisa
    ("N-KB9", "....9"),                 # não há fileira 9
])
def test_o_que_parece_descritivo_e_nao_e_segue_marcado(palavra, marcados):
    assert _marcados(palavra) == marcados


def _linha(texto: str, *, fonte="neural", confianca=0.99, fontes=None):
    """Uma linha de boxes de 10×20 px, 1 px entre letras e 12 px entre palavras."""
    boxes, x = [], 40
    for c in texto:
        if c == " ":
            x += 12
            continue
        f = (fontes or {}).get(len(boxes), fonte)
        boxes.append(BoxEntry(c, x, 100, x + 10, 120, confianca, f))
        x += 11
    return boxes


def test_o_improvavel_confiante_vai_para_a_fila_e_o_manual_nao():
    boxes = _linha("a c0l0ca e e4", fontes={2: FONTE_MANUAL})
    pendentes = contexto.pendentes(boxes, Limiares())
    assert [b.char for b, p in zip(boxes, pendentes) if p] == ["0"]       # o 1º é manual
    assert pg.fila_de_revisao(boxes, SimpleNamespace(limiares=Limiares())) == [4]


def test_o_padrao_do_livro_volta_e_o_texto_nativo_nao():
    assert contexto.volta_pelo_contexto(FONTE_LIVRO)
    assert not contexto.volta_pelo_contexto(FONTE_NATIVA)
    assert not contexto.volta_pelo_contexto(FONTE_MANUAL)
    boxes = _linha("p0r", fonte=FONTE_LIVRO, confianca=0.4)
    assert contexto.pendentes(boxes, Limiares()) == [False, True, False]


class _Leitor:
    """O k-NN do livro de mentira: lê todo glifo pendente como `char`."""

    limiares = Limiares()

    def __init__(self, char):
        self.char, self.lidos = char, 0

    def ler_pelo_livro(self, recorte, referencia, efeito):
        self.lidos += 1
        return SimpleNamespace(char=self.char, fonte=FONTE_LIVRO, confianca=0.5, amostra=None)


def test_a_propagacao_rele_o_improvavel():
    from PIL import Image

    boxes = _linha("p0r")
    leitor = _Leitor("o")
    assert pg.propagar_padroes(Image.new("L", (200, 200), 255), boxes, leitor) == 1
    assert leitor.lidos == 1 and "".join(b.char for b in boxes) == "por"


def test_o_improvavel_lido_igual_nao_conta_como_resolvido():
    from PIL import Image

    boxes = _linha("p0r")
    leitor = _Leitor("0")                       # o padrão do livro também diz 0
    assert pg.propagar_padroes(Image.new("L", (200, 200), 255), boxes, leitor) == 0
    assert leitor.lidos == 1
    assert contexto.pendentes(boxes, Limiares()) == [False, True, False]   # e segue na fila


def test_a_quebra_de_palavra_do_usuario_vale_e_a_mudanca_renova_o_julgamento():
    from abbychess import texto as tx

    pagina = tx.pagina_avulsa(_linha("c0l0ca"))
    zero = pagina.boxes[1].gid
    assert zero in contexto.improvaveis(pagina)
    pagina.boxes[1].entry.char = "o"                               # corrigido no lugar
    assert zero not in contexto.improvaveis(pagina)
    pagina.boxes[1].entry.char = "0"
    l_ = pagina.boxes[2].gid
    pagina.decisoes = type(pagina.decisoes)(quebras=frozenset({l_}))   # "c0" | "l0ca"
    assert zero not in contexto.improvaveis(pagina)                 # "c0": 1 letra antes
    assert pagina.boxes[3].gid in contexto.improvaveis(pagina)      # "l0ca" segue


@pytest.mark.parametrize("linha", [
    "1.e4 e5 2.Cf3 Cc6 3.Bb5 a6 4.BxC",          # português
    "1.e4 e5 2.Nf3 Nc6 3.Bb5 a6 4.BxN",          # inglês
    "1.e4 e5 2.Cf3 Cc6 3.Ab5 a6 4.AxC",          # espanhol: A, o alfil
    "1.e4 e5 2.Sf3 Sc6 3.Lb5 a6 4.LxS",          # alemão: S, o Springer; L, o Läufer
    "1.e4 e5 2.Cf3 Cc6 3.Fb5 a6 4.FxC",          # francês: F, o fou
])
def test_o_lance_do_idioma_do_livro_nao_e_improvavel(linha):
    """As letras das peças de todos os idiomas de `modelo.PECAS` fazem o lance: o "3" de
    "Sf3" e o "5" de "Lb5" num livro alemão não são algarismos entre letras."""
    from abbychess import texto as tx

    pagina = tx.pagina_avulsa(_linha(linha))
    assert [b.entry.char for b in pagina.boxes if b.gid in contexto.improvaveis(pagina)] == []


def test_o_resumo_conta_o_improvavel_com_qualquer_limiar():
    boxes = _linha("c0l0ca anteS")
    resumo = resumo_das_confiancas(boxes, Limiares())
    assert resumo["improvaveis"] == 3 and resumo["pendentes"] == 3
    assert sum(resumo["histograma"].values()) == len(boxes) - 3
    for revisao in (0.10, 0.90, 1.00):
        assert pendentes_pelo_histograma(resumo, revisao) >= 3
    assert pendentes_pelo_histograma(resumo, 0.90) == 3
    revisados = [b.char == "S" for b in boxes]
    assert resumo_das_confiancas(boxes, Limiares(), revisados)["improvaveis"] == 2


# ----------------------------------------------------------------------
# O lote (Ctrl+Enter no Glifo)
# ----------------------------------------------------------------------

def test_o_lote_e_a_mesma_leitura_que_a_palavra_desmente():
    boxes = _linha("c0l0ca n0 10 1.e4 b0l0s", fontes={15: FONTE_MANUAL})
    # O outro 0 de "c0l0ca" e o último de "b0l0s"; não o de "n0" (uma letra só), nem o de
    # "10" e o de "1.e4" (número e lance), nem o 0 manual (o primeiro de "b0l0s").
    assert contexto.lote_da_lista(boxes, {"0"}, "o", fora={1}) == [3, 17]
    assert contexto.lote_da_lista(boxes, {"0", "1"}, "o", fora={1}) == [3, 17]


def test_o_lote_so_troca_onde_a_troca_deixa_a_palavra_provavel():
    boxes = _linha("c0l0ca C0L0CA")
    assert contexto.lote_da_lista(boxes, {"0"}, "o") == [1, 3]          # não o de "CoLoCA"
    assert contexto.lote_da_lista(boxes, {"0"}, "O") == [7, 9]          # não o de "cOlOca"


def test_o_lote_deixa_de_fora_o_revisado_e_vale_pelos_gids():
    from abbychess import texto as tx

    pagina = tx.pagina_avulsa(_linha("c0l0ca b0l0s"))
    gids = [b.gid for b in pagina.boxes]
    assert contexto.lote(pagina, {"0"}, "o", {gids[1]}) == [gids[3], gids[7], gids[9]]
    boxes = list(pagina.boxes)
    boxes[7] = replace(boxes[7], revisado=True)
    pagina.boxes = boxes
    assert contexto.lote(pagina, {"0"}, "o", {gids[1]}) == [gids[3], gids[9]]
    assert contexto.lote(pagina, {"1"}, "l") == []


# ----------------------------------------------------------------------
# A letra onde o lance pede algarismo, e a linha (Mirkovic, Chess School 1)
# ----------------------------------------------------------------------

def _sugeridos(palavra: str) -> list:
    return [s for s in contexto.julgar_palavra(list(palavra))]


@pytest.mark.parametrize("palavra, sugestao", [
    ("l.♗h7!", ["1", None, None, None, None, None]),
    ("♕el", [None, None, "1"]),
    ("l0.f3", ["1", None, None, None, None]),
    ("l6l9", ["1", None, "1", None]),
    ("8.o—o", [None, None, "0", None, "0"]),
    ("c0l0ca", [None, "o", None, "o", None, None]),
    ("anteS", [None, None, None, None, "s"]),
])
def test_a_palavra_sugere_a_troca(palavra, sugestao):
    assert _sugeridos(palavra) == sugestao


@pytest.mark.parametrize("palavra", ["el", "lo.", "Ol", "Il", "Oslo", "lol"])
def test_letra_que_nao_vira_lance_nem_numero_fica(palavra):
    assert _marcados(palavra) == "." * len(palavra)


def _linha_medida(texto: str, x0: int = 40, altos=(), baixos=()):
    """Uma linha com as alturas da fonte: maiúscula e haste de 30 px, o x de 20, a cauda
    descendo 10, a vírgula na base e o apóstrofo no alto. `altos` e `baixos`: as posições
    (no texto sem espaços) desenhadas como a outra caixa ou a outra altura de pontuação."""
    boxes, x = [], x0
    for c in texto:
        if c == " ":
            x += 12
            continue
        k = len(boxes)
        if c in ",":
            y1, y2 = (90, 98) if k in altos else (115, 126)
        elif c in "'":
            y1, y2 = (115, 126) if k in baixos else (90, 98)
        elif c.isupper() or c in "bdfhklt" or k in altos:
            y1, y2 = 90, 120
        elif c in "gjpqy":
            y1, y2 = 100, 130
        else:
            y1, y2 = 100, 120
        if k in baixos and c.isalpha():
            y1, y2 = 100, 120
        boxes.append(BoxEntry(c, x, y1, x + 10, y2, 0.99, "neural"))
        x += 11
    return boxes


def _sugestoes_da_linha(boxes, forma_do_livro=None):
    from abbychess import texto as tx

    pagina = tx.pagina_avulsa(boxes)
    pagina.forma_do_livro = forma_do_livro
    sugestoes = contexto.sugestoes(pagina)
    return {k: sugestoes[b.gid] for k, b in enumerate(pagina.boxes) if b.gid in sugestoes}


def test_virgula_no_alto_e_apostrofo_e_o_contrario():
    # "pawn,s endings" com a vírgula desenhada no alto; "Linares' 2005" com o apóstrofo na base.
    assert _sugestoes_da_linha(_linha_medida("the pawn,s endings", altos={7})) == {7: "'"}
    assert _sugestoes_da_linha(_linha_medida("Linares' 2005 and the", baixos={7})) == {7: ","}
    # Os de verdade passam.
    assert _sugestoes_da_linha(_linha_medida("the pawn's endings, here")) == {}


def test_a_caixa_pelo_tamanho_da_letra():
    # "white moves": o w do tamanho das maiúsculas; "oPPOSITIoN": o o também.
    assert _sugestoes_da_linha(_linha_medida("white moves - a draw", altos={0})) == {0: "W"}
    assert _sugestoes_da_linha(_linha_medida("oPPOSITIoN and more", altos={0, 8})) == {0: "O", 8: "O"}
    # O O baixo é o.
    assert _sugestoes_da_linha(_linha_medida("the Opposition and more", baixos={3})) == {3: "o"}
    # "whereWhite": o W é maiúsculo pela altura; o que falta é o espaço, e não há sugestão.
    from abbychess import texto as tx

    pagina = tx.pagina_avulsa(_linha_medida("whereWhite wins"))
    assert pagina.boxes[5].gid in contexto.improvaveis(pagina)
    assert pagina.boxes[5].gid not in contexto.sugestoes(pagina)


def test_linha_de_um_tamanho_so_nao_decide_a_caixa():
    # Sem diferença de altura entre as caixas (os boxes do OCR de mentira), nada muda.
    assert _sugestoes_da_linha(_linha("white moves Opposition")) == {}


def test_o_lote_troca_pela_sugestao_da_linha_e_so_por_ela():
    boxes = _linha_medida("the pawn,s and dog,s", altos={7, 15})
    assert contexto.lote_da_lista(boxes, {","}, "'") == [7, 15]
    assert contexto.lote_da_lista(boxes, {","}, ".") == []


def test_o_numero_com_travessao_colado_ao_lance_descritivo():
    """"7—P4TD" (o Fischer em português): o número com travessão também é número do lance."""
    assert _marcados("7—P4TD") == "." * 6
    assert _marcados("10—...CD3B") == "." * 10


@pytest.mark.parametrize("palavra", ["Kt--KB3", "N—KB3", "P--K4", "Q--R5ch", "1.P—K4"])
def test_a_inglesa_com_travessao_passa(palavra):
    assert _marcados(palavra) == "." * len(palavra)


@pytest.mark.parametrize("palavra", [
    "A×C,", "D×A+,", "P×PT;", "PR×A", "C(4)2R;", "TC×P;", "D×C3T+!", "A×P5R", "P—K4", "P--K4",
])
def test_o_juizo_conhece_o_x_a_origem_e_a_coluna_da_peca(palavra):
    """O "×" dos livros, a origem entre parênteses ("C(4)2R") e a peça pela coluna onde está
    ("TC×P") também são lance descritivo."""
    assert contexto._e_lance_descritivo(list(palavra))
    assert _marcados(palavra) == "." * len(palavra)


@pytest.mark.parametrize("palavra, sugestoes", [
    ("R--BI", [None, None, None, None, "1"]),
    ("N-Bl", [None, None, None, "1"]),
    ("O--Kt3", ["Q", None, None, None, None, None]),
    ("Kt--O6", [None, None, None, None, "Q", None]),
    ("Q-KS", [None, None, None, "5"]),
    ("Kt--Ktich", [None] * 6 + ["1", None, None]),
])
def test_as_trocas_do_ocr_na_descritiva_inglesa(palavra, sugestoes):
    """O OCR do Internet Archive lê o Q como O, o 1 como I ou l, o 5 como S: na casa da
    descritiva inglesa a troca é quase certa."""
    assert contexto.julgar_palavra(list(palavra)) == sugestoes


@pytest.mark.parametrize("palavra", ["O-O", "SOS", "ISBN", "OK", "N-B6dis.ch"])
def test_a_troca_da_inglesa_so_onde_vira_lance(palavra):
    assert contexto.julgar_palavra(list(palavra)) == [None] * len(palavra)


@pytest.mark.parametrize("palavra", ["QB4", "KB3", "QR5", "KKt3", "QKt5", "K4", "(KB3)", "QB4."])
def test_a_casa_solta_da_inglesa_e_provavel(palavra):
    """A casa solta da prosa inglesa ("a pawn on QB4", "the knight on KB3") é provável, como a
    latina ("em 3CD") e a algébrica ("pawn on c6"): análise dos 15 livros em descritiva, §4."""
    assert contexto.julgar_palavra(list(palavra)) == [None] * len(palavra)


def test_a_casa_inglesa_lida_com_o_por_q_pede_a_troca():
    assert contexto.julgar_palavra(list("OB4")) == ["Q", None, None]


# ----------------------------------------------------------------------
# O l e o 1 que a palavra sozinha não decide: "el" é e1, "al" é a1, "Tel" é Te1
# ----------------------------------------------------------------------

def _trocadas(texto: str) -> list:
    """As palavras da linha que a página desmente: (lida, com as sugestões)."""
    sugestoes = _sugestoes_da_linha(_linha(texto))
    saida, k = [], 0
    for palavra in texto.split():
        trocada = "".join(sugestoes.get(k + j, c) for j, c in enumerate(palavra))
        if trocada != palavra:
            saida.append((palavra, trocada))
        k += len(palavra)
    return saida


@pytest.mark.parametrize("texto, trocadas", [
    ("las blancas juegan con e1 alfil y las negras", [("e1", "el")]),
    ("las negras llevan a1 rey y su torre al flanco", [("a1", "al")]),
    ("las blancas y las negras luchan por e1 control de1 centro",
     [("e1", "el"), ("de1", "del")]),
    ("De1 mismo modo las blancas y las negras", [("De1", "Del")]),
])
def test_o_artigo_do_espanhol_lido_como_casa(texto, trocadas):
    """No espanhol as palavras mais comuns também são casas: "e1 alfil" é "el alfil". A prosa
    em volta decide, e só na página em espanhol."""
    assert _trocadas(texto) == trocadas


@pytest.mark.parametrize("texto, trocadas", [
    # A seguinte também lida com algarismo (Grau, Rudimentos: "e1 b1anco", "e1 a1fi1").
    ("las blancas y las negras con e1 caba11o", [("e1", "el"), ("caba11o", "caballo")]),
    # "el que", "el de": o artigo do relativo (Grau, p. 35 e 158).
    ("las blancas y las negras: e1 que juega gana", [("e1", "el")]),
    ("las blancas y las negras pierden e1 de su rey", [("e1", "el")]),
    # A palavra partida no fim da linha não é o "es" nem o "se" (Grau: "e1 es-", "e1 se-").
    ("las blancas y las negras: e1 es- tudio", [("e1", "el")]),
])
def test_o_artigo_do_espanhol_com_a_seguinte_lida_errada(texto, trocadas):
    assert _trocadas(texto) == trocadas


def test_o_artigo_do_espanhol_no_fim_da_linha():
    """O artigo no fim da linha tem a seguinte na linha de baixo (Grau: "jugadas e1 / ca-")."""
    char, linhas = {}, []
    for texto in ("las blancas y las negras juegan con e1", "alfil y su torre", "a1"):
        linha = []
        for palavra in texto.split():
            linha.append(list(range(len(char), len(char) + len(palavra))))
            char.update(zip(linha[-1], palavra))
        linhas.append(linha)
    um_do_e1 = linhas[0][-1][1]
    assert contexto._artigos_do_espanhol(linhas, char) == {um_do_e1: "l"}   # o último fica


@pytest.mark.parametrize("texto", [
    "las blancas y las negras: las torres en a1 c1 y su rey",  # a seguinte é casa
    "las blancas llevan la torre de a1 a e1 y las negras",   # "de el" e "a el" não existem
    "las blancas y las negras: la casilla e1 es débil",
    "las blancas juegan con la torre en e1, y las negras",    # a pontuação colada
    "las blancas y las negras con a1 y e1 libres",            # duas casas ligadas
    "las blancas juegan 1.e4 e5 2.Cf3 Cc6 3.Te1 y las negras",
])
def test_a_casa_na_prosa_do_espanhol_fica(texto):
    assert _trocadas(texto) == []


@pytest.mark.parametrize("texto", [
    "the white rook goes from a1 to e1 rook and the bishop",
    "as brancas jogam com a torre em e1 contra o rei",
])
def test_a_casa_fora_do_espanhol_fica(texto):
    assert _trocadas(texto) == []


@pytest.mark.parametrize("texto, trocadas", [
    ("15.Tf1 Tel 16.Cf3 Cc6", [("Tel", "Te1")]),
    ("15.Tf1 Del 16.Cf3", [("Del", "De1")]),
    ("15.Rf1 Rel 16.Nf3", [("Rel", "Re1")]),
])
def test_a_letra_entre_dois_lances_e_o_algarismo(texto, trocadas):
    """"Tel" sozinho é palavra; entre dois lances, é o Te1 com o 1 lido l."""
    assert _trocadas(texto) == trocadas


@pytest.mark.parametrize("texto", ["15.Tf1 Del mismo modo", "Del 16.Cf3", "15.Tf1 y 16.Cf3"])
def test_a_palavra_ao_lado_de_um_lance_so_fica(texto):
    assert _trocadas(texto) == []


@pytest.mark.parametrize("texto, trocadas", [
    # Grau, Rudimentos: o número do lance partido pelo segmentador, com o 1 lido l.
    ("podría seguir l 8.Cg5+ Rg8", [("l", "1")]),
    ("seguiría l 5.♘xd4 ♘xd4", [("l", "1")]),
    ("si l 7...Rd7, Cf3", [("l", "1")]),
    ("así, a l .Ae3, el alfil", [("l", "1")]),
    ("en la posición l 1. Ad7", [("l", "1")]),
])
def test_o_numero_do_lance_partido(texto, trocadas):
    """"l 8.Cg5+" é o 18.Cg5+ que o segmentador partiu, com o 1 lido l: o lance logo depois
    decide, como o "l ...d3" das pretas."""
    assert _trocadas(texto) == trocadas


@pytest.mark.parametrize("texto", [
    "las blancas o 15.Cf3 y las negras",   # "o" é a conjunção: o 0 não começa o número
    "la casilla l 6 casillas más",         # sem o ponto do número do lance
    "veamos l .y las negras",              # depois do ponto não há lance
    "veamos l 6. y las negras",            # o número sem lance depois
])
def test_a_letra_antes_de_numero_sem_lance_fica(texto):
    assert _trocadas(texto) == []


# ----------------------------------------------------------------------
# A forma do l e do 1: a altura e a largura que a página mede
# ----------------------------------------------------------------------

#: No texto dos testes, o 1 desenhado como l e o l desenhado como 1.
_UM_COMO_L, _L_COMO_UM = "¹", "ł"


def _linha_de_formas(texto: str, forma_do_l=(29, 7), forma_do_um=(28, 9)):
    """Uma linha com o l e o 1 do Grau (Rudimentos): o l de 29×7 px, o 1 de 28×9; as outras
    letras de 20×10. `_UM_COMO_L` e `_L_COMO_UM` marcam o glifo lido com a forma do outro."""
    formas = {"l": forma_do_l, _L_COMO_UM: forma_do_um, "1": forma_do_um, _UM_COMO_L: forma_do_l}
    lidos = {_UM_COMO_L: "1", _L_COMO_UM: "l"}
    boxes, x = [], 40
    for c in texto:
        if c == " ":
            x += 12
            continue
        altura, largura = formas.get(c, (20, 10))
        base = 98 if c == "'" else 120                  # o apóstrofo no alto, e não vírgula
        altura = 8 if c == "'" else altura
        boxes.append(BoxEntry(lidos.get(c, c), x, base - altura, x + largura, base, 0.99,
                              "neural"))
        x += largura + 1
    return boxes


def _trocadas_pela_forma(texto: str, forma_do_livro=None, **formas) -> list:
    lido = texto.replace(_UM_COMO_L, "1").replace(_L_COMO_UM, "l")
    sugestoes = _sugestoes_da_linha(_linha_de_formas(texto, **formas), forma_do_livro)
    saida, k = [], 0
    for palavra in lido.split():
        trocada = "".join(sugestoes.get(k + j, c) for j, c in enumerate(palavra))
        if trocada != palavra:
            saida.append((palavra, trocada))
        k += len(palavra)
    return saida


#: As referências da página: o l das palavras e o 1 dos números.
_REFERENCIAS = "las blancas llegan 1. y 10. y 12."


@pytest.mark.parametrize("texto, trocadas", [
    # O 1 com a forma do l, onde a troca faz palavra (Grau: "1a", "10s", "materia1,").
    (f"{_REFERENCIAS} y ¹a casa", [("1a", "la")]),
    (f"{_REFERENCIAS} todos ¹0s peones", [("10s", "los")]),
    (f"{_REFERENCIAS} su materia¹, y", [("materia1,", "material,")]),
    # O l com a forma do 1, onde a troca faz número ao lado de um número ou lance (Grau:
    # "9 l," é "91,", "l 5.♕g5+" é "15.", e "''gl").
    (f"{_REFERENCIAS} 87, 9 ł, 12", [("l,", "1,")]),
    (f"{_REFERENCIAS} en ''gł'' y", [("''gl''", "''g1''")]),
    # O 1 no começo antes de consoante é o I (Aagaard, p. 94: "It is not possible").
    (f"{_REFERENCIAS} so ¹t is", [("1t", "It")]),
])
def test_a_forma_decide_o_l_e_o_1(texto, trocadas):
    assert _trocadas_pela_forma(texto) == trocadas


@pytest.mark.parametrize("texto", [
    f"{_REFERENCIAS} y 1a casa",          # o ordinal com a forma do 1 fica
    f"{_REFERENCIAS} todo eł peón",       # palavra de letras: "el" não vira casa pela forma
    f"{_REFERENCIAS} y ¹. casa",          # o número com a forma do l: a palavra decide
    "las blancas llegan 1. y 10. y ¹a",   # dois 1 de referência só: a página não mede
    f"{_REFERENCIAS} as black ł would",   # o I do inglês sem número ao lado (Aagaard)
    f"{_REFERENCIAS} g5-pawn. ł am",      # a vizinha tem algarismo, mas é prosa (p. 507)
])
def test_a_forma_nao_decide(texto):
    assert _trocadas_pela_forma(texto) == []


def test_a_forma_nao_faz_maiuscula_depois_de_minuscula():
    """Grau, p. 134: "11," lido "11S"; o "llS" da troca não é palavra. (O S baixo vira s pela
    altura, `_pela_linha`: outra regra.)"""
    trocadas = _trocadas_pela_forma(f"{_REFERENCIAS} núms. ¹1S 12")
    assert [t for t in trocadas if t[1].startswith("l")] == []


def test_a_pagina_sem_diferenca_entre_o_l_e_o_1_nao_decide():
    """Mirkovic, *Chess School 1*: o l e o 1 da fonte têm a mesma caixa."""
    assert _trocadas_pela_forma(f"{_REFERENCIAS} y ¹a casa", forma_do_um=(29, 7)) == []


#: A forma do l e do 1 no Grau inteiro (Rudimentos, 6.659 l e 2.637 1 das leituras gravadas).
_FORMA_DO_GRAU = ((29, 7), (28, 9))


def test_a_pagina_que_nao_mede_usa_a_forma_do_livro():
    """Grau: 87 das 203 páginas não têm três l e três 1 de referência; a forma do livro (os
    rótulos do contexto das outras páginas) decide nelas."""
    assert _trocadas_pela_forma("las negras y ¹a casa") == []
    assert _trocadas_pela_forma("las negras y ¹a casa", _FORMA_DO_GRAU) == [("1a", "la")]


def test_a_pagina_que_mede_decide_sem_o_livro():
    """A página com referências que mostram o l e o 1 iguais não usa a forma do livro."""
    assert _trocadas_pela_forma(f"{_REFERENCIAS} y ¹a casa", _FORMA_DO_GRAU,
                                forma_do_um=(29, 7)) == []


#: Os artigos lidos como casa, com o l de 29×7: a regra do artigo os marca.
_ARTIGOS = "e¹ alfil, e¹ rey, de¹ centro, a¹ flanco"


def test_o_glifo_ja_julgado_nao_e_referencia_da_forma():
    """Grau, p. 136 e 190: o "e1" do artigo conta como lance, e o l dele entrava nas
    referências do 1 (13 de 16 na p. 136); com elas, a página media o l e o 1 iguais."""
    assert ("1a", "la") in _trocadas_pela_forma(f"{_REFERENCIAS} {_ARTIGOS} y ¹a casa")


def test_as_amostras_da_forma_sao_o_l_das_palavras_e_o_1_dos_numeros():
    from abbychess import texto as tx

    pagina = tx.pagina_avulsa(_linha_de_formas(f"{_REFERENCIAS} y ¹a casa"))
    assert rl.amostras_da_forma(pagina) == {"l": {"29x7": 4}, "1": {"28x9": 3}}
    # Os artigos lidos como casa, que o juízo marca, não são rótulos do 1.
    pagina = tx.pagina_avulsa(_linha_de_formas(f"{_REFERENCIAS} {_ARTIGOS}"))
    assert rl.amostras_da_forma(pagina) == {"l": {"29x7": 5}, "1": {"28x9": 3}}


@pytest.mark.parametrize("amostras, forma", [
    ([{"l": {"29x7": 2}, "1": {"28x9": 1}},
      {"l": {"29x7": 1, "30x7": 1}, "1": {"28x9": 1, "28x12": 1}}], _FORMA_DO_GRAU),
    ([{"l": {"29x7": 2}, "1": {"28x9": 5}}], None),         # dois l só
    ([{"l": {"29x7": 3}, "1": {"29x7": 3}}], None),         # o Mirkovic: a mesma forma
    ([None, {}], None),                                     # páginas sem amostras
])
def test_a_forma_do_livro_junta_as_paginas(amostras, forma):
    assert rl.forma_do_livro(amostras) == forma


def test_o_glifo_fora_das_duas_formas_nao_vota():
    """Um 1 de 28×12 (o 1 largo do Grau) não está entre o l de 7 e o 1 de 9: a largura não
    vota, e só a altura não basta quando as duas separam."""
    boxes = _linha_de_formas(f"{_REFERENCIAS} y 1a casa")
    k = len(f"{_REFERENCIAS}y".replace(" ", ""))
    boxes[k] = replace(boxes[k], y1=120 - 29, x2=boxes[k].x1 + 12)
    assert _sugestoes_da_linha(boxes) == {}
