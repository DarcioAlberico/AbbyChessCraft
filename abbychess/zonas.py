"""As áreas da página, como as do FineReader: o que é texto, diagrama, imagem ou nada.

A segmentação automática erra o tipo das regiões de vez em quando: um diagrama
sem moldura vira texto, o cabeçalho corrido entra no meio da prosa, uma foto
enche a página de boxes. As áreas corrigem isso antes da leitura:

- **texto** é segmentado em glifos e lido, como sempre;
- **diagrama** vira tabuleiro (a lista `tabuleiros` de `segmentar_pagina`) e
  nenhum box de texto sai de dentro dele;
- **imagem** e **ignorar** não geram box nenhum. A diferença entre as duas é só
  o que a exportação fará com a região: a imagem é conservada, o resto não.

As áreas automáticas saem da segmentação atual: um bloco de texto por
parágrafo e um diagrama por tabuleiro, com a margem das coordenadas. O usuário
corrige o que estiver errado e reconhece de novo.

Com áreas gravadas, **só o que está dentro de uma área de texto vira box**,
como no FineReader. Áreas que se sobrepõem obedecem à mais restritiva: ignorar
e imagem vencem diagrama, que vence texto. Uma página sem áreas gravadas é lida
como antes, pela segmentação inteira.

Aqui não há Qt: o visor só desenha e devolve coordenadas, e a geometria de
criar, mover e esticar uma área está em funções puras, testadas sem tela.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from statistics import median
from typing import Iterable, List, Optional, Sequence, Tuple

from core.box_model import BoxEntry

from abbychess import blocos_de_texto as bt
from abbychess import marcas_do_diagrama
from abbychess.textos_das_areas import parece_lances, pode_ser_titulo, sao_jogadores

TEXTO = "texto"
DIAGRAMA = "diagrama"
IMAGEM = "imagem"
IGNORAR = "ignorar"

#: Na ordem das teclas 1 a 4 do editor de áreas.
TIPOS = (TEXTO, DIAGRAMA, IMAGEM, IGNORAR)

NOMES = {TEXTO: "Texto", DIAGRAMA: "Diagrama", IMAGEM: "Imagem", IGNORAR: "Ignorar"}

#: A função da área no documento (SPEC §4.2). O tipo diz como a área é lida; a função,
#: o que o texto dela é. Uma área de texto pode ser corpo, capítulo, título, cabeçalho
#: corrido, rodapé, número de página, nota, título do diagrama ou legenda.
#:
#: - o **capítulo** abre um capítulo (o `<h1>` do EPUB, o Heading 1 do DOCX); com capítulo
#:   marcado no livro, o **título** desce a seção (nível 2), senão continua abrindo capítulo
#:   (`montagem.niveis_dos_titulos`);
#: - o **título do diagrama** é o rótulo que o numera ("Diagrama 36", "Exercício 1",
#:   "Teste 2"); a **legenda**, o resto do que o acompanha ("Jogam as brancas", os jogadores).
#:   As duas ficam ligadas ao diagrama `dN` (`FUNCOES_DO_DIAGRAMA`).
FUNCOES = ("texto", "capitulo", "titulo", "cabecalho", "rodape", "numero_de_pagina", "nota",
           "titulo_do_diagrama", "legenda", "diagrama", "figura", "tabela", "ignorar")
NOMES_DAS_FUNCOES = {
    "texto": "Texto", "capitulo": "Capítulo", "titulo": "Título", "cabecalho": "Cabeçalho",
    "rodape": "Rodapé", "numero_de_pagina": "Nº de página", "nota": "Nota",
    "titulo_do_diagrama": "Título do diagrama", "legenda": "Legenda",
    "diagrama": "Diagrama", "figura": "Imagem", "tabela": "Tabela", "ignorar": "Ignorar",
}
#: As funções da área ligada a um diagrama `dN` (`Zona.diagrama_id`, `vincular_legendas`).
FUNCOES_DO_DIAGRAMA = frozenset({"titulo_do_diagrama", "legenda"})
#: O tipo que cada função dá à área. A tabela é lida como texto, sem as réguas
#: (`pagina.apagar_reguas`), e montada em linhas e colunas à parte (`tabelas`).
TIPO_DA_FUNCAO = {"texto": TEXTO, "capitulo": TEXTO, "titulo": TEXTO, "cabecalho": TEXTO,
                  "rodape": TEXTO, "numero_de_pagina": TEXTO, "nota": TEXTO,
                  "titulo_do_diagrama": TEXTO, "legenda": TEXTO,
                  "diagrama": DIAGRAMA, "figura": IMAGEM, "tabela": TEXTO, "ignorar": IGNORAR}
#: A função que escolher um tipo dá (até o passo F trazer a tabela como tipo próprio).
FUNCAO_DO_TIPO = {TEXTO: "texto", DIAGRAMA: "diagrama", IMAGEM: "figura", IGNORAR: "ignorar"}

#: Quem vence quando duas áreas cobrem o mesmo ponto: o maior.
PRIORIDADE = {TEXTO: 0, DIAGRAMA: 1, IMAGEM: 2, IGNORAR: 3}

#: Menor lado de uma área, em pixels da página. Menos que isso é um clique.
MENOR_LADO = 8

#: Folga em volta de um bloco de texto automático, em alturas de caractere.
FOLGA_DO_BLOCO = 0.4

#: Uma legenda fica encostada ao diagrama; a especificação admite acima ou abaixo.
DISTANCIA_DA_LEGENDA = 4.0
#: O corpo de um título é pelo menos 1,3 vez o corpo do texto (SPEC §5.1).
RAZAO_DO_TITULO = 1.3
RAZAO_DA_NOTA = 0.82
#: O título centrado na coluna tem no máximo esta fração da largura da área que o cobre: a
#: linha de comentário recuada, quase da largura da coluna, fica no meio dela sem ser título.
LARGURA_DA_COLUNA_DO_TITULO = 0.6

_INICIO_DA_LEGENDA = re.compile(
    r"^\s*(?:(?:diagrama|diagram|teste|test|exerc[ií]cio|exercise)\b|diag\.\s*\d)",
    re.IGNORECASE)
_SO_O_NUMERO = re.compile(r"^\s*\d+\.?\s*$")
#: O rótulo que numera o diagrama, sozinho na zona: "Diagrama 36", "Exercício 1", "Teste 2.",
#: "Diag. 5", "Diagram No. 7" ou só o número. Com mais texto ("Diagrama 6. Jogam as brancas.")
#: a zona continua legenda.
_ROTULO_DO_DIAGRAMA = re.compile(
    r"\s*(?:(?:diagram(?:a|me|m)?|diag\.|teste?|exerc[ií]cio|exercise)\s*(?:n[º°o]\.?\s*)?)?"
    r"\d{1,4}[a-z]?\s*[.:)]?\s*", re.IGNORECASE)
#: O rótulo com a palavra mal lida pelo OCR ("Dia9rama 5.", "iagrama 3."): a palavra e o número.
_PALAVRA_E_NUMERO = re.compile(r"(\S.{2,11}?)\s*\d{1,4}[a-z]?\s*[.:)]?\s*")
_TEXTO_DA_LEGENDA = re.compile(r"\b(?:jogam?|joga|to\s+play|white\s+to|black\s+to)\b",
                               re.IGNORECASE)


#: O ano, também colado à palavra pelo OCR ("Moscow2019").
#: O vão, em alturas, entre os jogadores e o lugar e o ano do cabeçalho da partida: no Aagaard
#: é de 1,7 (p. 448), mais que o da continuação da legenda embaixo dela (1,5).
VAO_DO_CABECALHO_DA_PARTIDA = 2.0
_ANO = re.compile(r"(?<!\d)(?:1[89]|20)\d\d(?!\d)")
#: A legenda é curta (§5.1): um parágrafo de prosa abaixo do diagrama não é legenda.
TAMANHO_DA_LEGENDA = 80
#: A linha que continua a legenda (os jogadores, o lugar e o ano) é mais curta ainda.
TAMANHO_DA_CONTINUACAO = 50
_NUMERO_DE_PAGINA = re.compile(r"^\s*(?:p(?:ág(?:ina)?|age)?\.?\s*)?\d+\s*$", re.IGNORECASE)

Caixa = Tuple[int, int, int, int]


@dataclass(frozen=True)
class ModeloDeAreas:
    """Zonas de uma página que podem ser reaplicadas somente na mesma resolução."""

    largura: int
    altura: int
    zonas: Tuple["Zona", ...]

    def aplicar(self, largura: int, altura: int) -> List["Zona"]:
        if (largura, altura) != (self.largura, self.altura):
            raise ValueError("A resolução da página é diferente da resolução do modelo.")
        # IDs pertencem à página de origem; a página de destino ganha os seus.
        return com_ids([replace(z, id="", diagrama_id=None) for z in self.zonas])


@dataclass(frozen=True)
class Zona:
    tipo: str
    x1: int
    y1: int
    x2: int
    y2: int
    #: Estável na página (`z0`, `z1`…): é a que o documento e as decisões citam.
    id: str = ""
    #: Vazia = a função padrão do tipo (`FUNCAO_DO_TIPO`).
    funcao: str = ""
    #: A posição da área na ordem de leitura do documento; `None` = pela posição na página.
    ordem: Optional[int] = None
    #: Veio das áreas automáticas (o layout pode dividi-la; a do usuário, não).
    automatica: bool = False
    #: Área de texto criada pelo Snip; permite detectar diagramas dentro dela na releitura.
    snip: bool = False
    #: O diagrama `dN` ao qual esta legenda (ou título do diagrama) pertence; vazio nas
    #: outras funções (`FUNCOES_DO_DIAGRAMA`).
    diagrama_id: Optional[str] = None

    def __post_init__(self):
        if not self.funcao:
            object.__setattr__(self, "funcao", FUNCAO_DO_TIPO.get(self.tipo, "texto"))
        if self.funcao not in FUNCOES:
            raise ValueError(f"Função de área desconhecida: {self.funcao!r}")
        if TIPO_DA_FUNCAO[self.funcao] != self.tipo:
            raise ValueError(f"A função {self.funcao!r} não é de uma área do tipo {self.tipo!r}")
        if self.funcao not in FUNCOES_DO_DIAGRAMA and self.diagrama_id is not None:
            object.__setattr__(self, "diagrama_id", None)

    @property
    def caixa(self) -> Caixa:
        return self.x1, self.y1, self.x2, self.y2

    def contem(self, x: float, y: float) -> bool:
        return self.x1 <= x <= self.x2 and self.y1 <= y <= self.y2

    def contem_o_centro(self, caixa) -> bool:
        """O glifo (qualquer coisa com x1, y1, x2, y2) é da área quando o centro dele cai nela."""
        return self.contem((caixa.x1 + caixa.x2) / 2, (caixa.y1 + caixa.y2) / 2)

    def como_dict(self) -> dict:
        return {"id": self.id, "tipo": self.tipo, "funcao": self.funcao, "caixa": list(self.caixa),
                "ordem": self.ordem, "automatica": self.automatica,
                "snip": self.snip,
                "diagrama_id": self.diagrama_id}

    @classmethod
    def de_dict(cls, dados: dict) -> "Zona":
        """Também lê o formato v1 (só `tipo` e `caixa`) e a tabela gravada com o tipo imagem."""
        tipo = dados.get("tipo", TEXTO)
        if tipo not in TIPOS:
            raise ValueError(f"Tipo de área desconhecido: {tipo!r}")
        x1, y1, x2, y2 = (int(v) for v in dados["caixa"])
        ordem = dados.get("ordem")
        funcao = str(dados.get("funcao") or "")
        if funcao == "tabela":          # gravada quando a tabela era do tipo imagem (não lida)
            tipo = TIPO_DA_FUNCAO[funcao]
        return cls(tipo, x1, y1, x2, y2, id=str(dados.get("id") or ""),
                   funcao=funcao,
                   ordem=None if ordem is None else int(ordem),
                   automatica=bool(dados.get("automatica", False)),
                   snip=bool(dados.get("snip", False)),
                   diagrama_id=str(dados.get("diagrama_id") or "") or None)


def ids_livres(itens: Sequence, prefixo: str) -> list:
    """Os itens (dataclasses com `id`) com `id` cada um: os que não têm ganham o próximo
    `<prefixo>N` livre. A regra das áreas (`zN`) e a dos diagramas (`dN`)."""
    usados = {i.id for i in itens if i.id}
    proximo, saida = 0, []
    for item in itens:
        if not item.id:
            while f"{prefixo}{proximo}" in usados:
                proximo += 1
            item = replace(item, id=f"{prefixo}{proximo}")
            usados.add(item.id)
        saida.append(item)
    return saida


def com_ids(zonas: Sequence[Zona]) -> List[Zona]:
    """As áreas com `id` cada uma: as que não têm ganham o próximo `zN` livre."""
    return ids_livres(zonas, "z")


def nova(tipo: str, caixa: Caixa, largura: int, altura: int) -> Zona:
    """A área com os cantos em ordem e dentro da página; erro se ficar pequena demais."""
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de área desconhecido: {tipo!r}")
    x1, y1, x2, y2 = caixa
    x1, x2 = sorted((int(x1), int(x2)))
    y1, y2 = sorted((int(y1), int(y2)))
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(largura, x2), min(altura, y2)
    if x2 - x1 < MENOR_LADO or y2 - y1 < MENOR_LADO:
        raise ValueError("A área é pequena demais ou está fora da página.")
    return Zona(tipo, x1, y1, x2, y2)


# ----------------------------------------------------------------------
# Editar: achar, mover, esticar
# ----------------------------------------------------------------------

def zona_em(zonas: Sequence[Zona], x: float, y: float) -> Optional[int]:
    """A área sob o ponto; com várias, a menor, que é a que o usuário mira."""
    achadas = [((z.x2 - z.x1) * (z.y2 - z.y1), i) for i, z in enumerate(zonas) if z.contem(x, y)]
    return min(achadas)[1] if achadas else None


def zona_que_vale(zonas: Sequence[Zona], x: float, y: float) -> Optional[Zona]:
    """A área que vale no ponto quando mais de uma o cobre (§5): a desenhada ou mexida pelo
    usuário antes da automática, e entre elas a menor. A mesma regra no Documento, na
    exportação e na medida (antes, cada um ficava com uma: a primeira, a menor…)."""
    achadas = [z for z in zonas if z.contem(x, y)]
    if not achadas:
        return None
    return min(achadas, key=lambda z: (z.automatica, (z.x2 - z.x1) * (z.y2 - z.y1)))


def na_ordem_das_areas(itens: Sequence, ordem_de) -> list:
    """Os itens de área ordenada (`ordem_de(item)` não é `None`) seguem a ordem dela, nos lugares
    que já ocupavam; o resto fica onde está. A mesma regra no Documento e na exportação."""
    posicoes = [i for i, item in enumerate(itens) if ordem_de(item) is not None]
    ordenados = sorted((itens[i] for i in posicoes), key=ordem_de)
    saida = list(itens)
    for i, item in zip(posicoes, ordenados):
        saida[i] = item
    return saida


def area_do_tabuleiro(zonas: Sequence[Zona], caixa) -> Optional[Zona]:
    """A área de diagrama que vale no centro da caixa do tabuleiro."""
    return zona_que_vale([z for z in zonas if z.tipo == DIAGRAMA],
                         (caixa[0] + caixa[2]) / 2, (caixa[1] + caixa[3]) / 2)


def ordem_do_tabuleiro(zonas: Sequence[Zona], caixa) -> Optional[int]:
    """A vez do tabuleiro na ordem das áreas: a da área de texto que o contém e vem logo antes
    da área de diagrama dele (o snip em volta das estrelas, do diagrama e da solução), para que
    ele fique entre as linhas dela, no lugar em que a página o lê; senão, a da área de
    diagrama. Os itens com a mesma vez guardam a ordem em que já estavam
    (`na_ordem_das_areas` é estável)."""
    x, y = (caixa[0] + caixa[2]) / 2, (caixa[1] + caixa[3]) / 2
    area = area_do_tabuleiro(zonas, caixa)
    if area is None:
        snip = zona_que_vale([z for z in zonas if z.snip and z.tipo == TEXTO], x, y)
        return snip.ordem if snip is not None else None
    if area.ordem is None:
        return None
    return max((z.ordem for z in zonas if _texto_antes(z, area.ordem, x, y)), default=area.ordem)


def _texto_antes(z: Zona, ordem: int, x: float, y: float) -> bool:
    """`z` é uma área de texto ordenada, antes da vez `ordem`, e contém o ponto."""
    return z.tipo == TEXTO and z.ordem is not None and z.ordem < ordem and z.contem(x, y)


def zona_da_maioria(zonas: Sequence[Zona], boxes: Sequence[BoxEntry]) -> Optional[Zona]:
    """A área que vale para a maioria dos glifos de uma linha (pelo centro de cada um). O
    centro da linha inteira engana: uma linha que pega as coordenadas do tabuleiro (a-h)
    junto da legenda tem o centro dentro do diagrama."""
    votos: dict = {}
    for b in boxes:
        zona = zona_que_vale(zonas, (b.x1 + b.x2) / 2, (b.y1 + b.y2) / 2)
        if zona is not None:
            votos[id(zona)] = (votos.get(id(zona), (0, zona))[0] + 1, zona)
    return max(votos.values(), key=lambda v: v[0])[1] if votos else None


def bordas_em(zona: Zona, x: float, y: float, tolerancia: float) -> str:
    """Quais bordas da área estão sob o ponto: letras de "ecdb" (esquerda, cima,
    direita, baixo). Num canto vêm duas. Vazio é o miolo, que move a área."""
    if not (zona.x1 - tolerancia <= x <= zona.x2 + tolerancia
            and zona.y1 - tolerancia <= y <= zona.y2 + tolerancia):
        return ""
    bordas = ""
    if abs(x - zona.x1) <= tolerancia:
        bordas += "e"
    elif abs(x - zona.x2) <= tolerancia:
        bordas += "d"
    if abs(y - zona.y1) <= tolerancia:
        bordas += "c"
    elif abs(y - zona.y2) <= tolerancia:
        bordas += "b"
    return bordas


def arrastar(zona: Zona, bordas: str, dx: float, dy: float, largura: int, altura: int) -> Zona:
    """A área depois de um arraste: sem bordas, move inteira; com elas, estica só essas.

    Mover para no limite da página sem deformar a área; esticar não deixa um
    lado passar do outro.
    """
    dx, dy = int(round(dx)), int(round(dy))
    x1, y1, x2, y2 = zona.caixa
    if not bordas:
        dx = min(max(dx, -x1), largura - x2)
        dy = min(max(dy, -y1), altura - y2)
        return replace(zona, x1=x1 + dx, y1=y1 + dy, x2=x2 + dx, y2=y2 + dy, automatica=False)
    if "e" in bordas:
        x1 = min(max(0, x1 + dx), x2 - MENOR_LADO)
    if "d" in bordas:
        x2 = max(min(largura, x2 + dx), x1 + MENOR_LADO)
    if "c" in bordas:
        y1 = min(max(0, y1 + dy), y2 - MENOR_LADO)
    if "b" in bordas:
        y2 = max(min(altura, y2 + dy), y1 + MENOR_LADO)
    return replace(zona, x1=x1, y1=y1, x2=x2, y2=y2, automatica=False)


def trocar_tipo(zonas: List[Zona], indice: int, tipo: str) -> None:
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de área desconhecido: {tipo!r}")
    # Mexida pelo usuário, a zona deixa de ser automática: a aprendizagem das margens e a
    # exportação não a reclassificam, e o endireitar a mantém (§5.1).
    zonas[indice] = replace(zonas[indice], tipo=tipo, funcao=FUNCAO_DO_TIPO[tipo],
                            diagrama_id=None, automatica=False)


def trocar_funcao(zonas: List[Zona], indice: int, funcao: str) -> None:
    """Troca a função e deriva dela o tipo da zona."""
    if funcao not in FUNCOES:
        raise ValueError(f"Função de área desconhecida: {funcao!r}")
    zonas[indice] = replace(zonas[indice], tipo=TIPO_DA_FUNCAO[funcao], funcao=funcao,
                            diagrama_id=(zonas[indice].diagrama_id
                                         if funcao in FUNCOES_DO_DIAGRAMA else None),
                            automatica=False)


def ordenar(zonas: Sequence[Zona], indices: Sequence[int]) -> List[Zona]:
    """Grava a ordem escolhida; cada zona deve aparecer exatamente uma vez."""
    if sorted(indices) != list(range(len(zonas))):
        raise ValueError("A ordem deve conter cada área exatamente uma vez.")
    posicao = {indice: ordem for ordem, indice in enumerate(indices)}
    return [replace(zona, ordem=posicao[i]) for i, zona in enumerate(zonas)]


# ----------------------------------------------------------------------
# Áreas automáticas
# ----------------------------------------------------------------------

def automaticas(boxes: Sequence[BoxEntry], tabuleiros: Iterable[Caixa],
                largura: int, altura: int, escala: Optional[float] = None) -> List[Zona]:
    """As áreas que a segmentação atual sugere: blocos de texto e diagramas.

    Cada tabuleiro vira um diagrama com a margem das coordenadas a-h e 1-8, a
    mesma `MARGEM_DO_TABULEIRO` com que `segmentar_pagina` tira os boxes de
    dentro dele, estendida até as coordenadas e o símbolo da vez que a segmentação
    deixou (`marcas_do_diagrama`): eles são do diagrama, e não legenda nem texto. O texto
    vira um bloco por grupo de linhas sem vão grande entre elas, que na prática é um por
    parágrafo, título ou número de página, dentro de cada coluna
    (`blocos_de_texto.blocos_por_trecho`).
    """
    tabuleiros = list(tabuleiros)
    if escala is None:
        escala = median(b.y2 - b.y1 for b in boxes) if boxes else 20
    zonas, boxes = _diagramas_com_as_marcas(boxes, tabuleiros, escala, largura, altura)
    folga = max(2, int(round(escala * FOLGA_DO_BLOCO)))
    for bloco in bt.blocos_por_trecho(boxes, tabuleiros, escala):
        x1, y1, x2, y2 = bloco
        try:
            zonas.append(nova(TEXTO, (x1 - folga, y1 - folga, x2 + folga, y2 + folga),
                              largura, altura))
        except ValueError:
            continue
    zonas = com_ids([replace(z, automatica=True) for z in zonas])
    return classificar_funcoes(zonas, boxes, largura, altura, escala)


def _diagramas_com_as_marcas(boxes: Sequence[BoxEntry], tabuleiros: Iterable[Caixa],
                             escala: float, largura: int, altura: int) -> tuple:
    """(a área de diagrama de cada tabuleiro, com a margem e as marcas dele; os boxes sem as
    marcas)."""
    from abbychess.pagina import MARGEM_DO_TABULEIRO

    m = int(round(escala * MARGEM_DO_TABULEIRO))
    marcas = marcas_do_diagrama.marcas(boxes, tabuleiros)
    zonas: List[Zona] = []
    for dele in marcas:
        x1, y1, x2, y2 = dele.tabuleiro
        mx1, my1, mx2, my2 = marcas_do_diagrama.caixa_com_as_marcas(boxes, dele)
        zonas.append(nova(DIAGRAMA, (min(x1 - m, mx1), min(y1 - m, my1),
                                     max(x2 + m, mx2), max(y2 + m, my2)), largura, altura))
    fora = {k for dele in marcas for k in dele.indices}
    return zonas, [b for k, b in enumerate(boxes) if k not in fora]


def classificar_funcoes(zonas: Sequence[Zona], boxes: Sequence[BoxEntry],
                        largura: int, altura: int, escala: float) -> List[Zona]:
    """Classifica as zonas automáticas sem alterar uma zona desenhada pelo usuário.

    Esta é a etapa local do pipeline de layout: legenda, número de página e título.
    Cabeçalhos corridos dependem de aprender repetições entre páginas e ficam na etapa
    do livro. Quando os boxes ainda não foram lidos, as regras que dependem de texto apenas
    não disparam.
    """
    classificacao = _Classificacao(zonas, boxes, largura, altura, escala)
    saida = [classificacao.zona(zona) if zona.automatica and zona.tipo == TEXTO else zona
             for zona in zonas]
    return _continuacoes_da_legenda(saida, boxes, escala)


class _Classificacao:
    """O que a página diz a `classificar_funcoes`: as zonas e os diagramas dela, o tamanho,
    a escala, o corpo do texto e o das maiúsculas."""

    def __init__(self, zonas: Sequence[Zona], boxes: Sequence[BoxEntry], largura: int,
                 altura: int, escala: float):
        self.zonas, self.boxes = zonas, boxes
        self.largura, self.altura, self.escala = largura, altura, escala
        self.diagramas = [z for z in zonas if z.funcao == "diagrama"]
        alturas = [b.y2 - b.y1 for b in boxes if b.char]
        self.corpo = median(alturas) if alturas else float(escala)
        # O corpo das maiúsculas e dos algarismos (o percentil 90): uma linha de lances, cheia
        # deles, tem a mediana alta sem ser de letra maior; o título tem as maiúsculas maiores.
        self.maiusculas = _percentil(alturas, 0.9) if alturas else float(escala)

    def zona(self, zona: Zona) -> Zona:
        """A zona automática de texto com a função que o texto dela diz."""
        dentro = [b for b in self.boxes if zona.contem_o_centro(b)]
        texto = _texto_dos_boxes(dentro)
        if not texto:
            return replace(zona, funcao="texto")
        if len(texto) <= 2 and not any(c.isalnum() for c in texto):
            # Poeira da digitalização (um ponto, um traço soltos): fica fora do texto.
            return replace(zona, tipo=IGNORAR, funcao="ignorar")
        return replace(zona, funcao=self.funcao(zona, dentro, texto))

    def funcao(self, zona: Zona, dentro: Sequence[BoxEntry], texto: str) -> str:
        """Número de página, legenda (o título do diagrama, quando é só o rótulo que o
        numera), título ou nota, nessa ordem; senão, texto."""
        if self._numero_de_pagina(zona, texto):
            return "numero_de_pagina"
        if self._legenda(zona, texto):
            return "titulo_do_diagrama" if _parece_rotulo_do_diagrama(texto) else "legenda"
        if self._cabecalho_da_partida(zona, texto):
            return "legenda"
        if self._titulo(zona, dentro, texto):
            return "titulo"
        if self._nota(zona, dentro):
            return "nota"
        return "texto"

    def _numero_de_pagina(self, zona: Zona, texto: str) -> bool:
        """Só o número (ou "pág. N"), no alto ou no pé da página."""
        return bool(_NUMERO_DE_PAGINA.fullmatch(texto)) and (
            zona.y1 < 0.15 * self.altura or zona.y2 > 0.85 * self.altura)

    def _legenda(self, zona: Zona, texto: str) -> bool:
        return _parece_legenda(texto) and self._vizinha_de_algum(zona)

    def _cabecalho_da_partida(self, zona: Zona, texto: str) -> bool:
        """Os jogadores (ou o lugar e o ano) numa linha curta e sem lances, colada a um
        diagrama e centrada sobre ele (ou sob ele): o cabeçalho da partida é a legenda dela
        (SPEC §4.2). Centrada sobre o tabuleiro, e não só vizinha: o cabeçalho corrido do
        Aagaard ("Chapter 6 – Illustrative Games", p. 806) fica a 50 px do diagrama do alto,
        no meio da página, e o tabuleiro está na coluna."""
        if len(texto) > TAMANHO_DA_CONTINUACAO or parece_lances(texto):
            return False
        if not (sao_jogadores(texto) or _ANO.search(texto)):
            return False
        meio = (zona.x1 + zona.x2) / 2
        return any(_vizinha_do_diagrama(zona, d, self.escala) and d.x1 <= meio <= d.x2
                   for d in self.diagramas)

    def _titulo(self, zona: Zona, dentro: Sequence[BoxEntry], texto: str) -> bool:
        """Com letra ou algarismo e sem lances (o número da seção que abre o título não é
        lance), com as maiúsculas maiores que as da página, ou curto, centrado na página ou
        na coluna, de uma linha só, sozinho e longe dos diagramas.

        A linha só de sinais não é título: as estrelas da dificuldade sobre os exercícios
        do Aagaard ("★★★☆☆ ★★★☆☆ ★★★★★", p. 15) são maiores que as letras e viravam. A linha
        curta e centrada encostada num diagrama é o cabeçalho da partida dele ("Nikita
        Afanasiev–Denis Khismatullin / Moscow 2019", p. 448), não título
        (`_perto_do_diagrama`)."""
        if not pode_ser_titulo(texto):
            return False
        if _percentil([b.y2 - b.y1 for b in dentro], 0.9) >= RAZAO_DO_TITULO * self.maiusculas:
            return True
        return (len(texto) <= 80
                and self._centrada(zona)
                and zona.y2 - zona.y1 <= 2.2 * self.maiusculas       # uma linha só
                and _isolada(zona, self.zonas, self.escala, self.altura)
                and not self._perto_do_diagrama(zona))

    def _perto_do_diagrama(self, zona: Zona) -> bool:
        """Encostada num diagrama, direto ou pela linha curta logo embaixo dela: o autor do
        estudo sobre o torneio e o ano ("Vladislav Tarasiuk / UAPA Internet (4) 2015", Aagaard
        p. 299) fica a mais de `DISTANCIA_DA_LEGENDA` do tabuleiro, e a linha de baixo, não."""
        if self._vizinha_de_algum(zona):
            return True
        return any(self._logo_embaixo(z, zona) and self._vizinha_de_algum(z)
                   and len(_texto_dos_boxes([b for b in self.boxes if z.contem_o_centro(b)]))
                   <= TAMANHO_DA_CONTINUACAO
                   for z in self.zonas)

    def _logo_embaixo(self, z: Zona, zona: Zona) -> bool:
        """`z` é outra área de texto logo embaixo de `zona`, sobrepondo-a na horizontal."""
        return (z is not zona and z.tipo == TEXTO and 0 <= z.y1 - zona.y2 <= 2 * self.escala
                and min(z.x2, zona.x2) > max(z.x1, zona.x1))

    def _vizinha_de_algum(self, zona: Zona) -> bool:
        return any(_vizinha_do_diagrama(zona, d, self.escala) for d in self.diagramas)

    def _centrada(self, zona: Zona) -> bool:
        """Centrada na página, ou na coluna dela: no meio de uma área de texto que a cobre na
        horizontal e tem bem mais que a largura dela (`LARGURA_DA_COLUNA_DO_TITULO`). O título
        de seção da página de duas colunas ("72. Deep resources", Aagaard p. 299) fica no meio
        da coluna, longe do meio da página."""
        meio = (zona.x1 + zona.x2) / 2
        if abs(meio - self.largura / 2) <= 0.1 * self.largura:
            return True
        largura = zona.x2 - zona.x1
        return any(z is not zona and z.tipo == TEXTO and z.x1 <= zona.x1 and zona.x2 <= z.x2
                   and largura <= LARGURA_DA_COLUNA_DO_TITULO * (z.x2 - z.x1)
                   and abs(meio - (z.x1 + z.x2) / 2) <= 0.1 * (z.x2 - z.x1)
                   for z in self.zonas)

    def _nota(self, zona: Zona, dentro: Sequence[BoxEntry]) -> bool:
        """No pé da página, com a letra menor que a do corpo, e sozinha."""
        return (zona.y1 >= 0.7 * self.altura
                and median(b.y2 - b.y1 for b in dentro) <= RAZAO_DA_NOTA * self.corpo
                and _isolada(zona, self.zonas, self.escala, self.altura))


#: As funções que a classificação local dá (as da margem vêm das páginas lidas do livro).
FUNCOES_LOCAIS = frozenset({"texto", "titulo", "nota", "titulo_do_diagrama", "legenda",
                            "ignorar"})


def reclassificar_automaticas(zonas: Sequence[Zona], boxes: Sequence[BoxEntry],
                              largura: int, altura: int) -> List[Zona]:
    """Depois do F5: as áreas que continuam automáticas (ninguém as mexeu) ganham a função
    pelo texto lido agora. As áreas feitas antes de reconhecer (o fluxo do FineReader) não
    tinham texto, e sem ele a função era só um palpite; a do usuário e a da margem
    aprendida pelo livro ficam como estão."""
    lidos = [b for b in boxes if b.char]
    marcadas = [z.automatica and z.funcao in FUNCOES_LOCAIS for z in zonas]
    if not lidos or not any(marcadas):
        return list(zonas)
    return _reclassificadas(zonas, marcadas, lidos, largura, altura)


def _reclassificadas(zonas: Sequence[Zona], marcadas: Sequence[bool], lidos: Sequence[BoxEntry],
                     largura: int, altura: int) -> List[Zona]:
    """As zonas `marcadas` de volta a texto e classificadas pelos glifos lidos; as outras
    como estão."""
    escala = median(b.y2 - b.y1 for b in lidos)
    candidatas = [replace(z, tipo=TEXTO, funcao="texto") if marcada else z
                  for z, marcada in zip(zonas, marcadas)]
    classificadas = classificar_funcoes(candidatas, lidos, largura, altura, escala)
    return [nova if marcada else velha
            for velha, nova, marcada in zip(zonas, classificadas, marcadas)]


def depois_de_ler(zonas: Sequence[Zona], boxes: Sequence[BoxEntry], tabuleiros: Iterable[Caixa],
                  diagramas: Sequence, largura: int, altura: int) -> List[Zona]:
    """As áreas da página depois de lê-la (o lote e o F5). Sem área nenhuma, as automáticas
    pela leitura, como o FineReader cria as dele ao reconhecer: o título, a legenda ligada
    ao diagrama e a nota chegam ao Documento e à exportação (o sumário) sem o usuário abrir
    o modo Áreas. Com áreas, as automáticas reclassificadas pelo texto lido; a do usuário
    fica como está."""
    tabuleiros = list(tabuleiros)
    zonas = sem_diagramas_vencidos(zonas, tabuleiros)
    if zonas:
        return reclassificar_automaticas(zonas, boxes, largura, altura)
    lidos = [b for b in boxes if b.char]
    if not lidos:
        return []
    zonas = com_os_sem_leitura(automaticas(lidos, tabuleiros, largura, altura), boxes,
                               largura, altura)
    return vincular_legendas(zonas, diagramas)


#: O glifo sem leitura encostado numa área de texto automática entra nela: a até esta
#: distância, em alturas de letra, de um lado da área, e só com tamanho de letra (até esta
#: altura, e até 1,5 vez isso de largura, que é o par colado, o "es").
ALCANCE_DO_SEM_LEITURA = 1.0
TAMANHO_DO_SEM_LEITURA = 2.0


def com_os_sem_leitura(zonas: Sequence[Zona], boxes: Sequence[BoxEntry],
                       largura: int, altura: int) -> List[Zona]:
    """As áreas automáticas da página lida esticadas até o glifo sem leitura encostado nelas.

    **As áreas são desenhadas pelos glifos lidos**, porque é o texto lido que diz se a área é
    título, legenda ou nota, e com os sem leitura junto o desenho muda: eles ligam blocos
    vizinhos (o título funde com o parágrafo) e mudam a régua do título. Medido em 650
    páginas de 6 projetos, desenhar com todos os boxes mudava o número de títulos em 31
    delas (no Odds & Ends p. 116, de 19 para 9).

    **Mas o glifo sem leitura na ponta da linha ficava de fora**, e a releitura com as áreas
    gravadas só aceita o glifo com o centro numa área: ele sumia. No Aagaard (*A Matter of
    Endgame Technique*, p. 10) era o "es" de "themes" e o "k" de "book" dos títulos; nas 650
    páginas, 295 glifos do tamanho de letra. Esticada aqui, a área os cobre (sobram 81, os
    soltos longe de toda área, como o número de um diagrama), sem nascer área nova, sem
    fundir duas e sem mudar função nenhuma.

    O glifo precisa estar encostado na área **como ela saiu**, e não na já esticada: senão a
    área anda de glifo em glifo pelas casas hachuradas de um diagrama não reconhecido (no
    Grau p. 156, um título engolia a fileira). E a área não estica para encostar noutra."""
    lidos = [b for b in boxes if b.char]
    if not lidos:
        return list(zonas)
    escala = median(b.y2 - b.y1 for b in lidos)
    alcance = ALCANCE_DO_SEM_LEITURA * escala
    maximo = TAMANHO_DO_SEM_LEITURA * escala
    folga = max(2, int(round(escala * FOLGA_DO_BLOCO)))
    originais = list(zonas)
    saida = list(zonas)
    for b in boxes:
        if (b.char or b.y2 - b.y1 > maximo or b.x2 - b.x1 > 1.5 * maximo
                or any(z.contem_o_centro(b) for z in saida)):
            continue
        perto = [(_vao(z.x1, z.x2, b.x1, b.x2) + _vao(z.y1, z.y2, b.y1, b.y2), i)
                 for i, z in enumerate(originais) if z.tipo == TEXTO and _encostado(z, b, alcance)]
        if not perto:
            continue
        _distancia, i = min(perto)
        z = saida[i]
        nova = replace(z, x1=max(0, min(z.x1, b.x1 - folga)), y1=max(0, min(z.y1, b.y1 - folga)),
                       x2=min(largura, max(z.x2, b.x2 + folga)),
                       y2=min(altura, max(z.y2, b.y2 + folga)))
        if any(k != i and _tocam(nova, o) and not _tocam(z, o) for k, o in enumerate(saida)):
            continue
        saida[i] = nova
    return saida


def _vao(a1: float, a2: float, b1: float, b2: float) -> float:
    """O vão entre dois intervalos; 0 quando se tocam ou se sobrepõem."""
    return max(0, max(a1, b1) - min(a2, b2))


def _encostado(zona: Zona, box: BoxEntry, alcance: float) -> bool:
    """O box encostado num lado da área: dentro da faixa dela num eixo, e a até `alcance`
    no outro."""
    vx, vy = _vao(zona.x1, zona.x2, box.x1, box.x2), _vao(zona.y1, zona.y2, box.y1, box.y2)
    return (vy == 0 and vx <= alcance) or (vx == 0 and vy <= alcance)


def _tocam(a: Zona, b: Zona) -> bool:
    return _vao(a.x1, a.x2, b.x1, b.x2) == 0 and _vao(a.y1, a.y2, b.y1, b.y2) == 0


def _continuacoes_da_legenda(zonas: List[Zona], boxes: Sequence[BoxEntry],
                             escala: float) -> List[Zona]:
    """A zona de texto curta logo embaixo de uma legenda ou de um título do diagrama,
    sobrepondo-a na horizontal, é a legenda (os jogadores, o lugar e o ano: "Diagrama 36 /
    Gormon-Silman / Memorial Ervin, 1987"), que a regra da primeira linha não reconhece
    sozinha. A logo em cima também, se é nome (`_parece_nome`): o cabeçalho da partida acima
    do tabuleiro tem os jogadores em cima do lugar e do ano ("Michael Concio Jr – Tin Jingyao
    / Internet 2021", Aagaard p. 28; "Vladislav Tarasiuk / UAPA Internet (4) 2015", p. 299);
    a linha de lances ("36.♖e1") e a frase que apresenta a partida ("For example, this one:",
    p. 448) ficam no texto."""
    saida = list(zonas)
    mudou = True
    while mudou:
        mudou = False
        for k, zona in enumerate(saida):
            if _continua_a_legenda(zona, saida, boxes, escala):
                saida[k] = replace(zona, funcao="legenda")
                mudou = True
    return saida


def _continua_a_legenda(zona: Zona, zonas: Sequence[Zona], boxes: Sequence[BoxEntry],
                        escala: float) -> bool:
    if not _pode_continuar(zona, boxes):
        return False
    if any(_embaixo_da_legenda(zona, legenda, escala) for legenda in zonas):
        return True
    texto = _texto_dos_boxes([b for b in boxes if zona.contem_o_centro(b)])
    return _parece_nome(texto) and any(
        _embaixo_da_legenda(legenda, zona, escala, VAO_DO_CABECALHO_DA_PARTIDA)
        and legenda.funcao in FUNCOES_DO_DIAGRAMA for legenda in zonas)


def _pode_continuar(zona: Zona, boxes: Sequence[BoxEntry]) -> bool:
    """A zona automática de texto, ainda sem outra função, com `TAMANHO_DA_CONTINUACAO`
    caracteres ou menos."""
    return (zona.automatica and zona.tipo == TEXTO and zona.funcao == "texto"
            and len(_texto_dos_boxes([b for b in boxes if zona.contem_o_centro(b)]))
            <= TAMANHO_DA_CONTINUACAO)


def _parece_nome(texto: str) -> bool:
    """Os jogadores ligados por travessão, ou palavras que começam por maiúscula, sem
    algarismo nem pontuação de frase (o autor do estudo, "Vladislav Tarasiuk")."""
    if sao_jogadores(texto):
        return True
    palavras = texto.split()
    return (bool(palavras) and all(p[0].isupper() for p in palavras)
            and not any(c.isdigit() or c in ",:;!?" for c in texto))


def _embaixo_da_legenda(zona: Zona, legenda: Zona, escala: float, vao: float = 1.5) -> bool:
    """Se `legenda` está logo acima da zona (a até `vao` alturas), sobrepondo-a na
    horizontal, e é uma legenda (ou um título do diagrama), ou a zona é (a continuação para
    cima)."""
    return ((legenda.funcao in FUNCOES_DO_DIAGRAMA or zona.funcao in FUNCOES_DO_DIAGRAMA)
            and min(zona.x2, legenda.x2) - max(zona.x1, legenda.x1) > 0
            and -escala <= zona.y1 - legenda.y2 <= vao * escala)


def _texto_dos_boxes(boxes: Sequence[BoxEntry]) -> str:
    """Texto suficiente para classificar uma zona, preservando espaços aproximados."""
    lidos = [b for b in boxes if b.char]
    if not lidos:
        return ""
    altura = median(b.y2 - b.y1 for b in lidos)
    linhas = sorted(_linhas_dos_lidos(lidos), key=lambda itens: min(b.y1 for b in itens))
    return " ".join(_texto_da_linha(linha, altura) for linha in linhas).strip()


def _linhas_dos_lidos(lidos: Sequence[BoxEntry]) -> List[List[BoxEntry]]:
    """Os glifos em linhas: cada um entra na linha cuja altura cobre o meio dele, ou cujo
    meio ele cobre, entre as três últimas."""
    linhas: List[List[BoxEntry]] = []
    for box in sorted(lidos, key=lambda b: (b.y1 + b.y2) / 2):
        meio = (box.y1 + box.y2) / 2
        for linha in reversed(linhas[-3:]):
            topo, pe = min(b.y1 for b in linha), max(b.y2 for b in linha)
            if topo <= meio <= pe or box.y1 <= (topo + pe) / 2 <= box.y2:
                linha.append(box)
                break
        else:
            linhas.append([box])
    return linhas


def _texto_da_linha(linha: Sequence[BoxEntry], altura: float) -> str:
    """Os caracteres da linha da esquerda para a direita, com um espaço onde o vão passa de
    0,6 altura."""
    partes = []
    anterior = None
    for box in sorted(linha, key=lambda b: b.x1):
        if anterior is not None and box.x1 - anterior.x2 > 0.6 * altura:
            partes.append(" ")
        partes.append(box.char)
        anterior = box
    return "".join(partes)


def _percentil(valores, q: float) -> float:
    ordenados = sorted(valores)
    return ordenados[min(len(ordenados) - 1, int(round(q * (len(ordenados) - 1))))]


def _comeca_como(texto: str, palavras: Sequence[str], erros: int = 2) -> bool:
    """Se o começo do texto (sem espaços) é uma das `palavras` com até `erros` letras
    trocadas, faltando ou sobrando: o OCR lê "Dia9rama", "Dia rama", "iagrama"."""
    junto = re.sub(r"\s+", "", texto.lower())
    for palavra in palavras:
        n = len(palavra)
        for tamanho in range(max(1, n - erros), n + erros + 1):
            if _distancia(junto[:tamanho], palavra) <= erros:
                return True
    return False


def _distancia(a: str, b: str) -> int:
    anterior = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        atual = [i]
        for j, cb in enumerate(b, start=1):
            atual.append(min(anterior[j] + 1, atual[j - 1] + 1, anterior[j - 1] + (ca != cb)))
        anterior = atual
    return anterior[-1]


def _parece_legenda(texto: str) -> bool:
    """§5.1: linha curta perto do diagrama que diz "Diagrama N", "Teste N" ou só o número,
    ou de quem é a vez ("jogam as brancas", "White to play"). A prosa ("Black moves the
    knight…") e os lances ("1.e4 e5 2.Nf3") ficam no texto, que valida os lances."""
    from abbychess.diagramas import _VEZ_PELO_VERBO

    if len(texto) > TAMANHO_DA_LEGENDA:
        return False
    return bool(_INICIO_DA_LEGENDA.search(texto) or _SO_O_NUMERO.fullmatch(texto)
                or _TEXTO_DA_LEGENDA.search(texto) or _VEZ_PELO_VERBO.match(texto)
                # A tolerância do OCR só na palavra longa: "teste" com 2 erros casava
                # "These squares" e "Tea time" (o "Teste N" impresso já casa acima).
                or _comeca_como(texto, ("diagrama", "diagram")))


def _parece_rotulo_do_diagrama(texto: str) -> bool:
    """Só o rótulo que numera o diagrama ("Diagrama 36", "Exercício 1", "12"), também com a
    palavra mal lida ("Dia9rama 5."): o título do diagrama, não a legenda."""
    if _ROTULO_DO_DIAGRAMA.fullmatch(texto):
        return True
    achado = _PALAVRA_E_NUMERO.fullmatch(texto.strip())
    return bool(achado) and _comeca_como(achado.group(1), ("diagrama", "diagram"))


def _vizinha_do_diagrama(zona: Zona, diagrama, escala: float) -> bool:
    """Embaixo ou em cima do diagrama (sobrepondo na horizontal), ou ao lado dele
    (sobrepondo na vertical), a até `DISTANCIA_DA_LEGENDA` alturas de letra."""
    return _distancia_ao_diagrama(zona, _caixa(diagrama)) <= DISTANCIA_DA_LEGENDA * escala


def _caixa(coisa) -> Caixa:
    return tuple(coisa.caixa) if hasattr(coisa, "caixa") else (coisa.x1, coisa.y1, coisa.x2, coisa.y2)


def _distancia_ao_diagrama(zona: Zona, caixa: Caixa) -> float:
    """A distância da zona ao diagrama pelo lado em que eles se encaram; infinita se não se
    encaram (nem na horizontal nem na vertical)."""
    x1, y1, x2, y2 = caixa
    if min(zona.x2, x2) - max(zona.x1, x1) > 0:
        return max(y1 - zona.y2, zona.y1 - y2, 0)
    if min(zona.y2, y2) - max(zona.y1, y1) > 0:
        return max(x1 - zona.x2, zona.x1 - x2, 0)
    return float("inf")


def _isolada(zona: Zona, zonas: Sequence[Zona], escala: float, altura: int) -> bool:
    """Longe, na vertical, das outras áreas de texto que a encaram (sobrepondo-a na
    horizontal): no miolo da página, a coluna do lado, na mesma altura, não conta (a prosa
    da direita encostava no título da coluna da esquerda e ele deixava de ser título). Na
    margem de cima e na de baixo (as do número de página) contam todas: o cabeçalho corrido
    tem o número ao lado, e o "Solution on page 45" do pé de cada coluna de exercícios, as
    das outras colunas."""
    na_margem = zona.y1 < 0.15 * altura or zona.y2 > 0.85 * altura
    outras = [z for z in zonas if z is not zona and z.tipo == TEXTO
              and (na_margem or min(z.x2, zona.x2) > max(z.x1, zona.x1))]
    distancia = min((max(z.y1 - zona.y2, zona.y1 - z.y2, 0) for z in outras), default=float("inf"))
    return distancia >= 1.5 * escala


def vincular_legendas(zonas: Sequence[Zona], diagramas: Sequence) -> List[Zona]:
    """Liga cada legenda e cada título do diagrama ao diagrama `dN` geometricamente mais
    próximo.

    O vínculo usa os diagramas lidos, cuja caixa é a do tabuleiro, e por isso sobrevive
    à reordenação das listas. Uma ligação existente a um diagrama da página é autoridade e
    fica; a legenda marcada à mão (L) sem ligação também ganha a do vizinho.
    """
    ids = {d.id for d in diagramas if getattr(d, "id", "")}
    saida = []
    for zona in zonas:
        if zona.funcao not in FUNCOES_DO_DIAGRAMA:
            saida.append(replace(zona, diagrama_id=None) if zona.diagrama_id else zona)
        elif zona.diagrama_id in ids:
            saida.append(zona)
        else:
            saida.append(replace(zona, diagrama_id=_diagrama_mais_perto(zona, diagramas)))
    return saida


def _diagrama_mais_perto(zona: Zona, diagramas: Sequence) -> Optional[str]:
    """O id do diagrama com id que encara a legenda mais de perto; na mesma distância, o de
    cima ou de baixo vence o do lado. None se nenhum a encara."""
    candidatos = []
    for diagrama in diagramas:
        if not getattr(diagrama, "id", ""):
            continue
        distancia = _distancia_ao_diagrama(zona, tuple(diagrama.caixa))
        if distancia == float("inf"):
            continue
        x1, y1, x2, y2 = diagrama.caixa
        embaixo = min(zona.x2, x2) - max(zona.x1, x1) > 0   # a de baixo vence a do lado
        candidatos.append((distancia, not embaixo, diagrama.id))
    return min(candidatos)[2] if candidatos else None


def aplicar_funcoes_de_margem(zonas: Sequence[Zona], boxes: Sequence[BoxEntry],
                              funcoes: dict) -> List[Zona]:
    """Aplica cabeçalho/rodapé/número aprendidos pelo livro às zonas automáticas."""
    return [_com_a_funcao_da_margem(zona, boxes, funcoes) for zona in zonas]


def _com_a_funcao_da_margem(zona: Zona, boxes: Sequence[BoxEntry], funcoes: dict) -> Zona:
    """A zona automática de texto (ou de uma função da margem) com a função que todos os
    glifos dela têm em `funcoes`; as outras como estão."""
    if not zona.automatica or zona.tipo != TEXTO or zona.funcao not in (
            "texto", "titulo", "cabecalho", "rodape", "numero_de_pagina"):
        return zona
    funcao = _funcao_de_todos([i for i, box in enumerate(boxes) if zona.contem_o_centro(box)],
                              funcoes)
    return replace(zona, funcao=funcao) if funcao else zona


def _funcao_de_todos(indices: Sequence[int], funcoes: dict) -> Optional[str]:
    """A função que todos os glifos de `indices` têm em `funcoes`; None se não há glifo, se
    algum não tem função ou se elas diferem."""
    votos = [funcoes[i] for i in indices if i in funcoes]
    return votos[0] if indices and len(votos) == len(indices) and len(set(votos)) == 1 else None


# ----------------------------------------------------------------------
# Reconhecer com as áreas
# ----------------------------------------------------------------------

def tipo_no_ponto(zonas: Sequence[Zona], x: float, y: float) -> Optional[str]:
    """O tipo que vale no ponto: o mais restritivo das áreas que o cobrem, ou `None`."""
    tipos = [z.tipo for z in zonas if z.contem(x, y)]
    return max(tipos, key=PRIORIDADE.__getitem__) if tipos else None


def filtrar(boxes: Sequence[BoxEntry], tabuleiros: Sequence[Caixa],
            zonas: Sequence[Zona]) -> Tuple[List[BoxEntry], List[Caixa]]:
    """Os boxes de texto e os tabuleiros que as áreas deixam passar.

    Um box fica se o centro dele cai numa área cujo tipo vencedor é texto. Cada
    área de diagrama dá um tabuleiro: o achado pela segmentação dentro dela,
    que é a caixa justa das 64 casas, ou a própria área, se não achou nenhum.
    A ordem dos boxes é mantida.
    """
    saida = _tabuleiros_das_areas(tabuleiros, zonas)
    for tabuleiro in _tabuleiros_dos_snips(tabuleiros, zonas):
        if tabuleiro not in saida:
            saida.append(tabuleiro)
    texto = [b for b in boxes if _no_texto(b, zonas, saida)]
    return texto, saida


def _tabuleiros_dos_snips(tabuleiros: Sequence[Caixa], zonas: Sequence[Zona]) -> List[Caixa]:
    """Os tabuleiros com o centro num snip, onde o texto vence, um por snip que o contém."""
    centros = [((t[0] + t[2]) / 2, (t[1] + t[3]) / 2) for t in tabuleiros]
    return [tuple(t) for z in zonas if z.snip for t, c in zip(tabuleiros, centros)
            if z.contem(*c) and tipo_no_ponto(zonas, *c) == TEXTO]


def _no_texto(b: BoxEntry, zonas: Sequence[Zona], tabuleiros: Sequence[Caixa]) -> bool:
    """O centro do box cai onde o texto vence e fora de todo tabuleiro."""
    x, y = (b.x1 + b.x2) / 2, (b.y1 + b.y2) / 2
    return (tipo_no_ponto(zonas, x, y) == TEXTO
            and not any(t[0] <= x <= t[2] and t[1] <= y <= t[3] for t in tabuleiros))


def sem_diagramas_vencidos(zonas: Sequence[Zona], tabuleiros: Sequence[Caixa]) -> List[Zona]:
    """As áreas sem as automáticas de diagrama em que a detecção não acha mais tabuleiro.

    **A área automática guardava o erro da detecção para sempre.** Ela nasce de um tabuleiro
    achado (`automaticas`); se ele era falso, como o "ryt" em negrito do título da p. 10 do
    Aagaard (*A Matter of Endgame Technique*), a área ficava gravada, e a de diagrama sem
    tabuleiro dentro vira, ela mesma, o tabuleiro (`_tabuleiros_das_areas`): reconhecer a
    página de novo, já com a detecção corrigida, devolvia o mesmo diagrama de 25 peças.

    Cai só a automática. A do usuário (desenhada, movida, esticada ou com o tipo trocado, que
    deixa de ser automática) diz que ali há diagrama mesmo que a detecção não ache."""
    tabuleiros = list(tabuleiros)

    def vencida(z: Zona) -> bool:
        return (z.automatica and z.tipo == DIAGRAMA
                and not any(z.contem((t[0] + t[2]) / 2, (t[1] + t[3]) / 2) for t in tabuleiros))

    return [z for z in zonas if not vencida(z)]


def _tabuleiros_das_areas(tabuleiros: Sequence[Caixa], zonas: Sequence[Zona]) -> List[Caixa]:
    """Cada área de diagrama dá os tabuleiros achados dentro dela, onde o diagrama vence, ou
    a própria área, se não achou nenhum e o diagrama vence no centro dela; sem repetir."""
    saida: List[Caixa] = []
    for z in zonas:
        if z.tipo != DIAGRAMA:
            continue
        dentro = _tabuleiros_dentro(z, tabuleiros, zonas)
        saida.extend(tuple(t) for t in dentro if tuple(t) not in saida)
        if not dentro and tipo_no_ponto(zonas, (z.x1 + z.x2) / 2, (z.y1 + z.y2) / 2) == DIAGRAMA:
            saida.append(z.caixa)
    return saida


def _tabuleiros_dentro(zona: Zona, tabuleiros: Sequence[Caixa], zonas: Sequence[Zona]) -> list:
    """Os tabuleiros com o centro na área e onde o diagrama vence."""
    return [t for t in tabuleiros if zona.contem((t[0] + t[2]) / 2, (t[1] + t[3]) / 2)
            and tipo_no_ponto(zonas, (t[0] + t[2]) / 2, (t[1] + t[3]) / 2) == DIAGRAMA]


def segmentar(imagem, zonas: Sequence[Zona], leitor=None):
    """A segmentação da página: pelas áreas, se houver, ou a automática inteira."""
    if zonas:
        return segmentar_com_zonas(imagem, zonas, leitor)
    from abbychess.pagina import segmentar_pagina

    return segmentar_pagina(imagem, leitor)


def segmentar_com_zonas(imagem, zonas: Sequence[Zona], leitor=None):
    """A `PaginaSegmentada` que as áreas pedem: texto só das áreas de texto.

    A segmentação roda na página inteira, sem tirar os diagramas que ela acha,
    porque é o usuário quem decide agora o que é diagrama: um tabuleiro achado
    numa área que ele marcou como texto é lido como texto.
    """
    from core.services.box_service import BoxService

    from abbychess.pagina import PaginaSegmentada, segmentar_tudo

    if not any(z.tipo in (TEXTO, DIAGRAMA) for z in zonas):     # só figura e ignorar: nada a ler
        return PaginaSegmentada([], [])
    bruta = segmentar_tudo(imagem, leitor)
    # A automática vencida sai já aqui, e não só ao gravar (`depois_de_ler`): o texto que ela
    # cobria é lido nesta mesma leitura.
    zonas = sem_diagramas_vencidos(zonas, bruta.tabuleiros)
    boxes, tabuleiros = filtrar(bruta.boxes, bruta.tabuleiros, zonas)
    return PaginaSegmentada(BoxService.sort_boxes_reading_order(boxes), tabuleiros)
