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
pedido é HTTP, sem dependência nova. Na máquina de 32 GB e RTX 5060 de 8 GB o modelo
divide a GPU com o LM Studio e o treino do comitê, então só pergunta quem pede (o botão da
verificação), em segundo plano, e cada recorte já lido fica em `<projeto>/gemma.json`, para
não perguntar de novo.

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
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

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
#: O modelo do Ollama: o E2B quantizado com treino (Q4_0, 4,3 GB). Nas p. 22 a 27 do Seirawan
#: ele acerta o mesmo que o E4B (128 opiniões certas cada, 11 erradas contra 10), em menos da
#: metade do tempo e com ~3 GB de RAM, contra os ~9 GB livres que o E4B pede (decisão do
#: usuário, 10/12/2026). O E4B fica a um `ABBY_GEMMA_MODELO=gemma4:e4b-it-qat` de distância.
MODELO = os.environ.get("ABBY_GEMMA_MODELO", "gemma4:e2b-it-qat")
ENDERECO = os.environ.get("ABBY_OLLAMA", "http://127.0.0.1:11434")
#: Quanto o Ollama mantém o modelo carregado depois do último pedido: pouco, porque são
#: gigabytes de RAM que o resto da máquina precisa.
MANTER_S = 120
MANTER = f"{MANTER_S}s"
#: Quanto antes do fim de `MANTER_S` a janela conta o modelo como já fora: o relógio dela
#: começa no fim da pergunta, um pouco depois do último pedido, que é o do Ollama.
MARGEM_DO_MANTER_S = 10
#: Os recortes já lidos, na pasta do projeto: {chave do recorte: leitura}.
ARQUIVO = "gemma.json"
#: Linhas por recorte: uma linha solta é uma tira fina demais para o codificador de imagem.
LINHAS_POR_RECORTE = 4

PEDIDO = ("Transcribe the printed text in this image exactly as printed, line by line. "
          "Keep the original spelling, punctuation, capitals and hyphens, even if they look "
          "wrong. Do not correct, translate, explain or add anything. Output only the text.")
#: A versão do pedido entra na chave do recorte (G1-f1): mudar o pedido não reaproveita a
#: leitura do outro. A "v1" é o pedido de antes da versão, com a chave de antes: as leituras
#: dela ficam no `gemma.json` (CA-G7.1). Desde o G-7 o programa pergunta com o v2 da língua
#: do projeto (`versao_do_projeto`); a "v1" fica de padrão só das funções que não recebem o
#: projeto, como as dos testes.
VERSAO_DO_PEDIDO = "v1"
PEDIDOS = {"v1": PEDIDO}

#: O pedido v2 (G-7) diz a língua do livro e, se o projeto pede, a grafia de antes do Acordo
#: de 1990: o v1 não diz nada, e o E2B moderniza ("idéia" → "ideia") e tira acento. As
#: instruções seguem em inglês, a língua em que o modelo as segue melhor; só o nome da
#: língua muda. A versão leva a língua e a grafia ("v2-pt-antiga"), porque cada combinação é
#: outro pedido e outra chave.
LINGUAS = {"pt": "Brazilian Portuguese", "en": "English", "es": "Spanish", "de": "German",
           "fr": "French", "it": "Italian", "nl": "Dutch", "ru": "Russian"}
_GRAFIA_ANTIGA = ("The book uses the spelling from before the 1990 Portuguese Orthographic "
                  "Agreement: keep every accent, diaeresis and hyphen exactly as printed (for "
                  "example idéia, tranqüilo, vôo), even if it looks old-fashioned. ")


def versao_v2(idioma: str, ortografia_antiga: bool = False) -> str:
    """A versão do pedido v2 para a língua do projeto: "v2-pt", "v2-pt-antiga", "v2-en"."""
    return f"v2-{idioma}" + ("-antiga" if ortografia_antiga else "")


def versao_do_projeto(dados) -> str:
    """A versão do pedido do projeto (decisão do usuário, 10/12/2026, G-7): o v2 da língua
    dele, com a grafia de antes do Acordo se ele a pede. Nas 32 páginas do Seirawan, o
    "v2-pt-antiga" deu 641 certas e 34 erradas, contra 620 e 41 do v1, no mesmo tempo."""
    if dados is None:
        return versao_v2("pt")
    return versao_v2(getattr(dados, "idioma", "pt") or "pt",
                     bool(getattr(dados, "ortografia_antiga", False)))


def texto_do_pedido(versao: str) -> str:
    """O texto do pedido de uma versão: o v1 de sempre, ou o v2 da língua e da grafia dela."""
    if versao in PEDIDOS:
        return PEDIDOS[versao]
    partes = versao.split("-")
    if partes[0] != "v2" or len(partes) < 2:
        raise ValueError(f"versão de pedido desconhecida: {versao!r}")
    lingua = LINGUAS.get(partes[1], partes[1])
    antiga = _GRAFIA_ANTIGA if "antiga" in partes[2:] else ""
    return (f"Transcribe the printed {lingua} text in this image exactly as printed, line by "
            f"line. {antiga}Keep the original spelling, accents, punctuation, capitals and "
            "hyphens, even if they look wrong or old-fashioned. Do not modernize, correct, "
            "translate, explain or add anything. Output only the text.")

#: O pico de RAM do Ollama com cada modelo, em MB (G1-f3): o maior medido, não a média.
#: A queda da RAM livre com o modelo carregado, que é mais que a memória do processo do
#: Ollama (2,9 GB). O E2B foi medido na CA-G1.7 (10/12/2026): 10 páginas do Seirawan num
#: processo só, com a vez da carga e o descarregar no fim de cada página, e a queda maior foi
#: 4.001 MB, já na 1.ª página. O valor é arredondado para cima. O E4B não foi medido de novo:
#: no estudo de 09/12, com o F5 junto, a RAM livre foi de 9,0 GB a 1,0 GB.
PICO_DO_GEMMA = {"gemma4:e2b-it-qat": 4100, "gemma4:e4b-it-qat": 8000}
#: O modelo que a tabela não tem: o do E4B, o maior.
PICO_PADRAO = 8000
#: A folga além do pico que precisa estar livre antes do primeiro pedido (CA-L2.5).
FOLGA_MB = 1024
#: O vigia: com a RAM livre abaixo disto durante a leitura, para depois do recorte (G1-f4).
RAM_MINIMA_MB = 800
#: A guarda de altura (G1-f6): o recorte mais alto que isto, em alturas medianas de linha
#: por linha dele, não vai ao Gemma. Por linha, e não do recorte: o de 4 linhas tem até
#: 6,7 alturas. Nas 32 páginas da régua o maior foi 3,0 (um título de 158 px numa linha,
#: p. 41); a p. 157 antes de `_faixas` tinha 1359 px numa linha de ~52, 26.
ALTURA_POR_LINHA = 6.0


def pico(modelo: str = MODELO) -> int:
    return PICO_DO_GEMMA.get(modelo, PICO_PADRAO)


def ram_livre_mb() -> float:
    import psutil

    return psutil.virtual_memory().available / 2 ** 20


class GemmaIndisponivel(RuntimeError):
    """O Ollama não responde ou não tem o modelo."""


# ----------------------------------------------------------------------
# O Ollama
# ----------------------------------------------------------------------

class ClienteDoOllama:
    def __init__(self, endereco: str = ENDERECO, modelo: str = MODELO, tempo: float = 600,
                 versao: str = VERSAO_DO_PEDIDO):
        self.endereco = endereco.rstrip("/")
        self.modelo = modelo
        self.tempo = tempo
        self.versao = versao

    def _pedir(self, caminho: str, dados: Optional[dict] = None, tempo: Optional[float] = None):
        corpo = None if dados is None else json.dumps(dados).encode("utf-8")
        pedido = urllib.request.Request(self.endereco + caminho, data=corpo,
                                        headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(pedido, timeout=tempo or self.tempo) as resposta:
            return json.loads(resposta.read().decode("utf-8"))

    def conferir(self) -> Optional[str]:
        """Levanta `GemmaIndisponivel`, com o que fazer, se o Ollama não está de pé ou não tem
        o modelo; senão, devolve o *digest* do modelo (G1-f8), se o Ollama o diz."""
        try:
            modelos = self._pedir("/api/tags", tempo=5).get("models", [])
        except (urllib.error.URLError, OSError, ValueError) as erro:
            raise GemmaIndisponivel(
                f"O Ollama não responde em {self.endereco} ({erro}). Abra o Ollama ou rode "
                "'ollama serve'.") from erro
        do_modelo = [m for m in modelos if self.modelo in (m.get("name"), m.get("model"))]
        if not do_modelo:
            raise GemmaIndisponivel(f"O Ollama não tem o modelo {self.modelo}. Rode "
                                    f"'ollama pull {self.modelo}'.")
        return do_modelo[0].get("digest") or None

    def descarregar(self) -> None:
        """Tira o modelo da memória agora (`keep_alive: 0`): ao fim da página, no ✕ e no
        vigia. A falha só vai ao log: o Ollama descarrega sozinho em `MANTER`."""
        try:
            self._pedir("/api/generate", {"model": self.modelo, "keep_alive": 0}, tempo=30)
        except (urllib.error.URLError, OSError, ValueError) as erro:
            log.warning("o Gemma não foi descarregado: %s", erro)

    def ler(self, png: bytes, caracteres: int = 400) -> str:
        """O texto que o Gemma lê na imagem PNG. `caracteres` é quanto o OCR leu ali: a
        resposta não passa de uns dois tokens por caractere. O laço de repetição (o modo de
        falha próprio dos VLMs, que o Ollama aborta) é uma leitura vazia: sem opinião."""
        dados = {"model": self.modelo, "prompt": texto_do_pedido(self.versao), "stream": False,
                 "think": False,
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
    #: Os índices dos boxes dela na página (a assinatura do recorte, G-2); fora da igualdade.
    indices: Tuple[int, ...] = field(default=(), compare=False)


@dataclass(frozen=True)
class Recorte:
    """Linhas de prosa vizinhas da mesma coluna: a caixa delas e as palavras do OCR."""
    caixa: Caixa
    palavras: Tuple[PalavraDoOcr, ...]
    #: Quantas linhas (faixas) ele junta.
    linhas: int = 1


def _de_prosa(texto: str) -> bool:
    return any(c.isalpha() for c in texto) and not any(c in camada._DE_LANCE for c in texto)


def _caixa_de(caixas: Sequence[Caixa]) -> Caixa:
    return (min(c[0] for c in caixas), min(c[1] for c in caixas),
            max(c[2] for c in caixas), max(c[3] for c in caixas))


Linha = List[PalavraDoOcr]


def _palavra_do_ocr(boxes: Sequence[BoxEntry], indices: Sequence[int]) -> PalavraDoOcr:
    escolhidos = [boxes[i] for i in indices]
    return PalavraDoOcr("".join(b.char for b in escolhidos),
                        _caixa_de([(b.x1, b.y1, b.x2, b.y2) for b in escolhidos]),
                        tuple(indices))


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


def _faixas(linha: Linha) -> List[Linha]:
    """A linha partida onde a palavra não se sobrepõe à anterior na vertical. Seirawan,
    p. 157: o Documento pôs o "vitorioso." do pé de um parágrafo na linha do cabeçalho da
    página, o recorte teve 1359 px de altura, e ler a imagem esgotou a RAM."""
    faixas = [[linha[0]]]
    for palavra in linha[1:]:
        if _na_mesma_linha([faixas[-1][-1], palavra]):
            faixas[-1].append(palavra)
        else:
            faixas.append([palavra])
    return faixas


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


def recortes(boxes: Sequence[BoxEntry], por_recorte: int = LINHAS_POR_RECORTE,
             altos: Optional[List[Recorte]] = None, *, selecao: Optional[Set[int]] = None,
             gids: Sequence[int] = ()) -> List[Recorte]:
    """As linhas com prosa, em grupos de até `por_recorte` vizinhas da mesma coluna. A linha
    só de lances não vai, e fecha o grupo: ali o Gemma não tem o que dizer que a legalidade
    não diga melhor. O recorte alto demais para as linhas dele (`ALTURA_POR_LINHA`) também
    não vai: entra em `altos`, para o aviso dizer qual (G1-f6).

    Com `selecao` (gids, com `gids` os dos boxes), só os recortes que tocam um glifo dela
    (G-6): os mesmos da página inteira, para a chave de cada um no `gemma.json` ser a mesma."""
    faixas = [faixa for linha in _linhas(boxes) for faixa in _faixas(linha)]
    todos = [_recorte(g) for g in _grupos(faixas, por_recorte) if g]
    if selecao is None:
        return _sem_os_altos(todos, faixas, altos)
    return _da_selecao(todos, faixas, altos, {i for i, g in enumerate(gids) if g in selecao})


def _grupos(faixas: List[Linha], por_recorte: int) -> List[List[Linha]]:
    """As faixas em grupos de vizinhas com prosa; a faixa só de lances fecha o grupo."""
    grupos: List[List[Linha]] = [[]]
    for linha in faixas:
        if not any(_de_prosa(p.texto) for p in linha):
            grupos.append([])
        elif _cabe(grupos[-1], linha, por_recorte):
            grupos[-1].append(linha)
        else:
            grupos.append([linha])
    return grupos


def _da_selecao(todos: List[Recorte], faixas: List[Linha], altos: Optional[List[Recorte]],
                indices: Set[int]) -> List[Recorte]:
    """Os recortes (e os altos) que tocam um glifo de `indices` (G-6). A guarda de altura
    olha a página inteira: a mediana é a mesma que sem a seleção."""
    fora: List[Recorte] = []
    saida = [r for r in _sem_os_altos(todos, faixas, fora) if _toca(r, indices)]
    if altos is not None:
        altos += [r for r in fora if _toca(r, indices)]
    return saida


def _toca(recorte: Recorte, indices: Set[int]) -> bool:
    return any(i in indices for p in recorte.palavras for i in p.indices)


def _sem_os_altos(todos: List[Recorte], faixas: List[Linha],
                  altos: Optional[List[Recorte]]) -> List[Recorte]:
    """A guarda de altura (G1-f6): fora o recorte mais alto que `ALTURA_POR_LINHA` alturas
    medianas de linha por linha dele, que vai para `altos`."""
    if not todos:
        return todos
    mediana = max(float(np.median([c[3] - c[1] for c in map(_caixa_da_linha, faixas)])), 1.0)
    saida = []
    for recorte in todos:
        altura = recorte.caixa[3] - recorte.caixa[1]
        if altura <= ALTURA_POR_LINHA * recorte.linhas * mediana:
            saida.append(recorte)
            continue
        log.info("recorte alto demais para o Gemma: %s (%.0f px em %d linha(s); a mediana é "
                 "%.0f px)", recorte.caixa, altura, recorte.linhas, mediana)
        if altos is not None:
            altos.append(recorte)
    return saida


def _recorte(grupo: List[Linha]) -> Recorte:
    return Recorte(_caixa_de([_caixa_da_linha(ln) for ln in grupo]),
                   tuple(p for ln in grupo for p in ln), len(grupo))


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


def chave(png: bytes, modelo: str = MODELO, versao: str = VERSAO_DO_PEDIDO) -> str:
    """A chave do recorte em `gemma.json`: o modelo, a versão do pedido e a imagem. A da
    "v1" não leva a versão, e fica igual à de antes dela (CA-G1.1)."""
    pedido = b"" if versao == "v1" else versao.encode("utf-8") + b"\0"
    return hashlib.sha1(modelo.encode("utf-8") + b"\0" + pedido + png).hexdigest()


# ----------------------------------------------------------------------
# O alinhamento
# ----------------------------------------------------------------------

#: Quantas palavras do OCR viram uma no alinhamento.
_JUNTAS = 3
#: Quantas palavras lidas uma do OCR pode virar: o OCR cola mais que o Gemma parte
#: ("apartidaparanã0ver27...Re7" é "a partida para não ver 27...Re7", Seirawan, p. 159; com
#: 3, o "a" ia para "abandonam", e a caixa partida o punha em cima do "m").
_PARTIDAS = 8


#: As trocas do OCR que o alinhamento não conta: com o "0" de "impede 0 ataque" diferente do
#: "o" lido, sair mais barato juntar "impede0" a "impede" e partir "oataque" em "o ataque", e
#: a opinião "o" ia para o primeiro "a" de "ataque" (Seirawan, p. 24).
_DOBRAS = str.maketrans({"0": "o", "1": "l"})
#: O hífen do fim da linha, e o que o OCR lê no lugar dele ("bran:" de "bran-", p. 25).
_HIFENS = "-‐–—~¬:"


def _comparavel(texto: str) -> str:
    return camada._limpa(texto).lower().translate(_DOBRAS)


def _sem_hifen(texto: str) -> str:
    return texto.rstrip(_HIFENS)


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
#: A palavra partida no fim da linha ("bran-" e "cas") o Gemma lê inteira ("brancas") ou
#: partida em outro lugar ("mobiliz-" e "ado" para "mobili-" e "zado"). Ali a quebra da linha
#: explica a diferença: o preço é menor que o de duas trocas quase iguais.
_PRECO_DA_QUEBRA = 0.1
#: E a grafia pode estar mais longe que no juntar da mesma linha: "estraté—" e "a" (o "gia"
#: mal lido) com "estratégia" dão 0,89 (Seirawan, p. 27).
QUEBRA = 0.85
#: A quebra sem o hífen (o OCR não o leu: "joga" / "dora" com "jogadora", Seirawan, p. 33)
#: custa mais que a com ele: só o Gemma juntando as duas numa palavra a sustenta (G-4).
_PRECO_DA_QUEBRA_SEM_HIFEN = 0.3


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
    para `k` de 2 a `_PARTIDAS`, e de juntar as `k` do OCR antes de `i` na lida `j - 1`, para
    `k` de 2 a `_JUNTAS`: só entre grafias quase iguais, e juntar só na mesma linha."""
    saida = _partidas(a[i - 1], b, j) if i >= 1 else []
    for k in range(2, _JUNTAS + 1):
        if i >= k and j >= 1 and _na_mesma_linha(ocr[i - k:i]):
            saida.append((_distancia("".join(a[i - k:i]), b[j - 1]), (k, 1),
                          _limiar_de_juntar(a[i - k:i], b[j - 1])))
    saida = [(d + _PRECO_DE_PARTIR, p) for d, p, limiar in saida if 1 - d >= limiar]
    return saida + _quebras(ocr, a, b, i, j)


def _partidas(do_ocr: str, b: Sequence[str], j: int) -> List[Tuple[float, Passo, float]]:
    """(distância, passo, limiar) de partir a palavra do OCR nas `k` lidas antes de `j`, só
    onde o tamanho deixa a semelhança chegar a `PARTIR` (ela não passa de 2·menor/soma): com
    oito, a conta de todas dobrava o tempo do alinhamento."""
    saida = []
    for k in range(2, min(_PARTIDAS, j) + 1):
        lida = "".join(b[j - k:j])
        if 2 * min(len(lida), len(do_ocr)) >= PARTIR * (len(lida) + len(do_ocr)):
            saida.append((_distancia(do_ocr, lida), (1, k), PARTIR))
        elif len(lida) > len(do_ocr):
            break
    return saida


def _limiar_de_juntar(do_ocr: Sequence[str], lida: str) -> float:
    """`JUNTAR`, ou nenhum quando as duas do OCR são pedaços da lida (`_pedacos`)."""
    return 0.0 if len(do_ocr) == 2 and _pedacos(do_ocr[0], do_ocr[1], lida) else JUNTAR


def _pedacos(antes: str, depois: str, lida: str) -> bool:
    """Se `antes` e `depois` cabem em `lida`, nessa ordem, um deles numa ponta, e cobrem ao
    menos metade dela: o OCR partiu a palavra e perdeu letras ("Jo" e "am" de "Jogam", "acr"
    e "ícios" de "sacrifícios", Seirawan, p. 25 e 26). Juntos ficam abaixo de `JUNTAR`, e a
    palavra inteira ia para um dos pedaços, com o outro sem par."""
    if not antes or not depois or 2 * (len(antes) + len(depois)) < len(lida):
        return False
    inicio, fim = lida.find(antes), lida.rfind(depois)
    return 0 <= inicio <= fim - len(antes) and (inicio == 0 or fim + len(depois) == len(lida))


def _quebras(ocr: Sequence[PalavraDoOcr], a: Sequence[str], b: Sequence[str],
             i: int, j: int) -> List[Tuple[float, Passo]]:
    """(custo, passo) de ler as duas palavras do OCR antes de `i`, a do fim de uma linha (com
    o hífen, ou o que o OCR leu no lugar dele: "superi," na p. 26) e a do começo da outra,
    como uma palavra partida: igual à lida `j - 1` (o Gemma juntou) ou às duas antes de `j`
    juntas (o Gemma partiu em outro lugar). Sem o hífen, o "de" do fim da linha e o
    "17...Dc5" da outra (p. 17) davam 0,89 com o "17...Dc5" lido: aí vale só `_sem_hifen`."""
    if i < 2 or _na_mesma_linha(ocr[i - 2:i]):
        return []
    if not ocr[i - 2].texto.endswith(tuple(_HIFENS + ",")):
        return _sem_hifen_na_quebra(ocr, a, b, i, j)
    partida = _sem_hifen(a[i - 2]) + a[i - 1]
    saida = []
    for k in (1, 2):
        if j >= k:
            lida = _sem_hifen(b[j - 2]) + b[j - 1] if k == 2 else b[j - 1]
            d = _distancia(partida, lida)
            if 1 - d >= QUEBRA:
                saida.append((d + _PRECO_DA_QUEBRA, (2, k)))
    return saida


def _sem_hifen_na_quebra(ocr: Sequence[PalavraDoOcr], a: Sequence[str], b: Sequence[str],
                         i: int, j: int) -> List[Tuple[float, Passo]]:
    """A quebra sem hífen (G-4): as duas do OCR, em linhas diferentes, são uma palavra partida
    quando a junção delas é quase a lida `j - 1` (≥ `QUEBRA`) e cada uma sozinha fica longe
    dela. O léxico não decide (ele conhece "joga" e "de"); o critério é a junção. Só o Gemma
    juntando sustenta a quebra: com ele partindo (o "de" e o "17...Dc5" lidos), cada palavra
    casa com a sua, e o par 1 a 1 é melhor. E as duas são só letras: a palavra partida no fim
    da linha é de prosa, e o lance ("de" e "Dc5" com "deDc5" lido) nunca junta."""
    if j < 1 or not all(camada._limpa(p.texto).isalpha() for p in ocr[i - 2:i]):
        return []
    lida, partida = b[j - 1], a[i - 2] + a[i - 1]
    d = _distancia(partida, lida)
    if (1 - d < QUEBRA or 1 - _distancia(a[i - 2], lida) >= QUEBRA
            or 1 - _distancia(a[i - 1], lida) >= QUEBRA):
        return []
    return [(d + _PRECO_DA_QUEBRA_SEM_HIFEN, (2, 1))]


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
    if j2 == j1 or i2 == i1:
        return []
    if i2 - i1 == 2 and not _na_mesma_linha(ocr[i1:i2]):
        return _metades(ocr[i1], ocr[i1 + 1], lidas[j1:j2])
    if i2 - i1 == 1:
        return _de_uma(ocr[i1], lidas[j1:j2])
    if j2 - j1 == 1:
        return [camada.PalavraDaCamada(_caixa_de([p.caixa for p in ocr[i1:i2]]), lidas[j1])]
    return []


def _de_uma(palavra: PalavraDoOcr, lidas: Sequence[str]) -> List[camada.PalavraDaCamada]:
    """A palavra do OCR lida como uma (com o trema dela) ou como várias (a caixa partida)."""
    if len(lidas) == 1:
        return [camada.PalavraDaCamada(palavra.caixa, _com_o_trema(palavra.texto, lidas[0]))]
    return [camada.PalavraDaCamada(c, t) for c, t in zip(_partir(palavra.caixa, lidas), lidas)]


def _metades(fim: PalavraDoOcr, comeco: PalavraDoOcr,
             lidas: Sequence[str]) -> List[camada.PalavraDaCamada]:
    """A palavra partida no fim da linha: a leitura do Gemma, junta, partida onde o OCR a
    partiu, cada metade na caixa da sua. "predeter-" e "minada." com "predeterminada." dão
    "predeter" e "minada.": a opinião não põe a palavra inteira numa das metades."""
    lida = _sem_hifen(lidas[0]) + lidas[1] if len(lidas) == 2 else lidas[0]
    corte = _onde_cortar(_sem_hifen(fim.texto), comeco.texto, lida)
    return [camada.PalavraDaCamada(fim.caixa, _com_o_trema(fim.texto, lida[:corte])),
            camada.PalavraDaCamada(comeco.caixa, _com_o_trema(comeco.texto, lida[corte:]))]


def _onde_cortar(antes: str, depois: str, lida: str) -> int:
    """Em que letra de `lida` cai a divisa entre `antes` e `depois`, pelas letras iguais."""
    corte = len(antes)
    blocos = SequenceMatcher(None, (antes + depois).lower().translate(_DOBRAS),
                             lida.lower().translate(_DOBRAS), autojunk=False).get_opcodes()
    for _, i1, i2, j1, j2 in blocos:
        if i1 <= corte <= i2:
            return j1 + round((corte - i1) * (j2 - j1) / max(i2 - i1, 1))
    return min(corte, len(lida))


def _com_o_trema(ocr: str, lida: str) -> str:
    """A leitura com o trema que o OCR viu e o Gemma tirou: ele moderniza "tranqüilo" para
    "tranquilo", e o livro é de antes do Acordo (Seirawan, p. 22, 24 e 27)."""
    letras = list(lida)
    blocos = SequenceMatcher(None, ocr.lower(), lida.lower(), autojunk=False).get_opcodes()
    for tag, i1, i2, j1, j2 in blocos:
        if tag == "replace" and i2 - i1 == j2 - j1:
            for k in range(i2 - i1):
                if ocr[i1 + k] in "üÜ" and lida[j1 + k] in "uU":
                    letras[j1 + k] = "ü" if lida[j1 + k] == "u" else "Ü"
    return "".join(letras)


def alinhar(ocr: Sequence[PalavraDoOcr], leitura: str) -> List[camada.PalavraDaCamada]:
    """As palavras da leitura do Gemma com a caixa da palavra do OCR que ocupam.

    Alinhamento global (Needleman-Wunsch) das duas listas de palavras, com o custo pela
    grafia: o par igual não custa, a troca custa a distância das letras, e a palavra sem par
    custa `_SOBRA`. Uma palavra pode virar até oito, e três uma, só entre grafias quase iguais
    (`PARTIR`, `JUNTAR`). A troca de uma por uma vale qualquer que seja a grafia: o lugar,
    entre as vizinhas, é que a garante ("am" e "and"; "rook" e "bishop" é discordância que o
    usuário tem de ver). A palavra sem par fica de fora: não há onde pôr a opinião dela."""
    lidas = leitura.split()
    a = [_comparavel(p.texto) for p in ocr]
    b = [_comparavel(t) for t in lidas]
    pares = _caminho(_tabela(ocr, a, b))
    if lidas and not lidas[-1].endswith(_FIM_DE_FRASE):
        pares = _sem_a_ultima_se_cortada(pares)
    return [palavra for par in pares for palavra in _palavras_do_par(ocr, lidas, *par)]


#: Como termina a leitura que o Gemma não cortou no meio.
_FIM_DE_FRASE = (".", "!", "?", ":", ";", ")", "»", '"', "”", "-")


def _sem_a_ultima_se_cortada(pares: List[Tuple[int, int, int, int]]
                             ) -> List[Tuple[int, int, int, int]]:
    """Os pares sem o da última palavra lida quando o OCR segue sem par depois dela: o Gemma
    parou no meio, e a última palavra dele pode ser metade ("considera" no lugar de
    "considerações", Seirawan, p. 24). Com a leitura terminada em ponto, o OCR que sobra é
    outra coisa ("hran as." com "brancas.", p. 26)."""
    com_lida = [k for k, (_, _, j1, j2) in enumerate(pares) if j2 > j1]
    if not com_lida or com_lida[-1] == len(pares) - 1:
        return pares
    return pares[:com_lida[-1]] + pares[com_lida[-1] + 1:]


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
        ch = chave(png, cliente.modelo, cliente.versao)
        if ch not in guardadas:
            guardadas[ch] = cliente.ler(png, sum(len(p.texto) + 1 for p in recorte.palavras))
            lidos += 1
        saida += alinhar(recorte.palavras, guardadas[ch])
    if progresso is not None:
        progresso(len(todos), len(todos))
    return saida, lidos


def _ler_o_arquivo(pasta: Optional[Path]) -> dict:
    """O `gemma.json` como {"leituras": {...}, "digests": {...}}. O de antes da versão 2
    era só as leituras."""
    if pasta is None:
        return {}
    try:
        dados = json.loads((Path(pasta) / ARQUIVO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(dados, dict):
        return {}
    if "leituras" not in dados:
        return {"leituras": dados}
    return dados


def _de_textos(dados) -> Dict[str, str]:
    return {str(k): str(v) for k, v in dados.items()} if isinstance(dados, dict) else {}


def carregar(pasta: Optional[Path]) -> Dict[str, str]:
    """As leituras guardadas: {chave do recorte: leitura}."""
    return _de_textos(_ler_o_arquivo(pasta).get("leituras"))


def carregar_digests(pasta: Optional[Path]) -> Dict[str, str]:
    """O *digest* de cada modelo quando ele leu (G1-f8): {modelo: digest}."""
    return _de_textos(_ler_o_arquivo(pasta).get("digests"))


def carregar_assinaturas(pasta: Optional[Path]) -> Dict[str, list]:
    """As palavras do OCR de cada recorte quando o Gemma o leu (G-2, CA-G2.4):
    {chave do recorte: [[gids, texto], ...]}."""
    dados = _ler_o_arquivo(pasta).get("palavras")
    return {str(k): v for k, v in dados.items() if isinstance(v, list)} \
        if isinstance(dados, dict) else {}


def carregar_paginas(pasta: Optional[Path]) -> Dict[str, str]:
    """As páginas que o Gemma leu inteiras (G-2, a gaveta): {pid: versão do pedido}."""
    return _de_textos(_ler_o_arquivo(pasta).get("paginas"))


def gravar(projeto, guardadas: Dict[str, str],
           digests: Optional[Dict[str, str]] = None, *,
           assinaturas: Optional[Dict[str, list]] = None,
           paginas: Optional[Dict[str, str]] = None) -> None:
    """Grava as leituras no projeto, com os *digests*, as assinaturas e as páginas inteiras
    (o que vier None fica como está no arquivo); num projeto só de leitura, ficam só na
    memória."""
    if projeto is None or getattr(projeto, "somente_leitura", False):
        return
    antes = _ler_o_arquivo(projeto.pasta)
    if digests is None:
        digests = _de_textos(antes.get("digests"))
    if assinaturas is None:
        assinaturas = carregar_assinaturas(projeto.pasta)
    if paginas is None:
        paginas = _de_textos(antes.get("paginas"))
    try:
        gv.gravar_json(Path(projeto.pasta) / ARQUIVO,
                       {"versao": 2, "digests": dict(digests), "leituras": dict(guardadas),
                        "palavras": dict(assinaturas), "paginas": dict(paginas)})
    except OSError:
        log.exception("as leituras do Gemma não foram gravadas")


# ----------------------------------------------------------------------
# A assinatura do recorte (G-2, CA-G2.4)
# ----------------------------------------------------------------------

def assinatura(recorte: Recorte, gids: Sequence[int]) -> list:
    """As palavras do OCR do recorte agora, como [[gids, texto], ...]: o que o Gemma leu
    junto com a imagem. Sem os gids (`gids` vazio), vazia."""
    if not gids:
        return []
    return [[[int(gids[i]) for i in p.indices if i < len(gids)], p.texto]
            for p in recorte.palavras]


def _mudadas(recorte: Recorte, gids: Sequence[int], guardada: Optional[list]) -> List[Caixa]:
    """As caixas das palavras do recorte que não estão como o Gemma as viu: outro texto ou
    outros gids. Sem assinatura guardada (a leitura de antes do G-2), nenhuma."""
    if not guardada or not gids:
        return []
    vistas = {(tuple(g), t) for g, t in guardada}
    return [p.caixa for p, (g, t) in zip(recorte.palavras, assinatura(recorte, gids))
            if (tuple(g), t) not in vistas]


def _cobre(caixa: Caixa, outra: Caixa) -> bool:
    """`outra` cobre mais da metade de `caixa`."""
    largura = min(caixa[2], outra[2]) - max(caixa[0], outra[0])
    altura = min(caixa[3], outra[3]) - max(caixa[1], outra[1])
    area = max((caixa[2] - caixa[0]) * (caixa[3] - caixa[1]), 1e-9)
    return largura > 0 and altura > 0 and largura * altura > 0.5 * area


def opiniao_do_recorte(recorte: Recorte, leitura: str, gids: Sequence[int] = (),
                       guardada: Optional[list] = None) -> List[camada.PalavraDaCamada]:
    """As palavras do Gemma no recorte, sem as que caem em palavra editada depois da leitura
    (pelos gids e o texto, não pelos índices: CA-G2.4)."""
    palavras = alinhar(recorte.palavras, leitura)
    mudadas = _mudadas(recorte, gids, guardada)
    if not mudadas:
        return palavras
    return [p for p in palavras if not any(_cobre(p.caixa, m) for m in mudadas)]


def palavras_guardadas(imagem: np.ndarray, boxes: Sequence[BoxEntry], guardadas: Dict[str, str],
                       modelo: str = MODELO, versao: str = VERSAO_DO_PEDIDO, *,
                       gids: Sequence[int] = (),
                       assinaturas: Optional[Dict[str, list]] = None,
                       ) -> Optional[List[camada.PalavraDaCamada]]:
    """As palavras do Gemma na página só com as leituras guardadas, sem o Ollama (G1-f2):
    as dos recortes que ele já leu (a página editada depois perde só os recortes cuja
    imagem mudou, e as palavras editadas, CA-G2.4); None se nenhum foi lido."""
    saida: List[camada.PalavraDaCamada] = []
    algum = False
    for recorte in recortes(boxes):
        ch = chave(png_do_recorte(imagem, recorte.caixa), modelo, versao)
        leitura = guardadas.get(ch)
        if leitura is None:
            continue
        algum = True
        saida += opiniao_do_recorte(recorte, leitura, gids, (assinaturas or {}).get(ch))
    return saida if algum else None
