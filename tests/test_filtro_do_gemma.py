"""O filtro dos erros do próprio Gemma (G-3 do `plans/plano-gemma.html`): cada regra nos casos
reais (CA-G3.1) e o filtro, que só cala a discordância em palavra aceita (CA-G3.3)."""

from __future__ import annotations

import pytest
from core.box_model import BoxEntry

from abbychess import filtro_do_gemma as fg
from abbychess import gemma
from abbychess import verificacao as vf

#: As regras que olham só o texto (a `firmes` olha os glifos).
DO_TEXTO = ("acento", "silaba", "letras")


def _glifos(palavra: str, confianca: float = 0.6, fonte: str = "neural"):
    return [BoxEntry(c, 10 * k, 0, 10 * k + 9, 20, confianca, fonte)
            for k, c in enumerate(palavra)]


@pytest.mark.parametrize("lido, leitura", [("idéia", "ideia"), ("ESTRATÉGIAS", "ESTRATEGIAS"),
                                           ("têm", "tem")])
def test_o_acento_tirado_pelo_gemma_cala(lido, leitura):
    assert fg.calam(lido, leitura, _glifos(lido), DO_TEXTO) == ("acento",)


@pytest.mark.parametrize("lido, leitura", [("am", "and"), ("defeSa", "defesa"),
                                           ("suaS", "suas"), ("c0luna", "coluna"),
                                           ("tranquilo", "tranqüilo")])
def test_os_casos_que_seguem_opinando(lido, leitura):
    """CA-G3.1: nenhuma regra cala o que o Gemma acerta, nem a `firmes` com glifo inseguro."""
    assert fg.calam(lido, leitura, _glifos(lido)) == ()


def test_a_silaba_inserida_no_meio():
    assert fg.silaba_inserida("resolveram", "resolveriam")
    assert fg.silaba_inserida("poriam", "piorariam")
    assert not fg.silaba_inserida("maio", "maior")          # na ponta, não
    assert not fg.silaba_inserida("am", "and")


def test_as_letras_tiradas():
    assert fg.letras_tiradas("Veremos", "Vemos")
    assert fg.letras_tiradas("Mais,", "Mas")
    assert fg.letras_tiradas("Reis", "Rei")
    assert not fg.letras_tiradas("am", "and")
    assert not fg.letras_tiradas("lance", "lança")         # troca, não tira


def test_os_glifos_firmes_pelo_corte_e_pela_fonte():
    assert fg.glifos_firmes("e", "é", _glifos("e", 0.999), corte=0.99)
    assert not fg.glifos_firmes("e", "é", _glifos("e", 0.95), corte=0.99)
    assert not fg.glifos_firmes("e", "é", _glifos("e", 1.0, "none"), corte=0.99)
    assert not fg.glifos_firmes("e", "é", [], corte=0.99)


def test_o_filtro_so_cala_a_discordancia_em_palavra_aceita():
    """CA-G3.3: a palavra marcada guarda a sugestão do Gemma, com qualquer regra ativa."""
    boxes = _glifos("idéia") + _glifos("ideia", 0.9)
    aceita = vf.Desconhecida("idéia", [0, 1, 2, 3, 4], gemma.MOTIVO, "ideia",
                             quem_sugere=gemma.MOTIVO)
    marcada = vf.Desconhecida("ideia", [5, 6, 7, 8, 9], sugestao="idéia",
                              quem_sugere=gemma.MOTIVO)
    todas = tuple(fg.REGRAS)
    assert fg.filtrar([aceita, marcada], boxes, gemma.MOTIVO, todas) == [marcada]
    assert fg.filtrar([aceita, marcada], boxes, gemma.MOTIVO, ()) == [aceita, marcada]


def test_so_a_regra_das_letras_tiradas_esta_ativa():
    """CA-G3.2, medida em 10/12/2026: nenhuma das três do plano passou. A `letras` entrou por
    decisão do usuário, a 0,2 errada dos 30 %."""
    assert fg.ATIVAS == frozenset({"letras"})
    assert set(fg.ATIVAS) <= set(fg.REGRAS)


def test_no_f7_a_letra_tirada_cala_e_o_resto_opina():
    boxes = _glifos("Veremos") + _glifos("Joam")
    tirada = vf.Desconhecida("Veremos", list(range(7)), gemma.MOTIVO, "Vemos",
                             quem_sugere=gemma.MOTIVO)
    acrescida = vf.Desconhecida("Joam", [7, 8, 9, 10], gemma.MOTIVO, "Jogam",
                                quem_sugere=gemma.MOTIVO)
    assert fg.filtrar([tirada, acrescida], boxes, gemma.MOTIVO) == [acrescida]
