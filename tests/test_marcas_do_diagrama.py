"""As marcas impressas em volta do tabuleiro: as coordenadas e o símbolo da vez.

Na p. 29 do Aagaard (*A Matter of Endgame Technique*), o Documento do "Reconhecer página"
saía com `8`, `7`... `2`, `△` e `a b c d e f g h` em blocos próprios, e as áreas automáticas
marcavam os números como legenda do diagrama. Nas páginas de exercícios do mesmo livro o `△`
e o `▼` à direita do tabuleiro dizem de quem é a vez, mas a segmentação nem cria box para
eles: o lado sai da imagem.
"""

from __future__ import annotations

from core.box_model import BoxEntry
from PIL import Image, ImageDraw

from abbychess import diagramas as dg
from abbychess import marcas_do_diagrama as md
from abbychess import texto as tx
from abbychess import zonas as zn
from abbychess.leitor import FONTE_MANUAL
from abbychess.modelo import Box, Pagina
from tests.ajudantes import _CAIXA, _lido

#: Um tabuleiro de 400 px (casa de 50) em (1000, 1000), como em `test_exportar_preciso`.
TABULEIRO = (1000, 1000, 1400, 1400)


def _box(c, x1, y1, x2, y2):
    return BoxEntry(c, x1, y1, x2, y2, 1.0, FONTE_MANUAL)


def _numeros(x=965, faltando=("1",)):
    """Os números das filas à esquerda (`x`), como o scanner os deixou (sem o `1`)."""
    return [_box(str(8 - k), x, 1010 + 50 * k, x + 20, 1040 + 50 * k) for k in range(8)
            if str(8 - k) not in faltando]


def _letras(y=1410):
    return [_box("abcdefgh"[k], 1015 + 50 * k, y, 1035 + 50 * k, y + 30) for k in range(8)]


def _linha(texto, y, x=300, altura=30, largura=20):
    return [_box(c, x + largura * i, y, x + largura * i + largura - 4, y + altura)
            for i, c in enumerate(texto) if c != " "]


def _triangulo():
    return _box("△", 1410, 1355, 1440, 1385)


def test_coordenadas_e_simbolo_saem_e_o_texto_fica():
    marcas = _numeros() + _letras() + [_triangulo()]
    acima = _linha("9.e4 Qh5", 940, x=1000)
    abaixo = _linha("1-40 Branco joga", 1460, x=1000)
    assert md.sem_as_marcas(marcas + acima + abaixo, [TABULEIRO]) == acima + abaixo

    [dele] = md.marcas(marcas, [TABULEIRO])
    assert len(dele.coordenadas) == 15
    assert (dele.lado, dele.trecho) == ("w", "△")


def test_coordenadas_do_tabuleiro_virado():
    """O tabuleiro visto pelas pretas: os números à direita, as letras em cima."""
    direita = _numeros(x=1415, faltando=())
    acima = _letras(y=960)
    assert md.sem_as_marcas(direita + acima, [TABULEIRO]) == []


def test_prosa_que_contorna_o_tabuleiro_nao_e_coordenada():
    """A linha que começa logo à direita do tabuleiro com "1" ou "5." tem vizinho colado; e
    o "a" da prosa embaixo do tabuleiro, mesmo na coluna dele e longe da palavra seguinte,
    não está sozinho na faixa."""
    prosa = (_linha("1 pawn up", 1020, x=1415) + _linha("5.e4 d5", 1120, x=1415)
             + _linha("a  pawn", 1410, x=1015, largura=30))
    assert md.sem_as_marcas(prosa, [TABULEIRO]) == prosa


def test_simbolo_na_prosa_nao_e_a_vez():
    """O `□` (lance único) colado num lance da prosa ao lado do tabuleiro não diz a vez."""
    prosa = _linha("24.Rd1", 1360, x=1415) + [_box("□", 1535, 1360, 1555, 1390)]
    assert md.lado_do_simbolo(prosa, TABULEIRO) == (None, "")


def test_simbolos_que_discordam_nao_dizem_nada():
    boxes = [_triangulo(), _box("▼", 1410, 1010, 1440, 1040)]
    assert md.lado_do_simbolo(boxes, TABULEIRO) == (None, "")


def test_o_simbolo_vai_ao_tabuleiro_mais_perto():
    """Entre dois tabuleiros lado a lado, o `▼` à direita do primeiro é dele, e não do
    segundo (que o tem à esquerda)."""
    segundo = (1500, 1000, 1900, 1400)
    pretas = _box("▼", 1410, 1010, 1440, 1040)
    assert md.lado_do_simbolo([pretas], TABULEIRO, [TABULEIRO, segundo]) == ("b", "▼")
    assert md.lado_do_simbolo([pretas], segundo, [TABULEIRO, segundo]) == (None, "")


def test_simbolo_proximo_das_coordenadas_do_tabuleiro_vizinho():
    segundo = (1510, 1000, 1910, 1400)
    simbolo = _box("△", 1410, 1355, 1440, 1385)
    numeros = _numeros(x=1475, faltando=())
    boxes = [simbolo] + numeros
    assert md.lado_do_simbolo(boxes, TABULEIRO, [TABULEIRO, segundo]) == ("w", "△")
    assert md.sem_as_marcas(boxes, [TABULEIRO, segundo]) == []


# ----------------------------------------------------------------------
# Na imagem
# ----------------------------------------------------------------------

def _pagina(desenhar):
    """Uma página branca com a moldura do tabuleiro e o que `desenhar` puser ao lado."""
    imagem = Image.new("L", (1700, 1600), 255)
    d = ImageDraw.Draw(imagem)
    d.rectangle(TABULEIRO, outline=0, width=4)
    desenhar(d)
    return imagem


def test_triangulo_vazado_na_imagem_e_brancas():
    imagem = _pagina(lambda d: d.polygon([(1415, 1390), (1430, 1364), (1445, 1390)],
                                         outline=0, width=3))
    assert md.simbolo_na_imagem(imagem, TABULEIRO) == ("w", "△")


def test_triangulo_cheio_na_imagem_e_pretas():
    imagem = _pagina(lambda d: d.polygon([(1415, 1010), (1445, 1010), (1430, 1036)], fill=0))
    assert md.simbolo_na_imagem(imagem, TABULEIRO) == ("b", "▼")


def test_sem_triangulo_na_imagem_nao_ha_lado():
    """Um número sozinho, a prosa e o papel em branco não são o símbolo da vez."""
    def desenhar(d):
        d.line([(1420, 1010), (1450, 1010), (1430, 1050)], fill=0, width=4)     # um "7"
        for k in range(6):
            d.rectangle((1420 + 14 * k, 1200, 1430 + 14 * k, 1215), fill=0)    # prosa
    assert md.simbolo_na_imagem(_pagina(desenhar), TABULEIRO) == (None, "")
    assert md.simbolo_na_imagem(_pagina(lambda d: None), TABULEIRO) == (None, "")


# ----------------------------------------------------------------------
# Quem usa
# ----------------------------------------------------------------------

def test_o_documento_nao_tem_as_coordenadas():
    texto = _linha("Internet 2021", 900, x=1000)
    entries = texto + _numeros() + _letras() + [_triangulo()]
    pagina = Pagina(1, 0, boxes=[Box(i, e) for i, e in enumerate(entries)],
                    tabuleiros=[TABULEIRO], proximo_n=len(entries))
    documento = tx.montar(pagina)
    gids = set(documento.gids())
    assert gids == set(range(len(texto)))


def test_as_areas_automaticas_levam_as_marcas_no_diagrama():
    texto = _linha("Internet 2021", 900, x=1000)
    entries = texto + _numeros() + _letras() + [_triangulo()]
    zonas = zn.automaticas(entries, [TABULEIRO], 2000, 2000)
    # Nenhuma marca numa legenda. "Internet 2021", o lugar e o ano da partida centrados sobre
    # o tabuleiro, é a legenda dele (SPEC §4.2, `zonas._cabecalho_da_partida`).
    marcas = _numeros() + _letras() + [_triangulo()]
    assert not any(z.contem_o_centro(b) for z in zonas if z.funcao == "legenda" for b in marcas)
    [diagrama] = [z for z in zonas if z.funcao == "diagrama"]
    x1, y1, x2, y2 = diagrama.caixa
    assert x1 <= 965 and y2 >= 1440 and x2 >= 1440
    assert sum(z.tipo == zn.TEXTO for z in zonas) == 1


def test_o_simbolo_diz_o_lado_e_vale_mais_que_a_legenda():
    d = _lido(caixa=_CAIXA)
    novo = dg._com_lado(d, ["Jogam as brancas."], ("b", "▼"))
    assert (novo.lado, novo.lado_origem, novo.lado_trecho) == ("b", dg.LADO_DA_LEGENDA, "▼")
    assert novo.fen.split()[1] == "b"
    assert novo.marca_do_lado() == "pretas a jogar (pelo símbolo ▼ ao lado do diagrama)"


def test_reler_a_legenda_nao_perde_o_simbolo_da_imagem():
    """O lado veio do `△` da imagem; a legenda muda nos boxes, sem dizer lado: o lado fica."""
    from tests.ajudantes import _legenda

    d = dg._com_lado(_lido(caixa=_CAIXA), [], ("w", "△"))
    antes = _legenda("Diagrama 5.", 110, 530)
    depois = _legenda("Diagrama 6.", 110, 530)
    [novo] = dg.rederivar_lados([d], antes, depois)
    assert (novo.lado, novo.lado_trecho) == ("w", "△")


def test_o_g_sozinho_que_escapou_da_segmentacao_e_coordenada():
    """Aagaard, pp. 16 e 30: a segmentação tirou as outras letras, e só o `g` da fileira de
    baixo (a perna desce além da margem) ficou. Sozinho na faixa, na coluna dele, sai; a
    mesma letra com prosa na faixa fica."""
    g = _box("g", 1315, 1410, 1335, 1445)
    assert md.sem_as_marcas([g], [TABULEIRO]) == []
    prosa = _linha("x y", 1415, x=1100, largura=60)
    assert md.sem_as_marcas([g] + prosa, [TABULEIRO]) == [g] + prosa
    # Na coluna errada não é coordenada, mesmo sozinha.
    fora = _box("g", 1015, 1410, 1035, 1445)
    assert md.sem_as_marcas([fora], [TABULEIRO]) == [fora]


def test_as_coordenadas_de_cada_tabuleiro_sao_procuradas_uma_vez(monkeypatch):
    """Numa página de seis diagramas eram 42 buscas: as de todos para cada um, e as dele."""
    chamadas = []
    original = md._coordenadas
    monkeypatch.setattr(md, "_coordenadas", lambda boxes, caixa: (
        chamadas.append(caixa) or original(boxes, caixa)))
    x1, y1, x2, y2 = TABULEIRO
    passo = 2 * (x2 - x1)
    tabuleiros = [(x1 + n * passo, y1, x2 + n * passo, y2) for n in range(6)]
    md.marcas([], tabuleiros)
    assert chamadas == tabuleiros
