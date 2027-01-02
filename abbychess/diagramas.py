"""Os diagramas da página: ler a posição, conferir e levar o FEN para o texto.

Sem Qt. A leitura é a do PyBoxEditor (`core.diagrama`): as duas redes, a de
ocupação e a das peças, sobre o resíduo de cada casa, com a legalidade como
árbitro; os rótulos `a`–`h` dizem a orientação quando o livro os imprime, e a
legenda em volta diz de quem é a vez quando diz (`core.lado_a_jogar`).

**O lado a jogar nunca é brancas em silêncio.** O FEN exige o campo e sai com
`w` quando ninguém disse, mas `lado` fica `None` e a linha do texto diz
"assumido: a página não diz". Só a legenda da página (`legenda`) ou quem
conferiu (`usuario`) afirmam um lado.

## O que a conferência vira

A correção casa a casa grava o FEN conferido na página, e ele não é relido:
reconhecer a página de novo mantém o diagrama conferido que ocupa o mesmo lugar
(`mesclar`). É a memória do livro para os diagramas.

**A correção não vira padrão de leitura do livro, e foi medido.** Um vizinho
mais próximo sobre o resíduo das casas, como o dos glifos, treinado nos
diagramas conferidos da p. 26 do Darcy Lima e testado no que ficou de fora:

| diagrama de teste | treino | casas certas | erradas |
|---|---|---:|---:|
| o das setas | 1 diagrama | 47 | 17 |
| o de cima | 2 diagramas | 58 | 6 |
| o do meio | 1 diagrama | 59 | 5 |

As distâncias das leituras erradas (a menor, 51,9) caem dentro das certas (até
83,2): não há limiar que separe. As redes do PyBoxEditor leram certos os dois
diagramas sem setas; trocar a leitura delas pelo vizinho do livro pioraria.
Por isso a conferência só **guarda** as amostras, e só na pasta do projeto
(`<projeto>/diagramas/`, no formato de `core.treino_diagrama`), para uma
promoção futura à base de diagramas. A base global não é tocada.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple


from core import diagrama_modelo as modelo
from core import lado_a_jogar
from core.box_model import BoxEntry
from core.tabuleiro_edicao import TabuleiroEdicao

from abbychess import lances, marcas_do_diagrama, tokens
from abbychess.geometria import cinza as _cinza
from abbychess.lances import Validacao

Caixa = Tuple[int, int, int, int]

#: Procedências do lado a jogar. Vazio quer dizer que ninguém disse.
LADO_DA_LEGENDA = "legenda"
LADO_DO_USUARIO = "usuario"

#: A faixa em que uma linha de boxes encostada no tabuleiro conta como legenda
#: (`legendas_dos_boxes`), em alturas de referência da página
#: (`core.proporcao.altura_de_referencia`, a dos padrões do livro). Não é a
#: escala da segmentação, que no Xadrez Vitorioso vai de 28 a 38 px de uma
#: página para outra, com a mesma fonte; a altura de referência dá 27 nas cinco
#: páginas com diagrama. Ali, de 21 a 27, a legenda começa de 1,2 a 2,7 alturas
#: abaixo do tabuleiro, e a prosa mais perto fica a 4,6 ou mais, menos a do
#: Teste 1, a 2,7 acima ("Jogam as pretas. O que fazer?"), que diz o lado
#: daquele diagrama.
FAIXA_DA_LEGENDA = 3.5

#: Box mais alto que isto, em alturas de referência, não é letra de legenda.
ALTURA_MAXIMA_DA_LEGENDA = 2.5

#: Quanto duas caixas precisam se sobrepor para serem o mesmo diagrama.
SOBREPOSICAO_DO_MESMO = 0.5

#: As pastas das amostras colhidas na conferência, dentro do projeto.
PASTA_DE_DIAGRAMAS = "diagramas"

_FIM_DE_FRASE = re.compile(r"[.:!?…»”\"]\s*$")

#: "White moves - a draw", "Black moves – winning": a legenda do Mirkovic (*Chess School 1*),
#: que o core não lê (ele conhece "to move" e "to play"). Só no começo da legenda e com
#: travessão, dois-pontos ou o fim logo depois: "Black moves the knight" é prosa. O OCR
#: perde o espaço ("whitemoves") e lê o `o` como `0` ("Black m0ves").
_VEZ_PELO_VERBO = re.compile(r"^\W*(white|black)\s*m[o0]ves?\s*(?:[-–—:,.]|$)", re.IGNORECASE)

#: "Ход белых", "Белые начинают и выигрывают", "Черные на ходу": só no começo da legenda e com a
#: frase acabando ali. "Ход белых слонов" e "Белые начинают атаку" são prosa.
_VEZ_EM_RUSSO = re.compile(
    r"^\W*(?:ход\s+(?:за\s+)?(?:белы|ч[её]рны)[хм]и?|(?:белые|ч[её]рные)\s+(?:начинают|на\s+ходу))"
    r"(?:\s+и\s+(?:выигрывают|делают\s+ничью|дают\s+мат.*))?\s*(?:[-–—:,.;)]|$)", re.IGNORECASE)

#: O lance que levou à posição, que a legenda diz ("Posición después de 30. ...P×P", "Posição
#: após 7 — P4TD", "Position after 12 N-B3"): a vez é do outro lado. Com as reticências, o lance
#: foi das pretas. O que segue o número precisa ser lance (`_e_lance_de_algum_livro`). **Só com
#: cara de legenda:** "Posição", "Position" ou "Diagrama" logo antes, ou o "após" no começo, e o
#: lance fechando a frase. Na prosa, "after 12 PxB, NxB; 13" é uma variante, e não a posição
#: (Horowitz e Reinfeld, *Chess Traps*), e a prosa encostada no tabuleiro entra nas legendas.
_CABECA_DA_LEGENDA = (r"(?:^\W*|(?<!\w)(?:posici[oó]n|posi[cç][aã]o|position|situaci[oó]n"
                      r"|situa[cç][aã]o|diagram[ae]?|позиция|положение|диаграмма)\s+)")
_DEPOIS_DE = rf"{_CABECA_DA_LEGENDA}(?:ap[oó]s|depois\s+d[eo]|despu[eé]s\s+de|after|apr[eè]s|после)"
_FIM_DA_LEGENDA = r"[\s.,;:!?)\]]*$"
_VEZ_DEPOIS_DO_LANCE = re.compile(
    rf"{_DEPOIS_DE}\s+[1-9]\d{{0,2}}\s*(?:\.|[—–-])?\s*(?P<pretas>(?:\.\s*){{2,}}|…)?\s*"
    rf"(?P<lance>[^\s,;:]+?){_FIM_DA_LEGENDA}", re.IGNORECASE)

#: O lance dito pela cor de quem o jogou: "después de la jugada 17 de las negras", "após o 17º
#: lance das brancas", "after Black's 17th move". A vez é do outro lado.
_COR_QUE_JOGOU = r"(?P<cor>white|black|brancas|pretas|negras|blancas|blancs|noirs)"
_NOME_DO_LANCE = r"(?:lance|jugada|move|coup)"
_ORDINAL = r"[1-9]\d{0,2}(?:[º°ª]|st|nd|rd|th|e)?"
_VEZ_PELA_COR = (
    re.compile(rf"{_DEPOIS_DE}\s+(?:(?:o|el|la|le|the)\s+)?"
               rf"(?:{_NOME_DO_LANCE}\s+{_ORDINAL}|{_ORDINAL}\s+{_NOME_DO_LANCE})\s+"
               rf"d(?:e|as|os|es)\s+(?:(?:las|los|les)\s+)?{_COR_QUE_JOGOU}{_FIM_DA_LEGENDA}",
               re.IGNORECASE),
    re.compile(rf"{_DEPOIS_DE}\s+{_COR_QUE_JOGOU}['’]s\s+{_ORDINAL}\s+move{_FIM_DA_LEGENDA}",
               re.IGNORECASE),
)
_JOGOU_COM_AS_BRANCAS = ("white", "brancas", "blancas", "blancs")

#: Os idiomas em que o lance da legenda é procurado: o livro pode ser de qualquer um.
_IDIOMAS_DA_LEGENDA = ("pt", "es", "en", "fr", "de", "ru")


def ler_legenda(texto: Optional[str]) -> "lado_a_jogar.LadoLido":
    """O lado dito por uma legenda (`core.lado_a_jogar.ler`); quando o core não achou nada,
    também pelo verbo (`_VEZ_PELO_VERBO`) e pelo lance que levou à posição."""
    lido = lado_a_jogar.ler(texto)
    if lido or lido.origem != "ausente":
        return lido
    limpo = str(texto or "").strip()
    return _vez_pelo_verbo(limpo) or _vez_em_russo(limpo) or _vez_depois_do_lance(limpo) or lido


def comeca_com_a_vez(texto: str) -> bool:
    """A legenda que diz a vez de um jeito que o core não lê ("White moves –", "Ход белых")."""
    return bool(_VEZ_PELO_VERBO.match(texto) or _VEZ_EM_RUSSO.match(texto))


def _vez_pelo_verbo(texto: str) -> Optional["lado_a_jogar.LadoLido"]:
    casado = _VEZ_PELO_VERBO.match(texto)
    if casado is None:
        return None
    return lado_a_jogar.LadoLido("w" if casado.group(1).lower() == "white" else "b",
                                 LADO_DA_LEGENDA, casado.group(0).strip(" -–—:,."))


def _vez_em_russo(texto: str) -> Optional["lado_a_jogar.LadoLido"]:
    casado = _VEZ_EM_RUSSO.match(texto)
    if casado is None:
        return None
    return lado_a_jogar.LadoLido("w" if "бел" in casado.group(0).lower() else "b",
                                 LADO_DA_LEGENDA, casado.group(0).strip(" -–—:,.;)"))


def _vez_depois_do_lance(texto: str) -> Optional["lado_a_jogar.LadoLido"]:
    """A vez do outro lado, quando a legenda diz o lance que levou à posição."""
    for padrao in _VEZ_PELA_COR:
        casado = padrao.search(texto)
        if casado is not None:
            brancas = casado.group("cor").lower() in _JOGOU_COM_AS_BRANCAS
            return _vez_depois(brancas, casado.group(0))
    casado = _VEZ_DEPOIS_DO_LANCE.search(texto)
    if casado is None or not _e_lance_de_algum_livro(casado.group("lance")):
        return None
    return _vez_depois(not casado.group("pretas"), casado.group(0))


def _vez_depois(jogaram_as_brancas: bool, trecho: str) -> "lado_a_jogar.LadoLido":
    return lado_a_jogar.LadoLido("b" if jogaram_as_brancas else "w", LADO_DA_LEGENDA,
                                 trecho.strip(" .,;:"))


def _e_lance_de_algum_livro(token: str) -> bool:
    return any(tokens.classificar_token(token, idioma).classe == tokens.LANCE
               for idioma in _IDIOMAS_DA_LEGENDA)


def ler_legendas(*textos: Optional[str]) -> "lado_a_jogar.LadoLido":
    """`core.lado_a_jogar.ler_varios` com `ler_legenda`: cada texto em separado, e dois que
    discordam são `ambigua`."""
    lidos = [item for item in (ler_legenda(lado_a_jogar.normalizar_legenda(t))
                               for t in textos if t) if item]
    if not lidos:
        return lado_a_jogar.LadoLido()
    if len({item.lado for item in lidos}) > 1:
        return lado_a_jogar.LadoLido(None, "ambigua", "; ".join(item.trecho for item in lidos))
    return lidos[0]


def roque_possivel(pecas: str, roque: str) -> str:
    """Os direitos de `roque` que rei e torre ainda permitem nas casas iniciais de `pecas`."""
    if not roque:
        return ""
    possiveis = lances.roque_inferido(pecas)
    return "".join(c for c in roque if c in possiveis)


@dataclass
class DiagramaLido:
    """Um diagrama da página: onde está, o que se leu e o que se conferiu."""

    caixa: Caixa
    #: As 64 casas, de a8 a h1. Vazia quando o diagrama não foi lido.
    casas: List[modelo.Casa] = field(default_factory=list)
    #: "w" ou "b" quando a legenda ou quem conferiu disse; `None` quando não.
    lado: Optional[str] = None
    lado_origem: str = ""
    #: O trecho da legenda que disse o lado, para quem confere poder julgar.
    lado_trecho: str = ""
    roque: str = ""
    #: Quem conferiu disse o roque, inclusive nenhum: desmarcar todos não volta ao inferido
    #: na validação pelos lances.
    roque_informado: bool = False
    #: Como o diagrama está impresso; as casas já vêm giradas para a posição.
    orientacao: str = "branca"
    #: Os rótulos impressos decidiram a orientação. Sem eles, é suposição.
    orientacao_confirmada: bool = False
    titulo: str = ""
    #: O título que o core releu em volta do tabuleiro; o lado sai dele quando a linha
    #: de boxes da legenda não diz (`rederivar_lado`).
    titulo_do_core: str = ""
    #: Os lados (`acima`, `abaixo`) em que o core achou os rótulos `a`–`h`: não são legenda.
    lados_de_rotulo: Tuple[str, ...] = ()
    conferido: bool = False
    #: Por que o porteiro do PyBoxEditor não confia na leitura; vazio se confia.
    motivo: str = ""
    #: Por que não deu para ler (modelo ausente, recorte ruim).
    erro: str = ""
    #: Estável na página (`d0`, `d1`…): é o que o documento cita (§4.2). Vazio até gravar.
    id: str = ""
    #: O que os lances do texto depois dele disseram (`lances.validar_pagina`); `None` sem
    #: lances. Derivada do texto, refeita a cada edição.
    validacao: Optional[Validacao] = None
    #: O número do lance que quem conferiu informou; `None` segue o do texto.
    numero: Optional[int] = None

    # ------------------------------------------------------------------
    @property
    def lido(self) -> bool:
        return len(self.casas) == 64

    @property
    def confiavel(self) -> bool:
        """Conferido; ou com a confiança do porteiro e sem lance ilegal no texto.

        A linha legal não anula a dúvida do porteiro: um lance só ("veja 3.e4") passa
        em muitas posições erradas, e o diagrama duvidoso sairia redesenhado do FEN."""
        if not self.lido:
            return False
        if self.conferido:
            return True
        if self.validacao is not None and not self.validacao.confiavel:
            return False
        return not self.motivo

    @property
    def roque_inferido(self) -> str:
        """O roque que rei e torre nas casas iniciais sugerem; nunca vai ao FEN (CA-10.3)."""
        return lances.roque_inferido(self.fen) if self.lido else ""

    @property
    def numero_do_lance(self) -> int:
        """O número do lance da posição: o informado, ou o do primeiro lance do texto, ou 1."""
        return self.numero or (self.validacao.numero if self.validacao else 1) or 1

    @property
    def fen(self) -> str:
        """O FEN da posição. Sem lado dito, o campo é `w` por exigência do formato."""
        if not self.lido:
            return ""
        pecas = self.leitura().tabuleiro().board_fen()
        return (f"{pecas} {self.lado or 'w'} {roque_possivel(pecas, self.roque) or '-'} - 0 "
                f"{self.numero_do_lance}")

    def marca_do_lado(self) -> str:
        """`brancas a jogar (assumido: a página não diz)` e as outras procedências."""
        if self.lado in lado_a_jogar.LADOS and self.lado_origem == lances.LADO_DOS_LANCES:
            cor = "brancas" if self.lado == "w" else "pretas"
            return f"{cor} a jogar (pelo número do lance do texto, {self.lado_trecho})"
        if (self.lado in lado_a_jogar.LADOS and self.lado_origem == LADO_DA_LEGENDA
                and self.lado_trecho in marcas_do_diagrama.SIMBOLOS_DO_LADO):
            cor = "brancas" if self.lado == "w" else "pretas"
            return f"{cor} a jogar (pelo símbolo {self.lado_trecho} ao lado do diagrama)"
        return lado_a_jogar.marca(self.lado, self.lado_origem if self.lado else "")

    def linha_de_texto(self, numero: int, *, com_ressalva: bool = True) -> str:
        """A linha do diagrama no texto reconhecido da página. `com_ressalva` falso tira o
        "não revisado" (o Documento mostra o estado à parte, §6.1)."""
        if not self.lido:
            motivo = self.erro or "ainda não lido"
            return f"[Diagrama {numero}: {motivo}]"
        ressalva = "" if self.conferido or not com_ressalva else f"; {lado_a_jogar.NAO_REVISADO}"
        return (f"[Diagrama {numero}: {self.fen}{lado_a_jogar.SEPARADOR_DO_ALT}"
                f"{self.marca_do_lado()}{ressalva}]")

    # ------------------------------------------------------------------
    def leitura(self) -> modelo.Leitura:
        """A `Leitura` do core, para o porteiro e o editor de posição."""
        casas = [replace(c) for c in self.casas]
        return modelo.Leitura(caixa=tuple(self.caixa), casas=casas, orientacao=self.orientacao,
                              lado_a_jogar=self.lado if self.lado_origem == LADO_DA_LEGENDA else None)

    def edicao(self) -> TabuleiroEdicao:
        """O tabuleiro editável do core, com o que já foi conferido."""
        tabuleiro = TabuleiroEdicao(self.leitura())
        for casa, gravada in zip(tabuleiro.casas, self.casas):
            casa.corrigida = gravada.corrigida
            casa.confianca_ocupacao = gravada.confianca_ocupacao
        if self.lado_origem == LADO_DO_USUARIO and self.lado in lado_a_jogar.LADOS:
            tabuleiro.lado, tabuleiro.lado_origem, tabuleiro.lado_informado = (
                self.lado, LADO_DO_USUARIO, True)
        elif self.lado_origem == lances.LADO_DOS_LANCES and self.lado in lado_a_jogar.LADOS:
            # O lado que o número do lance diz: o editor mostra e copia o mesmo FEN que a
            # página (não é "informado": conferir sem tocar nele o deixa vir dos lances).
            tabuleiro.lado, tabuleiro.lado_origem = self.lado, lances.LADO_DOS_LANCES
        if self.roque or self.roque_informado:
            tabuleiro.roque, tabuleiro.roque_informado = self.roque, True
        # O que veio gravado é o ponto de partida: não há o que desfazer antes dele.
        tabuleiro._historico = [tabuleiro._estado()]
        tabuleiro._indice = 0
        return tabuleiro

    def girado(self) -> "DiagramaLido":
        """O mesmo impresso visto do outro lado: as casas giram, sem reler, e a orientação passa
        a ser certa."""
        casas = [replace(c, linha=7 - c.linha, coluna=7 - c.coluna) for c in reversed(self.casas)]
        return replace(self, casas=casas, orientacao_confirmada=True,
                       orientacao="branca" if self.orientacao == "preta" else "preta")

    def conferir(self, tabuleiro: TabuleiroEdicao, *, conferido: bool = True,
                 numero=...) -> "DiagramaLido":
        """Este diagrama com a posição, o lado e o roque do tabuleiro conferido. `numero` é o
        número do lance informado (`None`: seguir o do texto); sem ele, fica o de antes."""
        numero = self.numero if numero is ... else (numero or None)
        casas = [modelo.Casa(c.linha, c.coluna, c.simbolo, c.confianca, c.arbitrada,
                             c.corrigida, getattr(c, "confianca_ocupacao", 0.0) or 0.0)
                 for c in tabuleiro.casas]
        dito = tabuleiro.lado_origem in (LADO_DA_LEGENDA, LADO_DO_USUARIO)
        return replace(self, casas=casas,
                       lado=tabuleiro.lado if dito else None,
                       lado_origem=tabuleiro.lado_origem if dito else "",
                       lado_trecho=self.lado_trecho if tabuleiro.lado_origem == LADO_DA_LEGENDA else "",
                       # O roque marcado que uma casa corrigida tornou impossível não vai
                       # ao FEN (ele sairia inválido e cairia do PGN).
                       roque=roque_possivel(tabuleiro.tabuleiro().board_fen(), tabuleiro.roque),
                       roque_informado=bool(tabuleiro.roque_informado or tabuleiro.roque),
                       conferido=conferido, numero=numero)

    # ------------------------------------------------------------------
    def para_json(self) -> dict:
        return {
            "id": self.id,
            "caixa": [int(v) for v in self.caixa],
            "fen": self.fen,
            "casas": [[c.simbolo or "", round(float(c.confianca), 4), bool(c.arbitrada),
                       bool(c.corrigida), round(float(c.confianca_ocupacao), 4)]
                      for c in self.casas],
            "lado": self.lado or "",
            "lado_origem": self.lado_origem,
            "lado_trecho": self.lado_trecho,
            "roque": self.roque,
            "roque_informado": self.roque_informado,
            "orientacao": self.orientacao,
            "orientacao_confirmada": self.orientacao_confirmada,
            "titulo": self.titulo,
            "titulo_do_core": self.titulo_do_core,
            "lados_de_rotulo": list(self.lados_de_rotulo),
            "conferido": self.conferido,
            "motivo": self.motivo,
            "erro": self.erro,
            **({"validacao": self.validacao.para_json()} if self.validacao else {}),
            **({"numero": self.numero} if self.numero else {}),
        }

    @classmethod
    def de_json(cls, bruto: dict) -> "DiagramaLido":
        casas = []
        for i, (simbolo, confianca, arbitrada, corrigida, ocupacao) in enumerate(bruto.get("casas", [])):
            casas.append(modelo.Casa(i // 8, i % 8, simbolo or None, float(confianca),
                                     bool(arbitrada), bool(corrigida), float(ocupacao)))
        lado = bruto.get("lado") or None
        return cls(caixa=tuple(int(v) for v in bruto["caixa"]), casas=casas,
                   lado=lado if lado in lado_a_jogar.LADOS else None,
                   lado_origem=bruto.get("lado_origem", "") if lado else "",
                   lado_trecho=bruto.get("lado_trecho", ""),
                   roque=bruto.get("roque", ""),
                   # Gravado antes do campo, só o roque marcado sabe que foi dito.
                   roque_informado=bool(bruto.get("roque_informado", bruto.get("roque"))),
                   orientacao=bruto.get("orientacao", "branca"),
                   orientacao_confirmada=bool(bruto.get("orientacao_confirmada", False)),
                   titulo=bruto.get("titulo", ""),
                   # Gravado antes do campo, o título é o que se tem do core.
                   titulo_do_core=bruto.get("titulo_do_core", bruto.get("titulo", "")),
                   lados_de_rotulo=tuple(bruto.get("lados_de_rotulo", ())),
                   conferido=bool(bruto.get("conferido", False)),
                   motivo=bruto.get("motivo", ""), erro=bruto.get("erro", ""),
                   id=str(bruto.get("id") or ""),
                   validacao=Validacao.de_json(bruto.get("validacao")),
                   numero=_numero_gravado(bruto.get("numero")))


def _numero_gravado(bruto) -> Optional[int]:
    """O número do lance gravado; o que não é um inteiro positivo é "seguir o texto"."""
    try:
        numero = int(bruto)
    except (TypeError, ValueError):
        return None
    return numero if numero > 0 else None


def com_ids(diagramas: Sequence[DiagramaLido]) -> List[DiagramaLido]:
    """Os diagramas com `id` cada um: os que não têm ganham o próximo `dN` livre."""
    from abbychess.zonas import ids_livres

    return ids_livres(diagramas, "d")


def afirmar_lado(tabuleiro: TabuleiroEdicao, lado: str) -> bool:
    """Quem confere diz de quem é a vez, mesmo que seja o `w` que já estava lá.

    `TabuleiroEdicao.definir_lado` não faz nada quando o lado não muda, e o `w`
    da convenção continuaria convenção. Aqui ele vira informado por quem
    conferiu, com um passo no desfazer. Devolve se algo mudou.
    """
    if lado not in lado_a_jogar.LADOS:
        return False
    if tabuleiro.definir_lado(lado, LADO_DO_USUARIO):
        return True
    if tabuleiro.lado_origem == LADO_DO_USUARIO:
        return False
    tabuleiro.lado_origem, tabuleiro.lado_informado = LADO_DO_USUARIO, True
    tabuleiro._registrar()
    return True


# ----------------------------------------------------------------------
# Ler
# ----------------------------------------------------------------------

def ler_diagrama(imagem, caixa: Caixa, *, escala: Optional[float] = None, classificar=None,
                 boxes: Optional[Sequence[BoxEntry]] = None,
                 tabuleiros: Sequence[Caixa] = ()) -> DiagramaLido:
    """Lê um tabuleiro da página em FEN, com a orientação e o lado que a página disser.

    `classificar` é `(recorte) -> (char, confiança)`, o `LeitorDoLivro.arbitro`:
    lê os rótulos `a`–`h` e a legenda. Sem ele a orientação fica suposta e o
    lado, por dizer, salvo o símbolo da vez ao lado do tabuleiro (`△`, `▼`), achado nos
    `boxes` ou, quando a segmentação não os trouxe, na imagem (`marcas_do_diagrama`).
    `tabuleiros` são os da página, para o símbolo ir ao tabuleiro mais perto dele.
    """
    from core import diagrama

    arr = _cinza(imagem)
    caixa = tuple(int(v) for v in caixa)
    escala = escala or None
    try:
        rotulos = diagrama.ler_rotulos(arr, caixa, escala, classificar)
        leitura = diagrama.ler(arr, caixa, orientacao=rotulos.orientacao or "branca")
        titulo = diagrama.ler_titulo(arr, caixa, escala, classificar, boxes=boxes, rotulos=rotulos)
    except diagrama.ModeloAusente as erro:
        return DiagramaLido(caixa, erro=f"o modelo de diagramas não carregou ({erro})")
    lido = _lido_do_core(caixa, leitura, rotulos, titulo)
    if lido.erro:
        return lido
    simbolo = simbolo_da_vez(boxes or (), caixa, tabuleiros)
    if simbolo[0] is None:
        simbolo = marcas_do_diagrama.simbolo_na_imagem(arr, caixa)
    return _com_lado(lido, legendas_dos_boxes(boxes, caixa, rotulos.lados) if boxes else [],
                     simbolo)


def o_que_a_rede_ve(imagem, caixa: Caixa) -> List[Dict[str, float]]:
    """Em cada casa, na ordem da imagem, `{peça ou "." vazia: probabilidade}`; vazio sem o modelo
    ou sem tabuleiro."""
    from core import diagrama

    try:
        vistas = diagrama.pontuacoes_de_casas(_cinza(imagem), tuple(int(v) for v in caixa),
                                              top_k=len(diagrama.SIMBOLOS) + 1)
    except diagrama.ModeloAusente:
        return []
    return [{simbolo or ".": p for simbolo, p in vistas.get((k // 8, k % 8), ())}
            for k in range(64)] if vistas else []


def _lido_do_core(caixa: Caixa, leitura, rotulos, titulo) -> DiagramaLido:
    """O tabuleiro como o core o leu, com o motivo da dúvida; o erro, sem as 64 casas."""
    from core import diagrama

    if len(leitura.casas) != 64:
        motivo = next((a for a in leitura.avisos if a != diagrama.AVISO_CONVENCAO), "")
        return DiagramaLido(caixa, erro=motivo or "não deu para ler o tabuleiro")
    ok, motivo = diagrama.confiavel(leitura)
    return DiagramaLido(caixa, casas=leitura.casas, orientacao=leitura.orientacao,
                        orientacao_confirmada=rotulos.orientacao is not None,
                        titulo_do_core=titulo.texto, lados_de_rotulo=tuple(rotulos.lados),
                        motivo="" if ok else motivo)


def _com_lado(d: DiagramaLido, legendas: Sequence[str],
              simbolo: Tuple[Optional[str], str] = (None, "")) -> DiagramaLido:
    """O diagrama com o lado, a procedência, o trecho e o título que a página diz.

    O símbolo da vez impresso ao lado do tabuleiro (`△` brancas, `▼` pretas: `simbolo`, o
    lado e o caractere) vale mais que tudo: é a página dizendo de quem é a vez daquele
    diagrama, e a legenda pode ser prosa vizinha. Depois, as linhas da página valem mais que
    a releitura do core: trazem os padrões do livro e as correções do usuário (ver
    `legendas_dos_boxes`). Sem lado nelas, vale o título do core.
    """
    dito, titulo = _dito_pelas_legendas(d, legendas)
    lado_do_simbolo, char = simbolo
    if lado_do_simbolo in lado_a_jogar.LADOS:
        dito = lado_a_jogar.LadoLido(lado_do_simbolo, LADO_DA_LEGENDA, char)
    dito = dito if dito and dito.lado else None
    return replace(d, lado=dito.lado if dito else None,
                   lado_origem=LADO_DA_LEGENDA if dito else "",
                   lado_trecho=dito.trecho if dito else "", titulo=titulo)


def _dito_pelas_legendas(d: DiagramaLido, legendas: Sequence[str]) -> tuple:
    """(o `LadoLido`, o título): pelas linhas da página quando dizem um lado, senão pelo
    título do core."""
    da_pagina = ler_legendas(*legendas) if legendas else None
    if da_pagina and da_pagina.lado:
        return da_pagina, " / ".join(legendas)
    return ler_legenda(d.titulo_do_core), d.titulo_do_core


def simbolo_da_vez(boxes: Sequence[BoxEntry], caixa: Caixa,
                   tabuleiros: Sequence[Caixa] = ()) -> Tuple[Optional[str], str]:
    """(o lado, o símbolo) do símbolo da vez de `caixa` nos boxes da página."""
    return marcas_do_diagrama.lado_do_simbolo(boxes, caixa, tabuleiros) if boxes else (None, "")


def _simbolo_guardado(d: DiagramaLido) -> Tuple[Optional[str], str]:
    """O símbolo que a leitura achou na imagem (o trecho do lado dele): a releitura das
    legendas, sem a imagem, não o perde."""
    if d.lado_origem == LADO_DA_LEGENDA and d.lado_trecho in marcas_do_diagrama.SIMBOLOS_DO_LADO:
        return d.lado, d.lado_trecho
    return None, ""


def rederivar_lados(diagramas: Sequence[DiagramaLido], antes: Sequence[BoxEntry],
                    depois: Sequence[BoxEntry]) -> List[DiagramaLido]:
    """Os diagramas com o lado dito de novo pela legenda, quando a linha dela mudou.

    Ensinar, corrigir, dividir ou juntar um box da legenda muda o que ela diz,
    e o lado não espera o F5 seguinte: sai das linhas de boxes de `depois`, sem
    reler o tabuleiro (só `lado`, `lado_origem`, `lado_trecho` e `titulo`). Só
    muda o diagrama cuja legenda mudou entre `antes` e `depois`; o conferido e o
    de lado informado por quem conferiu ficam como estão.
    """
    saida = []
    caixas = [d.caixa for d in diagramas]
    for d in diagramas:
        if d.lido and not d.conferido and d.lado_origem != LADO_DO_USUARIO:
            agora = legendas_dos_boxes(depois, d.caixa, d.lados_de_rotulo)
            simbolo = simbolo_da_vez(depois, d.caixa, caixas)
            if (agora != legendas_dos_boxes(antes, d.caixa, d.lados_de_rotulo)
                    or simbolo != simbolo_da_vez(antes, d.caixa, caixas)):
                d = _com_lado(d, agora, simbolo if simbolo[0] else _simbolo_guardado(d))
        saida.append(d)
    return saida


def legendas_dos_boxes(boxes: Sequence[BoxEntry], caixa: Caixa,
                       lados_de_rotulo: Sequence[str] = (),
                       referencia: Optional[float] = None) -> List[str]:
    """O texto da linha de boxes encostada no tabuleiro, acima e abaixo.

    **Por que não basta o `core.diagrama.ler_titulo`.** Ele acha as marcas pela
    borda voltada para o tabuleiro, numa faixa de `FAIXA_EM_CARACTERES` vezes
    a escala da página, e relê cada recorte. No Xadrez Vitorioso a legenda
    ("Diagrama 6. Jogam as brancas.") começa logo abaixo da faixa: só o alto
    das maiúsculas entrava, e o título saía "Di7Jb"; a da p. 25 nem entrava.
    E a releitura do recorte cru não usa a altura do glifo nem o que o usuário
    ensinou ou corrigiu naqueles boxes.

    Aqui a faixa é a `FAIXA_DA_LEGENDA`, e ela só acha a linha: o box mais
    perto do tabuleiro com a borda na faixa a escolhe, e entram os boxes da
    linha dele, com os caracteres que já têm. Só contam os boxes com o centro
    dentro da largura do tabuleiro, para a legenda do diagrama vizinho, na
    mesma linha, ficar de fora. Os lados em que o core achou os rótulos `a`–`h`
    não são legenda. Devolve um texto por lado, acima primeiro.
    """
    from core import proporcao
    from core.notacao import texto_da_pagina as texto_dos_boxes

    x1, y1, x2, y2 = caixa
    referencia = (referencia or proporcao.altura_de_referencia(list(boxes))
                  or (y2 - y1) / 16.0)
    na_largura = _na_largura(boxes, x1, x2, referencia)
    textos = []
    for lado in ("acima", "abaixo"):
        if lado in lados_de_rotulo:
            continue
        perto = _perto_do_lado(lado, na_largura, y1, y2, referencia * FAIXA_DA_LEGENDA)
        if not perto:
            continue
        semente = min(perto, key=lambda par: par[0])[1]
        texto = texto_dos_boxes(_linha_da_semente(semente, na_largura)).strip()
        if texto:
            textos.append(texto)
    return textos


def _na_largura(boxes: Sequence[BoxEntry], x1: int, x2: int, referencia: float) -> list:
    """Os boxes lidos com o centro na largura do tabuleiro e da altura de uma legenda."""
    return [b for b in boxes if b.char and x1 <= (b.x1 + b.x2) / 2 <= x2
            and b.y2 - b.y1 <= referencia * ALTURA_MAXIMA_DA_LEGENDA]


def _perto_do_lado(lado: str, na_largura: list, y1: int, y2: int, faixa: float) -> list:
    """(distância, box) dos boxes com a borda na faixa acima (ou abaixo) do tabuleiro."""
    if lado == "acima":
        return [(y1 - b.y2, b) for b in na_largura if y1 - faixa <= b.y2 <= y1]
    return [(b.y1 - y2, b) for b in na_largura if y2 <= b.y1 <= y2 + faixa]


def _linha_da_semente(semente, na_largura: list) -> list:
    return [b for b in na_largura if semente.y1 <= (b.y1 + b.y2) / 2 <= semente.y2]


def ler_diagramas(imagem, tabuleiros: Sequence[Caixa], *, escala: Optional[float] = None,
                  classificar=None, boxes: Optional[Sequence[BoxEntry]] = None
                  ) -> List[DiagramaLido]:
    """Todos os tabuleiros da página, de cima para baixo (`em_ordem`)."""
    arr = _cinza(imagem)
    return [ler_diagrama(arr, caixa, escala=escala, classificar=classificar, boxes=boxes,
                         tabuleiros=tabuleiros)
            for caixa in em_ordem(tabuleiros)]


def em_ordem(caixas: Sequence[Caixa]) -> List[Caixa]:
    """As caixas de cima para baixo e, na mesma altura, da esquerda para a direita.

    É a numeração do texto ("Diagrama 1") e a da conferência. A ordem em que o
    `core.diagrama.localizar` os acha não é a de leitura: na p. 26 do Darcy
    Lima ele dá primeiro o diagrama de baixo.
    """
    return sorted((tuple(int(v) for v in c) for c in caixas), key=lambda c: (c[1], c[0]))


def mesclar(novos: Sequence[DiagramaLido], antigos: Sequence[DiagramaLido]) -> List[DiagramaLido]:
    """Os diagramas relidos, com o conferido de antes onde ele ocupa o mesmo lugar.

    Reconhecer a página de novo não pode desfazer uma conferência: o FEN
    corrigido à mão vale mais que a releitura do mesmo tabuleiro. Nem a orientação que as
    coordenadas impressas confirmaram (`_com_a_orientacao_de_antes`).
    """
    conferidos = [a for a in antigos if a.conferido]
    confirmados = [a for a in antigos if a.lido and a.orientacao_confirmada]
    return [_com_a_orientacao_de_antes(_o_de_antes(conferidos, novo.caixa, novo), confirmados)
            for novo in novos]


def _com_a_orientacao_de_antes(d: DiagramaLido, confirmados: Sequence[DiagramaLido]) -> DiagramaLido:
    """O relido sem rótulo legível, com a orientação que eles confirmaram antes neste lugar.

    As coordenadas podem ter saído da imagem (CA-10.4), e sem elas a leitura supõe as brancas
    embaixo: o tabuleiro impresso com as pretas embaixo sairia de cabeça para baixo. As casas
    giram aqui, sem reler, como `core.diagrama.ler` as gira depois de lidas.
    """
    if not d.lido or d.conferido or d.orientacao_confirmada:
        return d
    igual = _o_de_antes(confirmados, d.caixa, None)
    if igual is None:
        return d
    return (replace(d, orientacao_confirmada=True) if igual.orientacao == d.orientacao
            else d.girado())


def _o_de_antes(antigos: Sequence[DiagramaLido], caixa: Caixa,
                senao: DiagramaLido) -> DiagramaLido:
    """O antigo que ocupa o mesmo lugar que `caixa`, com a caixa nova; `senao` se nenhum."""
    igual = next((a for a in antigos if _sobreposicao(a.caixa, caixa) >= SOBREPOSICAO_DO_MESMO),
                 None)
    return replace(igual, caixa=caixa) if igual is not None else senao


def diagrama_em(diagramas: Sequence[DiagramaLido], x: float, y: float) -> Optional[int]:
    """O índice do diagrama que contém o ponto da página, ou `None`."""
    for i, d in enumerate(diagramas):
        x1, y1, x2, y2 = d.caixa
        if x1 <= x <= x2 and y1 <= y <= y2:
            return i
    return None


def para_caixas(tabuleiros: Sequence[Caixa], diagramas: Sequence[DiagramaLido]
                ) -> List[DiagramaLido]:
    """Um diagrama por tabuleiro: os lidos onde há, e os por ler onde não há.

    Uma página gravada antes da leitura dos diagramas só tem as caixas; elas
    entram aqui como diagramas por ler, e a leitura vem no primeiro clique.
    """
    return [_o_de_antes(diagramas, caixa, DiagramaLido(caixa)) for caixa in em_ordem(tabuleiros)]


# ----------------------------------------------------------------------
# Amostras do livro
# ----------------------------------------------------------------------

def pasta_de_amostras(pasta_do_projeto: str | Path) -> Tuple[Path, Path]:
    """(peças, ocupação): onde a conferência guarda as amostras deste livro."""
    raiz = Path(pasta_do_projeto) / PASTA_DE_DIAGRAMAS
    return raiz / "pecas", raiz / "ocupacao"


def guardar_amostras(imagem, diagrama_lido: DiagramaLido, tabuleiro: TabuleiroEdicao,
                     pasta_do_projeto: str | Path, origem: str, *, tudo: bool = False) -> List[str]:
    """Guarda no projeto as casas conferidas, como amostras de peça e de ocupação.

    `tudo=False` guarda só as casas corrigidas à mão; `tudo=True`, as 64, que é
    o "conferi o diagrama inteiro". As pastas são sempre as do projeto: o
    `core.treino_diagrama.colher` gravaria na base global se elas faltassem.
    """
    from core import treino_diagrama

    pecas, ocupacao = pasta_de_amostras(pasta_do_projeto)
    caminhos = treino_diagrama.colher(_cinza(imagem), diagrama_lido.leitura(), tabuleiro,
                                      origem, tudo, pasta=str(pecas), pasta_ocupacao=str(ocupacao))
    return list(caminhos)


def amostras_guardadas(pasta_do_projeto: str | Path) -> int:
    pecas, ocupacao = pasta_de_amostras(pasta_do_projeto)
    return sum(1 for pasta in (pecas, ocupacao) if pasta.is_dir() for _ in pasta.rglob("*.png"))


# ----------------------------------------------------------------------
# O texto da página
# ----------------------------------------------------------------------

def texto_da_pagina(boxes: Sequence[BoxEntry], diagramas: Sequence[DiagramaLido]) -> str:
    """O texto da página com uma linha por diagrama, no lugar em que ele está.

    O diagrama entra na coluna dele, antes da primeira linha que começa na
    altura dele ou abaixo. Se essa linha fica ao lado do tabuleiro (o parágrafo
    que o contorna), só num fim de frase: a linha anterior termina em ponto,
    dois pontos, exclamação ou interrogação. Assim o parágrafo não é partido no
    meio, e "Veja a posição ao lado:" fica antes da posição. Sem fim de frase
    depois dele, o diagrama vai para o fim.

    A regra mora em `abbychess.texto.montar`; aqui é o modo `san`, como sempre foi.
    """
    from abbychess import texto as tx

    pagina = tx.pagina_avulsa(boxes, diagramas)
    return tx.texto(tx.montar(pagina), pagina.diagramas, modo=tx.SAN)


# ----------------------------------------------------------------------

def _sobreposicao(a: Sequence[int], b: Sequence[int]) -> float:
    """Interseção sobre a menor das duas áreas."""
    largura = min(a[2], b[2]) - max(a[0], b[0])
    altura = min(a[3], b[3]) - max(a[1], b[1])
    if largura <= 0 or altura <= 0:
        return 0.0
    menor = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return largura * altura / menor if menor > 0 else 0.0
