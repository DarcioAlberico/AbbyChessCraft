"""O desfazer da edição de texto guarda só o que mudou em cada passo e volta exatamente ao que
havia, também nos comandos compostos (roadmap M5)."""

from __future__ import annotations

import random
from copy import deepcopy
from dataclasses import replace

import pytest

from abbychess import modelo_editorial as me
from abbychess.app.workspace_edicao_texto import WorkspaceEdicaoTexto
from abbychess.importador_editorial import elementos_da_pagina, importar_paginas
from core.pagina import PaginaExtraida, Paragrafo

FEN = "8/8/8/4k3/8/8/4K3/8 w - - 0 1"


def _livro(*textos, **campos):
    return importar_paginas("livro", [
        PaginaExtraida(numero=n, blocos=[Paragrafo(t), Paragrafo(f"casa {n}")], **campos)
        for n, t in enumerate(textos)])


def _estado(documento):
    dados = deepcopy(documento.to_dict())
    del dados["modified_at"]                    # a data é a da última mudança, não a do passo
    return dados


# ---------------------------------------------------------------- o histórico, sem Qt

def test_o_passo_reaproveita_o_que_nao_mudou():
    documento = _livro("um", "dois", "três")
    historico = me.HistoricoEditorial(documento)
    historico.marcar()
    documento.elements[0].propriedades["text"] = "outro"
    historico.marcar()
    primeira, segunda = historico._antes
    assert primeira.elementos[0] is not segunda.elementos[0]
    assert all(a is b for a, b in zip(primeira.elementos[1:], segunda.elementos[1:]))
    assert all(a is b for a, b in zip(primeira.tabelas, segunda.tabelas))


def test_mudar_por_dentro_depois_de_voltar_nao_estraga_os_passos():
    """O que volta ao documento é cópia: mexer nele não alcança a foto guardada."""
    documento = _livro("um")
    e = documento.elements[0]
    e.propriedades["formatos"] = [[0, 1, {"cor": "#111111"}]]
    historico = me.HistoricoEditorial(documento)
    estados = [_estado(documento)]
    for cor in ("#222222", "#333333"):
        historico.marcar()
        documento.elements[0].propriedades["formatos"][0][2]["cor"] = cor
        documento.styles["Corpo"]["color"] = cor
        estados.append(_estado(documento))
    historico.desfazer()
    assert _estado(documento) == estados[1]
    documento.elements[0].propriedades["formatos"][0][2]["cor"] = "#999999"
    documento.styles["Corpo"]["color"] = "#999999"
    historico.desfazer()
    assert _estado(documento) == estados[0]


def test_os_dados_sao_os_do_documento_e_nao_mudam_com_ele():
    documento = _livro("um", "dois")
    documento.linhas = me.LINHAS_CORRIDAS
    documento.folha = replace(documento.folha, cabecalho="Livro")
    antes = _estado(documento)
    dados = me.HistoricoEditorial(documento).dados()
    documento.elements[0].propriedades["text"] = "outro"
    documento.styles["Corpo"]["size"] = 30
    documento.paginas_de_origem.clear()
    assert _estado(me.DocumentoEditorial.from_dict(dados)) == antes


def _mudar(documento, sorte):
    """Uma mudança qualquer, das que os comandos fazem no modelo."""
    elementos = documento.elements
    e = sorte.choice(elementos)
    qual = sorte.randrange(9)
    if qual == 0:
        e.propriedades["text"] = f"texto {sorte.random()}"
    elif qual == 1:
        e.propriedades.setdefault("formatos", []).append([0, 1, {"cor": "#123456"}])
    elif qual == 2 and len(elementos) > 2:
        documento.apagar(e.id)
    elif qual == 3:
        me.mover(documento, e.id, sorte.randrange(len(elementos)))
    elif qual == 4:
        me.inserir_diagrama(documento, fen=FEN, indice=sorte.randrange(len(elementos)))
    elif qual == 5:
        e.metadados["marca"] = [sorte.random()]
    elif qual == 6:
        documento.styles["Corpo"]["size"] = sorte.randrange(8, 20)
    elif qual == 7:
        documento.source_revision[0] = str(sorte.random())
        documento.paginas_de_origem[0] = {"colunas": sorte.randrange(1, 4)}
    else:
        documento.folha = replace(documento.folha, cabecalho=str(sorte.random()))
        e.tipo, e.estilo = "note", "Nota"


@pytest.mark.parametrize("semente", range(12))
def test_ir_e_voltar_ao_acaso_da_sempre_o_estado_daquele_passo(semente):
    sorte = random.Random(semente)
    documento = _livro("um", "dois", "três")
    historico = me.HistoricoEditorial(documento)
    estados, agora = [_estado(documento)], 0
    for _ in range(120):
        gesto = sorte.random()
        if gesto < 0.5:
            historico.marcar(agora)
            for _ in range(sorte.randrange(1, 4)):          # o passo composto
                _mudar(documento, sorte)
            del estados[agora + 1:]
            estados.append(_estado(documento))
            agora += 1
        elif gesto < 0.8:
            assert historico.desfazer(agora) == (agora > 0)
            agora = max(0, agora - 1)
        else:
            assert historico.refazer(agora) == (agora < len(estados) - 1)
            agora = min(len(estados) - 1, agora + 1)
        assert _estado(documento) == estados[agora]


# ---------------------------------------------------------------- os comandos, na área

@pytest.fixture
def area(qtbot):
    ws = WorkspaceEdicaoTexto(_livro("a torre\njoga", "a torre volta", "a dama joga"))
    qtbot.addWidget(ws)
    return ws


def _recriar_a_pagina(ws):
    nova = PaginaExtraida(numero=0, blocos=[Paragrafo("relida")])
    ws.substituir_pagina(0, elementos_da_pagina("livro", nova), revisao="nova")


def _selecionar_tudo_e(comando):
    def fazer(ws):
        ws.editor.selectAll()
        comando(ws)
    return fazer


COMPOSTOS = {
    "substituir no livro": lambda ws: ws.localizador.substituir_tudo("torre", "rainha"),
    "recriar a página": _recriar_a_pagina,
    "recriar o livro": lambda ws: ws.substituir_documento(_livro("x", "y", colunas=2)),
    "quebra de página": lambda ws: ws.insercao.quebra_de_pagina(),
    "tabela": lambda ws: ws.insercao.tabela(2, 3),
    "diagrama": lambda ws: ws.insercao.diagrama(FEN),
    "folha": lambda ws: ws.configurar_folha(cabecalho="Livro"),
    "negrito": _selecionar_tudo_e(lambda ws: ws.caracteres.negrito(True)),
    "alinhar": _selecionar_tudo_e(lambda ws: ws.paragrafos.alinhar("centro")),
    "lista": _selecionar_tudo_e(lambda ws: ws.paragrafos.lista("disc")),
    "juntar as linhas": _selecionar_tudo_e(lambda ws: ws.paragrafos.juntar_linhas()),
}


@pytest.mark.parametrize("nome", COMPOSTOS)
def test_o_comando_composto_e_um_passo_so(area, nome):
    area.sincronizar_pagina()                   # o que o editor normaliza ao ler não é o comando
    antes = _estado(area.documento)
    COMPOSTOS[nome](area)
    depois = _estado(area.documento)
    assert depois != antes
    area.desfazer()
    assert _estado(area.documento) == antes
    assert not area.historico.tem_desfazer
    area.refazer()
    assert _estado(area.documento) == depois


def test_recriar_o_livro_leva_os_dados_de_cada_pagina(area):
    """As colunas da leitura vão à exportação; ficavam as da leitura de antes."""
    antes = area.documento.paginas_de_origem[0]["colunas"]
    area.substituir_documento(_livro("x", "y", colunas=antes + 1))
    assert area.documento.paginas_de_origem[0]["colunas"] == antes + 1
    assert set(area.documento.paginas_de_origem) == {0, 1}
