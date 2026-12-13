"""O Snip: a ordem de leitura desenhada à mão, para o layout complexo em que a automática erra.

O usuário liga a ferramenta e arrasta, na ordem em que a página se lê, um retângulo em volta de
cada pedaço. Ao concluir (Enter, ou o botão de novo), cada retângulo vira uma área de texto do
usuário com aquele número na ordem, e o Documento passa a ler nessa sequência. Sem OCR de novo:
o Documento é derivado das áreas (`texto.montar`).

As regras (`aplicar`):

- **o retângulo é uma área do usuário**: o layout não a divide, e ela vale sobre a automática
  onde as duas se cobrem (`zonas.zona_que_vale`);
- **a função vem da área que ela cobre**: o snip sobre um título continua título (a área da
  maioria dos glifos dele, se for de texto), salvo se o usuário escolheu a função dele (o menu
  do botão, ou K capítulo, H título, G título do diagrama, L legenda… com o Snip ligado:
  `FUNCOES_DO_SNIP`);
- **o diagrama, a figura e a tabela não viram texto**: a área deles fica, e entra logo depois
  do snip que contém o centro dela;
- **a área de texto que perdeu todos os glifos para os snips sai**; a que guardou algum fica,
  salvo se ela, ficando, tomaria de volta um glifo de dentro de um snip (a do usuário menor
  que ele, como a de um Snip anterior refeito por cima): essa sai também;
- **o que não foi marcado mantém o lugar**: o grupo dos snips entra onde estava a primeira área
  que eles cobriram, e as outras seguem a ordem que tinham (o cabeçalho continua antes, o
  rodapé depois).

Sem Qt: a janela só desenha os retângulos e liga as teclas (`app/snip_na_imagem.py`).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Dict, List, Optional, Sequence, Tuple

from core.box_model import BoxEntry

from abbychess import zonas as zn

Caixa = Tuple[int, int, int, int]

#: As funções que o usuário pode dar a um snip: as de texto (o snip é uma área de texto).
FUNCOES_DO_SNIP = tuple(f for f in zn.FUNCOES if zn.TIPO_DA_FUNCAO[f] == zn.TEXTO)


def aplicar(zonas: Sequence[zn.Zona], caixas: Sequence[Caixa], boxes: Sequence[BoxEntry],
            largura: int, altura: int, numeros: Dict[str, int],
            funcoes: Sequence[Optional[str]] = ()) -> List[zn.Zona]:
    """As áreas da página com os snips `caixas` (na ordem de leitura) e a ordem de todas
    gravada. `numeros` é a ordem de agora ({id: número}, `texto.numeros_das_areas`);
    `funcoes`, a função escolhida para cada snip (`None` ou faltando: a da área que ele cobre).
    Levanta `ValueError` se um snip é pequeno demais ou cai fora da página, ou se a função não
    é de texto."""
    antigas = list(zonas)
    escolhidas = list(funcoes) + [None] * (len(caixas) - len(funcoes))
    snips = [_com_a_escolhida(zn.nova(zn.TEXTO, c, largura, altura), f, antigas, boxes)
             for c, f in zip(caixas, escolhidas)]
    ficam, cobertas = _as_que_ficam(antigas, snips, boxes)
    grupo = _o_grupo(snips, ficam)
    resto = sorted((z for z in ficam if z not in grupo), key=lambda z: _posicao(z, numeros))
    corte = _antes_do_grupo(resto, cobertas, numeros)
    ordem = resto[:corte] + grupo + resto[corte:]
    return [replace(z, ordem=k) for k, z in enumerate(ordem)]


def _centro(caixa) -> Tuple[float, float]:
    """O centro de uma área ou de um glifo."""
    return (caixa.x1 + caixa.x2) / 2, (caixa.y1 + caixa.y2) / 2


def _com_a_escolhida(snip: zn.Zona, funcao: Optional[str], antigas: Sequence[zn.Zona],
                     boxes: Sequence[BoxEntry]) -> zn.Zona:
    """O snip com a função que o usuário escolheu; sem escolha, a da área que ele cobre."""
    if funcao is None:
        return _com_a_funcao(snip, antigas, boxes)
    if funcao not in FUNCOES_DO_SNIP:
        raise ValueError(f"O snip é de texto; a função {funcao!r} não é.")
    return replace(snip, funcao=funcao)


def _com_a_funcao(snip: zn.Zona, antigas: Sequence[zn.Zona],
                  boxes: Sequence[BoxEntry]) -> zn.Zona:
    """O snip com a função da área que vale para a maioria dos glifos dentro dele, se ela é
    de texto (título, nota, legenda...); senão, texto."""
    dentro = [b for b in boxes if snip.contem(*_centro(b))]
    maioria = zn.zona_da_maioria(antigas, dentro)
    if maioria is None or maioria.tipo != zn.TEXTO or maioria.funcao == snip.funcao:
        return snip
    return replace(snip, funcao=maioria.funcao, diagrama_id=maioria.diagrama_id)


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


#: As letras do Snip ligado (`app/snip_na_imagem.TECLAS_DA_FUNCAO`), no aviso de ligar.
AS_LETRAS = ("Antes do arraste: K capítulo, H título, G título do diagrama, L legenda, T texto, "
             "A automática.")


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
        self.ligado = False
        self.pagina.eventos.ligar("pagina_trocou", self._pagina_trocou)

    def ligar(self) -> None:
        """Liga com a função dos próximos que já estiver escolhida (o menu liga o Snip)."""
        self.ligado, self.caixas, self.funcoes = True, [], []
        self.pagina.eventos.emitir("snip_mudou")
        self.pagina._avisar("Snip: arraste em volta de cada pedaço da página na ordem de "
                            "leitura; Enter aplica, Backspace tira o último, "
                            "{fechar_sobreposicao} cancela. " + AS_LETRAS, 0)

    def escolher_funcao(self, funcao: Optional[str]) -> None:
        """A função dos próximos retângulos; `None` (ou vazia): a da área que cada um cobre."""
        funcao = funcao or None
        if funcao is not None and funcao not in FUNCOES_DO_SNIP:
            raise ValueError(f"O snip é de texto; a função {funcao!r} não é.")
        self.funcao_seguinte = funcao
        self.pagina.eventos.emitir("snip_mudou")
        nome = zn.NOMES_DAS_FUNCOES[funcao].lower() if funcao else "automática (a da área)"
        self.pagina._avisar(f"Snip: os próximos pedaços como {nome}.", 0)

    def acrescentar(self, x1: int, y1: int, x2: int, y2: int) -> None:
        p = self.pagina
        if not self.ligado or p.imagem is None:
            return
        largura, altura = p.imagem.size
        try:
            z = zn.nova(zn.TEXTO, (x1, y1, x2, y2), largura, altura)
        except ValueError as erro:
            p._avisar(f"Snip: {erro}", 5000)
            return
        self.caixas.append(z.caixa)
        self.funcoes.append(self.funcao_seguinte)
        p.eventos.emitir("snip_mudou")
        como = (f" como {zn.NOMES_DAS_FUNCOES[self.funcao_seguinte].lower()}"
                if self.funcao_seguinte else "")
        p._avisar(f"Snip {len(self.caixas)} marcado{como} · o próximo, ou Enter aplica · "
                  "Backspace tira o último · {fechar_sobreposicao} cancela.", 0)

    def voltar(self) -> None:
        if self.caixas:
            self.caixas.pop()
            self.funcoes.pop()
            self.pagina.eventos.emitir("snip_mudou")
            self.pagina._avisar(f"Snip: {len(self.caixas)} marcado(s).", 4000)

    def cancelar(self) -> None:
        """Esc: os retângulos somem e nada muda na página."""
        if self.caixas:
            self.pagina._avisar("Snip cancelado: a ordem ficou como estava.", 4000)
        self.caixas, self.funcoes, self.funcao_seguinte = [], [], None
        self.pagina.eventos.emitir("snip_mudou")

    def concluir(self) -> bool:
        """Os retângulos viram as áreas da página, na ordem marcada (um passo do desfazer).
        Verdadeiro se mudou alguma coisa."""
        caixas, funcoes = self.caixas, self.funcoes
        self.caixas, self.funcoes, self.funcao_seguinte, self.ligado = [], [], None, False
        p = self.pagina
        p.eventos.emitir("snip_mudou")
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
                               "Snip: ordem de leitura")
        p._avisar(f"Snip: {len(caixas)} área(s) na ordem marcada · {{desfazer}} desfaz.", 8000)
        return True

    def _pagina_trocou(self) -> None:
        if self.caixas:
            self.caixas, self.funcoes = [], []
            self.pagina.eventos.emitir("snip_mudou")
