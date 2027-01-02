"""O que o texto de uma área parece ser: lances, título, os jogadores do cabeçalho da partida.

Só texto, sem área nem página: `zonas` usa para classificar as áreas automáticas."""

import re

from abbychess.modelo import LETRAS_DAS_PECAS

#: O cabeçalho da partida que acompanha o diagrama (a legenda da SPEC §4.2: "os jogadores, o
#: lugar e o ano"): os dois jogadores ligados por travessão ("Nikita Afanasiev–Denis
#: Khismatullin", "Ian Nepomniachtchi — Teimour Radjabov", Aagaard pp. 448 e 300; o OCR cola
#: as palavras), ou o lugar com o ano ("UAPA Internet (4) 2015", p. 299). O hífen só vale com
#: espaço dos dois lados: o da prosa ("well-known", "hybrid- zonal") não liga jogadores.
_JOGADORES = re.compile(r"[^\W\d_][^\W\d]*(?:[ .'][^\W\d]+)*\.?\s*(?:[–—]|\s-\s)\s*"
                        r"[^\W\d_][^\W\d]*(?:[ .'][^\W\d]+)*\.?")


def sao_jogadores(texto: str) -> bool:
    """Dois nomes ligados por travessão, com letra de verdade dos dois lados: o resultado
    "½–½" casava o padrão (o "½" é `\\w`)."""
    if not _JOGADORES.fullmatch(texto.strip()):
        return False
    return all(sum(c.isalpha() for c in lado) >= 2 for lado in re.split(r"[–—]|\s-\s", texto))


#: Um lance numerado ("1.e4", "10...Rf8"): a linha de lances não é título.
_LANCE = re.compile(r"\b\d{1,3}\s*\.{1,3}\s*\S")
#: Um lance pela casa de chegada ("exf4", "Cf3", "f5", "O-O"), também no texto da área,
#: que vem sem espaços: a linha de lances com o número mal lido ("2lI.exf4") ainda tem as
#: casas. E o que só lance tem: a peça (a letra de qualquer idioma, `modelo.LETRAS_DAS_PECAS`),
#: a captura ou o sinal colado na casa.
_CASA_DO_LANCE = re.compile(rf"[{LETRAS_DAS_PECAS}]?x?[a-h][1-8]|[O0]-[O0]")
_SO_DE_LANCE = re.compile(rf"[{LETRAS_DAS_PECAS}][a-h]?[1-8]?x?[a-h][1-8]|[a-h]x[a-h][1-8]"
                          r"|[a-h][1-8][+#?!]|[O0]-[O0]")


def parece_lances(texto: str) -> bool:
    """A linha de lances: o número do lance, ou duas casas de chegada com uma peça, uma
    captura ou um sinal ("de 1972 e 1980" tem as casas e não é lance)."""
    return bool(_LANCE.search(texto)) or (len(_CASA_DO_LANCE.findall(texto)) >= 2
                                         and bool(_SO_DE_LANCE.search(texto)))


#: O número da seção que abre o título ("1. Promotion and underpromotion", "72. Deep
#: resources", "18. Losing a tempo" no Aagaard): o número com ponto e logo uma palavra, não um
#: lance ("1.e4", "12.Nf3", "3.Bxe4"). Com ele o título parecia lance e virava texto.
_NUMERO_DA_SECAO = re.compile(r"^\s*\d{1,3}\s*\.\s*(?=[A-ZÀ-ÝА-ЯЁ][a-zà-ÿа-яё]{3})")


def pode_ser_titulo(texto: str) -> bool:
    """Com letra ou algarismo (as estrelas da dificuldade não) e sem lances, fora o número da
    seção que abre o título."""
    return (any(c.isalnum() for c in texto)
            and not parece_lances(_NUMERO_DA_SECAO.sub("", texto, count=1)))
