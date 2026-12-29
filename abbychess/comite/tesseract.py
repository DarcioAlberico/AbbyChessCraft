"""KL-2 (SPEC-ocr-comite): o Tesseract como segundo leitor de linha (L2).

Pelo mesmo desenho da CRNN (KG-3, passo 1): ele pontua as combinações de um token disputado.
A pontuação vem da saída dele por caractere, com as alternativas. Com `lstm_choice_mode=2`, o
hOCR traz, em cada caractere que ele escreveu, as classes que o LSTM considerou e a confiança de
cada uma (0 a 100). O espaço entre as palavras também vem como um caractere.

- `localizar`: `ABBY_TESSERACT`, depois o `PATH`, depois os dois `Program Files` (a ordem da L-2);
- `ler_linha`: um `subprocess` por linha (`--psm 7`, a imagem pelo `stdin`, `OMP_THREAD_LIMIT=1`),
  com prazo; devolve uma `Leitura`, ou None se o motor falha ou passa do prazo;
- `Leitura.pontuar`: alinha o texto da página ao que ele leu, acha o trecho do token e dá a cada
  combinação o melhor alinhamento dela com as posições do trecho. Um caractere vale o log da
  confiança da alternativa igual a ele, com piso em `PISO`. Pular uma posição ou um caractere
  custa log(`PISO`). O marcador do glifo de xadrez (`marcador.MARCADOR`, §8.1) vale 0 em
  qualquer posição: o Tesseract não o aprendeu, e o glifo embaixo dele não está em disputa;
- `SegundoLeitor`: localiza uma vez por sessão; sem o motor, avisa uma vez e o comitê segue com
  os votantes de glifo e a CRNN (CA-KL2.1).
"""

from __future__ import annotations

import difflib
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence

import numpy as np

from abbychess.comite.marcador import MARCADOR

PISO = 1e-3
PRAZO_S = 30.0
CONFIGURACAO = ("--psm", "7", "-c", "lstm_choice_mode=2", "hocr")
TITULO_DO_AVISO = "Leitor de linha"
TEXTO_DO_AVISO = ("O Tesseract não foi achado (ABBY_TESSERACT, PATH ou Program Files). O comitê segue "
                  "com os votantes de glifo e a CRNN de linha, sem o segundo leitor.")

Posicao = Dict[str, float]


def localizar(ambiente: Optional[Mapping[str, str]] = None) -> Optional[Path]:
    """O executável, na ordem da L-2, ou None."""
    ambiente = os.environ if ambiente is None else ambiente
    candidatos = [ambiente.get("ABBY_TESSERACT"), shutil.which("tesseract", path=ambiente.get("PATH"))]
    for chave, padrao in (("ProgramFiles", r"C:\Program Files"), ("ProgramFiles(x86)", r"C:\Program Files (x86)")):
        candidatos.append(str(Path(ambiente.get(chave, padrao)) / "Tesseract-OCR" / "tesseract.exe"))
    return next((Path(c) for c in candidatos if c and Path(c).is_file()), None)


class _Hocr(HTMLParser):
    """As posições do hOCR: em cada `lstm_choices`, as alternativas e a confiança (0 a 1)."""

    def __init__(self):
        super().__init__()
        self.palavras: List[List[Posicao]] = []
        self._confianca: Optional[float] = None
        self._texto = ""

    def handle_starttag(self, tag, atributos):
        atributos = dict(atributos)
        identificador = atributos.get("id") or ""
        if "ocrx_word" in (atributos.get("class") or ""):
            self.palavras.append([])
        elif identificador.startswith("lstm_choices") and self.palavras:
            self.palavras[-1].append({})
        elif identificador.startswith("choice_"):
            titulo = atributos.get("title") or ""
            self._confianca = float(titulo.split("x_confs")[-1]) / 100.0 if "x_confs" in titulo else 0.0
            self._texto = ""

    def handle_data(self, dados):
        if self._confianca is not None:
            self._texto += dados

    def handle_endtag(self, tag):
        if self._confianca is None or not self.palavras or not self.palavras[-1]:
            return
        posicao = self.palavras[-1][-1]
        if self._texto:
            posicao[self._texto] = max(posicao.get(self._texto, 0.0), self._confianca)
        self._confianca = None


def _emendar(saida: List[Posicao], palavra: List[Posicao]) -> None:
    """Põe a palavra na linha: um espaço antes dela se o hOCR não trouxe o dela, e nenhum no começo."""
    comeca_no_espaco = _melhor(palavra[0]) == " "
    if not saida and comeca_no_espaco:
        palavra = palavra[1:]
    elif saida and not comeca_no_espaco:
        saida.append({" ": 1.0})
    saida.extend(palavra)


def posicoes_do_hocr(hocr: str) -> List[Posicao]:
    """As posições da linha, com um espaço entre as palavras quando o hOCR não traz o dele."""
    leitor = _Hocr()
    leitor.feed(hocr)
    saida: List[Posicao] = []
    for palavra in leitor.palavras:
        palavra = [p for p in palavra if p]
        if palavra:
            _emendar(saida, palavra)
    return saida


def _melhor(posicao: Posicao) -> str:
    return max(posicao.items(), key=lambda par: par[1])[0]


def _mapa(origem: str, destino: str) -> List[int]:
    """Para cada índice de `origem` (0..len), o índice correspondente em `destino`."""
    mapa = [0] * (len(origem) + 1)
    blocos = difflib.SequenceMatcher(None, origem, destino, autojunk=False).get_opcodes()
    for _op, i1, i2, j1, j2 in blocos:
        for i in range(i1, i2 + 1):
            mapa[i] = j1 + (round((i - i1) * (j2 - j1) / (i2 - i1)) if i2 > i1 else 0)
    return mapa


def _alinhar(matriz: np.ndarray, pulo: float) -> np.ndarray:
    """O melhor alinhamento de cada combinação com as posições: `matriz` (B, L, J) é o log da
    confiança do caractere i da combinação na posição j. Devolve (B,)."""
    lote, tamanho, posicoes = matriz.shape
    passos = np.arange(posicoes + 1) * pulo
    anterior = np.broadcast_to(passos, (lote, posicoes + 1)).copy()   # nenhum caractere ainda
    for i in range(tamanho):
        candidato = anterior + pulo                                    # o caractere i sem posição
        candidato[:, 1:] = np.maximum(candidato[:, 1:], anterior[:, :-1] + matriz[:, i])
        anterior = np.maximum.accumulate(candidato - passos, axis=1) + passos  # pular posições
    return anterior[:, -1]


@dataclass
class Leitura:
    """O que o Tesseract leu numa linha: as posições e o texto pela melhor de cada uma."""

    posicoes: List[Posicao]
    texto: str = field(init=False)

    def __post_init__(self):
        self.texto = "".join(_melhor(p) for p in self.posicoes)

    def trecho(self, texto_da_pagina: str, inicio: int, fim: int) -> range:
        mapa = _mapa(texto_da_pagina, self.texto)
        return range(mapa[inicio], max(mapa[fim], mapa[inicio]))

    def pontuar(self, texto_da_pagina: str, inicio: int, fim: int, textos: Sequence[str]) -> np.ndarray:
        """Para cada texto, o melhor alinhamento dele com o trecho que o Tesseract leu no lugar do
        token `texto_da_pagina[inicio:fim]`, em log. Vazio: -inf."""
        trecho = [self.posicoes[j] for j in self.trecho(texto_da_pagina, inicio, fim)]
        pulo = float(np.log(PISO))
        escores = np.full(len(textos), -np.inf)
        grupos: Dict[int, List[int]] = {}
        for i, t in enumerate(textos):
            if t:
                grupos.setdefault(len(t), []).append(i)
        for tamanho, membros in grupos.items():
            matriz = np.empty((len(membros), tamanho, len(trecho)))
            for b, i in enumerate(membros):
                for k, c in enumerate(textos[i]):
                    matriz[b, k] = 0.0 if c == MARCADOR else [np.log(max(p.get(c, 0.0), PISO)) for p in trecho]
            escores[membros] = _alinhar(matriz, pulo)
        return escores


def ler_linha(executavel: Path, png: bytes, idioma: str = "eng", prazo: float = PRAZO_S) -> Optional[Leitura]:
    """Lê uma linha (PNG em memória). None se o motor falha, passa do prazo ou não lê nada."""
    ambiente = {**os.environ, "OMP_THREAD_LIMIT": "1"}
    opcoes = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    try:
        saida = subprocess.run([str(executavel), "stdin", "stdout", "-l", idioma, *CONFIGURACAO], input=png,
                               capture_output=True, timeout=prazo, env=ambiente, check=False, **opcoes)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if saida.returncode != 0:
        return None
    posicoes = posicoes_do_hocr(saida.stdout.decode("utf-8", errors="replace"))
    return Leitura(posicoes) if posicoes else None


class SegundoLeitor:
    """O Tesseract da sessão: localizado uma vez. Sem ele, `avisar(titulo, texto)` uma vez só, e
    `ler` devolve None (o comitê segue sem o L2)."""

    def __init__(self, avisar: Callable[[str, str], None], ambiente: Optional[Mapping[str, str]] = None,
                 idioma: str = "eng"):
        self._avisar = avisar
        self._ambiente = ambiente
        self.idioma = idioma
        self._executavel: Optional[Path] = None
        self._procurado = False
        self._avisado = False

    @property
    def executavel(self) -> Optional[Path]:
        if not self._procurado:
            self._executavel = localizar(self._ambiente)
            self._procurado = True
        return self._executavel

    def ler(self, png: bytes) -> Optional[Leitura]:
        if self.executavel is None:
            if not self._avisado:
                self._avisado = True
                self._avisar(TITULO_DO_AVISO, TEXTO_DO_AVISO)
            return None
        return ler_linha(self.executavel, png, self.idioma)
