"""A régua R-1 (`ferramentas/medir_motores.py`; SPEC da página perfeita §3.1, SPEC-ocr-comite KM-0).

Os gabaritos e as leituras são fabricados, com erros conhecidos, menos em CA-KM0.1, que lê os
gabaritos de verdade (fora do git) e pula sem eles.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "ferramentas"))

import medir_motores as mm  # noqa: E402

from abbychess import tokens as tk  # noqa: E402


def _leitura(texto: str, fortes=()):
    """Uma linha lida por linha de `texto`; cada caractere é um glifo (gid crescente). `fortes`:
    as palavras (pela posição, contando de 0 na página) com marca forte."""
    linhas, gid, n = [], 0, 0
    marcados = set()
    for linha in texto.splitlines():
        palavras = []
        for palavra in linha.split():
            gids = tuple(range(gid, gid + len(palavra)))
            gid += len(palavra)
            if n in fortes:
                marcados.add(gids[0])
            palavras.append((palavra, gids))
            n += 1
        linhas.append(tuple(palavras))
    return mm.Leitura(tuple(linhas), frozenset(marcados))


def _classe(medida, classe):
    return medida.classes[classe].relatorio()


def test_ca_r1_1_cada_erro_conta_na_classe_certa():
    verdade = ["12.Nf3 Bb4+ ± o bispo branco", "13.O-O ganha"]
    # Nf3 → Nf5 (troca, lance); "bispo" → "bisp" (falta, prosa); "±" sumiu (sinal);
    # "ganha" → "gan ha" (espaço, prosa).
    lida = _leitura("12.Nf5 Bb4+ o bisp branco\n13.O-O gan ha")
    medida = mm.medir_pagina(verdade, lida, "KQRBN")
    lance, sinal, prosa = (_classe(medida, c) for c in (tk.LANCE, tk.SINAL, tk.PROSA))
    assert lance["n"] == 3 and lance["por_tipo"]["troca"] == 1 and lance["errados"] == 1
    assert sinal["n"] == 1 and sinal["por_tipo"]["sumiu"] == 1
    assert prosa["n"] == 4 and prosa["por_tipo"]["falta"] == 1 and prosa["por_tipo"]["espaco"] == 1
    assert medida.inventados == 0


def test_ca_r1_2_sem_marca_forte_e_silencioso_com_marca_nao():
    verdade = ["1.e4 e5 2.Nf3"]
    sem = mm.medir_pagina(verdade, _leitura("1.e4 e6 2.Nf3"), "KQRBN")
    com = mm.medir_pagina(verdade, _leitura("1.e4 e6 2.Nf3", fortes={1}), "KQRBN")
    assert _classe(sem, tk.LANCE)["silenciosos"] == 1
    assert _classe(com, tk.LANCE)["silenciosos"] == 0
    assert _classe(com, tk.LANCE)["precisao"] == 1.0


def test_ca_r1_2_o_realce_de_hoje_nao_sinaliza():
    """O realce de confiança baixa não está nas marcas fortes (`evidencia.da_pagina`): a
    `Leitura` só leva as fortes, e o token só com realce é silencioso."""
    lida = _leitura("1.e4 e6 2.Nf3")
    realce = {lida.linhas[0][1][1][0]}  # o glifo de "e6", só realçado
    assert not realce & lida.fortes
    medida = mm.medir_pagina(["1.e4 e5 2.Nf3"], lida, "KQRBN")
    assert _classe(medida, tk.LANCE)["silenciosos"] == 1


def test_ca_r1_2_no_sumiu_vale_a_marca_do_vizinho():
    medida = mm.medir_pagina(["o bispo branco"], _leitura("o branco", fortes={0}), "pt")
    prosa = _classe(medida, tk.PROSA)
    assert prosa["por_tipo"]["sumiu"] == 1 and prosa["silenciosos"] == 0


def test_ca_r1_3_lance_errado_de_forma_valida_sai_a_parte():
    medida = mm.medir_pagina(["Nf3 Bb5 Qd1"], _leitura("Nf5 B$5 Qd1"), "KQRBN")
    lance = _classe(medida, tk.LANCE)
    assert lance["errados"] == 2 and lance["forma_valida"] == 1
    assert lance["forma_valida_silenciosos"] == 1


def test_ca_r1_5_marcar_tudo_da_silencioso_zero_e_m_cem_por_cento():
    verdade = ["12.Nf3 Bb4+ ± o bispo", "13.O-O ganha"]
    texto = "12.Nf5 Bb4+ o bisp\n13.O-O gan ha"
    tudo = set(range(len(texto.split())))
    relatorio = mm.medir_pagina(verdade, _leitura(texto, fortes=tudo), "KQRBN").relatorio()
    assert relatorio["m"] == 1.0
    assert all(c["silenciosos"] == 0 for c in relatorio["classes"].values())
    assert relatorio["classes"][tk.LANCE]["silencioso"] == 0.0


def test_inventado_conta_em_estrutura():
    medida = mm.medir_pagina(["o bispo"], _leitura("o xyz bispo", fortes={1}), "pt")
    assert medida.inventados == 1 and medida.inventados_marcados == 1
    assert _classe(medida, tk.PROSA)["errados"] == 0


def test_a_soma_de_paginas_soma_tudo():
    a = mm.medir_pagina(["1.e4 e5"], _leitura("1.e4 e6"), "KQRBN")
    b = mm.medir_pagina(["2.Nf3"], _leitura("2.Nf3", fortes={0}), "KQRBN")
    a.somar(b)
    relatorio = a.relatorio()
    assert relatorio["classes"][tk.LANCE]["n"] == 3 and relatorio["tokens_lidos"] == 3
    assert relatorio["marcados"] == 1 and relatorio["m"] == round(1 / 3, 4)


def test_o_json_nao_leva_texto_de_livro():
    relatorio = mm.medir_pagina(["o bispo branco"], _leitura("o bisp branco"), "pt").relatorio()
    assert "bisp" not in repr(relatorio) and "branco" not in repr(relatorio)


def test_ca_r1_4_o_ambiente_da_medida():
    ambiente = mm.ambiente()
    for chave in ("commit", "arvore_suja", "commit_do_core", "core_sujo", "modelo_sha256",
                  "versoes", "motores"):
        assert chave in ambiente
    assert "torch" in ambiente["versoes"]


def test_ca_r1_7_uma_normalizacao_e_uma_classificacao():
    """`normalizar` e `classificar_token` só existem em `abbychess/tokens.py`; a régua e o
    `medir_sincronia` os importam de lá, e nada importa os scripts de `experimentos/`."""
    for arquivo in sorted((RAIZ / "ferramentas").rglob("*.py")):
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        nomes = {n.name for n in ast.walk(arvore) if isinstance(n, ast.FunctionDef)}
        assert not nomes & {"normalizar", "classificar_token"}, arquivo
    for arquivo in [*(RAIZ / "abbychess").rglob("*.py"), *(RAIZ / "ferramentas").rglob("*.py"),
                    *(RAIZ / "tests").rglob("*.py")]:
        assert not re.search(r"^\s*(from|import)\s+\S*experimentos", arquivo.read_text(
            encoding="utf-8"), re.M), arquivo
    for nome in ("medir_motores.py", "medir_sincronia.py"):
        assert "from abbychess import tokens as tk" in (RAIZ / "ferramentas" / nome).read_text(
            encoding="utf-8")


#: A regra solta de 05/11 (`docs/pesquisa/checkup-2026-11/experimentos/final_resumo.py`, que
#: está no histórico, não no checkout), só para reproduzir os 395 tokens de Lance da página perfeita.
SAN_DE_0511 = re.compile(r"^(\d+\.{1,3})?([♔♕♖♗♘KQRBNDTCFP]?[a-h]?[1-8]?x?[a-h][1-8]"
                         r"(=[♕♖♗♘QRBNDTCF])?|O-O(-O)?|0-0(-0)?)[+#]*[!?]*[.,;)]*$")


@pytest.fixture(scope="module")
def gabaritos():
    import core

    corpus = Path(core.__file__).resolve().parent.parent / "benchmarks" / "corpus_v2"
    if not (mm.VERDADE / "xv").is_dir() or not corpus.is_dir():
        pytest.skip("sem os gabaritos (verdade/xv e o corpus_v2 do core)")
    return mm.paginas_do_gabarito(corpus)


def test_ca_km0_1_a_regua_le_os_tokens_que_a_pagina_perfeita_contou(gabaritos):
    """Com a regra de 05/11, os gabaritos que a régua lê dão os mesmos 135 + 74 + 44 + 142 = 395
    tokens de Lance. Com `classificar_token` (a regra única desde a PPL) dão 422: todo lance de
    05/11 continua lance, e os 27 a mais são parêntese antes do número (11), figurina ou letra que a
    regra de 05/11 não aceitava (13), sinal colado (2) e `++-` (1)."""
    antes, agora = {}, {}
    for livro, (paginas, letras) in gabaritos.items():
        palavras = [w for p in paginas for ln in p.linhas for w in ln.split()]
        antes[livro] = sum(bool(SAN_DE_0511.match(w)) for w in palavras)
        agora[livro] = sum(mm.contar_verdade(p.linhas, letras).classes[tk.LANCE].n for p in paginas)
        for w in palavras:
            if SAN_DE_0511.match(w):
                assert any(tk.classificar_token(x, letras).classe == tk.LANCE
                           for x in tk.normalizar(w, tk.SEMANTICA, letras).split()), (livro, w)
    assert antes == {"seirawan": 135, "aagaard": 74, "nunn": 44, "yusupov": 142}
    assert agora == {"seirawan": 136, "aagaard": 77, "nunn": 55, "yusupov": 154}


def test_a_leitura_de_um_documento_montado():
    """`leitura_do_documento` sobre um `Documento` (como o `texto.montar` dá), e a régua sobre ela."""
    import medir_sincronia as ms

    documento, _diagramas = ms.documento_de_linhas(["12.Nf5 Bb4+", "o bisp branco"])
    leitura = mm.leitura_do_documento(documento, fortes={0}, chave="KQRBN")
    assert [[t for t, _g in linha] for linha in leitura.linhas] == [["12.Nf5", "Bb4+"],
                                                                    ["o", "bisp", "branco"]]
    medida = mm.medir_pagina(["12.Nf3 Bb4+", "o bispo branco"], leitura, "KQRBN")
    assert _classe(medida, tk.LANCE)["errados"] == 1 and _classe(medida, tk.LANCE)["silenciosos"] == 0
    assert _classe(medida, tk.PROSA)["silenciosos"] == 1


def _errados(medida) -> int:
    return sum(c.relatorio()["errados"] for c in medida.classes.values())


def test_fca_a_ordem_das_linhas_nao_conta():
    """A §1: a ordem é só o Kendall. Lidas fora de ordem, as linhas certas não viram erro."""
    verdade = ["o bispo branco ataca", "12.Nf3 Bb4+ 13.O-O"]
    lida = _leitura("12.Nf3 Bb4+ 13.O-O\no bispo branco ataca")
    assert _errados(mm.medir_pagina(verdade, lida, "KQRBN")) == 0
    assert _errados(mm.medir_pagina(verdade, lida, "KQRBN", mm.SEQUENCIAL)) > 0


def test_fca_uma_linha_partida_em_duas_e_duas_juntas_numa():
    verdade = ["o bispo branco ataca a torre", "12.Nf3 Bb4+", "13.O-O ganha"]
    lida = _leitura("o bispo branco\n12.Nf3 Bb4+ 13.O-O ganha\nataca a torre")
    medida = mm.medir_pagina(verdade, lida, "KQRBN")
    assert _errados(medida) == 0 and medida.inventados == 0


def test_fca_linha_inventada_e_linha_perdida():
    verdade = ["o bispo branco ataca", "12.Nf3 Bb4+ 13.O-O"]
    lida = _leitura("xq zz wv\no bispo branco ataca")
    medida = mm.medir_pagina(verdade, lida, "KQRBN")
    assert _classe(medida, tk.LANCE)["por_tipo"]["sumiu"] == 3
    assert medida.inventados == 3 and _classe(medida, tk.PROSA)["errados"] == 0


def test_fca_com_erro_em_todo_lance_a_linha_ainda_casa():
    verdade = ["12.Nf3 Bb4+ 13.Qd1", "o bispo branco"]
    medida = mm.medir_pagina(verdade, _leitura("o bispo branco\n12.Nf5 Bb4t 13.Qd7"), "KQRBN")
    assert _classe(medida, tk.LANCE)["por_tipo"]["troca"] == 3 and medida.inventados == 0


def test_fca_um_paragrafo_da_referencia_contra_linhas_do_livro():
    """No `corpus_v2`, uma linha da referência é às vezes um parágrafo inteiro (até 80 palavras),
    que o livro quebra em várias linhas."""
    paragrafo = "o bispo branco ataca a torre preta e as brancas ganham material depois de 12.Nf3"
    lida = _leitura("e as brancas ganham material\no bispo branco ataca a torre preta\n"
                    "depois de 12.Nf3")
    medida = mm.medir_pagina([paragrafo], lida, "KQRBN")
    assert _errados(medida) == 0 and medida.inventados == 0
