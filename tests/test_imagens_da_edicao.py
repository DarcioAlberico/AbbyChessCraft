"""As imagens na exportação da edição: o diagrama sem imagem é redesenhado, e a falta se diz."""
import io
import zipfile

import pytest
from PIL import Image

from abbychess import exportador_editorial as ee
from abbychess.imagens_da_edicao import completar, fontes_escolhidas
from abbychess.modelo_editorial import ElementoEditorial, novo_documento

FEN = "8/8/8/4k3/8/8/4K3/8 w - - 0 1"


def _png(lado=40):
    saida = io.BytesIO()
    Image.new("RGB", (lado, lado), "red").save(saida, "PNG")
    return saida.getvalue()


def _documento(*elementos):
    documento = novo_documento("p")
    for elemento in elementos:
        documento.inserir(elemento)
    return documento


def _diagrama(fen=FEN, **campos):
    return ElementoEditorial("diagram", propriedades={
        "fen": fen, "lado_a_jogar": "w", "resource": "d.png", "largura": 900, "altura": 300},
        metadados={"campos": {"casas_de_largura": 24.0, **campos}})


def _texto(nome="texto"):
    return ElementoEditorial("paragraph", propriedades={"text": nome})


def _imagens(caminho):
    with zipfile.ZipFile(caminho) as z:
        return [n for n in z.namelist() if n.endswith((".png", ".jpg"))]


@pytest.mark.parametrize("formato", ["docx", "epub"])
def test_o_diagrama_sem_imagem_sai_desenhado_da_posicao(tmp_path, formato):
    destino, avisos, problemas = ee.exportar_com_relatorio(
        _documento(_texto(), _diagrama(), _texto("fim")), tmp_path / f"a.{formato}",
        formato=formato, titulo="T", recursos={})
    assert problemas == [] and len(_imagens(destino)) == 1
    assert "1 diagrama(s) desenhado(s) de novo da posição (página 1 da edição)" in avisos
    assert "0 recurso(s) ausente(s)" in avisos


def test_o_diagrama_redesenhado_tem_as_medidas_do_desenho_e_o_original_nao_muda():
    original = _documento(_diagrama())
    pronto, recursos, _faltas = completar(original, {})
    elemento = pronto.elements[0]
    with Image.open(io.BytesIO(recursos[elemento.id])) as desenho:
        assert desenho.size == (elemento.propriedades["largura"], elemento.propriedades["altura"])
    assert elemento.metadados["campos"]["casas_de_largura"] < 10
    assert original.elements[0].propriedades["largura"] == 900
    assert original.elements[0].metadados["campos"]["casas_de_largura"] == 24.0


def test_o_diagrama_do_lado_das_pretas_continua_virado():
    brancas, pretas = (completar(_documento(_diagrama(orientacao=lado)), {})[1]
                       for lado in ("branca", "preta"))
    assert list(brancas.values()) != list(pretas.values())


def test_quem_joga_so_se_desenha_quando_o_livro_diz():
    larguras = [completar(_documento(_diagrama(lado_origem=o)), {})[0].elements[0]
                .propriedades["largura"] for o in ("convencao", "legenda")]
    assert larguras[1] > larguras[0]


def test_a_imagem_que_existe_fica_como_esta():
    png, documento = _png(), _documento(_diagrama())
    pronto, recursos, faltas = completar(documento, {"d.png": png})
    assert pronto.elements == documento.elements and faltas.avisos() == []
    assert recursos[documento.elements[0].id] == png


@pytest.mark.parametrize("fen", ["", "lixo", "9/8/8/8/8/8/8/8 w", "8/8/8/8/8/8/8/XXXXXXXX w"])
def test_a_posicao_que_nao_da_tabuleiro_conta_como_perda(fen):
    faltas = completar(_documento(_diagrama(fen)), {})[2]
    assert faltas.perdas() == ["1 diagrama(s) sem o arquivo da imagem (página 1 da edição)"]


def test_a_imagem_perdida_diz_a_pagina(tmp_path):
    foto = ElementoEditorial("image", propriedades={"resource": "sumiu.png"})
    outra = ElementoEditorial("image", propriedades={"resource": "outra.png"})
    documento = _documento(_texto(), ElementoEditorial("page_break"), foto, outra)
    _destino, avisos, _problemas = ee.exportar_com_relatorio(
        documento, tmp_path / "a.docx", formato="docx", titulo="T", recursos={})
    assert "2 imagem(ns) sem o arquivo da imagem (página 2 da edição)" in avisos
    assert "2 recurso(s) ausente(s)" in avisos


def test_o_html_acha_a_imagem_pelo_nome_do_recurso(tmp_path):
    """A imagem que ainda está só na memória vem pelo nome, e o HTML só procurava pelo id."""
    foto = ElementoEditorial("image", propriedades={"resource": "foto.png", "alt": "Foto"})
    caminhos = ee.exportar_todos(_documento(_texto(), foto), tmp_path, titulo="T",
                                 recursos={"foto.png": _png()})["caminhos"]
    texto = caminhos["html"].read_text(encoding="utf-8")
    assert "<img" in texto and "recurso ausente" not in texto


def test_as_fontes_escolhidas_saem_uma_vez_so():
    trecho = [[0, 2, {"fonte": "Zeta"}], [2, 4, {"fonte": "Alfa"}], [4, 5, {"cor": "#ff0000"}]]
    paragrafos = [ElementoEditorial("paragraph", propriedades={"text": "texto", "formatos": trecho})
                  for _ in range(2)]
    assert fontes_escolhidas(_documento(*paragrafos)) == ["Alfa", "Zeta"]
