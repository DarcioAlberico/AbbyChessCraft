"""O vão das poucas linhas de um trecho não é calha (p. 157 do Seirawan, índice 156).

A página tem duas colunas (os lances numa estreita à esquerda, o texto à direita) e uma faixa
que atravessa a calha ("14...Cxh5"). Acima dela, o trecho da coluna da direita tem só o
cabeçalho, no alto à direita, e o pé de um parágrafo: "sivamente ou" e "vitorioso." à
esquerda de um vão que nenhuma das duas linhas cruza. A detecção do core, refeita no trecho,
tomava o vão por calha e lia "sivamente ou" e "vitorioso." como coluna; ao passar do pé dela
ao alto da seguinte, o cabeçalho "não estava abaixo" da linha corrente e entrava nela:
"vitorioso. XADREZ VITORIOSO 157", uma linha de 1359 px de altura no Documento, na
exportação e no recorte do Gemma."""

from __future__ import annotations

from core.box_model import BoxEntry

from abbychess import montagem as mo
from abbychess import texto as tx
from abbychess.layout import FILAS_DE_COLUNA, UMA_COLUNA, _deteccao_do_trecho


def _linha(texto: str, y: int, x0: int) -> list:
    return [BoxEntry(c, x0 + 22 * k, y, x0 + 22 * k + 20, y + 30, 0.9, "net")
            for k, c in enumerate(texto) if c != " "]


def _pagina() -> list:
    """O alto da coluna da direita (o cabeçalho e o pé do parágrafo, com o vão de 60 px depois
    de "ou"), a faixa do lance que atravessa a calha e, abaixo dela, os lances na coluna da
    esquerda e o texto na da direita."""
    entries = _linha("XADREZ VITORIOSO 157", 160, 1500)
    entries += (_linha("sivamente ou", 1420, 464)
                + _linha("desperdicar um lance o inimigo levara o ataque a cabo e saira", 1420, 788))
    entries += _linha("vitorioso.", 1480, 464)
    entries += _linha("14...Cxh5", 1600, 280)
    for k in range(8):
        entries += _linha(f"{15 + k}" + "x" * 12, 1700 + 120 * k, 123)
    for k in range(6):
        entries += _linha("b" * 84, 1700 + 60 * k, 464)
    return entries


def _textos(linhas, entries) -> list:
    """O texto de cada linha (as palavras separadas por espaço)."""
    por_gid = {b.gid: e for b, e in zip(tx.pagina_avulsa(entries).boxes, entries)}
    return [" ".join("".join(por_gid[g].char for g in p) for p in ln) for ln in linhas]


def test_a_ultima_palavra_do_paragrafo_nao_entra_na_linha_do_cabecalho():
    entries = _pagina()
    textos = _textos(tx.linhas_dos_gids(tx.pagina_avulsa(entries), com_os_nao_lidos=False),
                     entries)
    assert textos[:3] == [
        "XADREZ VITORIOSO 157",
        "sivamente ou desperdicar um lance o inimigo levara o ataque a cabo e saira",
        "vitorioso."]


def test_a_exportacao_le_o_trecho_pelas_linhas():
    """Os parágrafos da exportação (texto, EPUB) vêm da mesma ordem de leitura."""
    textos = [p.texto for p in mo.paragrafos(_pagina())]
    assert not any("vitorioso." in t and "XADREZ" in t for t in textos)
    assert any(t.endswith("cabo e saira vitorioso.") for t in textos)


def test_o_trecho_com_colunas_de_verdade_fica_com_elas():
    """Duas colunas de `FILAS_DE_COLUNA` linhas no trecho seguem lidas uma depois da outra."""
    trecho = [e for k in range(FILAS_DE_COLUNA)
              for e in _linha(f"e{k}" + "x" * 20, 100 + 50 * k, 100)
              + _linha(f"d{k}" + "x" * 20, 100 + 50 * k, 900)]
    deteccao = _deteccao_do_trecho(trecho, trecho)
    assert deteccao is not UMA_COLUNA and len(deteccao[0]) == 2
