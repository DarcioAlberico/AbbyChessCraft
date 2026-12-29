"""Passo 1a na janela: projeto só para leitura e fonte que sumiu.

A abertura passa por `JanelaPrincipal.abrir_caminho`, como pela linha de comando. O
leitor com os modelos globais é trocado por um só com os padrões do livro, para o teste
não carregar a rede.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from PySide6.QtWidgets import QFileDialog

from abbychess import gravacao as gv
from abbychess.app.janela import JanelaPrincipal
from abbychess.projeto import ProjetoDeLivro

from tests.ajudantes import _esperar, esperar  # noqa: E402,F401,F811
from tests.ajudantes import _pagina_sintetica  # noqa: E402,F401,F811
from tests.janela_util import atual, boxes, fila, mostrar, pulados, selecao  # noqa: E402,F401


def _instantaneo(pasta: Path) -> dict:
    return {str(p.relative_to(pasta)): (p.stat().st_mtime_ns,
                                        hashlib.sha256(p.read_bytes()).hexdigest())
            for p in sorted(pasta.rglob("*")) if p.is_file()}


def _abrir(app, pasta):  # noqa: F811
    janela = JanelaPrincipal()
    janela.abrir_caminho(str(pasta))
    _esperar(app, janela)
    return janela


def test_o_indice_nao_espera_a_interface_montar_o_espaco(app, projeto_lido, sem_dialogos,  # noqa: F811
                                                         monkeypatch):
    """CA-7.1 (`docs/revisoes/ca-7-1.md`): o índice começa antes do espaço, e uma vez só. Ele
    trabalha em outros processos, e esperar a interface era a maior parte do que ele atrasou."""
    from abbychess.controladores import ControladorDaBusca

    ordem = []
    abrir, espaco = ControladorDaBusca.abrir, JanelaPrincipal._espaco_do_projeto_aberto

    def abrir_o_indice(self):
        ordem.append("indice")
        abrir(self)

    def montar_o_espaco(self):
        ordem.append("espaco")
        espaco(self)

    monkeypatch.setattr(ControladorDaBusca, "abrir", abrir_o_indice)
    monkeypatch.setattr(JanelaPrincipal, "_espaco_do_projeto_aberto", montar_o_espaco)
    janela = _abrir(app, projeto_lido.pasta)
    try:
        assert ordem[:2] == ["indice", "espaco"] and ordem.count("indice") == 1
        assert esperar(janela.busca.pronto.is_set)
        assert sorted(janela.busca.indice) == janela.projeto.resumo.paginas_lidas()
    finally:
        janela.close()


@pytest.mark.parametrize("no_pool", [True, False], ids=["no-pool", "neste-processo"])
def test_o_indice_neste_processo_comeca_depois_do_painel(app, projeto_lido, sem_dialogos,  # noqa: F811
                                                         monkeypatch, no_pool):
    """CA-8.3: montado neste processo, o índice é Python puro e disputa o GIL com a interface
    (de 49 para 416 ms do abrir ao painel de Páginas): ele começa depois que `abrir` volta,
    na próxima volta do laço. No pool de processos ele começa já, sem esperar (CA-7.1)."""
    import threading

    from abbychess import busca as bs

    solta, chamadas = threading.Event(), []

    def construir(fontes, *_a, **_k):
        chamadas.append(sorted(fontes))
        solta.wait(10)
        return {}

    def montando():
        return any(t.name == "indice-da-busca" and t.is_alive() for t in threading.enumerate())

    assert esperar(lambda: not montando())     # nenhum índice de outro teste em voo
    monkeypatch.setattr(bs, "construir", construir)
    monkeypatch.setattr(bs, "MINIMO_DO_POOL", 1)    # a página lida já iria ao pool
    janela = JanelaPrincipal()
    janela.busca.paralelo = no_pool
    try:
        janela.abrir_caminho(str(projeto_lido.pasta))
        assert montando() is no_pool
        solta.set()
        _esperar(app, janela)
        assert esperar(janela.busca.pronto.is_set)
        assert chamadas == [janela.projeto.resumo.paginas_lidas()]   # uma vez só
    finally:
        solta.set()
        janela.close()


def test_versao_mais_nova_abre_so_para_leitura_e_nada_e_gravado(app, projeto_lido,  # noqa: F811
                                                               sem_dialogos):
    arquivo = projeto_lido.pasta / "projeto.json"
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    dados["versao"] = 99
    arquivo.write_text(json.dumps(dados), encoding="utf-8")
    antes = _instantaneo(projeto_lido.pasta)

    janela = _abrir(app, projeto_lido.pasta)
    try:
        assert janela.projeto.somente_leitura and "só leitura" in janela.windowTitle()
        assert any("só para leitura" in a for a in sem_dialogos)
        assert boxes(janela)                              # a página aparece
        mostrar(janela, 0)
        janela.treino.campo.setText("z")
        janela.treino.pedir_so_corrigir()                     # muda na tela, não no disco
        janela.areas.desenhar(1, 1, 60, 60)              # nem a área nova
        from abbychess.projeto import Limiares

        # Vale na sessão, não no disco.
        janela.pagina.padroes_do_livro.aplicar_limiares(Limiares(revisao=0.5))
        assert "nesta sessão" in janela.statusBar().currentMessage()
        janela.ir_para_pagina(0)                         # a troca de página grava, se puder
        assert _instantaneo(projeto_lido.pasta) == antes
    finally:
        janela.close()
    assert _instantaneo(projeto_lido.pasta) == antes     # fechar também não grava
    assert not gv.protegida(projeto_lido.pasta)          # e solta a trava


def test_fonte_sumida_e_pedida_e_conferida(app, projeto_lido, sem_dialogos, tmp_path,  # noqa: F811
                                         monkeypatch):
    guardada = tmp_path / "longe" / "a-fonte.png"
    guardada.parent.mkdir()
    projeto_lido.fonte.rename(guardada)
    errada = _pagina_sintetica(tmp_path / "longe" / "outra.png", ("xyz",))
    respostas = iter([str(errada), str(guardada)])
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        lambda *a, **k: (next(respostas), ""))

    janela = _abrir(app, projeto_lido.pasta)
    try:
        assert janela.projeto is not None and janela.projeto.fonte == guardada.resolve()
        assert any("não é a fonte" in a for a in sem_dialogos)    # a primeira foi recusada
        assert boxes(janela)
    finally:
        janela.close()


def test_fonte_sumida_e_cancelada_nao_abre(app, projeto_lido, sem_dialogos, tmp_path,  # noqa: F811
                                          monkeypatch):
    # Fora das pastas onde a abertura procura pelo SHA-256: renomeada ao lado, seria achada.
    (tmp_path / "longe").mkdir()
    projeto_lido.fonte.rename(tmp_path / "longe" / "sumiu.png")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: ("", ""))
    janela = _abrir(app, projeto_lido.pasta)
    try:
        assert janela.projeto is None
    finally:
        janela.close()


def test_cancelar_a_fonte_de_outro_projeto_mantem_o_aberto(app, projeto_lido, sem_dialogos,  # noqa: F811
                                                         tmp_path, monkeypatch):
    janela = _abrir(app, projeto_lido.pasta)
    try:
        aberto = janela.projeto
        segundo = ProjetoDeLivro.criar(tmp_path / "outros", "Segundo",
                                       _pagina_sintetica(tmp_path / "segunda.png", ("xyz",)))
        (tmp_path / "longe").mkdir()
        segundo.fonte.rename(tmp_path / "longe" / "sumiu.png")
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: ("", ""))
        janela.abrir_caminho(str(segundo.pasta))
        _esperar(app, janela)
        assert janela.projeto is aberto and boxes(janela)
        janela.ir_para_pagina(0)                        # e ainda grava normalmente
    finally:
        janela.close()


def test_fonte_achada_sozinha_e_avisada(app, projeto_lido, sem_dialogos):  # noqa: F811
    projeto_lido.fonte.rename(projeto_lido.fonte.with_name("renomeada.png"))
    janela = _abrir(app, projeto_lido.pasta)
    try:
        assert janela.projeto.fonte.name == "renomeada.png"
        assert any("foi achada" in a for a in sem_dialogos)
    finally:
        janela.close()


def test_so_leitura_com_fonte_sumida_acha_pela_memoria_e_nao_grava(app, projeto_lido,  # noqa: F811
                                                                  sem_dialogos):
    arquivo = projeto_lido.pasta / "projeto.json"
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    dados["versao"] = 99
    arquivo.write_text(json.dumps(dados), encoding="utf-8")
    projeto_lido.fonte.rename(projeto_lido.fonte.with_name("renomeada.png"))
    antes = _instantaneo(projeto_lido.pasta)
    janela = _abrir(app, projeto_lido.pasta)
    try:
        assert janela.projeto.somente_leitura and boxes(janela)
        assert janela.projeto.fonte.name == "renomeada.png"
    finally:
        janela.close()
    assert _instantaneo(projeto_lido.pasta) == antes


def test_falha_ao_abrir_nao_deixa_a_pasta_travada(app, projeto_lido, sem_dialogos,  # noqa: F811
                                                monkeypatch):
    arquivo = projeto_lido.pasta / "projeto.json"
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    dados["versao"] = 99
    arquivo.write_text(json.dumps(dados), encoding="utf-8")
    janela = JanelaPrincipal()

    def quebrar(*_a):
        raise RuntimeError("falha no meio da abertura")

    monkeypatch.setattr(janela, "trocar_projeto", quebrar)
    try:
        with pytest.raises(RuntimeError):
            janela.abrir(ProjetoDeLivro.abrir(projeto_lido.pasta))
        assert not gv.protegida(projeto_lido.pasta)
    finally:
        janela.close()


def test_limiares_que_nao_gravam_avisam_e_nao_dizem_gravados(app, projeto_lido,  # noqa: F811
                                                            sem_dialogos, monkeypatch):
    from abbychess.projeto import Limiares

    janela = _abrir(app, projeto_lido.pasta)
    try:
        def falhar(*_args):
            raise PermissionError("disco")

        monkeypatch.setattr(gv, "gravar_bytes", falhar)
        janela.pagina.padroes_do_livro.aplicar_limiares(Limiares(revisao=0.5))
        assert any("não foram gravados" in a for a in sem_dialogos)
        assert janela.statusBar().currentMessage() == ("Limiares aplicados nesta sessão "
                                                       "(não foram gravados).")
    finally:
        monkeypatch.undo()
        janela.close()
