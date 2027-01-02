"""A saída do livro russo: as exportações, as margens, as legendas, os links e a busca em
cirílico (R6 do `plans/plano-russo.md`)."""

from __future__ import annotations

import zipfile
from types import SimpleNamespace

import fitz
import pytest
from core.box_model import BoxEntry

from abbychess import (busca, capitular, diagramas, epub, escrita, layout, links_de_analise, margens,
                       paragrafos)
from abbychess import exportador_editorial as ee
from abbychess import italico_pela_linha as il
from abbychess import links_internos as li
from abbychess import pdf_pesquisavel as pp
from abbychess import textos_das_areas as ta
from abbychess import zonas as zn
from abbychess.modelo_editorial import ElementoEditorial, LayoutEditorial, novo_documento
from abbychess.projeto import nome_de_pasta
from tests import linha_russa as lr

FRASE = "Чёрные не успевают защитить пешку — ход белых №7."


def _documento():
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("heading", propriedades={"text": "Глава первая", "nivel": 1}))
    doc.inserir(ElementoEditorial("paragraph", propriedades={"text": FRASE}))
    return doc


def _tudo(caminho, parte: str) -> str:
    with zipfile.ZipFile(caminho) as z:
        return "".join(z.read(n).decode("utf-8") for n in z.namelist() if n.endswith(parte))


def test_as_quatro_exportacoes_levam_o_cirilico_e_o_idioma(tmp_path):
    saida = ee.exportar_todos(_documento(), tmp_path, titulo="Книга", idioma="ru")
    assert not any(saida["problemas"].values())
    caminhos = saida["caminhos"]
    livro = _tudo(caminhos["epub"], ".xhtml")
    assert FRASE in livro and "Содержание" in livro
    assert "<dc:language>ru</dc:language>" in _tudo(caminhos["epub"], ".opf")
    assert FRASE in _tudo(caminhos["docx"], "document.xml")
    assert 'w:val="ru"' in _tudo(caminhos["docx"], "styles.xml")
    html = caminhos["html"].read_text(encoding="utf-8")
    assert "<html lang='ru'>" in html and FRASE in html
    with fitz.open(caminhos["pdf"]) as pdf:
        assert pdf.language == "ru" and pdf.metadata["title"] == "Книга"
        assert FRASE in " ".join(pdf[0].get_text().split())


def test_o_cabecalho_e_o_rodape_do_pdf_saem_em_cirilico(tmp_path):
    folha = LayoutEditorial(cabecalho="Мои предшественники", rodape="Часть первая")
    ee.exportar_pdf(_documento(), tmp_path / "a.pdf", layout=folha, idioma="ru")
    with fitz.open(tmp_path / "a.pdf") as pdf:
        texto = pdf[0].get_text()
    assert "Мои предшественники" in texto and "Часть первая" in texto


def test_a_camada_do_pdf_pesquisavel_acha_a_palavra_russa():
    boxes = [BoxEntry(c, 100 + 20 * k, 100, 118 + 20 * k, 130) for k, c in enumerate("защита")]
    boxes += [BoxEntry("♘", 300, 100, 330, 130), BoxEntry("f", 331, 100, 345, 130)]
    resumo = pp.ResumoDoPdf()
    with fitz.open() as pdf:
        pagina = pdf.new_page()
        pp._escrever_camada(pagina, boxes, 0.24, pp._fontes(), resumo)
        pdf.subset_fonts()
        assert pagina.search_for("защита") and "♘" in pagina.get_text()
    assert resumo.sem_glifo == 0


def test_o_cabecalho_corrido_russo_e_reconhecido():
    def pagina(numero, corpo):
        textos = [("Шахматы до Стейница", 60), *((corpo, 300 + 40 * k) for k in range(20))]
        return ([BoxEntry(c, 100 + 14 * k, y, 112 + 14 * k, y + 20) for texto, y in textos
                 for k, c in enumerate(texto) if c != " "], 1400)
    paginas = {n: pagina(n, corpo) for n, corpo in
               ((2, "первая партия матча"), (4, "белые начали атаку"), (6, "конец этой истории"))}
    funcoes = margens.funcoes_das_margens(paginas)
    assert all(len(funcoes.get(n, {})) == len("ШахматыдоСтейница") for n in paginas)


@pytest.mark.parametrize("texto, lado", [
    ("Ход белых", "w"), ("Ход черных.", "b"), ("(Ход чёрных)", "b"),
    ("Белые начинают и выигрывают", "w"), ("Черные на ходу", "b"),
    ("Ход белых слонов ослаблен", None), ("Белые начинают атаку", None), ("Черные сдались", None)])
def test_a_vez_dita_em_russo(texto, lado):
    assert diagramas.ler_legenda(texto).lado == lado
    assert zn._parece_legenda(texto) is (lado is not None)


def test_as_legendas_os_titulos_e_os_numeros_em_russo():
    assert zn._parece_rotulo_do_diagrama("Диаграмма № 12") and zn._parece_legenda("Задача 5.")
    assert not zn._parece_legenda("Задача белых проста")
    assert layout.TITULO_DO_DIAGRAMA.match("Диаграмма 1-10")
    assert ta.pode_ser_titulo("3. Окончания с ладьями") and not ta.pode_ser_titulo("3. e4 e5")


def test_as_referencias_russas_viram_link():
    texto = "См. диаграмму 6, стр. 23 и главу 2."
    achados = li.referencias_internas(texto, "ru", {23: "p"}, {6: "d"}, {2: "c"})
    assert {href for _a, _b, href in achados} == {"p", "d", "c"}


def test_os_rotulos_russos_tem_os_mesmos_campos_dos_outros():
    assert epub.MENSAGENS["ru"].keys() == epub.MENSAGENS["pt"].keys()
    assert epub.PROCEDENCIAS["ru"].keys() == epub.PROCEDENCIAS["en"].keys()
    assert "{site}" in links_de_analise.ROTULOS["ru"]


def test_a_busca_acha_o_yo_e_o_ye():
    def acha(texto, onde, **opcoes):
        return bool(busca.compilar(busca.Opcoes(texto, **opcoes))[0].search(onde))
    assert acha("чёрные", "ЧЕРНЫЕ") and acha("черные", "чёрные") and acha("Ёж", "Еж", maiusculas=True)
    assert not acha("ёж", "Еж", maiusculas=True) and not acha("мел", "мол")


def test_a_pasta_do_livro_russo_tem_o_nome_dele():
    assert nome_de_pasta("Каспаров 1, глава 1") == "kasparov-1-glava-1"
    assert nome_de_pasta("Ботвинник 1") != nome_de_pasta("Каспаров 1")
    assert nome_de_pasta("Щёлочь") == "shcheloch"


def test_a_capitular_russa_e_julgada_pelo_lexico_russo(monkeypatch):
    conhecidas = {"ru": {"в", "начале"}, "en": set(), "pt": set()}

    class Lexico:
        def __init__(self, idioma):
            self.conhece = conhecidas[idioma].__contains__
    capitular._lexicos.cache_clear()
    monkeypatch.setattr(capitular, "carregar_lexico", Lexico)
    try:
        assert capitular._e_palavra_sozinha("В", "начале")
        assert not capitular._e_palavra_sozinha("В", "ильгельм")
    finally:
        capitular._lexicos.cache_clear()


def test_a_palavra_russa_partida_no_travessao_se_junta():
    junta = paragrafos.e_hifen_de_quebra
    assert junta("чер-", "ные") and junta("чер—", "ные") and junta("чер–", "ные")
    assert not junta("шах —", "ничья") and not junta("чер—", "Ные") and not junta("word—", "another")


@pytest.mark.parametrize("lida, certa", [
    ("по3и-", "пози-"), ("гpo3-", "гроз-"), ("Po3a-", "Роза-"), ("Bo3-", "Воз-"), ("30й", "зой"),
    ("всë", "всё"), ("Кс3", "Kc3"), ("с3", "c3"), ("сb6", "cb6"), ("Кbс6", "Kbc6"), ("1863", "1863"),
    ("C60", "C60"), ("360", "360")])
def test_o_ze_lido_como_tres_num_pedaco_de_palavra(lida, certa):
    assert escrita.sem_gemeas_trocadas(lida) == certa


@pytest.mark.parametrize("linha, rede, troca", [
    ("фи-", "♔□-", True), ("фи", "♔□", True), ("Кр", "♔□", False), ("фи", "□♔", False)])
def test_o_fe_lido_como_figurina_num_pedaco_de_duas_letras(linha, rede, troca):
    boxes = lr._boxes(rede)
    casado = il._Casado(None, boxes, list(range(len(boxes))), lr._letras(linha), set(), True)
    parte = [([k], [k]) for k in range(len(boxes))]
    assert il._figurina_de_verdade(casado, parte, [lr._letras(linha)]) is not troca


def test_o_pdf_de_poucas_paginas_nao_leva_as_etiquetas_do_livro_todo(tmp_path):
    origem = tmp_path / "etiquetado.pdf"
    with fitz.open() as pdf:
        for _ in range(3):
            pdf.new_page()
        arvore = pdf.get_new_xref()
        pdf.update_object(arvore, "<</Type/StructTreeRoot>>")
        pdf.xref_set_key(pdf.pdf_catalog(), "StructTreeRoot", f"{arvore} 0 R")
        pdf.save(origem)
    projeto = SimpleNamespace(fonte=origem)
    for paginas, ficam in (([1], False), ([0, 1, 2], True)):
        doc, _rotulos = pp._pdf_do_original(projeto, paginas)
        with doc:
            tipo, _valor = doc.xref_get_key(doc.pdf_catalog(), "StructTreeRoot")
            assert (tipo == "xref") is ficam and len(doc) == len(paginas)


def test_o_pdf_de_muitos_objetos_e_gravado_sem_os_comparar(tmp_path, monkeypatch):
    usadas = []
    doc = SimpleNamespace(metadata={}, xref_length=lambda: 5, set_metadata=lambda _m: None,
                          save=lambda nome, garbage, **_k: (usadas.append(garbage),
                                                            open(nome, "wb").close()))
    pp._gravar_pdf(doc, tmp_path / "a.pdf")
    monkeypatch.setattr(pp, "OBJETOS_PARA_COMPARAR", 4)
    pp._gravar_pdf(doc, tmp_path / "b.pdf")
    assert usadas == [3, 2]
