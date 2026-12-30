"""O resumo de cada página no `livro.json` (§4.3, §4.4, CA-4.4), à parte do `ProjetoDeLivro`
(SPEC-qualidade Q-A1). Por `pid`: o estado, os pendentes, o histograma das confianças (com ele,
`reaplicar_limiar` dá os pendentes de outro limiar sem reler as páginas), os diagramas por
conferir, as figurinas, a régua do negrito da página (§9.2, `regua_do_negrito`) e as amostras
da forma do l e do 1 (`amostras_da_forma`, no fim do módulo). É um cache
derivado: `carregar` o lê, ou o refaz das páginas gravadas (`recalcular`) se ele falta ou está
ilegível, e ler não grava (SPEC-qualidade Q-P8). Os caminhos que gravam a página (`_gravar`, o
gravador, `trocar_paginas`, a volta de antes do lote) o mudam por `atualizar` e
`atualizar_varias`; `do_livro` o dá pela posição de agora na sequência, já com as páginas
entregues ao gravador e ainda não gravadas. A trava do livro, a sequência e o cache das páginas
são do projeto (`self._p`)."""

from __future__ import annotations

import json
import logging
import math
from collections import Counter
from typing import TYPE_CHECKING, Dict, Iterable, List, Optional, Sequence, Tuple

from core.box_model import BoxEntry

from abbychess import contexto
from abbychess import gravacao as gv
from abbychess import layout
from abbychess import palavras_lidas as pl
from abbychess import texto as tx
from abbychess.modelo import FIGURINAS, LIDAS, NAO_RECONHECIDA, Pagina, PaginaDeOutraVersao
from abbychess.pagina_em_json import pagina_de_json
from abbychess.pasta_do_projeto import ARQUIVO_DO_LIVRO, PASTA_DE_PAGINAS

if TYPE_CHECKING:
    from abbychess.projeto import Limiares

log = logging.getLogger(__name__)

#: A versão do formato de `livro.json`; outra versão é refeita das páginas.
#: 2: a confiança 1,0 ganhou a faixa 100 do histograma; 3: o `pid` de cada página e os
#: estados de §4.4; 4: chaveado por `pid` (passo L), com o índice da página no PDF em cada
#: resumo (os caches anteriores são refeitos). Uma chave a mais não muda a versão (M2): a
#: página sem ela conta como desconhecida até ser gravada de novo (as amostras da forma,
#: `forma_do_l_e_1`, desde 09/12/2026; o gancho do "f", `gancho_do_f`, e as palavras lidas,
#: `palavras`, desde 30/12/2026).
VERSAO_DO_LIVRO = 4


class ResumoDoLivro:
    def __init__(self, p) -> None:
        self._p = p
        #: O `livro.json` lido (ou refeito), trocado inteiro a cada gravação; None: a próxima
        #: leitura é a do disco (`carregar`).
        self._livro: Optional[dict] = None
        #: (o `livro.json` lido, o gancho do livro dele): a conta de `gancho_do_livro`.
        self._gancho: Tuple[Optional[dict], float] = (None, 0.0)
        #: (o `livro.json` lido, em quantas páginas cada palavra foi lida): a conta de
        #: `vocabulario_do_livro`.
        self._vocabulario: Tuple[Optional[dict], Counter] = (None, Counter())
        #: (o `livro.json` lido, a forma do livro dele): a conta de `forma_do_livro`.
        self._forma: tuple = (None, None)

    def paginas_lidas(self) -> List[int]:
        """As páginas reconhecidas (F5 ou lote), sem as que só têm glifos marcados."""
        return sorted(i for i, r in self.do_livro().items() if r["estado"] in LIDAS)

    def pagina_reconhecida(self, indice: int) -> bool:
        resumo = self.do_livro().get(indice)
        return resumo is not None and resumo["estado"] in LIDAS

    def estado_da_pagina(self, indice: int) -> str:
        resumo = self.do_livro().get(indice)
        return resumo["estado"] if resumo is not None else NAO_RECONHECIDA

    def do_livro(self) -> Dict[int, dict]:
        """Posição da página no livro -> o resumo dela (`do_modelo`), de toda página
        gravada que está na sequência."""
        sequencia = self._p.sequencia
        # Os pendentes antes do livro: uma página que o gravador termine entre as duas
        # leituras já está no livro lido, e não some por uma chamada.
        pendentes = self._p.paginas_em_memoria.resumos_pendentes()
        livro = self._livro                     # trocado inteiro a cada gravação
        if livro is None:
            with self._p._trava_do_livro:
                livro = self.carregar()
        por_pid = {int(k): v for k, v in livro["paginas"].items()}
        por_pid.update(pendentes)
        resumo = {}
        for pid, r in por_pid.items():
            posicao = sequencia.posicao_de(pid)
            if posicao is not None:
                resumo[posicao] = r
        # Cópia funda: o cache não vaza.
        return {i: json.loads(json.dumps(resumo[i])) for i in sorted(resumo)}

    def regua_do_negrito(self, sem_o_pid: Optional[int] = None) -> dict:
        """A régua do negrito do livro (`regua_do_negrito.juntar`): a das páginas gravadas
        que estão na sequência, sem a `sem_o_pid` (a que se vai ler, que traz a dela)."""
        from abbychess import regua_do_negrito as rn

        sequencia = self._p.sequencia
        pendentes = self._p.paginas_em_memoria.resumos_pendentes()
        livro = self._livro                     # trocado inteiro a cada gravação
        if livro is None:
            with self._p._trava_do_livro:
                livro = self.carregar()
        por_pid = {int(k): v for k, v in livro["paginas"].items()}
        por_pid.update(pendentes)
        return rn.juntar(r.get("regua_do_negrito") for pid, r in por_pid.items()
                         if pid != sem_o_pid and sequencia.posicao_de(pid) is not None)

    def _lido(self) -> dict:
        """O `livro.json` da memória (trocado inteiro a cada gravação), ou o lido sob a trava."""
        livro = self._livro
        if livro is None:
            with self._p._trava_do_livro:
                livro = self.carregar()
        return livro

    def forma_do_livro(self) -> Optional[tuple]:
        """A forma do l e do 1 do livro (`forma_do_livro`), das amostras das páginas
        gravadas que estão na sequência; refeita só quando o `livro.json` lido muda."""
        livro = self._lido()
        if self._forma[0] is not livro:
            sequencia = self._p.sequencia
            amostras = (r.get("forma_do_l_e_1") for pid, r in livro["paginas"].items()
                        if sequencia.posicao_de(int(pid)) is not None)
            self._forma = (livro, forma_do_livro(amostras))
        return self._forma[1]

    def gancho_do_livro(self) -> float:
        """O gancho do "f" do livro, em larguras: a mediana do das páginas gravadas que o medem
        (`gancho_do_f`), com ao menos `PAGINAS_DO_GANCHO`; 0 sem elas. Refeito só quando o
        `livro.json` lido muda."""
        livro = self._lido()
        if self._gancho[0] is not livro:
            sequencia = self._p.sequencia
            self._gancho = (livro, gancho_do_livro(
                r.get("gancho_do_f") for pid, r in livro["paginas"].items()
                if sequencia.posicao_de(int(pid)) is not None))
        return self._gancho[1]

    def vocabulario_do_livro(self, sem_o_pid: Optional[int] = None) -> frozenset:
        """As palavras que ao menos `PAGINAS_DA_PALAVRA` páginas gravadas, fora a `sem_o_pid`,
        leram inteiras (`palavras`, de `palavras_lidas.da_pagina`): o que
        completa o glifo sem leitura na leitura (CA-6.14). A contagem é refeita só quando o
        `livro.json` lido muda."""
        livro = self._lido()
        if self._vocabulario[0] is not livro:
            sequencia = self._p.sequencia
            self._vocabulario = (livro, Counter(
                w for pid, r in livro["paginas"].items()
                if sequencia.posicao_de(int(pid)) is not None for w in r.get("palavras", ())))
        proprias = set((livro["paginas"].get(str(sem_o_pid)) or {}).get("palavras", ()))
        return frozenset(w for w, n in self._vocabulario[1].items()
                         if n - (w in proprias) >= PAGINAS_DA_PALAVRA)

    def reaplicar_limiar(self) -> None:
        """Os `pendentes` de `livro.json` com o limiar de revisão de agora, pelo histograma
        (exato para os limiares de duas casas da janela de opções)."""
        if self._p.somente_leitura:
            return
        with self._p._trava_do_livro:
            livro = self.carregar()
            revisao = self._p.dados.limiares.revisao
            novo = {"versao": livro["versao"],
                    "paginas": {k: {**v, "pendentes": pendentes_pelo_histograma(v, revisao)}
                                for k, v in livro["paginas"].items()}}
            gv.gravar_json(self._p.pasta / ARQUIVO_DO_LIVRO, novo)
            self._livro = novo                  # o cache só muda depois de gravado

    def recalcular(self) -> dict:
        """O `livro.json` como ele deve ser, lendo todas as páginas gravadas (as v2, e as v1
        da memória num projeto v1 aberto só para leitura)."""
        por_indice: Dict[int, Tuple[tuple, Pagina]] = {}
        for arquivo in sorted((self._p.pasta / PASTA_DE_PAGINAS).glob("p*.json")):
            if not arquivo.stem[1:].isdigit():
                continue
            try:
                bruto = json.loads(arquivo.read_text(encoding="utf-8"))
                pagina = pagina_de_json(bruto)
            except PaginaDeOutraVersao as erro:
                log.warning("%s fica fora do resumo: %s", arquivo.name, erro)
                continue
            except (OSError, ValueError, TypeError, KeyError):
                continue                # página ilegível: fica fora do resumo
            ordem = (bruto.get("gravado_em", ""), pagina.pid)
            if pagina.indice in por_indice:     # dois arquivos do mesmo índice: o mais recente
                log.warning("a página %d tem mais de um arquivo; vale o gravado por último",
                            pagina.indice + 1)
                if ordem < por_indice[pagina.indice][0]:
                    continue
            por_indice[pagina.indice] = (ordem, pagina)
        for indice, bruto in self._p._v1_so_leitura.items():
            por_indice[indice] = ((), pagina_de_json(bruto))
        paginas = {str(p.pid): self.do_modelo(p) for _, p in por_indice.values()}
        return {"versao": VERSAO_DO_LIVRO,
                "paginas": dict(sorted(paginas.items(), key=lambda kv: int(kv[0])))}

    def carregar(self, gravar: bool = False) -> dict:
        """O `livro.json`, ou o recalculado das páginas se ele falta ou está ilegível. Só
        `gravar` (a montagem da abertura, `ordem.montar`) grava o recalculado; ler não
        grava (SPEC-qualidade Q-P8), e a gravação seguinte do livro o leva ao disco."""
        if self._livro is None:
            arquivo = self._p.pasta / ARQUIVO_DO_LIVRO
            try:
                bruto = json.loads(arquivo.read_text(encoding="utf-8"))
                if bruto.get("versao") != VERSAO_DO_LIVRO or not isinstance(
                        bruto.get("paginas"), dict):
                    raise ValueError("versão ou forma inesperada")
            except (OSError, ValueError, AttributeError):
                bruto = self.recalcular()
                if gravar and not self._p.somente_leitura:
                    gv.gravar_json(arquivo, bruto)
            self._livro = bruto
        return self._livro

    def citar(self, pid: int, resumo: dict, gravar: bool) -> dict:
        """A página em disco que o `livro.json` não cita entra nele: gravada (`gravar`, a
        montagem da abertura) ou só na memória (a leitura, o projeto só para leitura), por
        troca e não no lugar. Devolve o livro de agora."""
        if gravar and not self._p.somente_leitura:
            self.atualizar(pid, resumo)
        else:
            livro = self.carregar()
            self._livro = {**livro, "paginas": {**livro["paginas"], str(pid): resumo}}
        return self.carregar()

    def tirar_da_memoria(self, pid: int) -> None:
        """A página sai só do resumo da memória (a ilegível no projeto só para leitura), por
        troca e não no lugar; o `livro.json` não muda."""
        livro = self.carregar()
        self._livro = {**livro, "paginas": {k: v for k, v in livro["paginas"].items()
                                            if k != str(pid)}}

    def esquecer(self) -> None:
        """O resumo da memória sai: a próxima leitura é a do disco (a montagem da abertura) ou a
        refeita das páginas (a v1 deixada na memória)."""
        self._livro = None

    def atualizar(self, pid: int, resumo: Optional[dict]) -> None:
        """O resumo da página no `livro.json` (None: ela sai dele)."""
        self.atualizar_varias({pid: resumo})

    def atualizar_varias(self, resumos: Dict[int, Optional[dict]]) -> None:
        """Os resumos de várias páginas no `livro.json`, numa gravação só (None: a página sai
        dele)."""
        if not resumos:
            return
        with self._p._trava_do_livro:
            livro = self.carregar()
            paginas = {**livro["paginas"], **{str(pid): r for pid, r in resumos.items()}}
            for pid, resumo in resumos.items():
                if resumo is None:
                    del paginas[str(pid)]
            novo = {"versao": livro["versao"],
                    "paginas": dict(sorted(paginas.items(), key=lambda kv: int(kv[0])))}
            gv.gravar_json(self._p.pasta / ARQUIVO_DO_LIVRO, novo)
            self._livro = novo                  # o cache só muda depois de gravado

    def do_modelo(self, pagina: Pagina, *, leve: bool = False) -> dict:
        """O resumo da página no `livro.json` (sem mudar nada: vale numa thread). `leve`, na
        thread da interface: as contagens dos lances ficam as da última gravação, que o gravador
        refaz logo depois, para o Enter não montar o texto da página duas vezes."""
        tabuleiros = len(pagina.tabuleiros)
        # O que falhou na leitura não tem posição a conferir, e o contador chega a zero (U-5a).
        conferidos = sum(1 for d in pagina.diagramas if d.conferido or d.erro)
        # A régua do negrito dela, para a do livro (`regua_do_negrito`), quando foi medida.
        regua = {"regua_do_negrito": pagina.regua_do_negrito} if pagina.regua_do_negrito else {}
        return {"pid": pagina.pid, "pagina_da_fonte": self._p.ordem.pagina_da_fonte(pagina),
                "estado": pagina.estado,
                **resumo_das_confiancas(pagina.entries(), self._p.dados.limiares,
                                        [b.revisado for b in pagina.boxes]),
                "diagramas": tabuleiros,
                "diagramas_por_conferir": max(0, tabuleiros - conferidos),
                # Alguma figurina lida (o modo "livro" das peças, §6.4, sem abrir as páginas).
                "figurinas": any(b.entry.char in FIGURINAS for b in pagina.boxes),
                **(self._dos_lances_guardados(pagina) if leve else self._dos_lances(pagina)),
                **_da_imagem(pagina), **regua, **self._das_amostras(pagina, leve)}

    def _das_amostras(self, pagina: Pagina, leve: bool) -> dict:
        """Os rótulos do contexto para a forma do l e do 1 do livro (`forma_do_livro`), o
        gancho do "f" dela para o do livro (`gancho_do_livro`), quando ela os mede, e as
        palavras que ela leu inteiras (`vocabulario_do_livro`); `leve`, os da última
        gravação: o Enter não monta as linhas da página duas vezes."""
        if leve:
            guardado = ((self._livro or {}).get("paginas") or {}).get(str(pagina.pid)) or {}
            return {k: guardado[k] for k in _AMOSTRAS if k in guardado}
        return {**self._da_forma(pagina), **_do_gancho(pagina), **_das_palavras(pagina)}

    @staticmethod
    def _da_forma(pagina: Pagina) -> dict:
        amostras = amostras_da_forma(pagina) if pagina.boxes else {}
        return {"forma_do_l_e_1": amostras} if any(amostras.values()) else {}

    def _dos_lances_guardados(self, pagina: Pagina) -> dict:
        """As contagens da última gravação; sem nenhuma, a chave falta, e a página conta como
        desconhecida. Sem a trava do livro: quem chama não pode esperar o disco."""
        guardado = ((self._livro or {}).get("paginas") or {}).get(str(pagina.pid)) or {}
        return {k: guardado[k] for k in ("lances_por_conferir", "fortes") if k in guardado}

    def do_livro_com_a_aberta(self, indice: int, pagina: Optional[Pagina]) -> dict:
        """O resumo do livro com as contagens de agora da página aberta (a gravação delas vem
        depois): a etiqueta do progresso, fora do Enter."""
        resumo = dict(self.do_livro())
        if pagina is not None:
            resumo[indice] = {**resumo.get(indice, {}), **self._dos_lances(pagina)}
        return resumo

    def _dos_lances(self, pagina: Pagina) -> dict:
        """`lances_por_conferir` e `fortes`, as contagens da fila Lances (F-4) e da marca forte."""
        from abbychess import decodificador_de_lances as dl
        from abbychess import evidencia as ev

        if not pagina.boxes:
            return {"lances_por_conferir": 0, "fortes": 0}
        chave = self._p.dados.chave_das_pecas
        documento = tx.montar(pagina, com_os_nao_lidos=True)
        return {"lances_por_conferir": dl.lances_por_conferir(documento, ev.conferidos(pagina), chave),
                "fortes": len(ev.da_pagina(pagina, documento, pagina.diagramas, chave).fortes)}


def _da_imagem(pagina: Pagina) -> dict:
    """`imagem`, só na página tratada como imagem (L-9): a gaveta filtra por ela."""
    from abbychess import tipo_de_pagina as tp

    return {"imagem": True} if tp.tratada_como_imagem(pagina) else {}


def resumo_das_confiancas(boxes: Sequence[BoxEntry], limiares: Limiares,
                          revisados: Optional[Sequence[bool]] = None) -> dict:
    """Os boxes da página em `confirmados`, `sem_leitura` e o histograma do resto.

    O histograma tem faixas de 0,01 (a chave é o centésimo de baixo; 100 é a confiança
    1,0) e conta só os boxes lidos e não confirmados, os únicos que um limiar de revisão
    diferente mudaria de lado: com ele, `pendentes_pelo_histograma` dá os pendentes de
    outro limiar (de duas casas) sem abrir a página. O glifo que a palavra desmente
    (`contexto`) é pendente com qualquer limiar: conta em `improvaveis`, fora do resto.
    """
    from abbychess.leitor import FONTE_NENHUMA, FONTES_CONFIRMADAS, precisa_revisao

    confirmados = sem_leitura = pendentes = improvaveis = 0
    histograma: Dict[int, int] = {}
    revisados = revisados or [False] * len(boxes)
    for b, revisado, improvavel in zip(boxes, revisados, contexto.improvaveis_da_lista(boxes)):
        if improvavel and not revisado:
            improvaveis += 1
            pendentes += 1
            continue
        if not revisado and precisa_revisao(b.char, b.source, b.confidence, limiares):
            pendentes += 1
        if b.source in FONTES_CONFIRMADAS or revisado:      # o revisado é aceito (§6.3)
            confirmados += 1
        elif not b.char or b.source == FONTE_NENHUMA:
            sem_leitura += 1
        else:
            faixa = _faixa(b.confidence)
            histograma[faixa] = histograma.get(faixa, 0) + 1
    return {"boxes": len(boxes), "pendentes": pendentes, "confirmados": confirmados,
            "sem_leitura": sem_leitura, "improvaveis": improvaveis,
            "histograma": {str(k): histograma[k] for k in sorted(histograma)}}


def pendentes_pelo_histograma(resumo: dict, revisao: float) -> int:
    """Os pendentes da página com o limiar `revisao` (de duas casas, de 0,00 a 1,00), pelo
    histograma."""
    corte = math.floor(round(float(revisao) * 100, 6))
    return (resumo["sem_leitura"] + int(resumo.get("improvaveis", 0) or 0)
            + sum(n for k, n in resumo["histograma"].items() if int(k) < corte))


def _faixa(confianca: float) -> int:
    # Arredondar a 6 casas antes do piso põe 0,29 na faixa 29, e não na 28 que
    # `0.29 * 100 == 28.999…` daria. Confiança 1,0 tem a faixa 100 só dela, para o limiar
    # 1,00 (o máximo das opções) não a contar como pendente.
    return min(100, max(0, math.floor(round(float(confianca) * 100, 6))))


# ----------------------------------------------------------------------
# A forma do l e do 1 do livro
# ----------------------------------------------------------------------
#
# A regra da forma (`contexto._pela_forma`) mede o l das palavras e o 1 dos números da página e
# decide pelo que é diferente nas duas formas (no Grau, *Rudimentos*, a largura: o l de 7 px, o
# 1 de 9). Uma página precisa de três de cada, e 87 das 203 do Grau não têm. Os mesmos rótulos
# de todas as páginas dão a forma do livro: cada página guarda as suas no resumo do
# `livro.json` (`amostras_da_forma`, por `ResumoDoLivro.do_modelo`), o resumo as junta
# (`forma_do_livro`), e o projeto põe a do livro na página que entrega
# (`Pagina.forma_do_livro`), que o juízo usa onde ela não mede sozinha.
#
# **Por que não ensinar os rótulos.** Medido no Grau (09/12/2026, 40 páginas ensinando e 40
# lendo): nos padrões do livro, 30 rótulos de cada fazem 626 dos 1.880 l da prosa serem lidos
# como 1 (eram 43), porque o recorte esticado a 32×32 apaga a largura; a rede global estica do
# mesmo jeito. Só a forma medida em pixels separa os dois.


def amostras_da_forma(pagina) -> Dict[str, Dict[str, int]]:
    """Os rótulos do contexto da página: {"l": {"29x7": n}, "1": {...}}, quantos l e 1 de
    referência (`contexto._referencias_da_forma`) de cada altura×largura, sem os que o juízo
    marca. Vão ao resumo do `livro.json` (`ResumoDoLivro.do_modelo`)."""
    char = contexto._chars(pagina)
    julgados = contexto.julgar(pagina)
    entry = {b.gid: b.entry for b in pagina.boxes if b.entry.char and b.gid not in julgados}
    palavras = [(p, "".join(char[g] for g in p)) for ln in tx.linhas_dos_gids(pagina) for p in ln]
    return {c: _histograma(medidas)
            for c, medidas in zip(("l", "1"), contexto._referencias_da_forma(palavras, entry))}


def _histograma(medidas: Sequence[Tuple[int, int]]) -> Dict[str, int]:
    contagem: Dict[str, int] = {}
    for h, w in medidas:
        chave = f"{h}x{w}"
        contagem[chave] = contagem.get(chave, 0) + 1
    return dict(sorted(contagem.items()))


def forma_do_livro(amostras: Iterable[Optional[dict]]
                   ) -> Optional[Tuple[Tuple[float, float], ...]]:
    """A forma do l e do 1 do livro, das `amostras_da_forma` das páginas: as medianas de
    todas, como `contexto._formas_da_pagina` (None com poucas, ou com as duas iguais). A
    página que não mede sozinha usa esta (`Pagina.forma_do_livro`): no Grau, 87 das 203."""
    medidas: Dict[str, List[Tuple[int, int]]] = {"l": [], "1": []}
    for da_pagina in amostras:
        for c, contagem in (da_pagina or {}).items():
            if c in medidas:
                medidas[c] += _medidas_do_histograma(contagem)
    if min(len(m) for m in medidas.values()) < contexto.FORMAS_DA_PAGINA:
        return None
    formas = (contexto._forma_mediana(medidas["l"]), contexto._forma_mediana(medidas["1"]))
    return None if formas[0] == formas[1] else formas


def _medidas_do_histograma(contagem: Dict[str, int]) -> List[Tuple[int, int]]:
    saida: List[Tuple[int, int]] = []
    for chave, n in contagem.items():
        h, w = (int(x) for x in chave.split("x"))
        saida += [(h, w)] * int(n)
    return saida


# ----------------------------------------------------------------------
# O gancho do "f" do livro
# ----------------------------------------------------------------------
#
# O gancho do "f" (`layout.partir_depois_do_f`) precisa de três "f" dentro de palavra no
# trecho, ou na página; no vol. 7 do Yusupov, 117 de 263 páginas não os têm, e "ofpoints",
# "ofgames" e "ofthe" ficavam colados nelas. Cada página guarda o dela no resumo, em larguras
# (`gancho_do_f`), e o do livro é a mediana (no vol. 7, p10 0,28, mediana 0,32, p90 0,39).

#: As páginas que precisam medir o gancho para o do livro valer.
PAGINAS_DO_GANCHO = 5

#: Em quantas outras páginas a palavra precisa ter sido lida para entrar no vocabulário do
#: livro. Medido no vol. 7 do Yusupov: com 2, o "Your" (lido inteiro numa página só) saía, e o
#: lixo da linha embaralhada do fim de capítulo ("wread theron"), que se repete, ficava.
PAGINAS_DA_PALAVRA = 1

#: As chaves do resumo que a gravação `leve` copia da anterior (`ResumoDoLivro._das_amostras`).
_AMOSTRAS = ("forma_do_l_e_1", "gancho_do_f", "palavras")


def _das_palavras(pagina: Pagina) -> dict:
    """As palavras que a página leu inteiras (vazio sem nenhuma)."""
    char = {b.gid: b.entry.char for b in pagina.boxes}
    palavras = pl.da_pagina(tx.linhas_dos_gids(pagina), char) if pagina.boxes else []
    return {"palavras": palavras} if palavras else {}


def _do_gancho(pagina: Pagina) -> dict:
    """O gancho do "f" da página, em larguras, nas palavras do Documento (vazio se ela não o
    mede)."""
    if not pagina.boxes:
        return {}
    entry = {b.gid: b.entry for b in pagina.boxes}
    palavras = [[entry[g] for g in p if g in entry]
                for linha in tx.linhas_dos_gids(pagina) for p in linha]
    gancho = layout.gancho_das_palavras(palavras, pagina.entries())
    return {"gancho_do_f": round(gancho, 4)} if gancho > 0 else {}


def gancho_do_livro(ganchos: Iterable[Optional[float]]) -> float:
    """A mediana dos ganchos das páginas que o medem; 0 com menos de `PAGINAS_DO_GANCHO`."""
    medidos = sorted(g for g in ganchos if g)
    if len(medidos) < PAGINAS_DO_GANCHO:
        return 0.0
    meio = len(medidos) // 2
    return medidos[meio] if len(medidos) % 2 else (medidos[meio - 1] + medidos[meio]) / 2
