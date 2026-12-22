"""O árbitro do corte lê na escala da rede, e não na do padrão do livro (Xadrez Básico, 17/12).

O separador de glifos colados do core compara a nota do box inteiro com a das partes. Quando o
inteiro vinha de um padrão do livro (1 - d/2000, uns 0,45) e as partes da rede (uns 0,99), o
corte ganhava sempre: o "O" de "Os" saía "( )" justamente por ter sido ensinado ao livro.
"""

import numpy as np

from abbychess.leitor import FONTE_LIVRO, LeitorDoLivro


class _Rede:
    def __init__(self, char="O", confianca=0.988):
        self.char, self.confianca = char, confianca
        self.recortes = []

    def predict(self, recorte):
        self.recortes.append(recorte)
        return self.char, self.confianca


def _o(altura=40):
    recorte = np.full((altura, 30), 255, np.uint8)
    recorte[4:-4, 4:8] = 0
    recorte[4:-4, 22:26] = 0
    recorte[4:8, 4:26] = 0
    recorte[-8:-4, 4:26] = 0
    return recorte


def test_o_padrao_do_livro_le_mas_o_arbitro_responde_pela_rede(tmp_path):
    leitor = LeitorDoLivro(tmp_path / "padroes", rede=_Rede())
    recorte = _o()
    leitor.ensinar(recorte, "O", altura_de_referencia=40)
    leitura = leitor.ler(recorte)
    assert leitura.fonte == FONTE_LIVRO, "o padrão do livro tem de ler o recorte"

    assert leitor.arbitro(recorte) == ("O", 0.988)
    assert leitor.rede.recortes, "a rede nem foi perguntada"


def test_a_confianca_sai_como_float(tmp_path):
    leitor = LeitorDoLivro(tmp_path / "padroes", rede=_Rede(confianca=np.float32(0.5)))
    char, confianca = leitor.arbitro(_o())
    assert char == "O" and type(confianca) is float


def test_sem_rede_o_arbitro_e_a_leitura_de_antes(tmp_path):
    leitor = LeitorDoLivro(tmp_path / "padroes")
    recorte = _o()
    leitor.ensinar(recorte, "O", altura_de_referencia=40)
    leitura = leitor.ler(recorte)
    assert leitor.arbitro(recorte) == (leitura.char, leitura.confianca)


def test_rede_descarregada_nao_e_arbitro(tmp_path):
    rede = _Rede()
    rede.loaded = False
    leitor = LeitorDoLivro(tmp_path / "padroes", rede=rede)
    leitor.arbitro(_o())
    assert rede.recortes == []


def test_recorte_vazio_nao_chega_a_rede(tmp_path):
    rede = _Rede()
    leitor = LeitorDoLivro(tmp_path / "padroes", rede=rede)
    assert leitor.arbitro(np.zeros((0, 0), np.uint8)) == ("", 0.0)
    assert rede.recortes == []
