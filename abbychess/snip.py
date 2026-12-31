"""O Snip: a ordem de leitura desenhada à mão, para o layout complexo em que a automática erra.

O usuário liga a ferramenta e arrasta, na ordem em que a página se lê, um retângulo em volta de
cada pedaço. Ao concluir (Enter, ou o botão de novo), cada retângulo vira uma área de texto do
usuário com aquele número na ordem, e o Documento passa a ler nessa sequência. Sem OCR de novo:
o Documento é derivado das áreas (`texto.montar`).

As regras (`aplicar`):

- **o retângulo é uma área do usuário**: o layout não a divide, e ela vale sobre a automática
  onde as duas se cobrem (`zonas.zona_que_vale`);
- **a função vem da área que ela cobre**: o snip sobre um título continua título (a função
  de mais da metade dos glifos dele, se for de texto), salvo se o usuário escolheu a função dele (o menu
  do botão, ou K capítulo, H título, S subtítulo, G título do diagrama, L legenda… com o Snip
  ligado: `FUNCOES_DO_SNIP`);
- **o snip pode ser imagem** (I, ou Imagem no menu): o pedaço vira área de imagem, a figura do
  Documento e da exportação, no lugar da área de imagem que já cobria o centro dele, e os
  glifos lidos dentro dele saem da página no mesmo passo do desfazer (a releitura também não
  os daria, `zonas.filtrar`);
- **ou diagrama** (D): o tabuleiro que a detecção não achou, ou tomou por figura. A área toma o
  lugar da de diagrama e da de imagem que ela cobre, os glifos dentro dela saem, e o tabuleiro é
  lido ao aplicar (`_ler_os_diagramas`), se a página já foi lida;
- **ou ignorar** (X): a sujeira, o carimbo, a anotação. Os glifos, as figuras e os diagramas
  dentro dele saem da página, e a releitura não os traz de volta;
- **o diagrama, a figura e a tabela não viram texto**: a área deles fica, e entra logo depois
  do snip que contém o centro dela;
- **a área de texto que perdeu todos os glifos para os snips sai**; a que guardou algum fica,
  salvo se ela, ficando, tomaria de volta um glifo de dentro de um snip (a do usuário menor
  que ele, como a de um Snip anterior refeito por cima): essa sai também;
- **o que não foi marcado mantém o lugar**: o grupo dos snips entra onde estava a primeira área
  que eles cobriram, e as outras seguem a ordem que tinham (o cabeçalho continua antes, o
  rodapé depois).

Enquanto o Snip está ligado, o engano num pedaço se desfaz sem perder os outros: o desfazer
(Ctrl+Z) tira o último marcado (e o refazer o devolve), o clique escolhe um pedaço e o Delete
(`snip_tirar_pedaco` no `atalhos.yaml`) ou o Backspace tira o escolhido, ou o último sem
escolha — também desfazível. Com um pedaço escolhido, a letra (ou o menu do botão) troca a
função dele, e não a dos próximos. É o desfazer do layout (`ControladorDeLayout._trocar`) em miniatura: os pedaços
ainda não são áreas da página, e por isso o histórico deles é do Snip, e não do projeto; o
fim é que vira um passo só do desfazer do projeto. Sair da página (outra página, o Ctrl+T,
fechar o projeto) aplica o que foi marcado nela, como desligar o Snip (`gravar_ao_sair`).

Sem Qt: a janela só desenha os retângulos e liga as teclas (`app/snip_na_imagem.py`).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import replace
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

from core.box_model import BoxEntry

from abbychess import zonas as zn
from abbychess.modelo import LIDAS

Caixa = Tuple[int, int, int, int]

#: A função que faz do snip uma área de imagem: o pedaço fica como figura, e os glifos lidos
#: dentro dele saem da página (`SnipDaPagina.concluir`), como sairiam na releitura.
FIGURA = zn.FUNCAO_DO_TIPO[zn.IMAGEM]
#: As funções que o usuário pode dar a um snip: todas as das áreas.
FUNCOES_DO_SNIP = tuple(zn.FUNCOES)

# Áreas manuais que pertencem à moldura da página, e não ao conteúdo reordenado pelo Snip.
FUNCOES_DA_MARGEM = frozenset({"cabecalho", "rodape", "numero_de_pagina"})


def sem_snips(zonas: Sequence[zn.Zona]) -> List[zn.Zona]:
    """Tira as áreas manuais do corpo criadas pelo Snip (as de imagem, diagrama e ignorar
    também; o que elas tiraram da página volta só com o desfazer ou relendo).

    As áreas automáticas e as áreas que não são de texto ficam; cabeçalho, rodapé e número
    de página também ficam, pois são moldura da página e não trechos reordenados pelo Snip.
    """
    return [z for z in zonas
            if not z.snip and (z.automatica or z.tipo != zn.TEXTO or z.funcao in FUNCOES_DA_MARGEM)]


def aplicar(zonas: Sequence[zn.Zona], caixas: Sequence[Caixa], boxes: Sequence[BoxEntry],
            largura: int, altura: int, numeros: Dict[str, int],
            funcoes: Sequence[Optional[str]] = ()) -> List[zn.Zona]:
    """As áreas da página com os snips `caixas` (na ordem de leitura) e a ordem de todas
    gravada. `numeros` é a ordem de agora ({id: número}, `texto.numeros_das_areas`);
    `funcoes`, a função escolhida para cada snip (`None` ou faltando: a da área que ele cobre).
    O snip que não é de texto toma o lugar das áreas que ele troca (`_toma_o_lugar`).
    Levanta `ValueError` se um snip é pequeno demais ou cai fora da página, ou se a função não
    existe (`FUNCOES_DO_SNIP`)."""
    antigas = list(zonas)
    escolhidas = list(funcoes) + [None] * (len(caixas) - len(funcoes))
    snips = [replace(_com_a_escolhida(zn.nova(_tipo_do_snip(f), c, largura, altura), f,
                                      antigas, boxes), snip=True)
             for c, f in zip(caixas, escolhidas)]
    ficam, cobertas = _as_que_ficam(antigas, snips, boxes)
    ficam = [z for z in ficam if not _trocada(z, snips)]
    grupo = _o_grupo(snips, ficam)
    resto = sorted((z for z in ficam if z not in grupo), key=lambda z: _posicao(z, numeros))
    corte = _antes_do_grupo(resto, cobertas, numeros)
    ordem = resto[:corte] + grupo + resto[corte:]
    return [replace(z, ordem=k) for k, z in enumerate(ordem)]


def _centro(caixa) -> Tuple[float, float]:
    """O centro de uma área ou de um glifo."""
    return (caixa.x1 + caixa.x2) / 2, (caixa.y1 + caixa.y2) / 2


def _tipo_do_snip(funcao: Optional[str]) -> str:
    """O tipo da área do snip: o da função; texto sem escolha (a função inválida é recusada
    depois, em `_com_a_escolhida`)."""
    return zn.TIPO_DA_FUNCAO.get(funcao or "", zn.TEXTO)


def _trocada(zona: zn.Zona, snips: Sequence[zn.Zona]) -> bool:
    """A área antiga de imagem, diagrama ou ignorar de que um snip toma o lugar."""
    return zona.tipo != zn.TEXTO and any(_toma_o_lugar(s, zona) for s in snips)


def _toma_o_lugar(snip: zn.Zona, zona: zn.Zona) -> bool:
    """O snip de imagem troca a imagem com o centro dentro dele (duas figuras iguais no
    Documento e na exportação, senão); o de ignorar, tudo o que tem o centro nele. O de
    diagrama troca o diagrama e a imagem com o centro nele e a automática de imagem ou de
    ignorar que cobre o centro dele: ela venceria o diagrama na releitura (`zonas.PRIORIDADE`),
    e o tabuleiro que a segmentação tomou por figura continuaria perdido."""
    dentro = snip.contem(*_centro(zona))
    if snip.tipo == zn.DIAGRAMA:
        cobre = zona.automatica and zona.contem(*_centro(snip))
        if zona.tipo == zn.IGNORAR:
            return cobre
        return dentro or (cobre and zona.tipo == zn.IMAGEM)
    return dentro and (snip.tipo == zn.IGNORAR or snip.tipo == zona.tipo)


def caixas_sem_glifos(caixas: Sequence[Caixa], funcoes: Sequence[Optional[str]]) -> List[Caixa]:
    """Os retângulos marcados como imagem, diagrama ou ignorar: os glifos lidos dentro deles
    saem da página."""
    return [c for c, f in zip(caixas, funcoes) if _tipo_do_snip(f) != zn.TEXTO]


def caixas_ignoradas(caixas: Sequence[Caixa], funcoes: Sequence[Optional[str]]) -> List[Caixa]:
    """Os retângulos marcados para ignorar: os diagramas lidos dentro deles também saem."""
    return [c for c, f in zip(caixas, funcoes) if _tipo_do_snip(f) == zn.IGNORAR]


def diagramas_a_ler(zonas: Sequence[zn.Zona], tabuleiros: Sequence[Caixa]) -> List[zn.Zona]:
    """Os snips de diagrama sem tabuleiro lido dentro deles."""
    centros = [((t[0] + t[2]) / 2, (t[1] + t[3]) / 2) for t in tabuleiros]
    return [z for z in zonas if z.snip and z.tipo == zn.DIAGRAMA
            and not any(z.contem(*c) for c in centros)]


def _com_a_escolhida(snip: zn.Zona, funcao: Optional[str], antigas: Sequence[zn.Zona],
                     boxes: Sequence[BoxEntry]) -> zn.Zona:
    """O snip com a função que o usuário escolheu; sem escolha, a da área que ele cobre."""
    if funcao is None:
        return _com_a_funcao(snip, antigas, boxes)
    if funcao not in FUNCOES_DO_SNIP:
        raise ValueError(f"A função {funcao!r} não existe.")
    return replace(snip, funcao=funcao)


def _com_a_funcao(snip: zn.Zona, antigas: Sequence[zn.Zona],
                  boxes: Sequence[BoxEntry]) -> zn.Zona:
    """O snip com a função das áreas de texto (título, nota, legenda...) que valem para mais
    da metade dos glifos dentro dele; senão, texto.

    A maior área sozinha não basta: o snip em volta de uma legenda de 20 glifos e de três
    linhas de lances de 15 ficava legenda inteiro, com os lances dentro, por ela ser a área
    com mais glifos. A ligação ao diagrama vem da área daquela função com mais glifos."""
    dentro = [b for b in boxes if snip.contem(*_centro(b))]
    areas = [zn.zona_que_vale(antigas, *_centro(b)) for b in dentro]
    funcao = _funcao_de_mais_da_metade(areas)
    if funcao is None or funcao == snip.funcao:
        return snip
    da_funcao = [z for z in areas if z is not None and z.funcao == funcao]
    maior = max(set(da_funcao), key=da_funcao.count)
    return replace(snip, funcao=funcao, diagrama_id=maior.diagrama_id)


def _funcao_de_mais_da_metade(areas: Sequence[Optional[zn.Zona]]) -> Optional[str]:
    """A função das áreas de texto que valem para mais da metade dos glifos (a área de cada
    um em `areas`, `None` sem área), ou None."""
    votos = Counter(z.funcao for z in areas if z is not None and z.tipo == zn.TEXTO)
    if not votos:
        return None
    funcao, n = votos.most_common(1)[0]
    return funcao if 2 * n > len(areas) else None


def _as_que_ficam(antigas: List[zn.Zona], snips: List[zn.Zona],
                  boxes: Sequence[BoxEntry]) -> Tuple[List[zn.Zona], List[zn.Zona]]:
    """(as áreas antigas que ficam, as que os snips cobriram). Fica a que não é de texto, a
    que ainda vale para algum glifo e a que já não tinha glifo; a coberta é a de texto que
    perdeu glifos para os snips e a não-texto com o centro dentro de um snip."""
    tinha, guarda, perdeu = _os_glifos_de_cada(antigas, snips, boxes)
    ficam = [z for z in antigas if z.tipo != zn.TEXTO or id(z) in guarda or id(z) not in tinha]
    ficam = _sem_as_que_tomam_dos_snips(ficam, snips, boxes)
    return ficam, [z for z in antigas if _coberta(z, snips, perdeu)]


def _sem_as_que_tomam_dos_snips(ficam: List[zn.Zona], snips: List[zn.Zona],
                                boxes: Sequence[BoxEntry]) -> List[zn.Zona]:
    """Sem as áreas de texto que, ficando, tomariam um glifo de dentro de um snip: a do
    usuário menor que ele (a de um Snip anterior, refeito por cima) vale sobre ele no
    Documento (`zonas.zona_que_vale`). Ela sai; o glifo dela fora dos snips fica sem área e
    mantém o lugar."""
    dentro = [(x, y) for x, y in map(_centro, boxes) if zn.zona_que_vale(snips, x, y)]
    while True:
        tomam = _as_que_tomam(dentro, snips, ficam)
        if not tomam:
            return ficam
        ficam = [z for z in ficam if id(z) not in tomam]


def _as_que_tomam(dentro, snips: List[zn.Zona], ficam: List[zn.Zona]) -> set:
    """Os ids das áreas de texto de `ficam` que valem, no Documento, num dos pontos `dentro`."""
    vencedoras = (zn.zona_que_vale(snips + ficam, x, y) for x, y in dentro)
    return {id(z) for z in vencedoras
            if z is not None and z.tipo == zn.TEXTO and not any(z is s for s in snips)}


def _os_glifos_de_cada(antigas: List[zn.Zona], snips: List[zn.Zona],
                       boxes: Sequence[BoxEntry]) -> Tuple[set, set, set]:
    """Os ids das áreas antigas (as que valiam para algum glifo; as que valem ainda com os
    snips; as que perderam algum para eles). O glifo dentro de um snip é dele, mesmo sob uma
    área antiga menor. O id do None, que entra junto, não é de área."""
    centros = [_centro(b) for b in boxes]
    antes = [zn.zona_que_vale(antigas, x, y) for x, y in centros]
    depois = [zn.zona_que_vale(snips, x, y) or zn.zona_que_vale(antigas, x, y)
              for x, y in centros]
    tinha = {id(z) for z in antes}
    guarda = {id(z) for z in depois}
    perdeu = {id(a) for a, d in zip(antes, depois) if d is not a}
    return tinha, guarda, perdeu


def _coberta(zona: zn.Zona, snips: List[zn.Zona], perdeu: set) -> bool:
    if zona.tipo != zn.TEXTO:
        return any(s.contem(*_centro(zona)) for s in snips)
    return id(zona) in perdeu


def _o_grupo(snips: List[zn.Zona], ficam: List[zn.Zona]) -> List[zn.Zona]:
    """Os snips na ordem marcada, cada um seguido dos diagramas (figuras, tabelas) com o
    centro dentro dele, de cima para baixo."""
    grupo: List[zn.Zona] = []
    for s in snips:
        grupo.append(s)
        dentro = [z for z in ficam
                  if z.tipo != zn.TEXTO and z not in grupo and s.contem(*_centro(z))]
        grupo += sorted(dentro, key=lambda z: (z.y1, z.x1))
    return grupo


def _antes_do_grupo(resto: List[zn.Zona], cobertas: List[zn.Zona],
                    numeros: Dict[str, int]) -> int:
    """Quantas das áreas que ficaram (na ordem de agora) vêm antes do grupo dos snips: as
    que estavam antes da primeira que eles cobriram. Sem nenhuma coberta, o grupo vai ao fim."""
    if not cobertas:
        return len(resto)
    lugar = min(_posicao(z, numeros) for z in cobertas)
    return sum(1 for z in resto if _posicao(z, numeros) < lugar)


def _posicao(zona: zn.Zona, numeros: Dict[str, int]) -> Tuple[int, int, int]:
    """A posição da área na ordem de agora; a sem número vai depois, pela altura."""
    numero: Optional[int] = numeros.get(zona.id)
    return (0, numero, 0) if numero is not None else (1, zona.y1, zona.x1)


class Passo(NamedTuple):
    """Um passo do histórico do Snip ligado: "pôs", "tirou" ou "trocou" (a função)."""

    tipo: str
    posicao: int
    caixa: Caixa
    funcao: Optional[str]
    #: A função de antes, no "trocou".
    antes: Optional[str] = None


def _nome_da_funcao(funcao: Optional[str]) -> str:
    return zn.NOMES_DAS_FUNCOES[funcao].lower() if funcao else "automática (a da área)"


#: As letras do Snip ligado (`app/snip_na_imagem.TECLAS_DA_FUNCAO`), no aviso de ligar.
AS_LETRAS = ("Antes do arraste: K capítulo, H título, S subtítulo, G título do diagrama, "
             "L legenda, T texto, D diagrama, I imagem, X ignorar, A automática.")


class SnipDaPagina:
    """A ferramenta na página aberta: os retângulos desenhados até agora e o fim. Fala pelos
    `Eventos` da página (`snip_mudou`), e o fim é uma transação do desfazer do layout."""

    def __init__(self, layout):
        self.layout = layout
        self.pagina = layout.pagina
        #: Os retângulos desenhados, na ordem (em pixels da página).
        self.caixas: List[Caixa] = []
        #: A função escolhida para cada retângulo (`None`: a da área que ele cobre).
        self.funcoes: List[Optional[str]] = []
        #: A função dos próximos retângulos (o menu do botão, as letras); `None`: automática.
        self.funcao_seguinte: Optional[str] = None
        #: O pedaço escolhido pelo clique (a posição em `caixas`), que o Delete tira.
        self.escolhido: Optional[int] = None
        self.ligado = False
        #: O histórico dos pedaços (`Passo`): o que o desfazer volta e o refazer refaz.
        self._feitos: List[Passo] = []
        self._desfeitos: List[Passo] = []
        self.pagina.eventos.ligar("pagina_trocou", self._pagina_trocou)

    @property
    def pode_desfazer(self) -> bool:
        return self.ligado and bool(self._feitos)

    @property
    def pode_refazer(self) -> bool:
        return self.ligado and bool(self._desfeitos)

    def _esquecer(self) -> None:
        """Sem pedaços, sem escolha e sem histórico."""
        self.caixas, self.funcoes, self.escolhido = [], [], None
        self._feitos, self._desfeitos = [], []

    def ligar(self) -> None:
        """Liga com a função dos próximos que já estiver escolhida (o menu liga o Snip)."""
        self._esquecer()
        self.ligado = True
        self.pagina.eventos.emitir("snip_mudou")
        self.pagina._avisar("Snip: arraste em volta de cada pedaço da página na ordem de "
                            "leitura; Enter aplica, ou desligue o Snip para gravar; "
                            "{desfazer} ou Backspace tira o último, o "
                            "clique escolhe um: {snip_tirar_pedaco} o tira e a letra troca a função dele; "
                            "{fechar_sobreposicao} cancela. " + AS_LETRAS, 0)

    def escolher_funcao(self, funcao: Optional[str]) -> None:
        """A função do pedaço escolhido (um passo do histórico) ou, sem escolha, a dos próximos
        retângulos; `None` (ou vazia): a da área que cada um cobre."""
        funcao = funcao or None
        if funcao is not None and funcao not in FUNCOES_DO_SNIP:
            raise ValueError(f"A função {funcao!r} não existe.")
        if self.escolhido is not None:
            aviso = self._trocar_a_do_escolhido(self.escolhido, funcao)
        else:
            self.funcao_seguinte = funcao
            self.pagina.eventos.emitir("snip_mudou")
            aviso = f"Snip: os próximos pedaços como {_nome_da_funcao(funcao)}."
        self.pagina._avisar(aviso, 0)

    @property
    def funcao_no_menu(self) -> Optional[str]:
        """A que o menu do botão marca: a do pedaço escolhido, ou a dos próximos."""
        return self.funcao_seguinte if self.escolhido is None else self.funcoes[self.escolhido]

    def _trocar_a_do_escolhido(self, k: int, funcao: Optional[str]) -> str:
        """O pedaço continua escolhido, no lugar dele na ordem. Devolve o aviso."""
        antes = self.funcoes[k]
        if funcao != antes:
            self._fazer(Passo("trocou", k, self.caixas[k], funcao, antes))
        else:
            self.pagina.eventos.emitir("snip_mudou")     # o menu volta a marcar a dele
        return (f"Snip: pedaço {k + 1} como {_nome_da_funcao(funcao)} · {{desfazer}} desfaz · "
                "o clique fora dele o solta.")

    def acrescentar(self, x1: int, y1: int, x2: int, y2: int) -> None:
        """O arraste marca o próximo pedaço; o clique (o arraste pequeno demais para área)
        escolhe o pedaço sob ele, ou desfaz a escolha fora de todos."""
        p = self.pagina
        if not self.ligado or p.imagem is None:
            return
        largura, altura = p.imagem.size
        try:
            z = zn.nova(zn.TEXTO, (x1, y1, x2, y2), largura, altura)
        except ValueError as erro:
            clique = max(abs(x2 - x1), abs(y2 - y1)) < zn.MENOR_LADO
            if not self.escolher((x1 + x2) / 2, (y1 + y2) / 2) and not clique:
                p._avisar(f"Snip: {erro}", 5000)
            return
        self._fazer(Passo("pôs", len(self.caixas), z.caixa, self.funcao_seguinte))
        como = (f" como {zn.NOMES_DAS_FUNCOES[self.funcao_seguinte].lower()}"
                if self.funcao_seguinte else "")
        p._avisar(f"Snip {len(self.caixas)} marcado{como} · o próximo; Enter aplica ou "
                  "desligue o Snip para gravar · "
                  "{desfazer} tira o último · {fechar_sobreposicao} cancela.", 0)

    def escolher(self, x: float, y: float) -> bool:
        """Escolhe o pedaço sob o ponto (o menor, se vários o cobrem), ou desfaz a escolha
        fora de todos. Verdadeiro se escolheu um."""
        sob = [((c[2] - c[0]) * (c[3] - c[1]), k) for k, c in enumerate(self.caixas)
               if c[0] <= x <= c[2] and c[1] <= y <= c[3]]
        self.escolhido = min(sob)[1] if sob else None
        self.pagina.eventos.emitir("snip_mudou")
        if self.escolhido is not None:
            self.pagina._avisar(f"Snip: pedaço {self.escolhido + 1} escolhido · "
                                "{snip_tirar_pedaco} o tira · a letra troca a função dele.", 0)
        return self.escolhido is not None

    def tirar(self) -> None:
        """Tira o pedaço escolhido, ou o último sem escolha; os outros ficam, na ordem
        (um passo do histórico do Snip: o desfazer o devolve no lugar)."""
        if not self.ligado or not self.caixas:
            return
        k = self.escolhido if self.escolhido is not None else len(self.caixas) - 1
        self._fazer(Passo("tirou", k, self.caixas[k], self.funcoes[k]))
        self.pagina._avisar(f"Snip: pedaço {k + 1} tirado; {len(self.caixas)} marcado(s) · "
                            "{desfazer} o devolve.", 4000)

    def voltar(self) -> None:
        """Backspace: o mesmo que tirar."""
        self.tirar()

    def desfazer(self) -> bool:
        """O último passo dos pedaços ao contrário (o pedaço marcado sai, o tirado volta ao
        lugar, a função trocada volta). Verdadeiro se havia o que desfazer."""
        if not self.pode_desfazer:
            return False
        passo = self._feitos.pop()
        self._desfeitos.append(passo)
        self._aplicar(passo, ao_contrario=True)
        self.pagina._avisar(f"Snip: desfeito; {len(self.caixas)} marcado(s) · {{refazer}} "
                            "refaz.", 4000)
        return True

    def refazer(self) -> bool:
        if not self.pode_refazer:
            return False
        passo = self._desfeitos.pop()
        self._feitos.append(passo)
        self._aplicar(passo, ao_contrario=False)
        self.pagina._avisar(f"Snip: refeito; {len(self.caixas)} marcado(s).", 4000)
        return True

    def _fazer(self, passo: Passo) -> None:
        """Um passo novo: aplica, guarda no histórico e esquece o que estava desfeito."""
        self._feitos.append(passo)
        self._desfeitos = []
        self._aplicar(passo, ao_contrario=False)

    def _aplicar(self, passo: Passo, ao_contrario: bool) -> None:
        """Põe ou tira o pedaço do passo (`ao_contrario`: o inverso), sem escolha; ou troca a
        função dele, que fica escolhido."""
        tipo, k, caixa, funcao, antes = passo
        if tipo == "trocou":
            self.funcoes[k] = antes if ao_contrario else funcao
            self.escolhido = k
            self.pagina.eventos.emitir("snip_mudou")
            return
        if (tipo == "pôs") != ao_contrario:
            self.caixas.insert(k, caixa)
            self.funcoes.insert(k, funcao)
        else:
            del self.caixas[k]
            del self.funcoes[k]
        self.escolhido = None
        self.pagina.eventos.emitir("snip_mudou")

    def cancelar(self) -> None:
        """Esc: os retângulos somem e nada muda na página."""
        if self.caixas:
            self.pagina._avisar("Snip cancelado: a ordem ficou como estava.", 4000)
        self._esquecer()
        self.funcao_seguinte = None
        self.pagina.eventos.emitir("snip_mudou")

    def concluir(self) -> bool:
        """Os retângulos viram as áreas da página, na ordem marcada (um passo do desfazer).
        Verdadeiro se mudou alguma coisa."""
        caixas, funcoes = self.caixas, self.funcoes
        self._esquecer()
        self.funcao_seguinte, self.ligado = None, False
        self.pagina.eventos.emitir("snip_mudou")
        modelo = self.pagina.modelo              # antes: sem glifo, ela volta a não lida
        lida = modelo is not None and modelo.estado in LIDAS
        gravou = self._gravar(caixas, funcoes)
        if gravou and lida:
            self._ler_os_diagramas()
        return gravou

    def _ler_os_diagramas(self) -> None:
        """Lê o tabuleiro de cada snip de diagrama que ainda não tem um, como o
        {reconhecer_area} faria (cada leitura é um passo do desfazer). A página ainda não lida
        fica para o reconhecer dela, que segue as áreas."""
        p = self.pagina
        for zona in diagramas_a_ler(self.layout.zonas, p.tabuleiros):
            p.leitura.reconhecer_zona(zona)

    def gravar_ao_sair(self) -> bool:
        """Antes de sair da página: o que foi marcado nela vira as áreas dela, em vez de se
        perder. O Snip continua ligado, com a mesma função, para a página seguinte."""
        if not self.caixas:
            return False
        caixas, funcoes = self.caixas, self.funcoes
        self._esquecer()
        self.pagina.eventos.emitir("snip_mudou")
        return self._gravar(caixas, funcoes)

    def _gravar(self, caixas: List[Caixa], funcoes: List[Optional[str]]) -> bool:
        """As áreas da página trocadas pelas dos retângulos, num passo do desfazer."""
        p = self.pagina
        if not caixas or p.imagem is None:
            return False
        largura, altura = p.imagem.size
        boxes = list(p.boxes or [])
        base = list(self.layout.zonas)
        numeros = self.layout.numeros() if base else {}
        if not base and boxes:                    # sem áreas: as automáticas são o resto
            base = zn.com_ids(zn.automaticas(boxes, p.tabuleiros, largura, altura))
        # O cabeçalho e o rodapé corridos que o livro aprendeu, nas áreas automáticas: o snip
        # em volta do cabeçalho herda "cabeçalho", não o "título" da regra local.
        base = self.layout.com_as_margens_aprendidas(base)
        zonas = aplicar(base, caixas, boxes, largura, altura, numeros, funcoes)
        diagramas = list(p.modelo.diagramas) if p.modelo is not None else []
        self.layout.substituir(zn.vincular_legendas(zn.com_ids(zonas), diagramas),
                               "Snip: ordem de leitura",
                               sem_os_glifos_em=caixas_sem_glifos(caixas, funcoes),
                               sem_os_diagramas_em=caixas_ignoradas(caixas, funcoes))
        falta = (" · {reconhecer_pagina} lê o diagrama marcado"
                 if diagramas_a_ler(self.layout.zonas, p.tabuleiros) else "")
        p._avisar(f"Snip: {len(caixas)} área(s) na ordem marcada · {{desfazer}} desfaz{falta}.",
                  8000)
        return True

    def limpar(self) -> bool:
        """Remove os snips já aplicados e deixa a página pronta para marcá-los de novo."""
        self.cancelar()
        zonas = sem_snips(self.layout.zonas)
        if len(zonas) == len(self.layout.zonas):
            self.pagina._avisar("Snip: não havia áreas do corpo para limpar.", 5000)
            return False
        self.layout.substituir(zn.vincular_legendas(zn.com_ids(zonas),
                                                    list(self.pagina.diagramas)),
                               "Limpar snips")
        self.pagina._avisar("Snip: áreas do corpo limpas; marque-as de novo na ordem de leitura.",
                            8000)
        return True

    def _pagina_trocou(self) -> None:
        if self.caixas or self._feitos:
            self._esquecer()
            self.pagina.eventos.emitir("snip_mudou")
