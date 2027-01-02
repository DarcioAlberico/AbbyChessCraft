"""O lote pelo condutor (SPEC §11, §4.6): as regras de quem escreve.

Sem servidor, o condutor lê cada página numa tarefa do executor (aqui, o `ExecutorManual`,
que deixa o teste escolher quando a leitura termina); com o servidor falso
(`tests/servidor_falso.py`), numa thread, e o teste segura a leitura para editar no meio.
Ele grava na thread de quem chama. Os casos:
a página aberta e suja não é sobrescrita (CA-11.4), nem a verificada ou mudada enquanto o
servidor a lia (aberta ou não); a verificada é pulada (CA-8.5);
cancelar e retomar não lê página duas vezes (CA-11.5); o "refazer" guarda a página de
antes e "Voltar ao estado antes do lote" a devolve idêntica (CA-4.8, a parte do lote); e
as edições não são recusadas durante o lote.
"""

from __future__ import annotations

import hashlib
import json

import pytest

from abbychess import livro as lv
from abbychess import pagina as pg
from abbychess.controlador import ControladorDePagina, Eventos
from abbychess.controlador_do_livro import ControladorDoLivro
from abbychess.leitor import FONTE_MANUAL, LeitorDoLivro
from abbychess.modelo import VERIFICADA
from abbychess.projeto import ProjetoDeLivro

from tests.ajudantes import ExecutorManual, esperar  # noqa: E402,F401,F811
from tests.ajudantes import pdf_sintetico  # noqa: E402,F401,F811


@pytest.fixture(scope="module")
def _pdf(tmp_path_factory):
    """O PDF de três páginas, um para o módulo (os projetos só o leem)."""
    return pdf_sintetico(tmp_path_factory.mktemp("pdf"))


@pytest.fixture
def projeto(tmp_path, _pdf):
    projeto = ProjetoDeLivro.criar(tmp_path / "livros", "Lote", _pdf)
    yield projeto
    projeto.fechar()


@pytest.fixture
def ctl(projeto):
    executor = ExecutorManual()
    pagina = ControladorDePagina(Eventos(), executar=executor)
    pagina.ligar(projeto, pg.FonteDePaginas(projeto.fonte),
                 LeitorDoLivro(projeto.pasta_de_padroes, limiares=projeto.dados.limiares))
    pagina.ir_para(0)
    livro = ControladorDoLivro(pagina)
    livro.executor = executor
    livro.fins = []
    pagina.eventos.ligar("lote_terminou", lambda mensagem, resultado: livro.fins.append(resultado))
    return livro


def _sem_hora(dados: bytes) -> dict:
    bruto = json.loads(dados)
    bruto.pop("gravado_em")
    return bruto


def _hash(projeto, indice) -> str:
    pid = projeto.ordem.pid_em(indice)
    return hashlib.sha256(projeto._arquivo_v2(pid).read_bytes()).hexdigest()


def test_ca_9_4_o_projeto_novo_le_a_amostra_e_guarda_a_saude(ctl, projeto):
    projeto.dados.extras.update(amostra_guiada_pendente=True, intervalo_do_corpo=[0, 2])
    projeto.salvar()
    terminou = []
    ctl.eventos.ligar("amostra_terminou", lambda paginas: terminou.append(tuple(paginas)))

    assert ctl.iniciar_amostra_guiada()
    assert not ctl.iniciar_amostra_guiada()       # uma abertura não agenda a amostra duas vezes
    ctl.executor.tudo()

    assert terminou == [(0, 1, 2)]
    saude = lv.saude(projeto, padroes=4)
    assert saude.paginas == (0, 1, 2)
    assert saude.pendentes_antes == saude.pendentes_agora > 0
    assert saude.padroes == 4 and not saude.pode_reconhecer_o_livro


def test_amostra_cancelada_fica_pendente_para_a_proxima_abertura(ctl, projeto):
    projeto.dados.extras.update(amostra_guiada_pendente=True, intervalo_do_corpo=[0, 2])
    projeto.salvar()
    terminou = []
    ctl.eventos.ligar("amostra_terminou", lambda paginas: terminou.append(tuple(paginas)))

    assert ctl.iniciar_amostra_guiada()
    ctl.cancelar()
    ctl.executor.tudo()

    assert terminou == []
    assert projeto.dados.extras["amostra_guiada_pendente"] is True


def _com_a_amostra_da_primeira_pagina(ctl, projeto):
    projeto.dados.extras.update(amostra_guiada_pendente=True, intervalo_do_corpo=[0, 2],
                                candidatos_da_amostra_guiada=[0])
    projeto.salvar()
    assert ctl.iniciar_amostra_guiada()
    ctl.executor.tudo()
    projeto.dados.extras[lv.CHAVE_DOS_CANDIDATOS_DA_AMOSTRA] = [0, 1, 2]


def test_aumentar_a_amostra_junta_as_paginas_novas_e_guarda_os_pendentes(ctl, projeto):
    _com_a_amostra_da_primeira_pagina(ctl, projeto)
    antes = lv.saude(projeto)
    aumentou, terminou, mensagens = [], [], []
    ctl.eventos.ligar("amostra_aumentou", aumentou.append)
    ctl.eventos.ligar("amostra_terminou", terminou.append)
    ctl.eventos.ligar("mensagem", lambda texto, *_: mensagens.append(texto))

    assert ctl.livres_para_a_amostra() == [1, 2]
    assert ctl.aumentar_a_amostra(1)
    assert not ctl.aumentar_a_amostra(1)                  # o lote delas ainda roda
    ctl.executor.tudo()
    assert aumentou == [(2,)] and terminou == []          # a mais longe; sem trocar de página
    saude = lv.saude(projeto)
    assert saude.paginas == (0, 2)
    assert "entraram as páginas 3, com" in mensagens[-1]
    assert saude.por_pagina[0] == antes.por_pagina[0]
    assert saude.por_pagina[1][1] == saude.por_pagina[1][2] > 0

    assert ctl.aumentar_a_amostra(5)
    ctl.executor.tudo()
    assert lv.saude(projeto).paginas == (0, 1, 2)
    assert ctl.livres_para_a_amostra() == [] and not ctl.aumentar_a_amostra(1)


def test_a_amostra_nao_muda_com_o_lote_rodando_nem_so_para_leitura(ctl, projeto):
    _com_a_amostra_da_primeira_pagina(ctl, projeto)
    assert ctl.aumentar_a_amostra(1)
    assert "lote" in ctl.por_que_nao_tirar_da_amostra([0])
    ctl.executor.tudo()
    assert ctl.por_que_nao_tirar_da_amostra([0]) == ""
    assert "ao menos uma" in ctl.por_que_nao_tirar_da_amostra([0, 2])
    projeto.somente_leitura = True
    assert "leitura" in ctl.por_que_nao_tirar_da_amostra([0])
    projeto.somente_leitura = False


def test_a_pagina_a_mais_cancelada_nao_entra_na_amostra(ctl, projeto):
    _com_a_amostra_da_primeira_pagina(ctl, projeto)
    assert ctl.aumentar_a_amostra(2)
    ctl.cancelar()
    ctl.executor.tudo()
    assert lv.saude(projeto).paginas == (0,)
    assert not projeto.dados.extras["amostra_guiada_pendente"]
    ctl.reconhecer([1], refazer=False)                    # o lote seguinte é um lote comum
    ctl.executor.tudo()
    assert lv.saude(projeto).paginas == (0,)


def test_amostra_guiada_usa_apenas_as_paginas_que_ficaram_para_ocr(ctl, projeto):
    projeto.dados.extras.update(
        amostra_guiada_pendente=True,
        candidatos_da_amostra_guiada=[1, 2],
        intervalo_do_corpo=[0, 2],
    )
    projeto.salvar()
    terminou = []
    ctl.eventos.ligar("amostra_terminou", lambda paginas: terminou.append(tuple(paginas)))

    assert ctl.iniciar_amostra_guiada()
    ctl.executor.tudo()

    assert terminou == [(1, 2)]
    assert projeto.resumo.paginas_lidas() == [1, 2]


def test_o_lote_le_e_grava_as_paginas_e_a_aberta_aparece(ctl, projeto):
    ctl.reconhecer([0, 1, 2], refazer=False)
    assert ctl.lote_rodando
    ctl.executor.tudo()
    [resultado] = ctl.fins
    assert resultado.lidas == [0, 1, 2] and not ctl.lote_rodando
    assert projeto.resumo.paginas_lidas() == [0, 1, 2]
    assert ctl.pagina.boxes                               # a página aberta, já com os glifos


def test_ca_11_4_a_pagina_aberta_e_suja_nao_e_sobrescrita(ctl, projeto):
    p = ctl.pagina
    ctl.reconhecer([0], refazer=False)
    ctl.executor.tudo()
    projeto.paginas_em_memoria.descarregar(10)
    antes = _hash(projeto, 0)
    p.escolher(p.gids[0])
    p.corrigir("Z")                                       # a aberta, com um passo no desfazer
    projeto.paginas_em_memoria.descarregar(10)
    gravado = _hash(projeto, 0)
    assert gravado != antes
    ctl.reconhecer([0, 1], refazer=True)
    ctl.executor.tudo()
    resultado = ctl.fins[-1]
    assert resultado.reler_depois == [0] and resultado.lidas == [1]
    projeto.paginas_em_memoria.descarregar(10)
    assert _hash(projeto, 0) == gravado                   # o arquivo não mudou
    assert p.box(p.gids[0]).char == "Z"


def test_a_pagina_aberta_nao_sai_do_cache_num_lote_maior_que_ele(ctl, projeto, monkeypatch):
    """CA-Q-P3: o lote de mais páginas que o cache (aqui o cache de 1 e o lote de 3) não
    despeja a página aberta e limpa: o lote que a relê depois mostra a leitura nova na
    janela, e a correção seguinte, feita lá, não a apaga do disco."""
    from abbychess import lote
    from abbychess import cache_do_projeto as modulo

    p = ctl.pagina
    ctl.reconhecer([0], refazer=False)
    ctl.executor.tudo()
    projeto.paginas_em_memoria.descarregar(10)
    monkeypatch.setattr(modulo, "PAGINAS_EM_MEMORIA", 1)
    ctl.reconhecer([1, 2], refazer=False)
    ctl.executor.tudo()

    ler_pagina = lote.sl.ler_pagina

    def outra_leitura(*args, **kwargs):          # a releitura acha outra letra no 1º glifo
        lida = ler_pagina(*args, **kwargs)
        lida.boxes[0].char = "W"
        return lida

    monkeypatch.setattr(lote.sl, "ler_pagina", outra_leitura)
    primeiro, segundo = p.gids[0], p.gids[1]
    ctl.reconhecer([0], refazer=True)
    ctl.executor.tudo()
    assert ctl.fins[-1].lidas == [0]
    assert p.box(primeiro).char == "W"           # a janela mostra o que o lote leu
    p.escolher(segundo)
    p.corrigir("Z")
    projeto.paginas_em_memoria.descarregar(10)
    gravada = {b.gid: b.entry.char for b in ProjetoDeLivro.abrir(projeto.pasta)
               .carregar_modelo(0).boxes}
    assert (gravada[primeiro], gravada[segundo]) == ("W", "Z")


def test_sem_servidor_a_edicao_espera_a_pagina_do_lote_e_vale_depois(ctl, projeto):
    """Sem servidor, a leitura do lote prende o leitor da interface: a edição pedida no meio
    entra na fila e roda depois da página (com o servidor, roda na hora, e a página vai
    para "reler depois": `tests/test_servidor_janela.py`)."""
    p = ctl.pagina
    ctl.reconhecer([0], refazer=False)
    ctl.executor.tudo()
    ctl.reconhecer([0], refazer=True)
    fim = ctl.executor.comecar()                          # o lote leu; a gravação não veio
    p.escolher(p.gids[0])
    p.corrigir("Q")                                       # não é recusada: espera a vez
    fim()
    ctl.executor.tudo()
    assert ctl.fins[-1].lidas == [0]
    assert p.box(p.gids[0]).char == "Q"


def test_ca_8_5_o_lote_pula_as_verificadas_mesmo_com_refazer(ctl, projeto):
    ctl.reconhecer([0, 1], refazer=False)
    ctl.executor.tudo()
    projeto.paginas_em_memoria.descarregar(10)                               # o gravador não passa por cima
    pagina = projeto.carregar_modelo(1)
    pagina.estado = VERIFICADA
    projeto.salvar_modelo(pagina)
    ctl.reconhecer([0, 1, 2], refazer=True)
    ctl.executor.tudo()
    resultado = ctl.fins[-1]
    assert resultado.verificadas == [1] and resultado.lidas == [0, 2]


def test_ca_11_5_cancelar_e_retomar_le_cada_pagina_uma_vez(ctl, projeto):
    lidas = []
    ctl.eventos.ligar("pagina_do_lote", lidas.append)
    ctl.reconhecer([0, 1, 2], refazer=True)
    fim = ctl.executor.comecar()
    fim()                                                 # a página 1 entrou
    fim = ctl.executor.comecar()                          # a 2 foi lida…
    ctl.cancelar()                                        # …e o cancelamento chega antes
    fim()                                                 # ela grava (a leitura acabou)
    ctl.executor.tudo()
    assert ctl.fins[-1].cancelado and ctl.pode_retomar
    assert ctl.restante == ([2], True)
    ctl.retomar()
    ctl.executor.tudo()
    assert lidas == [0, 1, 2] and not ctl.pode_retomar     # a união, sem repetir


def test_cancelar_no_meio_da_leitura_deixa_a_pagina_como_estava(ctl, projeto):
    ctl.reconhecer([0], refazer=False)
    ctl.executor.tudo()
    projeto.paginas_em_memoria.descarregar(10)
    antes = _hash(projeto, 0)
    ctl.reconhecer([0], refazer=True)
    ctl.cancelar()                                        # antes de a leitura começar
    ctl.executor.tudo()
    assert ctl.fins[-1].cancelado and ctl.fins[-1].lidas == []
    projeto.paginas_em_memoria.descarregar(10)
    assert _hash(projeto, 0) == antes and ctl.restante == ([0], True)


def test_ca_4_8_voltar_ao_estado_antes_do_lote_devolve_o_json_copiado(ctl, projeto):
    p = ctl.pagina
    ctl.reconhecer([0, 1], refazer=False)
    ctl.executor.tudo()
    p.ir_para(1)
    p.escolher(p.gids[1])
    p.corrigir("W")                                       # manual: o refazer o mantém (§4.6)
    p.ir_para(0)                                          # a 1 não está aberta: o lote a relê
    p.escolher(p.gids[0])
    p.leitura.ensinar("a")                                        # o lote lê os "a" da 1 pelo padrão
    ctl.executor.tudo()
    projeto.paginas_em_memoria.descarregar(10)
    copia_esperada = (projeto.pasta / "paginas" / f"p{projeto.ordem.pid_em(1)}.json").read_bytes()
    assert not any(b.entry.source == "livro" for b in projeto.carregar_modelo(1).boxes)
    ctl.reconhecer([1], refazer=True)
    ctl.executor.tudo()
    assert ctl.fins[-1].lidas == [1]
    projeto.paginas_em_memoria.descarregar(10)
    pid = projeto.ordem.pid_em(1)
    copia = projeto.pasta / "paginas" / ".antes-do-lote" / f"p{pid}.json"
    relida = projeto.carregar_modelo(1)
    assert any(b.entry.char == "W" and b.entry.source == FONTE_MANUAL for b in relida.boxes)
    assert any(b.entry.source == "livro" for b in relida.boxes)      # a releitura mudou algo
    guardado = copia.read_bytes()
    assert _sem_hora(guardado) == _sem_hora(copia_esperada)     # a página de antes do lote

    p.ir_para(1)
    p.escolher(p.gids[2])
    p.corrigir("Z")                                       # editada depois do lote
    recusas = []
    p.eventos.ligar("recusa", lambda refazer, texto: recusas.append(texto))
    ctl.voltar_ao_antes_do_lote()
    projeto.paginas_em_memoria.descarregar(10)
    assert (projeto.pasta / "paginas" / f"p{pid}.json").read_bytes() == guardado
    assert not copia.exists() and not projeto.antes_do_lote.tem(1)
    assert not any(b.source == "livro" for b in p.boxes)       # a aberta mostra a de antes
    assert any(b.char == "W" for b in p.boxes) and not any(b.char == "Z" for b in p.boxes)
    p.desfazedor.desfazer()                                          # o "Z" não está mais lá: recusa
    assert recusas and "Corrigir para 'Z'" in recusas[0]


def test_voltar_ao_antes_do_lote_nao_grava_no_projeto_so_de_leitura(ctl, projeto):
    p = ctl.pagina
    ctl.reconhecer([0], refazer=False)
    ctl.executor.tudo()
    p.ir_para(1)
    ctl.reconhecer([0], refazer=True)
    ctl.executor.tudo()
    projeto.paginas_em_memoria.descarregar(10)
    p.ir_para(0)
    antes = _hash(projeto, 0)
    avisos = []
    p.eventos.ligar("aviso", lambda titulo, texto: avisos.append(texto))
    projeto.somente_leitura = True
    ctl.voltar_ao_antes_do_lote()
    assert avisos and "só para leitura" in avisos[0]
    assert _hash(projeto, 0) == antes and projeto.antes_do_lote.tem(0)


# ----------------------------------------------------------------------
# Com o servidor (o falso, no mesmo processo): a leitura numa thread, a gravação aqui
# ----------------------------------------------------------------------

@pytest.fixture
def com_servidor(ctl, projeto, monkeypatch):
    from tests import servidor_falso

    monkeypatch.setenv("ABBY_FALSO_MS_POR_GLIFO", "0")
    servidor = servidor_falso.ServidorFalso(projeto.pasta_de_padroes, projeto.dados.limiares)
    fila = servidor_falso.ligar(ctl.pagina, servidor)
    ctl.reconhecer([0, 1], refazer=False)                # as duas, lidas pelo servidor
    servidor_falso.entregar(fila, esperar_por=1)
    servidor_falso.entregar(fila, esperar_por=1)
    assert ctl.fins[-1].lidas == [0, 1]
    ctl.pagina.ir_para(0)
    return servidor, fila


def test_g2_a_pagina_verificada_durante_a_leitura_continua_verificada(ctl, projeto,
                                                                      com_servidor):
    from tests.servidor_falso import entregar

    servidor, fila = com_servidor
    p = ctl.pagina
    servidor.segurar.clear()
    ctl.reconhecer([0], refazer=True)
    p.verificar()                                         # Ctrl+T: verifica a 0 e abre a 1
    assert p.indice == 1 and projeto.resumo.estado_da_pagina(0) == VERIFICADA
    servidor.segurar.set()
    entregar(fila, esperar_por=1)
    assert ctl.fins[-1].verificadas == [0] and ctl.fins[-1].lidas == []
    assert projeto.resumo.estado_da_pagina(0) == VERIFICADA


def test_g2_a_correcao_feita_durante_a_leitura_numa_pagina_deixada_fica(ctl, projeto,
                                                                       com_servidor):
    from tests.servidor_falso import entregar

    servidor, fila = com_servidor
    p = ctl.pagina
    servidor.segurar.clear()
    ctl.reconhecer([0], refazer=True)
    gid = p.gids[3]
    p.escolher(gid)
    p.corrigir("Q")                                       # na hora: o lote está no servidor
    p.ir_para(1)                                          # e a página é deixada
    servidor.segurar.set()
    entregar(fila, esperar_por=1)
    assert ctl.fins[-1].reler_depois == [0] and ctl.fins[-1].lidas == []
    corrigido = projeto.carregar_modelo(0).box(gid).entry
    assert (corrigido.char, corrigido.source) == ("Q", FONTE_MANUAL)
    p.ir_para(0)
    p.desfazedor.desfazer()                                          # o Ctrl+Z dela continua valendo
    assert projeto.carregar_modelo(0).box(gid).entry.char != "Q"


def test_o_lote_deixa_para_depois_a_pagina_com_um_f5_em_voo(ctl, projeto, com_servidor,
                                                             monkeypatch):
    """CA-Q-C2: com o servidor, o lote grava pela fila da interface, fora do executor. Um F5
    da página aberta já leu e espera o `pronto`; o lote que termina a mesma página nesse meio
    a deixa para reler depois (vale o comando do usuário), e o Ctrl+Z do F5 volta à página de
    antes dele, sem desfazer nem misturar uma leitura do lote."""
    from abbychess import lote
    from tests.servidor_falso import entregar

    _servidor, fila = com_servidor
    p = ctl.pagina
    gid = p.gids[0]
    antes = p.box(gid).char
    p.leitura.reconhecer()
    fim_do_f5 = ctl.executor.comecar()                    # o F5 leu; o pronto não veio
    ler_pagina = lote.sl.ler_pagina

    def outra_leitura(*args, **kwargs):                  # o lote acha outra letra no 1º glifo
        lida = ler_pagina(*args, **kwargs)
        lida.boxes[0].char = "W"
        return lida

    monkeypatch.setattr(lote.sl, "ler_pagina", outra_leitura)
    ctl.reconhecer([0], refazer=True)
    entregar(fila, esperar_por=1)
    fim_do_f5()
    ctl.executor.tudo()
    assert ctl.fins[-1].reler_depois == [0] and ctl.fins[-1].lidas == []
    assert p.box(gid).char != "W"
    p.desfazedor.desfazer()
    assert p.box(gid).char == antes
    projeto.paginas_em_memoria.descarregar(10)
    assert ProjetoDeLivro.abrir(projeto.pasta).carregar_modelo(0).box(gid).entry.char == antes


def test_a_procedencia_volta_do_servidor_com_a_leitura(ctl, projeto, com_servidor):
    from tests.servidor_falso import entregar

    servidor, fila = com_servidor
    p = ctl.pagina
    p.escolher(p.gids[0])
    p.leitura.ensinar("a")                                        # o padrão vai ao servidor
    ctl.executor.tudo()
    ctl.reconhecer([1], refazer=True)
    entregar(fila, esperar_por=1)
    pela_amostra = [b for b in projeto.carregar_modelo(1).boxes if b.entry.source == "livro"]
    assert pela_amostra and all(b.amostra for b in pela_amostra)


def test_o_glifo_aguardando_que_volta_no_refazer_e_lido_e_o_desfazer_vale(ctl, projeto,
                                                                         com_servidor):
    from abbychess import pagina as pg
    from tests.servidor_falso import entregar

    servidor, fila = com_servidor
    p = ctl.pagina
    p.leitor.aguardar = True                              # a interface só com os padrões
    p.leitor.ocr = None
    b = p.box(p.gids[0])
    antes = len(p.gids)
    p.marcar(b.x1 - 1, b.y1 - 1, b.x2 + 1, b.y2 + 1)
    gid = p.atual
    assert pg.aguardando(p.box(gid))
    p.desfazedor.desfazer()                                          # antes de a leitura chegar
    p.desfazedor.refazer()
    assert pg.aguardando(p.box(gid))
    entregar(fila, esperar_por=1)                         # a leitura do primeiro pedido
    assert p.box(gid).char == "x"
    assert p.historico.proximo_a_desfazer == "Marcar glifo"
    recusas = []
    p.eventos.ligar("recusa", lambda refazer, texto: recusas.append(texto))
    p.desfazedor.desfazer()                                          # a leitura não impede o desfazer
    assert not recusas and gid not in p.gids and len(p.gids) == antes
    p.desfazedor.refazer()
    entregar(fila, esperar_por=1)
    assert p.box(gid).char == "x"


def test_abrir_a_pagina_com_aguardando_le_fora_do_desfazer(ctl, projeto, com_servidor):
    from dataclasses import replace

    from tests.servidor_falso import entregar

    servidor, fila = com_servidor
    p = ctl.pagina
    p.escolher(p.gids[0])
    p.corrigir("k")
    p.desfazedor.desfazer()                                          # algo para refazer
    pagina = projeto.carregar_modelo(1)
    pagina.boxes = [replace(b, entry=replace(b.entry, char="", source="", confidence=0.0))
                    if k == 0 else b for k, b in enumerate(pagina.boxes)]
    projeto.salvar_modelo(pagina)                         # um glifo da 1 ficou aguardando
    p.ir_para(1)
    entregar(fila, esperar_por=1)
    assert p.boxes[0].char == "x"
    assert p.historico.proximo_a_refazer == "Corrigir para 'k'"     # o refazer ficou


def _marcado_aguardando(p):
    """Marca de novo o primeiro glifo da página aberta, que fica aguardando o servidor (a
    interface só com os padrões); devolve o gid dele."""
    from abbychess import pagina as pg

    p.leitor.aguardar = True
    p.leitor.ocr = None
    b = p.box(p.gids[0])
    p.marcar(b.x1 - 1, b.y1 - 1, b.x2 + 1, b.y2 + 1)
    assert pg.aguardando(p.box(p.atual))
    return p.atual


def test_a_leitura_do_aguardando_entra_no_marcar_e_o_refazer_o_traz_lido(ctl, projeto,
                                                                          com_servidor):
    from tests.servidor_falso import entregar

    servidor, fila = com_servidor
    p = ctl.pagina
    gid = _marcado_aguardando(p)
    entregar(fila, esperar_por=1)
    assert p.box(gid).char == "x"
    pedidos = len(servidor.pedidos)
    p.desfazedor.desfazer()
    p.desfazedor.refazer()
    assert p.box(gid).char == "x" and len(servidor.pedidos) == pedidos   # sem pedir de novo


def test_a_leitura_do_aguardando_nao_passa_por_cima_da_correcao(ctl, projeto, com_servidor):
    from tests.servidor_falso import entregar

    servidor, fila = com_servidor
    p = ctl.pagina
    gid = _marcado_aguardando(p)
    p.corrigir("k")                                       # antes de a leitura chegar
    entregar(fila, esperar_por=1)
    assert p.box(gid).char == "k"
    assert p.historico.proximo_a_desfazer == "Corrigir para 'k'"


def test_a_leitura_do_aguardando_que_falha_deixa_o_glifo_aguardando(ctl, projeto, com_servidor,
                                                                     monkeypatch, caplog):
    import logging

    from abbychess import pagina as pg
    from abbychess import servidor_de_leitura as sl
    from tests.servidor_falso import entregar

    def falhar(*_a, **_k):
        raise RuntimeError("o modelo não carregou")

    servidor, fila = com_servidor
    monkeypatch.setattr(sl, "ler_recortes", falhar)
    p = ctl.pagina
    with caplog.at_level(logging.WARNING, logger="abbychess.ponte_de_leitura"):
        gid = _marcado_aguardando(p)
        entregar(fila, esperar_por=1)
    assert pg.aguardando(p.box(gid)) and not p.leitura.lendo
    assert any("o modelo não carregou" in r.getMessage() for r in caplog.records)


def test_com_o_servidor_parado_os_comandos_avisam_e_nao_leem(ctl, projeto, com_servidor):
    servidor, fila = com_servidor
    p = ctl.pagina
    mensagens = []
    p.eventos.ligar("mensagem", lambda texto, ms: mensagens.append(texto))
    servidor.desistiu = True
    pedidos = len(servidor.pedidos)
    p.leitura.reconhecer()
    p.leitura.reler_pendentes()
    assert len(servidor.pedidos) == pedidos and not ctl.executor.fila
    assert sum("Reabra o projeto" in m for m in mensagens) == 2


def test_o_lote_sincrono_de_centenas_de_paginas_nao_aninha_a_pilha(projeto, monkeypatch):
    """O executor síncrono (as ferramentas) termina cada página dentro da chamada que a
    pediu: o laço do condutor não pode se aninhar, ou um livro grande estouraria a pilha."""
    from abbychess import lote
    from abbychess import servidor_de_leitura as sl

    monkeypatch.setattr(lote.sl, "ler_pagina", lambda *a, **k: sl.PaginaLida([], [], [], None))
    monkeypatch.setattr(projeto.antes_do_lote, "guardar", lambda pagina: None)   # o disco, não
    pagina = ControladorDePagina(Eventos())
    pagina.ligar(projeto, pg.FonteDePaginas(projeto.fonte),
                 LeitorDoLivro(projeto.pasta_de_padroes, limiares=projeto.dados.limiares))
    fins = []
    condutor = lote.CondutorDoLote(pagina, [0, 1, 2] * 84, refazer=True, ao_fim=fins.append)
    condutor.comecar()
    assert len(fins[0].lidas) == 252


def test_voltar_ao_antes_do_lote_durante_a_releitura_nao_e_sobrescrito(ctl, projeto,
                                                                       com_servidor):
    from tests.servidor_falso import entregar

    servidor, fila = com_servidor
    p = ctl.pagina
    ctl.reconhecer([0], refazer=True)                    # a cópia de antes
    entregar(fila, esperar_por=1)
    servidor.segurar.clear()
    ctl.reconhecer([0], refazer=True)                    # outro lote, relendo a 0
    ctl.voltar_ao_antes_do_lote()
    servidor.segurar.set()
    entregar(fila, esperar_por=1)
    assert ctl.fins[-1].reler_depois == [0] and p.historico.versao(p.modelo.pid) == 1


def test_o_que_falta_retomar_fica_no_projeto_e_volta_ao_reabrir(ctl, projeto):
    from abbychess.controlador_do_livro import ARQUIVO_DO_LOTE

    ctl.reconhecer([0, 1, 2], refazer=True)
    fim = ctl.executor.comecar()
    fim()
    ctl.cancelar()
    ctl.executor.tudo()
    arquivo = projeto.pasta / ARQUIVO_DO_LOTE
    # Por pid desde a v3 (§12.4): no projeto novo, o pid da página é a posição dela.
    assert json.loads(arquivo.read_text(encoding="utf-8")) == {
        "paginas": [projeto.ordem.pid_em(1), projeto.ordem.pid_em(2)], "refazer": True,
        "reler_depois": [], "pids": True}
    p = ctl.pagina                                        # reabre o projeto
    ctl.usar(projeto, p.fonte, p.leitor)
    assert ctl.restante == ([1, 2], True) and ctl.pode_retomar
    ctl.retomar()
    ctl.executor.tudo()
    assert ctl.fins[-1].lidas == [1, 2]
    assert not arquivo.exists() and ctl.restante is None


def test_o_lote_a_retomar_gravado_por_posicao_volta_sem_as_de_fora_do_livro(ctl, projeto):
    """O `lote.json` da v2 é por posição (sem "pids"): as páginas fora do livro saem."""
    from abbychess.controlador_do_livro import ARQUIVO_DO_LOTE

    (projeto.pasta / ARQUIVO_DO_LOTE).write_text(json.dumps(
        {"paginas": [1, 2, 7], "refazer": False, "reler_depois": [0, 9]}), encoding="utf-8")
    p = ctl.pagina                                        # reabre o projeto
    ctl.usar(projeto, p.fonte, p.leitor)
    assert ctl.restante == ([1, 2], False) and ctl.reler_depois == [0] and ctl.pode_retomar


def test_o_lote_a_retomar_ilegivel_nao_impede_abrir(ctl, projeto, caplog):
    import logging

    from abbychess.controlador_do_livro import ARQUIVO_DO_LOTE

    (projeto.pasta / ARQUIVO_DO_LOTE).write_text('{"paginas": [1', encoding="utf-8")
    p = ctl.pagina
    with caplog.at_level(logging.WARNING, logger="abbychess.controlador_do_livro"):
        ctl.usar(projeto, p.fonte, p.leitor)
    assert ctl.restante is None and ctl.reler_depois == [] and not ctl.pode_retomar
    assert any("não abriu" in r.getMessage() for r in caplog.records)


def test_o_servidor_que_desiste_para_o_lote_e_retomar_vale_ao_reabrir(ctl, projeto,
                                                                      com_servidor):
    from tests import servidor_falso

    servidor, fila = com_servidor
    servidor.segurar.clear()
    ctl.reconhecer([0, 1], refazer=True)
    servidor.derrubar()                                   # a segunda queda
    servidor_falso.entregar(fila, esperar_por=1)
    resultado = ctl.fins[-1]
    assert resultado.servidor_parou and not resultado.falhas and resultado.lidas == []
    assert ctl.restante == ([0, 1], True)
    assert not ctl.pode_retomar                           # "Não": o servidor está parado
    ctl.retomar()
    assert not ctl.lote_rodando
    novo = servidor_falso.ServidorFalso(projeto.pasta_de_padroes, projeto.dados.limiares)
    p = ctl.pagina                                        # "Sim": o projeto reabre
    ctl.usar(projeto, p.fonte, p.leitor)
    fila = servidor_falso.ligar(p, novo)
    assert ctl.pode_retomar
    ctl.retomar()
    servidor_falso.entregar(fila, esperar_por=1)
    servidor_falso.entregar(fila, esperar_por=1)
    assert ctl.fins[-1].lidas == [0, 1] and ctl.restante is None


def test_g1_fechar_com_o_lote_ativo_guarda_o_ponto_e_nao_rele_nada(ctl, projeto,
                                                                  com_servidor):
    """Rodada 3: fechar no meio do lote (a resposta da página em curso nunca chega à janela)
    deixa em `lote.json` só o que falta; um arquivo de um lote anterior não volta."""
    from abbychess.controlador_do_livro import ARQUIVO_DO_LOTE
    from tests import servidor_falso

    servidor, fila = com_servidor
    arquivo = projeto.pasta / ARQUIVO_DO_LOTE
    arquivo.write_text(json.dumps({"paginas": [0, 1, 2], "refazer": True}), encoding="utf-8")
    lidas = []
    ctl.eventos.ligar("pagina_do_lote", lidas.append)
    ctl.reconhecer([0, 1, 2], refazer=True)
    assert esperar(lambda: fila)                          # a página 1 foi lida
    servidor.segurar.clear()                              # a 2, pedida ao entregar, fica lá
    servidor_falso.entregar(fila)
    p = ctl.pagina
    ctl.usar(projeto, p.fonte, p.leitor)                  # fecha e reabre no meio
    servidor.segurar.set()
    assert ctl.restante == ([1, 2], True)
    fila = servidor_falso.ligar(p, servidor_falso.ServidorFalso(projeto.pasta_de_padroes,
                                                                projeto.dados.limiares))
    ctl.retomar()
    # Até o fim do lote, e não por itens da fila: a resposta atrasada do lote largado também
    # cai na fila nova (o condutor a descarta) e contava como uma das páginas.
    assert esperar(lambda: not ctl.lote_rodando, a_cada=lambda: servidor_falso.entregar(fila))
    assert lidas == [0, 1, 2] and not arquivo.exists()   # cada página uma vez


def test_retomar_so_le_as_de_reler_depois_com_a_confirmacao(ctl, projeto):
    p = ctl.pagina
    ctl.reconhecer([0, 1], refazer=False)
    ctl.executor.tudo()
    p.escolher(p.gids[0])
    p.corrigir("R")                                       # a 0, aberta e mudada
    ctl.reconhecer([0, 1], refazer=True)
    ctl.executor.tudo()
    assert ctl.fins[-1].reler_depois == [0] and ctl.reler_depois == [0]
    assert ctl.restante is None and ctl.pode_retomar
    lidas = []
    ctl.eventos.ligar("pagina_do_lote", lidas.append)
    ctl.retomar()                                         # sem a confirmação: nada a ler
    ctl.executor.tudo()
    assert lidas == [] and ctl.reler_depois == [0]
    p.ir_para(1)                                          # a 0 não está mais aberta
    ctl.retomar(com_reler_depois=True)
    ctl.executor.tudo()
    assert lidas == [0] and ctl.reler_depois == [] and not ctl.pode_retomar


def test_o_detalhe_do_fim_aguenta_o_motivo_vazio():
    from abbychess import lote

    resultado = lote.ResultadoDoLote(falhas={3: ""}, caidas={1: ["quebra do glifo 'a'"]})
    texto = lote.detalhe_do_fim(resultado)
    assert "4 (sem motivo)" in texto and "Página 2" in texto


def test_a_decisao_que_cai_e_descrita_pelo_glifo_e_nao_pelo_gid():
    from core.box_model import BoxEntry

    from abbychess.modelo import Box, descrever_caidas, gid_de

    gid = gid_de(7, 3)
    caidas = descrever_caidas([f"quebra do glifo {gid} (o glifo saiu)"],
                              [Box(gid, BoxEntry("k", 40, 50, 60, 80, 0.9, "rede"))])
    assert caidas == ["quebra do glifo 'k' em (40, 50) (o glifo saiu)"]


def test_retomar_com_reler_depois_nao_rele_o_que_o_lote_mandou_pular(ctl, projeto):
    """Rodada 4: o "Não" (sem refazer) do lote cancelado continua valendo para o que faltou;
    só as páginas confirmadas são lidas de novo."""
    p = ctl.pagina
    ctl.reconhecer([1, 2], refazer=False)
    ctl.executor.tudo()
    p.ir_para(1)
    p.escolher(p.gids[0])
    p.corrigir("R")
    ctl.reconhecer([1], refazer=True)                     # a 1, aberta e mudada
    ctl.executor.tudo()
    ctl.reconhecer([0, 2], refazer=False)
    ctl.cancelar()                                        # antes de começar
    ctl.executor.tudo()
    assert ctl.restante == ([0, 2], False) and ctl.reler_depois == [1]
    lidas = []
    ctl.eventos.ligar("pagina_do_lote", lidas.append)
    ctl.retomar(com_reler_depois=True)                    # a 1 ainda aberta: lida também
    ctl.executor.tudo()
    assert sorted(lidas) == [0, 1] and ctl.fins[-1].puladas == [2]
    assert ctl.reler_depois == [] and not ctl.pode_retomar


def test_o_f5_tira_a_pagina_de_reler_depois(ctl, projeto):
    from abbychess.controlador_do_livro import ARQUIVO_DO_LOTE

    p = ctl.pagina
    ctl.reconhecer([0], refazer=False)
    ctl.executor.tudo()
    p.escolher(p.gids[0])
    p.corrigir("R")
    ctl.reconhecer([0], refazer=True)
    ctl.executor.tudo()
    assert ctl.reler_depois == [0] and (projeto.pasta / ARQUIVO_DO_LOTE).exists()
    p.leitura.reconhecer()                                        # o F5 a releu
    ctl.executor.tudo()
    assert ctl.reler_depois == [] and not (projeto.pasta / ARQUIVO_DO_LOTE).exists()


def test_o_digito_do_glifo_virtual_nao_vira_um_glifo():
    from core.box_model import BoxEntry

    from abbychess.modelo import Box, descrever_caidas, gid_de

    quatro, outro = gid_de(0, 4), gid_de(0, 17)
    boxes = [Box(quatro, BoxEntry("x", 1, 2, 3, 4, 0.9, "rede")),
             Box(outro, BoxEntry("e", 40, 50, 60, 80, 0.9, "rede"))]
    texto = f"glifo virtual '4' depois do glifo {outro} (o glifo saiu)"
    assert descrever_caidas([texto], boxes) == [
        "glifo virtual '4' depois do glifo 'e' em (40, 50) (o glifo saiu)"]


def test_as_paginas_do_detalhe_vao_em_faixas_e_o_lote_limpo_nao_tem_detalhe():
    from abbychess import lote

    limpo = lote.ResultadoDoLote(lidas=list(range(1, 51)) + [59])
    assert not lote.tem_detalhe(limpo)
    assert "Lidas: 2–51, 60;" in lote.detalhe_do_fim(limpo)
    parou = lote.ResultadoDoLote(lidas=[0], cancelado=True, servidor_parou=True)
    assert lote.tem_detalhe(parou)
    assert lote.resumo_do_fim(parou).startswith("Lote interrompido (o servidor de leitura parou): ")



# ----------------------------------------------------------------------
# O `lote.json` gravado numa thread (`_GravadorDoLote`)
# ----------------------------------------------------------------------

def test_o_gravador_do_lote_fica_com_o_mais_novo_e_apaga(tmp_path, monkeypatch):
    import threading

    from abbychess import gravacao as gv
    from abbychess.controlador_do_livro import _GravadorDoLote

    arquivo = tmp_path / "lote.json"
    liberar = threading.Event()
    gravar_de_verdade = gv.gravar_json

    def gravar_devagar(caminho, dados):
        liberar.wait(5)                                   # a 1ª gravação fica presa aqui
        gravar_de_verdade(caminho, dados)
    monkeypatch.setattr(gv, "gravar_json", gravar_devagar)
    gravador = _GravadorDoLote()
    gravador.gravar(arquivo, {"paginas": [1]})
    gravador.gravar(arquivo, {"paginas": [2]})
    gravador.gravar(arquivo, {"paginas": [3]})            # o mais novo vence os do meio
    liberar.set()
    gravador.esperar()
    assert json.loads(arquivo.read_text(encoding="utf-8")) == {"paginas": [3]}
    gravador.gravar(arquivo, None)                        # o lote acabou: o arquivo sai
    gravador.esperar()
    assert not arquivo.exists()


def test_a_pagina_lida_pelo_lote_ganha_as_areas_automaticas(projeto):
    """A página sem área nenhuma sai do lote com as automáticas (o título chega ao
    Documento e ao sumário sem abrir o modo Áreas)."""
    from tests.ajudantes import _ensinar_e_ler  # noqa: E402,F401,F811

    leitor = LeitorDoLivro(projeto.pasta_de_padroes, limiares=projeto.dados.limiares)
    _ensinar_e_ler(projeto, pg.FonteDePaginas(projeto.fonte), leitor)   # o lote, sem janela
    pagina = projeto.carregar_modelo(0)
    assert any(b.entry.char for b in pagina.boxes)
    assert pagina.zonas and all(z.automatica for z in pagina.zonas)
