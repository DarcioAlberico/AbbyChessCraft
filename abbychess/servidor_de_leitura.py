"""O servidor de leitura (SPEC §11): os modelos globais num processo filho só.

**Por que um processo.** A base global do PyBoxEditor ocupa ~700 MB e a leitura de uma
página prende a CPU por segundos; na interface, o lote travava a janela (o passo E é o "o
lote não trava mais"). O filho é aberto com o projeto (`spawn`), importa só este módulo e o
que a leitura pede (sem PySide6), guarda os modelos e atende **toda** leitura global: o F5,
as releituras de glifo, a leitura e releitura dos diagramas, e o lote.

**A vez.** Os pedidos têm duas prioridades, interativo e lote. A página do lote roda numa
thread de trabalho do filho, e um pedido interativo (um F5, uma releitura) é atendido assim
que chega: a página do lote para antes do glifo seguinte até ele terminar (`_Laco`), mesmo
no meio da segmentação dela; um cancelamento do lote para a página no glifo seguinte.
Prioridade `BELOW_NORMAL`, normal enquanto atende um interativo (há alguém esperando), e uma
thread do torch (`uma_thread_na_rede`).

**Os padrões.** O filho tem os padrões do livro lidos do disco ao começar. Depois, a
interface manda os **deltas** (as amostras criadas e as apagadas), que valem a partir do
pedido seguinte e do glifo seguinte do lote (`incluir`/`excluir`, sem gravar nada: quem grava
é a interface).

**O escritor único.** O servidor só lê e devolve (os boxes sem gid, a procedência de cada
leitura, os diagramas lidos); a interface aplica a regra de conflito, dá os gids, aplica o
§4.6 e grava pelo gravador.

**A fábrica de leitor** é importável por caminho (`"modulo:funcao"`, ou a variável de ambiente
`ABBY_FABRICA_DE_LEITOR`): os testes usam um leitor sem torch (`tests/leitor_falso.py`).

Do lado da interface, `ServidorDeLeitura` abre o filho, manda os pedidos e recebe as
respostas numa thread ouvinte, que chama o `ao_terminar` de cada pedido (quem usa leva o
resultado para a thread da interface). Se o filho morre, ele é aberto de novo uma vez e os
pedidos pendentes são reenviados; na segunda queda, os pedidos falham e `ao_avisar` diz.

**O vigia** (CA-C3, CA-C4). O filho diz `("comecou", id)` ao começar um pedido e `("vivo", id)`
a cada `SINAL_A_CADA` glifos. Com um pedido em curso e nada do filho por `PRAZO_SEM_SINAL`
segundos, o `vigia_da_leitura` olha o processador que ele gastou: o travado é morto, e vale a
regra da queda; o que só está sem a vez, com a máquina lotada, continua (e já foi posto na
prioridade normal, até o fim da página). O pedido em curso numa queda leva a culpa; com a segunda, ele falha e não volta ao filho, e o resto segue (a página que derruba o
filho não prende mais o lote). `reinicios` zera a cada resposta: só duas quedas seguidas, sem
nada concluído nem culpado, fazem o servidor desistir.
"""

from __future__ import annotations

import importlib
import itertools
import logging
import multiprocessing as mp
import os
import queue
import sys
import threading
import time
import traceback
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from abbychess import carga
from abbychess.vigia_da_leitura import Vigia

log = logging.getLogger(__name__)
#: Soltar a vez de um pedido é uma vez só, mesmo concluído por duas threads.
_TRAVA_DA_VEZ = threading.Lock()

FABRICA_PADRAO = "abbychess.servidor_de_leitura:leitor_global"
INTERATIVO, LOTE = 0, 1
#: O resultado de um pedido cancelado (ou abandonado ao fechar).
CANCELADO = "cancelado"
#: O máximo que um pedido da janela ou do lote espera o servidor (o F5 com os modelos ainda
#: carregando cabe com folga): um servidor travado sem morrer não prende a fila para sempre.
TEMPO_DO_PEDIDO = 600.0
#: O filho diz que está vivo a cada tantos glifos lidos num pedido (CA-C3).
SINAL_A_CADA = 50
#: Com um pedido em curso, quantos segundos sem nada do filho o fazem ser dado por travado, se
#: ele também não anda (`vigia_da_leitura`); o que anda devagar tem até o `TEMPO_DO_PEDIDO`.
#: Um glifo leva ~0,1 s com os modelos de verdade: 50 deles, ~5 s; a segmentação da página
#: cheia, ~0,5 s. Com a volta do vigia, o travado é morto em até 70 s (CA-C3).
PRAZO_SEM_SINAL = 60.0
#: De quanto em quanto tempo o ouvinte olha a fila do filho (e o vigia, o prazo).
VOLTA_DO_VIGIA = 0.3
#: Quantas quedas com um pedido em curso fazem dele uma falha, e não um reenvio (CA-C4).
QUEDAS_POR_PEDIDO = 2
#: Os pedidos que pegam a vez da carga pesada (`carga.VEZ`, G1-f5): do envio à resposta,
#: nenhum recorte do Gemma roda junto.
PESADAS = frozenset({"ler_pagina", "reler_boxes", "ler_diagramas", "automaticas"})


#: Quantas classes da rede contam como dúvida de um glifo.
ALTERNATIVAS = 8


class Cancelado(Exception):
    """O pedido foi cancelado no meio (o lote, entre um glifo e outro)."""


class ErroDoServidor(RuntimeError):
    """O servidor não leu: a leitura falhou nele, ou ele caiu duas vezes."""


# ----------------------------------------------------------------------
# A leitura (as mesmas funções servem ao filho e ao caminho sem servidor dos testes)
# ----------------------------------------------------------------------

@dataclass
class PaginaLida:
    """O que o servidor devolve de uma página: os boxes lidos (sem gid), a procedência de
    cada leitura, os tabuleiros, a escala e os diagramas lidos."""

    boxes: list
    amostras: list
    tabuleiros: list
    escala: Optional[float]
    diagramas: list = field(default_factory=list)
    #: ``True``/``False`` quando o negrito foi medido; ``None`` quando faltou medida.
    negritos: list = field(default_factory=list)
    #: O mesmo para o itálico (vazio: não medido, como no servidor falso dos testes).
    italicos: list = field(default_factory=list)
    #: A régua do negrito da página (`regua_do_negrito.regua_da_pagina`), que a interface
    #: grava com ela (vazia: não medida).
    regua_do_negrito: dict = field(default_factory=dict)
    #: A página é imagem, e não texto (L-9): nada foi segmentado nem lido.
    imagem: bool = False
    #: Os índices dos boxes antes dos quais começa palavra nova pela tinta
    #: (`efeitos.espacos_do_italico`): a marca automática do espaço.
    espacos: list = field(default_factory=list)

    def estilos(self) -> dict:
        """`{id(entry): Estilo}` dos boxes com o negrito ou o itálico medido; o eixo sem
        medida fica `None` (o efeito desconhecido, que o k-NN compara com todas as
        amostras), e o box sem medida nenhuma fica de fora."""
        from abbychess.modelo import Estilo

        vazio = [None] * len(self.boxes)
        return {id(entry): Estilo(negrito=negrito, italico=italico)
                for entry, negrito, italico in zip(self.boxes, self.negritos or vazio,
                                                   self.italicos or vazio)
                if negrito is not None or italico is not None}


def ler_pagina(imagem, zonas, marcados, leitor, *, regua_do_livro: Optional[dict] = None,
               vocabulario: frozenset = frozenset(), idioma: str = "", progresso=None,
               cancelado: Callable[[], bool] = lambda: False) -> PaginaLida:
    """Segmenta pelas áreas, põe no lugar os glifos que ficam (§4.6), lê e acha os diagramas.
    O negrito é decidido com a régua do livro (`projeto.resumo.regua_do_negrito`), quando dada;
    o glifo sem leitura é completado também pelo `vocabulario` do livro
    (`projeto.resumo.vocabulario_do_livro`). O `idioma` do livro escolhe o leitor de linha."""
    from abbychess import aspas, capitular
    from abbychess import diagramas as dg
    from abbychess import pagina as pg
    from abbychess import editar_boxes as eb
    from abbychess import efeitos as ef
    from abbychess import procedencia
    from abbychess import tabelas as tb
    from abbychess import edicao as ed, letra_pela_palavra as lp, tipo_de_pagina as tp, trama
    from abbychess import zonas as zn

    if not zonas and not marcados and tp.e_imagem(imagem):
        return PaginaLida([], [], [], None, imagem=True)
    # As réguas das áreas de tabela fazem dela um contorno só, sem glifo nenhum dentro (§4.2):
    # a página é segmentada e lida sem elas.
    imagem = tb.apagar_reguas(imagem, [z.caixa for z in zonas if z.funcao == "tabela"])
    original, imagem = imagem, trama.sem_trama(imagem)
    segmentada = zn.segmentar(imagem, zonas, leitor)
    if marcados:
        segmentada.boxes = eb.manter_marcados(segmentada.boxes, marcados, imagem)
    pg.ler_boxes(imagem, segmentada.boxes, leitor, progresso=progresso, cancelado=cancelado)
    if cancelado():
        raise Cancelado
    _separar_os_colados(pg.cinza(imagem), segmentada.boxes, _ver(imagem, leitor, pg, 1),
                        _ids(marcados))
    aspas.juntar(segmentada.boxes, _ids(marcados))
    segmentada.boxes = trama.resolver_os_nao_lidos(
        imagem, capitular.sem_as_figuras(segmentada.boxes), leitor.sugerir, marcados)
    lidos = dg.ler_diagramas(original, segmentada.tabuleiros, escala=segmentada.escala,
                             classificar=leitor.arbitro, boxes=segmentada.boxes)
    efeitos = ef.medir_efeitos(imagem, segmentada.boxes, regua_do_livro)
    ef.reler_pelo_efeito(imagem, segmentada.boxes, leitor, efeitos.negritos, efeitos.italicos)
    da_linha = _ler_o_italico(imagem, segmentada.boxes, efeitos, leitor, marcados, idioma)
    # O glifo sem leitura completado pela palavra ("wr□ng"); o par colado vira dois boxes.
    lp.completar_os_nao_lidos(segmentada.boxes, (efeitos.negritos, efeitos.italicos),
                              _ver(imagem, leitor, pg, lp.PALPITES),
                              lambda entry: ed.partes_pela_tinta(imagem, entry, 2),
                              _ids(marcados) | da_linha.lidos(segmentada.boxes), vocabulario)
    return PaginaLida(segmentada.boxes, [procedencia.amostra_de(b) for b in segmentada.boxes],
                      list(segmentada.tabuleiros), segmentada.escala, lidos, efeitos.negritos,
                      efeitos.italicos, efeitos.regua,
                      espacos=_espacos(ef, lp, imagem, segmentada.boxes, efeitos.italicos,
                                       da_linha.espacos))


def _separar_os_colados(cinza, boxes, ver, fora) -> None:
    from abbychess import figurina_colada, par_sem_leitura
    for colados in (figurina_colada, par_sem_leitura):
        colados.separar(cinza, boxes, ver, fora)


def _ler_o_italico(imagem, boxes, efeitos, leitor, marcados, idioma: str = ""):
    """A prosa itálica (no livro russo, toda a prosa e os lances) lida pela linha e encaixada
    nos boxes (`italico_pela_linha.encaixar`); sem o leitor de linha, ou se ele falha (a
    memória que acabou), a página fica com a leitura da rede: o encaixe só muda os boxes no
    fim (antes, no russo, só os dois pontos que a rede partiu)."""
    from abbychess import escrita, italico_pela_linha as il, lances_russos
    from abbychess.letra_pela_palavra import dicionario_do_texto

    linha = (leitor.linha_do_idioma(idioma) if hasattr(leitor, "linha_do_idioma")
             else getattr(leitor, "linha", None))
    if linha is None:
        return il.Encaixe()
    try:
        encaixe = il.encaixar(imagem, boxes, efeitos.italicos, [efeitos.negritos], linha.ler,
                              lambda linhas: dicionario_do_texto(linhas, boxes), _ids(marcados),
                              escrita.do_idioma(idioma))
        if encaixe.figurinas:
            lances_russos.ler_as_figurinas(imagem, boxes, encaixe.figurinas, leitor)
        return encaixe
    except Exception:
        log.warning("a leitura do itálico pela linha falhou nesta página", exc_info=True)
        return il.Encaixe()


def _espacos(ef, lp, imagem, boxes, italicos, da_linha) -> list:
    """A marca automática do espaço: o que a linha leu entre as palavras itálicas (os boxes
    `da_linha`), o escondido pela cauda do itálico (`efeitos.espacos_do_italico`) e o perdido
    entre duas palavras (`letra_pela_palavra.espacos_pela_palavra`). `ef` e `lp`, importados por quem chama."""
    depois_do_espaco = _ids(da_linha)
    return sorted({i for i, b in enumerate(boxes) if id(b) in depois_do_espaco}
                  | set(ef.espacos_do_italico(imagem, boxes, italicos))
                  | set(lp.espacos_pela_palavra(boxes)))


def _ver(imagem, leitor, pg, k: int) -> Callable[[list], list]:
    """O que a rede vê nos boxes dados (`LeitorDoLivro.alternativas`); `pg` é o
    `abbychess.pagina`, importado por quem chama. A página é convertida uma vez, e não a cada
    box: os pares colados perguntam mais de mil vezes numa página russa."""
    imagem = pg.cinza(imagem)

    def ver(partes: list) -> list:
        return [leitor.alternativas(recorte, k)
                for recorte, _altura in pg.recortes_para_ler(imagem, partes, range(len(partes)))]
    return ver


def _ids(boxes) -> set:
    return {id(b) for b in boxes or ()}


def reler_boxes(imagem, boxes, leitor, *, so_pendentes: bool, progresso=None, nao_ler=()):
    """Lê de novo os boxes (cópias), menos os de `nao_ler`, e devolve `(boxes, amostras, resumo)`."""
    from abbychess import pagina as pg
    from abbychess import procedencia, trama

    resumo = pg.ler_boxes(trama.sem_trama(imagem), boxes, leitor, so_pendentes=so_pendentes, progresso=progresso,
                          nao_ler=nao_ler)
    return boxes, [procedencia.amostra_de(b) for b in boxes], resumo


def registrar_procedencia(boxes, amostras) -> None:
    """A procedência das leituras que voltaram do filho: o registro é por objeto e não
    atravessa a fila (§4.1), e a interface o refaz nos boxes que chegaram."""
    from abbychess import procedencia

    for box, amostra in zip(boxes, amostras):
        if amostra is not None:
            procedencia.registrar(box, amostra)


def ler_recortes(itens, leitor) -> list:
    """As leituras de recortes soltos: `[(recorte, altura_de_referencia)]` → `[Leitura]`."""
    return [leitor.ler(recorte, altura_de_referencia=altura) for recorte, altura in itens]


def sugerir_recortes(itens, leitor) -> list:
    """Os palpites da rede para glifos que ninguém leu: `[(recorte, altura_de_referencia)]` →
    `[(char, confiança) ou None]` (`LeitorDoLivro.sugerir`)."""
    return [leitor.sugerir(recorte, altura) for recorte, altura in itens]


def alternativas_dos_recortes(itens, leitor) -> list:
    """O que a rede vê em cada glifo, para ordenar os lances possíveis (`sugestao_de_lances`):
    `[(recorte, altura)]` → `[{caractere: probabilidade}]` (`LeitorDoLivro.alternativas`)."""
    return [leitor.alternativas(recorte, ALTERNATIVAS) for recorte, _altura in itens]


def alternativas_das_casas(imagem, caixas) -> list:
    """O que a rede dos diagramas vê em cada casa, para os lances acharem a peça trocada
    (`diagrama_pelos_lances`): um `diagramas.o_que_a_rede_ve` por caixa."""
    return [_diagramas().o_que_a_rede_ve(imagem, caixa) for caixa in caixas]


def _diagramas():
    from abbychess import diagramas

    return diagramas


def ler_diagramas(imagem, caixas, boxes, leitor) -> list:
    return _diagramas().ler_diagramas(imagem, caixas, classificar=leitor.arbitro, boxes=boxes)


def automaticas(imagem, leitor) -> list:
    """As áreas que a segmentação sugere numa página ainda sem boxes (o árbitro dos glifos
    colados é o leitor global)."""
    from abbychess import pagina as pg, trama
    from abbychess import zonas as zn

    largura, altura = imagem.size
    bruta = pg.segmentar_pagina(trama.sem_trama(imagem), leitor)
    return zn.automaticas(bruta.boxes, bruta.tabuleiros, largura, altura)


def estado_do_leitor(leitor) -> dict:
    """O que a abertura diz dos modelos (a rede carregou? quantas referências globais?)."""
    base = getattr(leitor, "base", None)
    return {"rede": getattr(leitor, "rede", None) is not None,
            "base": getattr(base, "total", 0) if base is not None else 0,
            "falta_da_linha": getattr(leitor, "falta_da_linha", "")}


def leitor_global(pasta_de_padroes, limiares):
    """A fábrica de verdade: o leitor com a rede e a base global do PyBoxEditor."""
    from abbychess.leitor import LeitorDoLivro

    return LeitorDoLivro.com_modelos_globais(pasta_de_padroes, limiares=limiares)


def _fabrica(caminho: str):
    modulo, nome = caminho.split(":", 1)
    return getattr(importlib.import_module(modulo), nome)


# ----------------------------------------------------------------------
# O filho
# ----------------------------------------------------------------------

def _baixar_a_prioridade() -> None:
    _mudar_a_prioridade(normal=False)
    uma_thread_na_rede()


def _mudar_a_prioridade(normal: bool) -> None:
    """Normal com um interativo em curso, baixa no resto. Com a CPU a 100 %, a página que leva
    6 s na normal não terminava em 25 s na baixa."""
    try:
        import psutil

        if os.name == "nt":
            valor = psutil.NORMAL_PRIORITY_CLASS if normal else psutil.BELOW_NORMAL_PRIORITY_CLASS
        else:
            valor = 0 if normal else 10
        psutil.Process().nice(valor)
    except Exception:  # sem psutil ou sem permissão: fica como está
        log.debug("a prioridade do servidor não mudou", exc_info=True)


def uma_thread_na_rede() -> None:
    """A rede lê um glifo por vez, conta curta demais para dividir: com a máquina ocupada, 10
    threads liam de 158 a 387 glifos por segundo, e uma lê de 704 a 842. O diagrama (64 casas
    por vez) não perde nada. As threads do BLAS ficam: elas dobram a busca na base global."""
    if "torch" in sys.modules:
        sys.modules["torch"].set_num_threads(1)


class _Laco:
    """O laço do filho: recebe e atende, com a página do lote numa thread de trabalho.

    **A vez.** A thread principal recebe as mensagens e atende os pedidos interativos na
    hora, mesmo com uma página do lote em curso: enquanto um interativo roda, a página do lote
    para antes do glifo seguinte (`_livre`), e o leitor lê um glifo por vez (`_trava`). Assim
    a segmentação da página do lote, que não tem glifos no meio (~0,5 s numa página cheia),
    também dá a vez, e a releitura de um glifo não espera por ela. Os deltas dos padrões e
    os limiares entram assim que chegam, entre um glifo e outro (sob a mesma trava).

    Durante um interativo longo (um F5), a thread principal não recebe nada: o "cancelar"
    do lote, os deltas e o "sair" esperam o fim dele (a página do lote fica parada em
    `_livre`; fechar o projeto no meio de um F5 depende do `terminate` de `fechar`).
    """

    def __init__(self, entrada, saida, fabrica: str, pasta_de_padroes, limiares):
        self.entrada, self.saida = entrada, saida
        self.fabrica, self.pasta, self.limiares = fabrica, pasta_de_padroes, limiares
        self.interativos: deque = deque()
        self.lotes: deque = deque()
        self.cancelados: set = set()
        self.sair = False
        self.interativo: Optional[int] = None      # o id do interativo em curso
        self.no_lote: Optional[int] = None         # o id da página do lote em curso
        #: A ordem em que os pedidos começaram e a em que terminaram (os testes as pedem:
        #: CA-11.8 e a vez entre glifos).
        self.ordem: List[int] = []
        self.fins: List[int] = []
        #: O leitor: um glifo por vez. Reentrante: o `ler` chama o `ler_pelo_livro`.
        self._trava = threading.RLock()
        self._livre = threading.Event()            # nenhum interativo rodando
        self._livre.set()
        self._acordar = threading.Event()          # a página do lote terminou
        self._trabalhador: Optional[threading.Thread] = None
        #: Os glifos lidos em cada pedido em curso, para o "vivo" (CA-C3).
        self._glifos: Dict[int, int] = {}

    def rodar(self) -> None:
        self.leitor = _fabrica(self.fabrica)(self.pasta, self.limiares)
        _baixar_a_prioridade()
        self.dar_a_vez()
        self.saida.put(("pronto", os.getpid(), estado_do_leitor(self.leitor)))
        while not self.sair:
            self._receber(bloquear=not (self.interativos or (self.lotes and not self._no_lote())))
            if self.interativos:
                self._atender_interativo(self.interativos.popleft())
            elif self.lotes and not self._no_lote():
                self._comecar_lote(self.lotes.popleft())
        if self._trabalhador is not None:          # o "sair" para a página no glifo seguinte
            self._trabalhador.join(5)

    def _no_lote(self) -> bool:
        # O `no_lote`, que o trabalhador zera antes de acordar o laço, e não o `is_alive()`:
        # a thread ainda viva logo depois do `_acordar.set()` deixaria a página seguinte
        # parada na fila (o acordar consumido e o laço bloqueado esperando mensagem).
        return self.no_lote is not None

    def _receber(self, bloquear: bool) -> None:
        while True:
            try:
                mensagem = self.entrada.get(timeout=0.2) if bloquear else self.entrada.get_nowait()
            except queue.Empty:
                if bloquear and not self._acordar.is_set():
                    continue
                self._acordar.clear()
                return
            bloquear = False
            if self._tratar(mensagem):
                return

    def _tratar(self, mensagem) -> bool:
        """Uma mensagem da interface; verdadeiro no "sair"."""
        tipo = mensagem[0]
        if tipo == "pedido":
            (self.interativos if mensagem[2] == INTERATIVO else self.lotes).append(mensagem)
        elif tipo == "padroes":
            self._aplicar_os_deltas(mensagem)
        elif tipo == "limiares":
            with self._trava:
                self.leitor.trocar_limiares(mensagem[1])
        elif tipo == "cancelar":
            self._marcar_cancelado(mensagem[1])
        elif tipo == "sair":
            self.sair = True
            return True
        return False

    def _aplicar_os_deltas(self, mensagem) -> None:
        _, criados, apagados = mensagem
        with self._trava:                  # não no meio do glifo do lote
            for caminho in apagados:
                self.leitor.padroes.excluir(caminho)
            for criado in criados:
                caminho, altura, *resto = criado
                self.leitor.padroes.incluir(caminho, altura, resto[0] if resto else None)

    def _marcar_cancelado(self, id_) -> None:
        # O que espera na fila continua nela e, na vez dele, responde "cancelado"
        # (`_atender`): quem pediu sempre recebe resposta. O que já terminou não guarda
        # nada (o cancelamento chegou tarde).
        na_fila = any(m[1] == id_ for m in (*self.interativos, *self.lotes))
        if na_fila or id_ in (self.interativo, self.no_lote):
            self.cancelados.add(id_)

    def dar_a_vez(self) -> None:
        """Os métodos do leitor que as duas threads chamam passam pela trava (SPEC-qualidade
        Q-C3): o `ler` pela vez inteira (`_ler_com_vez`), o `ler_pelo_livro` (os padrões que
        os deltas mudam) e o `sugerir` (a rede) só pela trava. O `arbitro` lê pelo `ler`."""
        ler_original = self.leitor.ler
        self.leitor.ler = lambda recorte, **k: self._ler_com_vez(ler_original, recorte, **k)
        for nome in ("ler_pelo_livro", "sugerir"):
            setattr(self.leitor, nome, self._com_a_trava(getattr(self.leitor, nome)))

    def _com_a_trava(self, metodo):
        def com_a_trava(*args, **k):
            with self._trava:
                return metodo(*args, **k)
        return com_a_trava

    def _ler_com_vez(self, ler, recorte, **k):
        """Um glifo. O do lote espera os interativos em curso e para se foi cancelado (ou se
        o servidor vai sair); o interativo só espera o glifo do lote que está sendo lido."""
        do_lote = threading.current_thread() is self._trabalhador
        if do_lote:
            while not self._livre.wait(0.1) and not self.sair:
                pass
            if self.no_lote in self.cancelados or self.sair:
                raise Cancelado
        with self._trava:
            leitura = ler(recorte, **k)
        self._contar_o_glifo(self.no_lote if do_lote else self.interativo)
        return leitura

    def _contar_o_glifo(self, id_) -> None:
        """Mais um glifo lido no pedido `id_`; a cada `SINAL_A_CADA`, o "vivo" (CA-C3)."""
        if id_ is None:
            return
        lidos = self._glifos.get(id_, 0) + 1
        self._glifos[id_] = lidos
        if lidos % SINAL_A_CADA == 0:
            self.saida.put(("vivo", id_))

    def _atender_interativo(self, mensagem) -> None:
        self.interativo = mensagem[1]
        self._livre.clear()
        _mudar_a_prioridade(normal=True)
        try:
            self._atender(mensagem)
        finally:
            _mudar_a_prioridade(normal=False)
            self._livre.set()
            self.interativo = None

    def _comecar_lote(self, mensagem) -> None:
        self.no_lote = mensagem[1]

        def rodar():
            try:
                self._atender(mensagem)
            finally:
                self.no_lote = None
                self.cancelados.discard(mensagem[1])   # um cancelar que chegou no fim
                if self.interativo is None:        # o vigia pode tê-la subido no meio
                    _mudar_a_prioridade(normal=False)
                self._acordar.set()                # o laço começa a página seguinte

        self._trabalhador = threading.Thread(target=rodar, name="pagina-do-lote", daemon=True)
        self._trabalhador.start()

    def _atender(self, mensagem) -> None:
        _, id_, _prioridade, operacao, argumentos = mensagem
        if id_ in self.cancelados or self.sair:
            self.cancelados.discard(id_)
            self.saida.put(("resposta", id_, False, CANCELADO))
            return
        self.ordem.append(id_)
        self.saida.put(("comecou", id_))       # a culpa de uma queda agora é dele (CA-C4)
        try:
            resultado = self._operar(operacao, argumentos)
        except Cancelado:
            self.saida.put(("resposta", id_, False, CANCELADO))
        except Exception as erro:  # a interface decide: o log do filho guarda o rastro
            self.saida.put(("resposta", id_, False,
                            f"{erro}\n\n{traceback.format_exc(limit=4)}"))
        else:
            self.saida.put(("resposta", id_, True, resultado))
        finally:
            self.fins.append(id_)
            self.cancelados.discard(id_)
            self._glifos.pop(id_, None)

    def _operar(self, operacao: str, argumentos):
        leitor = self.leitor
        if operacao == "ler_pagina":
            # A régua do livro é o quarto argumento (os pedidos de antes dela têm três), o
            # vocabulário dele, o quinto, e o idioma, o sexto.
            imagem, zonas, marcados, *livro = argumentos
            return ler_pagina(imagem, zonas, marcados, leitor,
                              regua_do_livro=livro[0] if livro else None,
                              vocabulario=livro[1] if len(livro) > 1 else frozenset(),
                              idioma=livro[2] if len(livro) > 2 else "")
        if operacao == "reler_boxes":
            imagem, boxes, so_pendentes, nao_ler = argumentos
            return reler_boxes(imagem, boxes, leitor, so_pendentes=so_pendentes, nao_ler=nao_ler)
        if operacao == "ler_recortes":
            return ler_recortes(argumentos, leitor)
        if operacao == "sugerir_recortes":
            return sugerir_recortes(argumentos, leitor)
        if operacao == "alternativas_dos_recortes":
            return alternativas_dos_recortes(argumentos, leitor)
        if operacao == "alternativas_das_casas":
            return alternativas_das_casas(*argumentos)
        if operacao == "ler_diagramas":
            imagem, caixas, boxes = argumentos
            return ler_diagramas(imagem, caixas, boxes, leitor)
        if operacao == "automaticas":
            return automaticas(argumentos, leitor)
        if operacao == "ordem":
            return list(self.ordem)
        if operacao == "fins":
            return list(self.fins)
        if operacao == "padroes":                  # os testes conferem os deltas
            return leitor.padroes.total
        if operacao == "pid":
            return os.getpid()
        if operacao == "modulos":                  # os testes: o filho não carrega o Qt
            return sorted(m for m in ("PySide6", "torch") if m in sys.modules)
        raise ValueError(f"operação desconhecida {operacao!r}")


def _principal(entrada, saida, fabrica, pasta_de_padroes, limiares) -> None:
    """A entrada do filho (`spawn`). O vigia do pai vem antes de carregar os modelos: morta a
    interface à força, ele não fica órfão com gigabytes na memória (C-1)."""
    from abbychess import log_em_arquivo
    from abbychess.render import vigiar_o_pai

    vigiar_o_pai()
    logging.basicConfig(level=logging.WARNING)
    log_em_arquivo.ligar("leitura", logging.WARNING)
    try:
        _Laco(entrada, saida, fabrica, pasta_de_padroes, limiares).rodar()
    except Exception:  # a queda vira resposta: a interface reabre ou desiste
        saida.put(("caiu", traceback.format_exc(limit=6)))


# ----------------------------------------------------------------------
# A interface
# ----------------------------------------------------------------------

@dataclass
class Pedido:
    id: int
    operacao: str
    prioridade: int
    mensagem: tuple
    ao_terminar: Optional[Callable[["Pedido"], None]] = None
    feito: threading.Event = field(default_factory=threading.Event)
    ok: bool = False
    resultado: Any = None
    enviado_em: float = field(default_factory=time.perf_counter)
    #: O cancelar foi pedido: o filho reaberto depois de uma queda o recebe de novo.
    cancelar_pedido: bool = False
    #: O filho disse que começou (CA-C4): numa queda, a culpa é dele.
    em_curso: bool = False
    #: As quedas do filho com este pedido em curso; com `QUEDAS_POR_PEDIDO`, ele falha.
    quedas: int = 0
    #: O pedido pegou a vez da carga (`PESADAS`) e a solta ao terminar, uma vez só.
    vez: bool = False

    @property
    def cancelado(self) -> bool:
        return not self.ok and self.resultado == CANCELADO


class ServidorDeLeitura:
    """O filho, visto da interface: pedir, esperar, cancelar, mandar os deltas, fechar."""

    def __init__(self, pasta_de_padroes, limiares, *, fabrica: Optional[str] = None,
                 ao_avisar: Optional[Callable[[str, str, bool], None]] = None,
                 ao_ficar_pronto: Optional[Callable[[dict], None]] = None,
                 prazo_sem_sinal: float = PRAZO_SEM_SINAL):
        self.pasta, self.limiares = pasta_de_padroes, limiares
        #: Com um pedido em curso, os segundos sem nada do filho que o dão por travado.
        self.prazo_sem_sinal = prazo_sem_sinal
        self._vigia = Vigia(prazo_sem_sinal, TEMPO_DO_PEDIDO)
        self.fabrica = fabrica or os.environ.get("ABBY_FABRICA_DE_LEITOR") or FABRICA_PADRAO
        #: `ao_avisar(titulo, texto, desistiu)`, na thread ouvinte, com o `desistiu` da hora
        #: do aviso (duas quedas seguidas não chegam as duas como a segunda).
        self.ao_avisar = ao_avisar or (lambda titulo, texto, _desistiu: log.warning(
            "%s: %s", titulo, texto))
        self._contexto = mp.get_context("spawn")
        self._ids = itertools.count(1)
        self._pendentes: Dict[int, Pedido] = {}
        self._trava = threading.RLock()
        self.pronto = threading.Event()
        #: O estado dos modelos do filho (`estado_do_leitor`), quando ele fica pronto; e
        #: `ao_ficar_pronto(estado)`, chamado na thread ouvinte (só na primeira vez).
        self.estado: Optional[dict] = None
        self.ao_ficar_pronto = ao_ficar_pronto
        self.reinicios = 0
        self.desistiu = False
        self._fechando = False
        self._abrir()
        self._ouvinte = threading.Thread(target=self._ouvir, name="ouvinte-da-leitura", daemon=True)
        self._ouvinte.start()

    # ------------------------------------------------------------------
    def _abrir(self) -> None:
        self.pronto.clear()
        # As filas do filho que caiu: sem o `cancel_join_thread`, a thread que alimenta a
        # entrada velha (com pedidos no buffer, que ninguém mais lê) prende a saída do
        # programa no `join` do multiprocessing.
        for fila in (getattr(self, "_entrada", None), getattr(self, "_saida", None)):
            if fila is not None:
                try:
                    fila.close()
                    fila.cancel_join_thread()
                except (OSError, ValueError):
                    pass
        self._entrada = self._contexto.Queue()
        self._saida = self._contexto.Queue()
        self.processo = self._contexto.Process(
            target=_principal, name="abbychess-servidor-de-leitura", daemon=True,
            args=(self._entrada, self._saida, self.fabrica, self.pasta, self.limiares))
        self.processo.start()
        self._vigia.sinal()

    @property
    def pid(self) -> Optional[int]:
        return self.processo.pid if self.processo is not None else None

    def pedir(self, operacao: str, argumentos=None, *, prioridade: int = INTERATIVO,
              ao_terminar: Optional[Callable[[Pedido], None]] = None) -> Pedido:
        """Manda um pedido; `ao_terminar(pedido)` roda na thread ouvinte quando ele volta."""
        id_ = next(self._ids)
        mensagem = ("pedido", id_, prioridade, operacao, argumentos)
        pedido = Pedido(id_, operacao, prioridade, mensagem, ao_terminar)
        if operacao in PESADAS:                 # espera o recorte do Gemma em curso
            carga.VEZ.pegar_leitura(interativa=prioridade == INTERATIVO)
            pedido.vez = True
        with self._trava:
            if self.desistiu:
                self._concluir(pedido, False, "o servidor de leitura caiu duas vezes")
                return pedido
            self._pendentes[id_] = pedido
            self._entrada.put(mensagem)
        return pedido

    @property
    def parado(self) -> bool:
        """Desistiu depois da segunda queda, ou fechou: não lê mais."""
        return self.desistiu or self._fechando

    def esperar(self, pedido: Pedido, timeout: Optional[float] = None):
        """O resultado do pedido (numa thread que pode esperar: nunca na da interface)."""
        if not pedido.feito.wait(timeout):
            raise TimeoutError(f"o servidor não respondeu ao pedido {pedido.operacao!r}")
        if not pedido.ok:
            if pedido.cancelado:
                raise Cancelado
            raise ErroDoServidor(str(pedido.resultado))
        return pedido.resultado

    def chamar(self, operacao: str, argumentos=None, *, prioridade: int = INTERATIVO,
               timeout: Optional[float] = None):
        return self.esperar(self.pedir(operacao, argumentos, prioridade=prioridade), timeout)

    def cancelar(self, pedido: Pedido) -> None:
        """Para o pedido (o do lote para no glifo seguinte; um que não começou nem começa, e
        responde "cancelado" na vez dele)."""
        with self._trava:
            if not pedido.feito.is_set() and not self._fechando:
                pedido.cancelar_pedido = True
                self._entrada.put(("cancelar", pedido.id))

    def abandonar_pendentes(self) -> None:
        """Ao fechar: quem espera um pedido recebe "cancelado" já (a tarefa em curso termina
        sem esperar a leitura), e o filho é avisado para não começar o que falta."""
        with self._trava:
            pendentes, self._pendentes = list(self._pendentes.values()), {}
            if not self._fechando:
                for pedido in pendentes:
                    self._entrada.put(("cancelar", pedido.id))
        for pedido in pendentes:
            self._concluir(pedido, False, CANCELADO)

    def enviar_padroes(self, criados, apagados) -> None:
        """Deltas: `criados` tem `(caminho, altura[, efeito])`; `apagados`, caminhos."""
        if criados or apagados:
            with self._trava:
                self._entrada.put(("padroes", [(str(item[0]), *item[1:]) for item in criados],
                                   [str(c) for c in apagados]))

    def trocar_limiares(self, limiares) -> None:
        self.limiares = limiares
        with self._trava:
            self._entrada.put(("limiares", limiares))

    # ------------------------------------------------------------------
    def _ouvir(self) -> None:
        while not self._fechando:
            mensagem = self._proxima_do_filho()
            if mensagem is not None:
                self._tratar(mensagem)

    def _proxima_do_filho(self):
        """A mensagem seguinte do filho, ou None (nenhuma em 0,3 s, ou a queda dele, já
        tratada)."""
        try:
            mensagem = self._saida.get(timeout=VOLTA_DO_VIGIA)
        except queue.Empty:
            if not self._fechando and not self.processo.is_alive():
                self._caiu("o processo terminou")
            elif not self._fechando and self._travado():
                self._matar_o_travado()
        except (EOFError, OSError):
            if not self._fechando:
                self._caiu("a fila do processo fechou")
        else:
            self._vigia.sinal()
            return mensagem
        return None

    def _travado(self) -> bool:
        """Há um pedido em curso, e o filho calado não está só sem a vez (CA-C3)."""
        with self._trava:
            em_curso = any(p.em_curso for p in self._pendentes.values())
        return em_curso and self._vigia.travado(self.processo.pid)

    def _matar_o_travado(self) -> None:
        log.error("o servidor de leitura não deu sinal em %.0f s com um pedido em curso",
                  self.prazo_sem_sinal)
        try:
            self.processo.kill()
        except Exception:                       # já morto entre o olhar e o matar
            log.debug("matar o filho travado falhou", exc_info=True)
        self._caiu(f"não deu sinal em {self.prazo_sem_sinal:.0f} s")

    def _tratar(self, mensagem) -> None:
        tipo = mensagem[0]
        if tipo == "pronto":
            self._ficou_pronto(mensagem[2])
        elif tipo == "resposta":
            _, id_, ok, resultado = mensagem
            with self._trava:
                pedido = self._pendentes.pop(id_, None)
                self.reinicios = 0                  # o filho concluiu um pedido (CA-C4)
            if pedido is not None:
                self._concluir(pedido, ok, resultado)
        elif tipo == "comecou":
            with self._trava:
                pedido = self._pendentes.get(mensagem[1])
                if pedido is not None:
                    pedido.em_curso = True
        elif tipo == "caiu":
            log.error("o servidor de leitura caiu:\n%s", mensagem[1])
            self._caiu(mensagem[1].strip().splitlines()[-1] if mensagem[1].strip() else "")

    def _ficou_pronto(self, estado: dict) -> None:
        primeira = self.estado is None
        self.estado = estado
        self.pronto.set()
        if primeira and self.ao_ficar_pronto is not None:
            try:
                self.ao_ficar_pronto(self.estado)
            except Exception:  # quem ouve falhou: o ouvinte continua
                log.exception("o aviso de servidor pronto falhou")

    def _concluir(self, pedido: Pedido, ok: bool, resultado) -> None:
        with _TRAVA_DA_VEZ:
            soltar, pedido.vez = pedido.vez, False
        if soltar:
            carga.VEZ.soltar_leitura()
        pedido.ok, pedido.resultado = ok, resultado
        pedido.feito.set()
        if pedido.ao_terminar is not None:
            try:
                pedido.ao_terminar(pedido)
            except Exception:  # quem pediu falhou ao receber: o ouvinte continua
                log.exception("o fim do pedido %r falhou", pedido.operacao)

    def _caiu(self, motivo: str) -> None:
        """Reabre e reenvia os pendentes. O pedido em curso leva a culpa: com a segunda queda
        nele, ele falha e não volta (CA-C4). Duas quedas seguidas sem nada concluído nem
        culpado: desiste."""
        with self._trava:
            if self._fechando or self.desistiu:
                return
            self._esperar_o_que_caiu()
            culpados = self._culpar()
            desiste = not culpados and self.reinicios >= 1
            if desiste:
                self.desistiu = True
                pendentes, self._pendentes = list(self._pendentes.values()), {}
            else:
                self.reinicios = 0 if culpados else self.reinicios + 1
                self._reabrir_e_reenviar()
        if desiste:
            self._desistir(motivo, pendentes)
        else:
            self._reaberto(motivo, culpados)

    def _esperar_o_que_caiu(self) -> None:
        try:
            self.processo.join(0.1)
        except Exception:                       # o filho que caiu pode nem ter começado
            log.debug("a espera do filho que caiu falhou", exc_info=True)

    def _reabrir_e_reenviar(self) -> None:
        """O filho novo, com os pendentes de novo (sob a trava)."""
        self._abrir()
        for pedido in self._pendentes.values():
            self._entrada.put(pedido.mensagem)
            if pedido.cancelar_pedido:          # o cancelar foi ao filho que caiu
                self._entrada.put(("cancelar", pedido.id))

    def _reaberto(self, motivo: str, culpados: list) -> None:
        for pedido in culpados:
            self._concluir(pedido, False, f"o pedido {pedido.operacao!r} derrubou o servidor "
                           f"de leitura duas vezes ({motivo})")
        fora = (f" O pedido que o derrubou duas vezes ({culpados[0].operacao}) ficou de fora."
                if culpados else "")
        self._avisar(f"O servidor de leitura parou ({motivo}) e foi aberto de novo; os pedidos "
                     f"em curso foram reenviados.{fora}", False)

    def _desistir(self, motivo: str, pendentes: list) -> None:
        for pedido in pendentes:
            self._concluir(pedido, False, "o servidor de leitura caiu duas vezes")
        self._avisar(f"O servidor de leitura parou de novo ({motivo}). Reabra o projeto para "
                     "voltar a ler as páginas.", True)

    def _culpar(self) -> list:
        """Uma queda a mais em cada pedido em curso (sob a trava); os que chegam a
        `QUEDAS_POR_PEDIDO` saem dos pendentes e são devolvidos, para falhar."""
        culpados = []
        for pedido in list(self._pendentes.values()):
            if pedido.em_curso:
                pedido.quedas += 1
                pedido.em_curso = False
                if pedido.quedas >= QUEDAS_POR_PEDIDO:
                    culpados.append(self._pendentes.pop(pedido.id))
        return culpados

    def _avisar(self, texto: str, desistiu: bool) -> None:
        try:
            self.ao_avisar("Servidor de leitura", texto, desistiu)
        except Exception:  # quem ouve falhou: o ouvinte continua (e o rastro fica no log)
            log.exception("o aviso do servidor de leitura falhou")

    def fechar(self, espera: float = 5.0) -> None:
        """Termina o filho: pede para sair, espera `espera` s e, se preciso, o encerra."""
        with self._trava:                       # uma queda agora não reabre o filho
            if self._fechando:
                return
            self._fechando = True
            try:
                self._entrada.put(("sair",))
            except (OSError, ValueError):
                pass
        self.processo.join(espera)
        if self.processo.is_alive():
            self.processo.terminate()
            self.processo.join(1)
        with self._trava:
            pendentes, self._pendentes = list(self._pendentes.values()), {}
        for pedido in pendentes:
            self._concluir(pedido, False, CANCELADO)
        for fila in (self._entrada, self._saida):
            try:
                fila.close()
                fila.cancel_join_thread()
            except (OSError, ValueError):
                pass
        self._ouvinte.join(1)
