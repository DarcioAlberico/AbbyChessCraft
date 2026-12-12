"""A opinião do Gemma na verificação de texto (F7): o colaborador do
`ControladorDeVerificacao` que guarda as palavras dele por página, pergunta
(`pergunta_ao_gemma.PerguntaAoGemma`, fora da fila de tarefas) e diz como foi (G-1 do
`plans/plano-gemma.html`).

- A página com todos os recortes no `gemma.json` mostra a opinião ao abrir, sem o Ollama e sem
  o botão (G1-f2).
- A pergunta roda numa thread; o progresso, o fim e os avisos vêm à thread da interface pelo
  executor, e só valem no projeto e na pergunta de quando ela começou (CA-G1.6).
- A fila depois do lote (`gemma_depois_do_lote.FilaDoGemma`, G-2) é dela: as duas usam as
  mesmas leituras guardadas e nunca rodam juntas.

Sem Qt.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import List, Optional

from abbychess import gemma
from abbychess import pergunta_ao_gemma as pa
from abbychess.controlador import AVISO_LONGO_MS
from abbychess.gemma_depois_do_lote import FilaDoGemma

log = logging.getLogger(__name__)


class OpiniaoDoGemma:
    def __init__(self, verificador):
        self.v = verificador
        #: As palavras do Gemma por página (índice), nesta sessão: as da pergunta, ou as
        #: guardadas da página toda, ao abri-la.
        self.do_gemma: dict = {}
        #: Os glifos da página quando as palavras dela foram vistas ({índice: {gid: (letra,
        #: cx, cy)}}): a palavra editada depois perde a opinião (CA-G2.4 na sessão, CA-G5.3).
        self._vistos: dict = {}
        #: Os recortes que o Gemma já leu, do `gemma.json` do projeto (lido na primeira vez).
        self._leituras: Optional[dict] = None
        #: As assinaturas dos recortes lidos e as páginas lidas inteiras ({pid: versão}), do
        #: mesmo arquivo (G-2).
        self._assinaturas: Optional[dict] = None
        self._paginas: Optional[dict] = None
        #: As páginas a que falta algum recorte no `gemma.json`: não se olha de novo a cada
        #: recontagem (a pergunta as completa).
        self._sem_guardado: set = set()
        #: A pergunta em curso, e se a troca de modelo já foi avisada (uma vez por projeto).
        self.pergunta: Optional[pa.PerguntaAoGemma] = None
        self._digest_avisado = False
        #: Os testes rodam a pergunta na hora, sem a thread.
        self.em_thread = True
        #: As páginas lidas à espera do Gemma, com a máquina parada (G-2).
        self.fila = FilaDoGemma(self)
        #: Até quando o modelo segue na memória depois da pergunta pela seleção (G-6: a
        #: seguinte não paga a carga de novo; decisão do usuário, 12/12), pelo `relogio`.
        self._carregado_ate = 0.0
        self.relogio = time.monotonic

    # ------------------------------------------------------------------
    def esquecer(self) -> None:
        self.do_gemma, self._leituras, self._vistos = {}, None, {}
        self._assinaturas = self._paginas = None
        self._sem_guardado, self._digest_avisado = set(), False
        self.largar()

    def largar(self) -> None:
        """A pergunta em curso para no fim do recorte e o que vier dela não entra (fechar ou
        trocar de projeto, CA-G1.6). O modelo que a seleção deixou na memória sai."""
        pergunta, self.pergunta = self.pergunta, None
        rodava = pergunta is not None or self.fila.rodando
        if self.modelo_na_memoria():
            self.modelo_ficou(False)
            self._descarregar()
        self.fila.largar()
        if pergunta is not None:
            pergunta.cancelar()
        if rodava:
            self.v.eventos.emitir("gemma_mudou")

    def modelo_na_memoria(self) -> bool:
        """A pergunta pela seleção deixou o modelo carregado, e o Ollama ainda não o tirou."""
        return self.relogio() < self._carregado_ate

    def modelo_ficou(self, carregado: bool) -> None:
        """O fim de uma pergunta: o modelo ficou na memória (a janela de `MANTER_S` começa
        agora) ou saiu."""
        self._carregado_ate = (self.relogio() + gemma.MANTER_S - gemma.MARGEM_DO_MANTER_S
                               if carregado else 0.0)

    def _descarregar(self) -> None:
        cliente = self.fila.da_pergunta.get("cliente") or (
            lambda: gemma.ClienteDoOllama(modelo=gemma.MODELO))

        def tirar() -> None:
            try:
                cliente().descarregar()
            except Exception:                   # o Ollama o tira sozinho em `MANTER`
                log.exception("o Gemma da seleção não foi descarregado")

        if self.em_thread:
            threading.Thread(target=tirar, name="gemma-descarrega", daemon=True).start()
        else:
            tirar()

    def cancelar(self) -> None:
        """O ✕ da barra: para no fim do recorte em curso, com o que já foi lido gravado."""
        if self.pergunta is not None or self.fila.rodando:
            if self.pergunta is not None:
                self.pergunta.cancelar()
            self.fila.cancelar()
            self.v.pagina._avisar("Cancelando o Gemma: ele para no fim do recorte em curso…", 0)

    @property
    def rodando(self) -> bool:
        return self.pergunta is not None or self.fila.rodando

    def leituras(self) -> dict:
        if self._leituras is None:
            self._leituras = gemma.carregar(self.v.pagina.projeto.pasta)
        return self._leituras

    def assinaturas(self) -> dict:
        if self._assinaturas is None:
            self._assinaturas = gemma.carregar_assinaturas(self.v.pagina.projeto.pasta)
        return self._assinaturas

    def _marcas(self) -> dict:
        if self._paginas is None:
            projeto = self.v.pagina.projeto
            self._paginas = gemma.carregar_paginas(projeto.pasta) if projeto is not None else {}
        return self._paginas

    def paginas_lidas_pelo_gemma(self) -> set:
        """Os pids das páginas que o Gemma leu inteiras com o pedido do projeto (a gaveta)."""
        projeto = self.v.pagina.projeto
        if projeto is None:
            return set()
        versao = gemma.versao_do_projeto(projeto.dados)
        return {int(pid) for pid, v in self._marcas().items() if v == versao}

    def desmarcar(self, pid: int) -> None:
        """A página lida de novo: ela deixa de estar lida inteira pelo Gemma."""
        if self._marcas().pop(str(pid), None) is not None:
            self._gravar_as_marcas()

    def _gravar_as_marcas(self) -> None:
        gemma.gravar(self.v.pagina.projeto, self.leituras(), assinaturas=self.assinaturas(),
                     paginas=self._marcas())

    def pagina_lida(self, indice: int, pid: Optional[int], pergunta, fim, *,
                    inteira: bool, palavras=None) -> None:
        """Na thread da interface, no fim de uma pergunta (do botão ou da fila): as leituras
        dela passam a ser as guardadas, a página inteira ganha a marca, e a opinião da página
        é `palavras` ou, sem elas, a refeita das guardadas na próxima recontagem."""
        self._leituras = pergunta.guardadas
        self._assinaturas = pergunta.assinaturas
        self._sem_guardado.discard(indice)
        self._vistos.pop(indice, None)
        if palavras is None:
            self.do_gemma.pop(indice, None)
        else:
            self.do_gemma[indice] = palavras
        p = self.v.pagina
        if inteira and pid is not None and p.projeto is not None:
            self._marcas()[str(pid)] = gemma.versao_do_projeto(p.projeto.dados)
            self._gravar_as_marcas()
        for texto in avisos(fim, indice, avisar_o_digest=not self._digest_avisado):
            self.v.eventos.emitir("aviso", "Gemma", texto)
        self._digest_avisado = self._digest_avisado or fim.digest_trocou
        self.v.eventos.emitir("gemma_pagina", indice)
        if p.indice == indice and self.v.lexico is not None:
            self.v.recontar(self.v.posicao)

    def palavras(self):
        """As palavras do Gemma na página aberta: as desta sessão, ou, com todos os recortes
        dela no `gemma.json`, as guardadas, sem o Ollama (G1-f2, CA-G1.2)."""
        p = self.v.pagina
        if p.indice in self.do_gemma:
            return self._sem_as_editadas(p)
        if (p.indice in self._sem_guardado or p.projeto is None or p.matriz is None
                or not p.boxes):
            return None
        try:
            palavras = gemma.palavras_guardadas(p.matriz, list(p.boxes), self.leituras(),
                                                versao=gemma.versao_do_projeto(p.projeto.dados),
                                                gids=list(p.gids),
                                                assinaturas=self.assinaturas())
        except Exception:                       # a opinião guardada não para a verificação
            log.exception("as leituras guardadas do Gemma não abriram")
            palavras = None
        if palavras is None:
            self._sem_guardado.add(p.indice)
        else:
            self.do_gemma[p.indice] = palavras
            self._vistos[p.indice] = _glifos(p)
        return palavras

    def _sem_as_editadas(self, p):
        """As palavras do Gemma da página aberta sem as que cobrem um glifo editado, tirado ou
        posto desde que elas foram vistas (pelo gid e a letra, não pelo índice). A comparação
        é sempre com a página de quando foram vistas: desfeita a edição, a opinião volta."""
        palavras = self.do_gemma[p.indice]
        agora = _glifos(p)
        vistos = self._vistos.setdefault(p.indice, agora)
        if vistos == agora:
            return palavras
        centros = [c[1:] for g, c in vistos.items() if agora.get(g, (None,))[0] != c[0]]
        centros += [c[1:] for g, c in agora.items() if g not in vistos]
        return [w for w in palavras if not any(_dentro(w.caixa, c) for c in centros)]

    # ------------------------------------------------------------------
    def perguntar(self, selecao: Optional[set] = None) -> None:
        """Só os recortes que o Gemma ainda não leu vão ao Ollama, um por vez, na vez da
        carga; depois, a verificação é recontada com as palavras dele. Com `selecao` (gids),
        só os recortes que tocam o trecho, e só as palavras dele recebem a opinião (G-6)."""
        p = self.v.pagina
        if not self._pode_perguntar(selecao):
            return
        indice, projeto, geracao = p.indice, p.projeto, p.geracao
        pid = projeto.ordem.pid_em(indice) if getattr(projeto, "ordem", None) else None
        if selecao is not None:
            pid = None                          # a seleção não marca a página como lida inteira
        digests = gemma.carregar_digests(projeto.pasta)

        def valendo() -> bool:
            return p.geracao == geracao and self.pergunta is pergunta

        def na_interface(funcao) -> None:
            try:
                p.executar.na_interface(funcao)
            except RuntimeError:                # a janela fechou no meio da pergunta
                log.info("a pergunta ao Gemma terminou com a janela já fechada")

        def ao_gravar(leituras, digest) -> None:
            if not valendo():                   # outro projeto: nada dela no novo (CA-G1.6)
                return
            if digest:
                digests[gemma.MODELO] = digest
            gemma.gravar(projeto, leituras, digests, assinaturas=pergunta.assinaturas)

        def ao_progresso(feitos: int, total: int) -> None:
            na_interface(lambda: valendo() and self.v.eventos.emitir("gemma_progresso", feitos,
                                                                     total))

        def ao_fim(fim) -> None:
            na_interface(lambda: self._fim(pergunta, valendo(), indice, pid, fim))

        pergunta = pa.PerguntaAoGemma(p.matriz, list(p.boxes), dict(self.leituras()),
                                      ao_fim=ao_fim, ao_progresso=ao_progresso,
                                      ao_gravar=ao_gravar,
                                      digest_guardado=digests.get(gemma.MODELO),
                                      versao=gemma.versao_do_projeto(projeto.dados),
                                      gids=list(p.gids), assinaturas=dict(self.assinaturas()),
                                      selecao=None if selecao is None else set(selecao),
                                      carregado=self.modelo_na_memoria(),
                                      descarregar_no_fim=selecao is None)
        self.pergunta = pergunta
        self.v.eventos.emitir("gemma_mudou")
        if self.em_thread:
            pergunta.comecar()
        else:
            pergunta.rodar()

    def _pode_perguntar(self, selecao: Optional[set]) -> bool:
        """Há página lida, léxico e nenhuma outra pergunta; senão, a barra diz o que falta.
        O botão com a fila rodando põe a aberta na frente dela."""
        p = self.v.pagina
        if p.projeto is None or p.matriz is None or not p.boxes:
            return False
        if not self._a_selecao_tem_prosa(selecao):
            return False
        if self.v.lexico is None:
            p._avisar("Abra a verificação (F7) antes de perguntar ao Gemma: ele opina com o "
                      "léxico do livro.", AVISO_LONGO_MS)
            return False
        if self.pergunta is not None:
            p._avisar("O Gemma já está lendo uma página. Espere, ou cancele no ✕ da barra.",
                      AVISO_LONGO_MS)
            return False
        if not self.fila.rodando:
            return True
        if selecao is None:
            self._na_frente_da_fila()
        else:
            p._avisar("O Gemma está lendo a fila depois do lote. Espere, ou cancele no ✕ "
                      "da barra.", AVISO_LONGO_MS)
        return False

    def _a_selecao_tem_prosa(self, selecao: Optional[set]) -> bool:
        """Se algum recorte toca a seleção (sem seleção, a página inteira: sim); senão, a barra
        diz por quê (CA-G6.2)."""
        p = self.v.pagina
        if selecao is None:
            return True
        if not selecao:
            p._avisar("Selecione um trecho no Documento ou glifos na Imagem para perguntar ao "
                      "Gemma por ele.", AVISO_LONGO_MS)
            return False
        if gemma.recortes(list(p.boxes), selecao=set(selecao), gids=list(p.gids)):
            return True
        p._avisar("A seleção não tem prosa: o Gemma não opina em lances (a legalidade os "
                  "confere melhor).", AVISO_LONGO_MS)
        return False

    def _na_frente_da_fila(self) -> None:
        """O botão com a fila rodando: a página aberta vai na frente dela."""
        p, fila = self.v.pagina, self.fila
        pid = p.projeto.ordem.pid_em(p.indice)
        if pid == fila.pid_em_curso:
            p._avisar("O Gemma já está lendo esta página, na fila depois do lote.",
                      AVISO_LONGO_MS)
            return
        if pid in fila.pendentes:
            fila.pendentes.remove(pid)
        fila.pendentes.insert(0, pid)
        p._avisar("O Gemma está lendo a fila depois do lote: esta página vai na frente, logo "
                  "depois da que ele está lendo.", AVISO_LONGO_MS)

    def _fim(self, pergunta, valendo: bool, indice: int, pid, fim: pa.FimDaPergunta) -> None:
        """Na thread da interface: as palavras na página e o aviso de como foi."""
        if not valendo:
            return
        self.pergunta = None
        self.modelo_ficou(fim.carregado)
        self.v.eventos.emitir("gemma_mudou")
        palavras, alvo = fim.palavras, "a página"
        if pergunta.selecao is not None:        # soma à opinião que a página já tinha (G-6)
            alvo = "a seleção"
            antigas = self.palavras() or []
            palavras = [w for w in antigas
                        if not any(_sobrepoe(w.caixa, n.caixa) for n in palavras)] + palavras
        self.pagina_lida(indice, pid, pergunta, fim,
                         inteira=fim.parou is None and pergunta.selecao is None,
                         palavras=palavras)
        self.v.pagina._avisar(resumo(fim, self.v.desconhecidas, alvo), AVISO_LONGO_MS)
        self.fila.andar()                       # a fila esperava o botão


def _glifos(p) -> dict:
    """{gid: (letra, cx, cy)} dos glifos da página aberta."""
    return {g: (b.char, (b.x1 + b.x2) / 2, (b.y1 + b.y2) / 2) for g, b in zip(p.gids, p.boxes)}


def _dentro(caixa, centro) -> bool:
    return caixa[0] <= centro[0] <= caixa[2] and caixa[1] <= centro[1] <= caixa[3]


def avisos(fim: pa.FimDaPergunta, indice: int, avisar_o_digest: bool = True) -> List[str]:
    """O que vai para Avisos: a troca de modelo, os recortes altos e por que parou."""
    saida = []
    if fim.digest_trocou and avisar_o_digest:
        saida.append(f"O Ollama trocou o modelo {gemma.MODELO} desde a última leitura (outro "
                     "digest). As leituras antigas seguem valendo; as páginas que o Gemma ler "
                     "agora usam o modelo novo.")
    if fim.altos:
        onde = "; ".join(f"y {r.caixa[1]:.0f}–{r.caixa[3]:.0f}" for r in fim.altos)
        saida.append(f"Página {indice + 1}: {len(fim.altos)} recorte(s) alto(s) demais para as "
                     "linhas deles não foram ao Gemma (a linha do Documento pode ter juntado "
                     f"partes da página): {onde}.")
    if fim.parou in (pa.SEM_RAM, pa.VIGIA, pa.INDISPONIVEL):
        saida.append(f"Página {indice + 1}: {fim.detalhe}")
    return saida


_COMO = {pa.CANCELADA: "O Gemma foi cancelado ({lidos}, gravado(s))",
         pa.VIGIA: "O Gemma parou por falta de RAM ({lidos}; detalhes em Avisos)",
         None: "O Gemma leu {alvo} ({lidos})"}


def _sobrepoe(caixa, outra) -> bool:
    return (min(caixa[2], outra[2]) > max(caixa[0], outra[0])
            and min(caixa[3], outra[3]) > max(caixa[1], outra[1]))


def resumo(fim: pa.FimDaPergunta, desconhecidas, alvo: str = "a página") -> str:
    """A mensagem da barra no fim da pergunta."""
    if fim.parou == pa.SEM_RAM:
        return "O Gemma não perguntou: falta RAM livre. Detalhes em Avisos (⚠)."
    if fim.parou == pa.INDISPONIVEL:
        return f"O Gemma não respondeu: {fim.detalhe}"
    novas = sum(1 for d in desconhecidas if d.motivo == gemma.MOTIVO)
    sugere = sum(1 for d in desconhecidas
                 if d.quem_sugere == gemma.MOTIVO and d.motivo != gemma.MOTIVO)
    como = _COMO[fim.parou].format(lidos=f"{fim.lidos} de {fim.faltavam} recorte(s) novo(s)",
                                   alvo=alvo)
    return f"{como}: discorda em {novas} palavra(s) aceita(s) e sugere em {sugere} das marcadas."
