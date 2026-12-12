"""O Gemma depois do lote (G-2 do `plans/plano-gemma.html`, Dec-G1 b): as páginas lidas
entram numa fila, e o Gemma as lê sozinho, com a máquina parada, para a opinião já estar lá
quando o usuário abre o F7.

- **Desligada** (o padrão, `gemma_depois_do_lote` do projeto): nada entra, e nenhum pedido sai
  sem o botão (CA-G2.1).
- **Entram** as páginas que o lote grava (`pagina_do_lote`) e as que o F5 lê
  (`pagina_reconhecida`); ligar a opção traz as lidas do livro que ainda não têm opinião. A
  verificada não entra, nem é lida se for verificada depois de entrar.
- **Anda** só com o lote parado e sem a pergunta do botão; a página aberta vai na frente.
- **Pausa** (CA-G2.2): um F5 ou um lote, antes do recorte seguinte, tiram o modelo da memória;
  a página retoma sozinha quando eles acabam, e o lote que acaba faz a fila andar de novo.
- **A RAM** (G2-f4): o modelo fica carregado de uma página para a outra, e sai a cada
  `PAGINAS_POR_CARGA` páginas e no fim da fila (a lição das 6 páginas seguidas de 09/12).
- Cada página corre numa thread (`PerguntaAoGemma`, com o orçamento e o vigia de G-1); o fim
  vem à thread da interface pelo executor. O ✕ da barra para a fila no fim do recorte em
  curso; ela volta com a próxima página lida.

Sem Qt.
"""

from __future__ import annotations

import logging
import threading
from typing import List, Optional

from abbychess import carga, gemma
from abbychess import pergunta_ao_gemma as pa
from abbychess.modelo import LIDAS, VERIFICADA

log = logging.getLogger(__name__)

#: De quantas em quantas páginas o modelo sai da memória (`keep_alive: 0`).
PAGINAS_POR_CARGA = 5


def _a_ler(estado) -> bool:
    """A página lida e ainda não verificada: o Gemma a lê."""
    return estado in LIDAS and estado != VERIFICADA


class FilaDoGemma:
    """As páginas à espera do Gemma, por pid (a ordem do livro pode mudar no meio)."""

    def __init__(self, opiniao):
        self.o = opiniao
        #: Os pids à espera, na ordem de chegada.
        self.pendentes: List[int] = []
        #: A pergunta em curso (a página e ela), ou None.
        self.pergunta: Optional[pa.PerguntaAoGemma] = None
        self.pid_em_curso: Optional[int] = None
        #: O ✕ ou um erro pararam a fila: só a próxima página lida a faz andar de novo.
        self.parada = False
        #: O modelo ficou carregado na página anterior, e há quantas páginas.
        self._carregado = False
        self._desde_a_carga = 0
        #: Os testes rodam a página na hora, sem a thread.
        self.em_thread = True
        #: Quem decide a pausa (os testes trocam): uma leitura na vez da carga, ou o lote.
        self.vez = carga.VEZ
        #: O que mais vai à `PerguntaAoGemma` (os testes dão o Ollama falso e a RAM).
        self.da_pergunta: dict = {}

    # ------------------------------------------------------------------
    @property
    def p(self):
        return self.o.v.pagina

    @property
    def ligada(self) -> bool:
        projeto = self.p.projeto
        return projeto is not None and bool(getattr(projeto.dados, "gemma_depois_do_lote", False))

    @property
    def rodando(self) -> bool:
        return self.pergunta is not None

    def pausada(self) -> bool:
        """Uma leitura do servidor (o F5, o reler, uma página do lote) ou o lote: o Gemma
        espera. Lido da thread da pergunta."""
        return bool(self.p.lote_rodando) or self.vez.ha_leitura()

    # ------------------------------------------------------------------
    def entrar(self, indice: int) -> None:
        """A página lida agora (pelo lote ou pelo F5): entra no fim da fila e perde a marca de
        lida inteira (os recortes que não mudaram não vão ao Ollama de novo)."""
        if not self.ligada:
            return
        pid = self.p.projeto.ordem.pid_em(indice)
        if pid is None:
            return
        self.o.desmarcar(pid)
        if pid not in self.pendentes and pid != self.pid_em_curso:
            self.pendentes.append(pid)
        self.parada = False
        self.andar()

    def entrar_o_livro(self) -> int:
        """A opção ligada agora: as páginas lidas, não verificadas e sem opinião inteira
        entram, na ordem do livro. Devolve quantas."""
        if not self.ligada:
            return 0
        projeto = self.p.projeto
        fora = self.o.paginas_lidas_pelo_gemma() | set(self.pendentes) | {self.pid_em_curso}
        novas = [projeto.ordem.pid_em(indice)
                 for indice, resumo in sorted(projeto.resumo.do_livro().items())
                 if _a_ler(resumo.get("estado"))]
        novas = [pid for pid in novas if pid is not None and pid not in fora]
        self.pendentes += novas
        if novas:
            self.parada = False
            self.andar()
        return len(novas)

    def cancelar(self) -> None:
        """O ✕: para no fim do recorte em curso, com o que já foi lido gravado."""
        self.parada = True
        if self.pergunta is not None:
            self.pergunta.cancelar()

    def largar(self) -> None:
        """Fechar ou trocar de projeto: a pergunta em curso não grava nem mostra mais nada."""
        pergunta, self.pergunta = self.pergunta, None
        self.pendentes, self.pid_em_curso, self.parada = [], None, False
        self._carregado, self._desde_a_carga = False, 0
        if pergunta is not None:
            pergunta.cancelar()
            # O que ela já gravou está no arquivo, e não nas leituras da opinião: relidas.
            self.o._leituras = self.o._assinaturas = None

    # ------------------------------------------------------------------
    def andar(self) -> None:
        """Na thread da interface: a próxima página, se a fila pode andar."""
        if self.pergunta is not None:
            return
        if self._pode_andar():
            while self.pendentes:
                pid = self._a_seguir()
                indice = self.p.projeto.ordem.posicao_de(pid)
                if indice is not None and _a_ler(self.p.projeto.resumo.estado_da_pagina(indice)):
                    self._comecar(pid, indice)
                    return                      # senão saiu do livro, ou foi verificada
        if self._carregado:                     # a fila parou com o modelo na memória
            self._descarregar()
        self.o.v.eventos.emitir("gemma_mudou")

    def _pode_andar(self) -> bool:
        p = self.p
        return (self.ligada and not self.parada and not p.lote_rodando
                and self.o.pergunta is None and p.projeto is not None and p.cache is not None)

    def _descarregar(self) -> None:
        """O modelo que a página anterior deixou carregado sai, fora da interface."""
        self._carregado, self._desde_a_carga = False, 0
        cliente = self.da_pergunta.get("cliente") or (
            lambda: gemma.ClienteDoOllama(modelo=gemma.MODELO))

        def tirar() -> None:
            try:
                cliente().descarregar()
            except Exception:                   # o Ollama o tira sozinho em `MANTER`
                log.exception("o Gemma não foi descarregado no fim da fila")

        if self.em_thread:
            threading.Thread(target=tirar, name="fila-do-gemma-descarrega", daemon=True).start()
        else:
            tirar()

    def _a_seguir(self) -> int:
        """A página aberta vai na frente; senão, a primeira que chegou."""
        aberta = self.p.projeto.ordem.pid_em(self.p.indice)
        if aberta in self.pendentes:
            self.pendentes.remove(aberta)
            return aberta
        return self.pendentes.pop(0)

    def _comecar(self, pid: int, indice: int) -> None:
        p, o = self.p, self.o
        projeto, geracao = p.projeto, p.geracao
        aberta = indice == p.indice and p.matriz is not None and p.boxes
        # A aberta vai como está na janela (com as edições ainda não gravadas); as outras
        # saem do disco, na thread.
        dados_da_aberta = (p.matriz, list(p.boxes), list(p.gids)) if aberta else None
        cache = p.cache
        digests = gemma.carregar_digests(projeto.pasta)
        if o.modelo_na_memoria():               # a seleção o deixou (G-6): agora é da fila
            o.modelo_ficou(False)
            self._carregado = True
        self._desde_a_carga = self._desde_a_carga + 1 if self._carregado else 1
        ultima = not self.pendentes or self._desde_a_carga >= PAGINAS_POR_CARGA

        def valendo() -> bool:
            return p.geracao == geracao and self.pergunta is pergunta

        def na_interface(funcao) -> None:
            try:
                p.executar.na_interface(funcao)
            except RuntimeError:                # a janela fechou no meio da fila
                log.info("a fila do Gemma terminou com a janela já fechada")

        def ao_gravar(leituras, digest) -> None:
            if not valendo():
                return
            if digest:
                digests[gemma.MODELO] = digest
            gemma.gravar(projeto, leituras, digests, assinaturas=pergunta.assinaturas)

        def ao_progresso(feitos: int, total: int) -> None:
            na_interface(lambda: valendo() and o.v.eventos.emitir("gemma_progresso", feitos,
                                                                  total))

        def ao_fim(fim) -> None:
            na_interface(lambda: self._fim(pergunta, valendo(), pid, indice, fim))

        pergunta = pa.PerguntaAoGemma(
            None, [], dict(o.leituras()), ao_fim=ao_fim, ao_progresso=ao_progresso,
            ao_gravar=ao_gravar, digest_guardado=digests.get(gemma.MODELO),
            versao=gemma.versao_do_projeto(projeto.dados), assinaturas=dict(o.assinaturas()),
            descarregar_no_fim=ultima, carregado=self._carregado, pausar=self.pausada,
            **{"vez": self.vez, **self.da_pergunta})
        self.pergunta, self.pid_em_curso = pergunta, pid
        o.v.eventos.emitir("gemma_mudou")

        def rodar() -> None:
            try:
                if dados_da_aberta is not None:
                    pergunta.imagem, pergunta.boxes, pergunta.gids = dados_da_aberta
                else:
                    modelo = projeto.carregar_modelo(indice)
                    pergunta.boxes = modelo.entries() if modelo is not None else []
                    pergunta.gids = [b.gid for b in modelo.boxes] if modelo is not None else []
                    pergunta.imagem = cache.pagina(indice)[1]
            except Exception as erro:           # a página não abriu: a fila segue sem ela
                log.exception("a fila do Gemma não abriu a página %d", indice + 1)
                ao_fim(pa.FimDaPergunta([], 0, 0, parou=pa.INDISPONIVEL,
                                        detalhe=f"a página não abriu: {erro}"))
                return
            if not pergunta.boxes:
                ao_fim(pa.FimDaPergunta([], 0, 0, carregado=pergunta.carregado))
                return
            pergunta.rodar()

        if self.em_thread:
            threading.Thread(target=rodar, name="fila-do-gemma", daemon=True).start()
        else:
            rodar()

    def _fim(self, pergunta, valendo: bool, pid: int, indice: int, fim: pa.FimDaPergunta
             ) -> None:
        """Na thread da interface: a página com opinião, e a seguinte."""
        if not valendo:
            return
        self.pergunta, self.pid_em_curso = None, None
        self._carregado = fim.carregado
        if not fim.carregado:
            self._desde_a_carga = 0
        inteira = fim.parou is None
        self.o.pagina_lida(indice, pid, pergunta, fim, inteira=inteira)
        if fim.parou is not None:
            self.parada = True
            self.pendentes.insert(0, pid)       # a página parada no meio fica na fila
            self.o.v.eventos.emitir("gemma_mudou")
            return
        self.andar()
