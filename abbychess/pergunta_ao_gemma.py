"""A pergunta ao Gemma de uma página, numa thread dela (G-1 do `plans/plano-gemma.html`).

Antes, a pergunta era uma tarefa da fila: o F5 e as edições esperavam a página inteira (até
um minuto), e o modelo seguia carregado depois dela. Agora ela roda como o lote, fora da
fila, recorte a recorte:

- **só o que falta** vai ao Ollama: os recortes já em `gemma.json` não pedem nada, nem o
  `conferir` (G1-f2);
- **o orçamento** (G1-f3): antes do primeiro pedido, a RAM livre precisa ser o pico do modelo
  (`gemma.PICO_DO_GEMMA`) mais `gemma.FOLGA_MB`; senão nenhum pedido sai, e o fim diz por quê;
- **a vez da carga** (G1-f5, `carga.VEZ`): cada recorte espera as leituras do servidor em curso
  e roda sozinho; um F5 pedido durante ele começa depois dele;
- **o vigia** (G1-f4): a RAM livre abaixo de `gemma.RAM_MINIMA_MB` durante um recorte faz
  parar depois dele;
- **cancelar** (G1-f7) para no fim do recorte em curso;
- cada leitura nova é **gravada** na hora (`ao_gravar`), e no fim, de qualquer jeito, o modelo
  é **descarregado** (`keep_alive: 0`).

Sem Qt e sem a janela: quem pergunta (`ControladorDeVerificacao`) passa as funções de volta e
as leva à thread da interface.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence

import numpy as np
from core.box_model import BoxEntry

from abbychess import camada, carga, gemma

log = logging.getLogger(__name__)

#: De quanto em quanto tempo o vigia olha a RAM livre durante um recorte, em segundos.
VOLTA_DO_VIGIA = 0.5

#: Os motivos de parar antes do fim.
CANCELADA, SEM_RAM, VIGIA, INDISPONIVEL = "cancelada", "sem-ram", "vigia", "indisponivel"


@dataclass
class FimDaPergunta:
    #: As palavras do Gemma nos recortes que têm leitura (mesmo parando no meio).
    palavras: List[camada.PalavraDaCamada]
    #: Os recortes lidos agora, e quantos faltavam ao começar.
    lidos: int
    faltavam: int
    #: None: leu tudo. Senão, um dos motivos acima, e `detalhe` o diz por extenso.
    parou: Optional[str] = None
    detalhe: str = ""
    #: Os recortes altos demais, que não foram ao Gemma (G1-f6).
    altos: List[gemma.Recorte] = field(default_factory=list)
    #: O *digest* do modelo agora, e se ele mudou desde a última leitura (G1-f8).
    digest: Optional[str] = None
    digest_trocou: bool = False


class _Vigia:
    """A menor RAM livre vista durante um recorte, numa thread que olha a cada volta."""

    def __init__(self, ram_livre: Callable[[], float], volta: float):
        self._ram_livre, self._volta = ram_livre, volta
        self._parar = threading.Event()
        self.minima = float("inf")
        self._thread = threading.Thread(target=self._olhar, name="vigia-do-gemma", daemon=True)

    def _olhar(self) -> None:
        while True:
            self.minima = min(self.minima, self._ram_livre())
            if self._parar.wait(self._volta):
                return

    def __enter__(self) -> "_Vigia":
        self._thread.start()
        return self

    def __exit__(self, *_exc) -> None:
        self._parar.set()
        self._thread.join(2)
        self.minima = min(self.minima, self._ram_livre())     # e a de agora, sem depender da volta


class PerguntaAoGemma:
    """Uma página: os recortes que faltam, um por vez, e o fim (`ao_fim`), sempre uma vez."""

    def __init__(self, imagem: np.ndarray, boxes: Sequence[BoxEntry], guardadas: Dict[str, str],
                 *, ao_fim: Callable[[FimDaPergunta], None],
                 ao_progresso: Callable[[int, int], None] = lambda *_: None,
                 ao_gravar: Callable[[Dict[str, str], Optional[str]], None] = lambda *_: None,
                 digest_guardado: Optional[str] = None,
                 modelo: str = gemma.MODELO, versao: str = gemma.VERSAO_DO_PEDIDO,
                 cliente: Optional[Callable[[], gemma.ClienteDoOllama]] = None,
                 ram_livre: Optional[Callable[[], float]] = None,
                 vez: Optional[carga.VezDaCarga] = None, volta_do_vigia: float = VOLTA_DO_VIGIA):
        self.imagem, self.boxes = imagem, list(boxes)
        #: As leituras: as guardadas e, ao longo da pergunta, as novas (só esta thread mexe).
        self.guardadas = guardadas
        self.ao_fim, self.ao_progresso, self.ao_gravar = ao_fim, ao_progresso, ao_gravar
        self.digest_guardado = digest_guardado
        self.modelo, self.versao = modelo, versao
        self._cliente = cliente or (lambda: gemma.ClienteDoOllama(modelo=modelo, versao=versao))
        # Resolvidos aqui, e não na assinatura: quem troca `gemma.ram_livre_mb` ou `carga.VEZ`
        # (um teste, uma medida) vale para a pergunta seguinte.
        self._ram_livre = ram_livre or (lambda: gemma.ram_livre_mb())
        self._vez = vez or carga.VEZ
        self._volta = volta_do_vigia
        self._cancelar = threading.Event()
        self.thread: Optional[threading.Thread] = None

    def comecar(self) -> None:
        self.thread = threading.Thread(target=self.rodar, name="pergunta-ao-gemma", daemon=True)
        self.thread.start()

    def cancelar(self) -> None:
        """Para no fim do recorte em curso; o que já foi lido fica gravado."""
        self._cancelar.set()

    @property
    def cancelada(self) -> bool:
        return self._cancelar.is_set()

    # ------------------------------------------------------------------
    def rodar(self) -> None:
        altos: List[gemma.Recorte] = []
        todos = gemma.recortes(self.boxes, altos=altos)
        pngs = [gemma.png_do_recorte(self.imagem, r.caixa) for r in todos]
        fim = FimDaPergunta([], 0, 0, altos=altos)
        try:
            faltam = self._faltam(todos, pngs)
            fim.faltavam = len(faltam)
            if faltam:
                self._perguntar(todos, pngs, faltam, fim)
        except Exception as erro:  # o fim sai sempre: quem espera não fica preso
            log.exception("a pergunta ao Gemma falhou")
            fim.parou, fim.detalhe = INDISPONIVEL, str(erro)
        fim.palavras = self._palavras(todos, pngs)
        self.ao_fim(fim)

    def _chave(self, png: bytes) -> str:
        return gemma.chave(png, self.modelo, self.versao)

    def _faltam(self, todos, pngs) -> List[int]:
        return [k for k, png in enumerate(pngs) if self._chave(png) not in self.guardadas]

    def _perguntar(self, todos, pngs, faltam: List[int], fim: FimDaPergunta) -> None:
        livre, precisa = self._ram_livre(), gemma.pico(self.modelo) + gemma.FOLGA_MB
        if livre < precisa:                          # antes de qualquer pedido (CA-G1.3)
            fim.parou = SEM_RAM
            fim.detalhe = (f"há {livre / 1024:.1f} GB de RAM livres, e o {self.modelo} precisa "
                           f"de {precisa / 1024:.1f} GB (o pico dele, {gemma.pico(self.modelo)} "
                           f"MB, e mais {gemma.FOLGA_MB} MB de folga). Feche outros programas e "
                           "pergunte de novo.")
            return
        cliente = self._cliente()
        try:
            fim.digest = cliente.conferir()
        except gemma.GemmaIndisponivel as erro:
            fim.parou, fim.detalhe = INDISPONIVEL, str(erro)
            return
        fim.digest_trocou = bool(self.digest_guardado and fim.digest
                                 and fim.digest != self.digest_guardado)
        try:
            self._ler(cliente, todos, pngs, faltam, fim)
        finally:
            cliente.descarregar()                    # o fim da página, o ✕ ou o vigia

    def _ler(self, cliente, todos, pngs, faltam: List[int], fim: FimDaPergunta) -> None:
        for k in faltam:
            if self.cancelada:
                fim.parou, fim.detalhe = CANCELADA, "cancelada no ✕"
                return
            recorte = todos[k]
            with self._vez.do_gemma(), _Vigia(self._ram_livre, self._volta) as vigia:
                leitura = cliente.ler(pngs[k], sum(len(p.texto) + 1 for p in recorte.palavras))
            self.guardadas[self._chave(pngs[k])] = leitura
            fim.lidos += 1
            self.ao_gravar(self.guardadas, fim.digest)
            self.ao_progresso(fim.lidos, fim.faltavam)
            if vigia.minima < gemma.RAM_MINIMA_MB:
                fim.parou = VIGIA
                fim.detalhe = (f"a RAM livre caiu a {vigia.minima / 1024:.1f} GB durante o "
                               f"recorte {fim.lidos} de {fim.faltavam}; o Gemma parou e foi "
                               "descarregado.")
                return

    def _palavras(self, todos, pngs) -> List[camada.PalavraDaCamada]:
        saida: List[camada.PalavraDaCamada] = []
        for recorte, png in zip(todos, pngs):
            leitura = self.guardadas.get(self._chave(png))
            if leitura is not None:
                saida += gemma.alinhar(recorte.palavras, leitura)
        return saida
