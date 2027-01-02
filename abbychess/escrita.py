"""O que muda com o alfabeto do livro no encaixe da leitura da linha (`italico_pela_linha`): que
palavras a linha lê, que caracteres ela pode pôr, as larguras das letras e as letras gêmeas, as
de desenho igual nos dois alfabetos (o `с` russo e o `c` da casa c5). R2 do
`plans/plano-russo.md`."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Dict, Tuple


def _do_latino(char: str) -> bool:
    return ord(char) < 0x250 or 0x2010 <= ord(char) <= 0x203A


def _do_russo(char: str) -> bool:
    return _do_latino(char) or 0x400 <= ord(char) < 0x460 or char == "№"


@dataclass(frozen=True)
class Escrita:
    #: A linha lê toda a prosa, e não só a itálica: a rede de glifos não conhece o alfabeto.
    toda_a_prosa: bool = False
    #: O caractere que pode estar no livro; o resto do alfabeto do modelo é engano da leitura.
    do_livro: Callable[[str], bool] = _do_latino
    #: A palavra com as letras gêmeas num alfabeto só, do mesmo tamanho da lida.
    acertar: Callable[[str], str] = str
    #: As larguras das letras que não são as do itálico latino, em larguras medianas da linha.
    larguras: Dict[str, float] = field(default_factory=dict)
    #: A página imprime as letras das peças, e não as figurinas (`lances_com_letra`).
    letras_nos_lances: bool = False


_CIRILICAS, _LATINAS = "аеокрсухзАВЕКМНОРСТХ", "aeokpcyxzABEKMHOPCTX"
_PARA_CIRILICO = str.maketrans(_LATINAS + "ëË", _CIRILICAS + "ёЁ")
_PARA_LATINO = str.maketrans(_CIRILICAS, _LATINAS)


#: O russo em letras latinas, como no nome de uma pasta ("Каспаров" vira "Kasparov").
_TRANSLITERADAS = str.maketrans({
    **dict(zip("абвгдеёзийклмнопрстуфыэ", "abvgdeeziiklmnoprstufye")), "ж": "zh", "х": "kh",
    "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ь": "", "ю": "yu", "я": "ya"})


def transliterar(texto: str) -> str:
    """O texto em minúsculas com as letras russas trocadas pelas latinas que soam igual."""
    return texto.lower().translate(_TRANSLITERADAS)


#: As latinas que o modelo às vezes põe no meio da palavra russa.
_PERDIDAS = str.maketrans("dlmnrtu", "длмпгти")
#: Os trechos só de letras ou algarismos: "55-летний" tem dois.
_TRECHO = re.compile(r"\w+")
#: A coluna entre aspas: o peão "b".
_COLUNA = re.compile(r'"([a-hасеь])"')


#: O roque, com a letra no lugar do zero, e o número do lance antes dele.
_ROQUE = re.compile(r"[(\[]*(?:\d+\.+)?[oOоО0](?:-[oOоО0]){1,2}[+#!?.,;:)\]]*")
#: A captura só com as colunas depois do número do lance ("74.ba").
_CURTA = re.compile(r"(?<=\d\.)[a-hасеьбдгф]{2}(?![^\W_])")
_NA_CAPTURA = str.maketrans("ьбдгф", "bbdgf")
#: O "б", o "з" e o "о" lidos como algarismo no começo da palavra ("6о-").
_LETRA_COMO_ALGARISMO = re.compile(r"[630][а-яёaeokpcyxz]+")
_ALGARISMO_E_LETRA = str.maketrans("630" + _LATINAS, "бзо" + _CIRILICAS)
#: O mesmo no meio ou no fim do pedaço de palavra que a linha partiu ("гро3-", "30й" de
#: "угрозой"), com duas letras ou mais, e que não é lance nem casa ("Кс3", "сb6").
_PEDACO_COM_ALGARISMO = re.compile(r"30й|(?=(?:\w*[^\W\d_]){2})[а-яёА-ЯЁaeokpcyxzABEKMHOPCTX630]+")
_TEM_CASA = re.compile(r"[a-h][1-8]")


def sem_gemeas_trocadas(palavra: str) -> str:
    """A palavra russa só com letras russas, e a latina só com latinas: decide a letra que não
    tem gêmea. Com algarismo no mesmo trecho é casa ou lance ("с5"), e as colunas são latinas,
    como a letra sozinha entre aspas. A que só tem gêmeas ("а", "со", "Она") é russa: o livro é."""
    if _ROQUE.fullmatch(palavra):
        return re.sub("[oOоО]", "0", palavra)
    palavra = _CURTA.sub(lambda m: m[0].translate(_PARA_LATINO).translate(_NA_CAPTURA), palavra)
    palavra = _TRECHO.sub(lambda m: _num_alfabeto(m[0]), palavra)
    return _COLUNA.sub(lambda m: m[0].translate(_PARA_LATINO).replace("ь", "b"), palavra)


def _num_alfabeto(trecho: str) -> str:
    if _LETRA_COMO_ALGARISMO.fullmatch(trecho) or _e_pedaco_de_palavra(trecho):
        return trecho.translate(_ALGARISMO_E_LETRA)
    if any(c.isdigit() for c in trecho):
        return trecho.translate(_PARA_LATINO)
    russas, latinas = _votos(trecho)
    if latinas > russas:
        return trecho.translate(_PARA_LATINO)
    return trecho.translate(_PARA_CIRILICO).translate(_PERDIDAS if russas else {})


def _votos(trecho: str) -> Tuple[int, int]:
    """Quantas letras só russas e quantas só latinas: as que não têm gêmea."""
    sem_gemea = [c for c in trecho if c.isalpha() and c not in _CIRILICAS + _LATINAS]
    return sum(map(e_russa, sem_gemea)), sum(map(str.isascii, sem_gemea))


def _e_pedaco_de_palavra(trecho: str) -> bool:
    return (any(c in "630" for c in trecho) and bool(_PEDACO_COM_ALGARISMO.fullmatch(trecho))
            and not _TEM_CASA.search(para_latino(trecho)))


def para_latino(texto: str) -> str:
    """As letras com gêmea no desenho latino; as outras como vieram."""
    return texto.translate(_PARA_LATINO)


def e_russa(char: str) -> bool:
    return "а" <= char.lower() <= "ё"


#: A letra encostada no algarismo: a casa, o lance e o código de abertura são da rede.
_LETRA_E_ALGARISMO = re.compile(r"[^\W\d_]\d|\d[^\W\d_]")


#: A casa presa a uma palavra ("g2-пешка", "b8-ладья").
_CASA_E_PALAVRA = re.compile(r"(?<!\w)[a-h][1-8]-(?=[а-яё]{3})")


def sem_a_casa(texto: str) -> str:
    """O texto sem a casa presa a uma palavra, que não faz dele um lance."""
    return _CASA_E_PALAVRA.sub("", texto)


def prosa_ou_numero(texto: str) -> bool:
    return not _LETRA_E_ALGARISMO.search(texto)


def palavra_russa(texto: str, minimo: int = 3) -> bool:
    """O que a linha leu é palavra com certeza, mesmo onde a rede viu uma figurina (o "ф")."""
    return sum(map(e_russa, texto)) >= minimo and not any(c.isdigit() for c in texto)


#: Medidas em 5.100 letras retas de quatro páginas de ajuste; as que faltam têm a largura comum.
_LARGURAS_DO_RUSSO = {
    "е": 0.89, "с": 0.89, "з": 0.83, "г": 0.79, "в": 0.95, "а": 0.95, "т": 0.97, "м": 1.26,
    "ы": 1.45, "ж": 1.52, "ф": 1.5, "ш": 1.58, "щ": 1.6, "ю": 1.5, "М": 1.83, "Ш": 2.0,
    "Щ": 2.0, "Ж": 2.0, "Ю": 2.0, "Ф": 1.7, "Ы": 1.9, "Р": 1.16, "Б": 1.21,
    "0": 1.0, "1": 0.56, "2": 0.97, "3": 0.91, "4": 1.06, "5": 0.94, "6": 1.0, "7": 0.96,
    "8": 0.94, "9": 1.0, "-": 0.67, "—": 1.44, "(": 0.58, ")": 0.58, "«": 0.81, "»": 0.81}

LATINA = Escrita()
_POR_IDIOMA = {"ru": Escrita(True, _do_russo, sem_gemeas_trocadas, _LARGURAS_DO_RUSSO)}


def do_idioma(idioma: str) -> Escrita:
    return _POR_IDIOMA.get(idioma, LATINA)
