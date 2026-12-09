"""A segunda opinião do Gemma 4 na verificação de texto (F7), ao lado da camada do PDF.

O Gemma é um modelo de visão e linguagem: lê a imagem e escreve o texto. A pesquisa do
checkup (`docs/pesquisa/checkup-2026-11/estado-da-arte.md`, seção 3) mostra por que ele não
pode ser o leitor: não dá caixa nem confiança por caractere, e o erro dele é **plausível**
(lê "and" onde está impresso "am", e a frase fica boa). Por isso ele entra exatamente como a
camada de texto do PDF (`camada.py`), uma opinião com o léxico do livro de juiz:

- na palavra que o léxico já marcou, a leitura do Gemma no mesmo lugar vira a sugestão do
  campo, se o léxico a conhece;
- a palavra que o léxico aceita mas o Gemma lê outra, conhecida também, entra na verificação
  com o motivo `gemma`.

Nada é trocado sozinho, e lance nenhum é comparado: só as linhas com prosa vão ao Gemma, e
`camada.opinioes` não opina na palavra com glifo de lance.

O Gemma roda no Ollama (`ollama serve`, em http://127.0.0.1:11434), fora do programa: o
pedido é HTTP, sem dependência nova. Na máquina de 16 GB e GTX 750 de 4 GB o modelo roda
quase todo na CPU, então só pergunta quem pede (o botão da verificação), em segundo plano,
e cada recorte já lido fica em `<projeto>/gemma.json`, para não perguntar de novo.

O Gemma não sabe onde está cada palavra. As coordenadas saem do alinhamento da leitura dele
com as palavras do OCR do mesmo recorte (`alinhar`): o par que o alinhamento não garante
fica de fora, porque opinião no lugar errado é pior que nenhuma.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image

from core.box_model import BoxEntry

from abbychess import camada
from abbychess import gravacao as gv
from abbychess import texto as tx

log = logging.getLogger(__name__)

Caixa = Tuple[float, float, float, float]

#: O motivo das palavras que só o Gemma pôs na verificação.
MOTIVO = "gemma"
#: O modelo do Ollama: o E4B quantizado com treino (Q4_0, 6,1 GB), o maior que cabe na RAM.
MODELO = os.environ.get("ABBY_GEMMA_MODELO", "gemma4:e4b-it-qat")
ENDERECO = os.environ.get("ABBY_OLLAMA", "http://127.0.0.1:11434")
#: Quanto o Ollama mantém o modelo carregado depois do último pedido: pouco, porque são
#: gigabytes de RAM que o resto da máquina precisa.
MANTER = "2m"
#: Os recortes já lidos, na pasta do projeto: {chave do recorte: leitura}.
ARQUIVO = "gemma.json"
#: Linhas por recorte: uma linha solta é uma tira fina demais para o codificador de imagem.
LINHAS_POR_RECORTE = 4

PEDIDO = ("Transcribe the printed text in this image exactly as printed, line by line. "
          "Keep the original spelling, punctuation, capitals and hyphens, even if they look "
          "wrong. Do not correct, translate, explain or add anything. Output only the text.")


class GemmaIndisponivel(RuntimeError):
    """O Ollama não responde ou não tem o modelo."""


# ----------------------------------------------------------------------
# O Ollama
# ----------------------------------------------------------------------

class ClienteDoOllama:
    def __init__(self, endereco: str = ENDERECO, modelo: str = MODELO, tempo: float = 600):
        self.endereco = endereco.rstrip("/")
        self.modelo = modelo
        self.tempo = tempo

    def _pedir(self, caminho: str, dados: Optional[dict] = None, tempo: Optional[float] = None):
        corpo = None if dados is None else json.dumps(dados).encode("utf-8")
        pedido = urllib.request.Request(self.endereco + caminho, data=corpo,
                                        headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(pedido, timeout=tempo or self.tempo) as resposta:
            return json.loads(resposta.read().decode("utf-8"))

    def conferir(self) -> None:
        """Levanta `GemmaIndisponivel`, com o que fazer, se o Ollama não está de pé ou não tem
        o modelo."""
        try:
            modelos = self._pedir("/api/tags", tempo=5).get("models", [])
        except (urllib.error.URLError, OSError, ValueError) as erro:
            raise GemmaIndisponivel(
                f"O Ollama não responde em {self.endereco} ({erro}). Abra o Ollama ou rode "
                "'ollama serve'.") from erro
        nomes = {m.get("name") for m in modelos} | {m.get("model") for m in modelos}
        if self.modelo not in nomes:
            raise GemmaIndisponivel(f"O Ollama não tem o modelo {self.modelo}. Rode "
                                    f"'ollama pull {self.modelo}'.")

    def ler(self, png: bytes, caracteres: int = 400) -> str:
        """O texto que o Gemma lê na imagem PNG. `caracteres` é quanto o OCR leu ali: a
        resposta não passa de uns dois tokens por caractere. O laço de repetição (o modo de
        falha próprio dos VLMs, que o Ollama aborta) é uma leitura vazia: sem opinião."""
        dados = {"model": self.modelo, "prompt": PEDIDO, "stream": False, "think": False,
                 "images": [base64.b64encode(png).decode("ascii")], "keep_alive": MANTER,
                 "options": {"temperature": 0, "num_ctx": 4096,
                             "num_predict": 64 + caracteres}}
        try:
            return self._pedir("/api/generate", dados).get("response", "").strip()
        except urllib.error.HTTPError as erro:
            detalhe = erro.read().decode("utf-8", "replace")[:300]
            if "repeat" in detalhe:
                log.info("o Gemma entrou em laço de repetição num recorte: %s", detalhe)
                return ""
            raise GemmaIndisponivel(f"O Ollama recusou o pedido ({erro.code}): {detalhe}") from erro
        except (urllib.error.URLError, OSError) as erro:
            raise GemmaIndisponivel(f"O Ollama parou de responder ({erro}).") from erro


# ----------------------------------------------------------------------
# Os recortes
# ----------------------------------------------------------------------

@dataclass(frozen=True)
class PalavraDoOcr:
    texto: str
    caixa: Caixa


@dataclass(frozen=True)
class Recorte:
    """Linhas de prosa vizinhas da mesma coluna: a caixa delas e as palavras do OCR."""
    caixa: Caixa
    palavras: Tuple[PalavraDoOcr, ...]


def _de_prosa(texto: str) -> bool:
    return any(c.isalpha() for c in texto) and not any(c in camada._DE_LANCE for c in texto)


def _caixa_de(caixas: Sequence[Caixa]) -> Caixa:
    return (min(c[0] for c in caixas), min(c[1] for c in caixas),
            max(c[2] for c in caixas), max(c[3] for c in caixas))


Linha = List[PalavraDoOcr]


def _palavra_do_ocr(boxes: Sequence[BoxEntry], indices: Sequence[int]) -> PalavraDoOcr:
    escolhidos = [boxes[i] for i in indices]
    return PalavraDoOcr("".join(b.char for b in escolhidos),
                        _caixa_de([(b.x1, b.y1, b.x2, b.y2) for b in escolhidos]))


def _palavras_da_linha(boxes: Sequence[BoxEntry], linha, posicao: Dict[int, int]) -> Linha:
    """As palavras lidas da linha (gids por palavra), com o texto e a caixa."""
    indices = ([posicao[g] for g in gids if g in posicao] for gids in linha)
    return [_palavra_do_ocr(boxes, i) for i in indices if i]


def _linhas(boxes: Sequence[BoxEntry]) -> List[Linha]:
    """As linhas da página na ordem de leitura do Documento, com as palavras lidas."""
    pagina = tx.pagina_avulsa(list(boxes))
    posicao = {b.gid: k for k, b in enumerate(pagina.boxes)}
    saida = (_palavras_da_linha(boxes, linha, posicao)
             for linha in tx.linhas_dos_gids(pagina, com_os_nao_lidos=False))
    return [linha for linha in saida if linha]


def _caixa_da_linha(linha: Linha) -> Caixa:
    return _caixa_de([p.caixa for p in linha])


def _continua(anterior: Caixa, linha: Caixa) -> bool:
    """A linha vem logo abaixo da anterior, na mesma coluna."""
    altura = max(anterior[3] - anterior[1], linha[3] - linha[1], 1)
    sobra = min(anterior[2], linha[2]) - max(anterior[0], linha[0])
    menor = max(min(anterior[2] - anterior[0], linha[2] - linha[0]), 1)
    return 0 <= linha[1] - anterior[1] <= 2.5 * altura and sobra >= 0.5 * menor


def _cabe(grupo: List[Linha], linha: Linha, por_recorte: int) -> bool:
    """A linha entra no grupo aberto: há lugar, e ela vem logo abaixo da última dele."""
    return (bool(grupo) and len(grupo) < por_recorte
            and _continua(_caixa_da_linha(grupo[-1]), _caixa_da_linha(linha)))


def recortes(boxes: Sequence[BoxEntry], por_recorte: int = LINHAS_POR_RECORTE) -> List[Recorte]:
    """As linhas com prosa, em grupos de até `por_recorte` vizinhas da mesma coluna. A linha
    só de lances não vai, e fecha o grupo: ali o Gemma não tem o que dizer que a legalidade
    não diga melhor."""
    grupos: List[List[Linha]] = [[]]
    for linha in _linhas(boxes):
        if not any(_de_prosa(p.texto) for p in linha):
            grupos.append([])
        elif _cabe(grupos[-1], linha, por_recorte):
            grupos[-1].append(linha)
        else:
            grupos.append([linha])
    return [_recorte(g) for g in grupos if g]


def _recorte(grupo: List[Linha]) -> Recorte:
    return Recorte(_caixa_de([_caixa_da_linha(ln) for ln in grupo]),
                   tuple(p for ln in grupo for p in ln))


def png_do_recorte(imagem: np.ndarray, caixa: Caixa) -> bytes:
    """A caixa da página em PNG, com a folga de meia linha em volta."""
    x1, y1, x2, y2 = caixa
    folga = 12
    altura, largura = imagem.shape[:2]
    pedaco = imagem[max(0, int(y1) - folga):min(altura, int(y2) + folga),
                    max(0, int(x1) - folga):min(largura, int(x2) + folga)]
    saida = io.BytesIO()
    Image.fromarray(np.ascontiguousarray(pedaco)).save(saida, format="PNG")
    return saida.getvalue()


def chave(png: bytes, modelo: str = MODELO) -> str:
    return hashlib.sha1(modelo.encode("utf-8") + b"\0" + png).hexdigest()


# ----------------------------------------------------------------------
# O alinhamento
# ----------------------------------------------------------------------

#: Quantas palavras uma só pode virar (ou quantas viram uma) no alinhamento.
_JUNTAS = 3


def _comparavel(texto: str) -> str:
    return camada._limpa(texto).lower()


def _partir(caixa: Caixa, textos: Sequence[str]) -> List[Caixa]:
    """A caixa partida na horizontal, cada pedaço do tamanho do seu texto."""
    x1, y1, x2, y2 = caixa
    pesos = [max(len(t), 1) for t in textos]
    total, saida, x = sum(pesos), [], x1
    for peso in pesos:
        largura = (x2 - x1) * peso / total
        saida.append((x, y1, x + largura, y2))
        x += largura
    return saida


#: O custo de deixar uma palavra sem par (o Gemma pulou ou inventou): acima da troca de
#: uma palavra por outra qualquer (no máximo 1), abaixo de duas trocas. Assim a palavra trocada
#: fica no lugar dela, entre as vizinhas iguais, e o trecho que não fecha sai sem par.
_SOBRA = 0.6
#: Partir ou juntar palavras só vale entre grafias quase iguais ("distancebetween" e
#: "distance between"): é onde o OCR e o Gemma discordam do espaço, não da palavra.
#: Partir (uma do OCR, várias lidas) aceita o erro de letra da palavra colada: "umjogad0r" e
#: "um jogador" dão 0,89, e sem partir a sugestão era "jogador", sem o "um" (Seirawan, p. 21).
PARTIR = 0.8
#: Juntar (várias do OCR, uma lida) é mais exigente: com 0,75, a palavra curta que o Gemma
#: pulou grudava na vizinha ("depois de" → "depois", 0,86, Seirawan, p. 17).
JUNTAR = 0.9
#: Caro o bastante para que juntar "kings am" e partir "andvertical" não saia mais barato
#: que trocar "am" por "and" (0,6): a palavra curta engolida pela vizinha passa do limiar.
_PRECO_DE_PARTIR = 0.3


def _na_mesma_linha(palavras: Sequence[PalavraDoOcr]) -> bool:
    """Se as palavras do OCR se sobrepõem na vertical. Seirawan, p. 17: o "de" do fim de uma
    linha e o "17...Dc5" do começo da outra viravam uma caixa da largura da página."""
    return max(p.caixa[1] for p in palavras) < min(p.caixa[3] for p in palavras)


def _distancia(ocr: str, lida: str) -> float:
    return 1 - SequenceMatcher(None, ocr, lida, autojunk=False).ratio()


Passo = Tuple[int, int]


def _partir_ou_juntar(ocr: Sequence[PalavraDoOcr], a: Sequence[str], b: Sequence[str],
                      i: int, j: int) -> List[Tuple[float, Passo]]:
    """(custo do passo, passo) de partir a palavra `i - 1` do OCR nas `k` lidas antes de `j`,
    e de juntar as `k` do OCR antes de `i` na lida `j - 1`, para `k` de 2 a `_JUNTAS`: só
    entre grafias quase iguais, e juntar só na mesma linha."""
    saida = []
    for k in range(2, _JUNTAS + 1):
        if i >= 1 and j >= k:
            saida.append((_distancia(a[i - 1], "".join(b[j - k:j])), (1, k), PARTIR))
        if i >= k and j >= 1 and _na_mesma_linha(ocr[i - k:i]):
            saida.append((_distancia("".join(a[i - k:i]), b[j - 1]), (k, 1), JUNTAR))
    return [(d + _PRECO_DE_PARTIR, p) for d, p, limiar in saida if 1 - d >= limiar]


def _passos(ocr, a, b, i: int, j: int) -> List[Tuple[float, Passo]]:
    """Os passos que chegam à célula (i, j), com o custo de cada um."""
    saida = _partir_ou_juntar(ocr, a, b, i, j)
    if i and j:
        saida.append((_distancia(a[i - 1], b[j - 1]), (1, 1)))
    if i:
        saida.append((_SOBRA, (1, 0)))
    if j:
        saida.append((_SOBRA, (0, 1)))
    return saida


def _tabela(ocr, a, b) -> List[List[Optional[Passo]]]:
    """O melhor passo para chegar a cada célula da tabela de alinhamento."""
    n, m = len(a), len(b)
    custo = [[0.0] * (m + 1) for _ in range(n + 1)]
    passo: List[List[Optional[Passo]]] = [[None] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        for j in range(m + 1):
            if i or j:
                custo[i][j], passo[i][j] = min(
                    ((custo[i - di][j - dj] + c, (di, dj))
                     for c, (di, dj) in _passos(ocr, a, b, i, j)), key=lambda o: o[0])
    return passo


def _caminho(passo: List[List[Optional[Passo]]]) -> List[Tuple[int, int, int, int]]:
    """Os pares (i1, i2, j1, j2) do melhor alinhamento, do começo ao fim."""
    pares = []
    i, j = len(passo) - 1, len(passo[0]) - 1
    while i or j:
        di, dj = passo[i][j]
        pares.append((i - di, i, j - dj, j))
        i, j = i - di, j - dj
    return pares[::-1]


def _palavras_do_par(ocr: Sequence[PalavraDoOcr], lidas: Sequence[str],
                     i1: int, i2: int, j1: int, j2: int) -> List[camada.PalavraDaCamada]:
    """As palavras lidas do par com a caixa delas: a da palavra do OCR, partida quando ela
    virou várias, ou a das palavras juntadas. Sem par, nada."""
    if i2 - i1 == 1 and j2 > j1:
        pedacos = _partir(ocr[i1].caixa, lidas[j1:j2]) if j2 - j1 > 1 else [ocr[i1].caixa]
        return [camada.PalavraDaCamada(c, t) for c, t in zip(pedacos, lidas[j1:j2])]
    if i2 - i1 > 1 and j2 - j1 == 1:
        return [camada.PalavraDaCamada(_caixa_de([p.caixa for p in ocr[i1:i2]]), lidas[j1])]
    return []


def alinhar(ocr: Sequence[PalavraDoOcr], leitura: str) -> List[camada.PalavraDaCamada]:
    """As palavras da leitura do Gemma com a caixa da palavra do OCR que ocupam.

    Alinhamento global (Needleman-Wunsch) das duas listas de palavras, com o custo pela
    grafia: o par igual não custa, a troca custa a distância das letras, e a palavra sem par
    custa `_SOBRA`. Uma palavra pode virar até três, e três uma, só entre grafias quase iguais
    (`PARTIR`, `JUNTAR`). A troca de uma por uma vale qualquer que seja a grafia: o lugar,
    entre as vizinhas, é que a garante ("am" e "and"; "rook" e "bishop" é discordância que o
    usuário tem de ver). A palavra sem par fica de fora: não há onde pôr a opinião dela."""
    lidas = leitura.split()
    a = [_comparavel(p.texto) for p in ocr]
    b = [_comparavel(t) for t in lidas]
    return [palavra for par in _caminho(_tabela(ocr, a, b))
            for palavra in _palavras_do_par(ocr, lidas, *par)]


# ----------------------------------------------------------------------
# A página
# ----------------------------------------------------------------------

def ler_a_pagina(imagem: np.ndarray, boxes: Sequence[BoxEntry], cliente: ClienteDoOllama,
                 guardadas: Dict[str, str],
                 progresso: Optional[Callable[[int, int], None]] = None,
                 ) -> Tuple[List[camada.PalavraDaCamada], int]:
    """As palavras do Gemma na página, em pixels da imagem, e quantos recortes ele leu agora
    (os outros vieram de `guardadas`, que ganha as leituras novas)."""
    saida: List[camada.PalavraDaCamada] = []
    lidos = 0
    todos = recortes(boxes)
    for k, recorte in enumerate(todos):
        if progresso is not None:
            progresso(k, len(todos))
        png = png_do_recorte(imagem, recorte.caixa)
        ch = chave(png, cliente.modelo)
        if ch not in guardadas:
            guardadas[ch] = cliente.ler(png, sum(len(p.texto) + 1 for p in recorte.palavras))
            lidos += 1
        saida += alinhar(recorte.palavras, guardadas[ch])
    if progresso is not None:
        progresso(len(todos), len(todos))
    return saida, lidos


def carregar(pasta: Optional[Path]) -> Dict[str, str]:
    if pasta is None:
        return {}
    try:
        dados = json.loads((Path(pasta) / ARQUIVO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(k): str(v) for k, v in dados.items()} if isinstance(dados, dict) else {}


def gravar(projeto, guardadas: Dict[str, str]) -> None:
    """Grava as leituras no projeto; num projeto só de leitura, ficam só na memória."""
    if projeto is None or getattr(projeto, "somente_leitura", False):
        return
    try:
        gv.gravar_json(Path(projeto.pasta) / ARQUIVO, guardadas)
    except OSError:
        log.exception("as leituras do Gemma não foram gravadas")
