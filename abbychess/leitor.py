"""A leitura de um glifo com os padrões do livro na frente da cadeia global.

A ordem é a do treino de padrões do FineReader: o que o usuário ensinou para este
livro vale antes de tudo, e o resto vem do conhecimento geral.

1. **Padrões do livro** (`abbychess.padroes.PadroesDoLivro`): vizinho mais
   próximo só com as amostras ensinadas neste projeto, com a altura do glifo
   na comparação. Ensinar grava a amostra e ela já responde na leitura
   seguinte, sem treino.
2. **Cadeia global do PyBoxEditor** (`OCRService.fallback_chain_detalhado`): a
   rede de glifos e o k-NN da base global, com os vetos de proporção e de
   alfabeto e os limiares medidos lá. O EasyOCR, último elo dessa cadeia, fica
   desligado por padrão: é lento, e o box que nenhum dos outros leu é
   justamente o que deve ir para a revisão.

Os padrões de um livro não tocam a base global. Promover uma amostra para lá é
outra decisão, explícita.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from abbychess import leitor_de_linha
from abbychess.padroes import ESCALA_DA_CONFIANCA, PadroesDoLivro
from abbychess.projeto import Limiares, nome_de_pasta

FONTE_LIVRO = "livro"
FONTE_MANUAL = "manual"
FONTE_NATIVA = "nativa"
#: O lance quebrado que se corrigiu sozinho (`correcao_de_lances`): ninguém o conferiu.
FONTE_LANCES = "lances"
#: A palavra itálica lida pela linha inteira (`italico_pela_linha`).
FONTE_LINHA = "linha"
FONTE_NENHUMA = "none"
#: A rede global de glifos, no nome que a cadeia do core dá.
FONTE_REDE = "neural"
#: Ainda não lido: o leitor da interface só tem os padrões do livro, e o resto espera o
#: servidor de leitura (SPEC §11; o estado de desenho `grade.AGUARDANDO`).
FONTE_AGUARDANDO = ""

#: Fontes que o usuário decidiu ou confirmou, e que a revisão não volta a mostrar.
FONTES_CONFIRMADAS = {FONTE_LIVRO, FONTE_MANUAL, FONTE_NATIVA}


@dataclass
class Leitura:
    char: str
    fonte: str
    confianca: float
    #: O padrão do livro que deu a leitura (caminho relativo à pasta dos padrões, com /),
    #: ou `None` quando ela não veio do livro (procedência, §4.1).
    amostra: Optional[str] = None


class _SemEasyOCR:
    """Leitor vazio no lugar do EasyOCR: a cadeia termina em "não li"."""

    def recognize(self, *_args, **_kwargs):
        return []


def base_global() -> Path:
    """A base de treino global do PyBoxEditor, uma pasta por caractere."""
    from config.paths import projeto_dir

    return projeto_dir() / "training_data"


def rede_global():
    """Só a rede de glifos global do PyBoxEditor (`NeuralPredictor`), sem a base; None se
    ela não carrega. Para quem quer o palpite (`LeitorDoLivro.sugerir`) e não a cadeia."""
    from core.services.learning_service import LearningService

    servico = LearningService(data_dir=str(base_global()))
    return servico._predictor if servico.load_predictor() else None


def altura_relativa(recorte: np.ndarray, altura_de_referencia: Optional[float]) -> Optional[float]:
    """A altura do glifo em pé dividida pela altura de referência da página."""
    if not altura_de_referencia or recorte is None or recorte.size == 0:
        return None
    return recorte.shape[0] / float(altura_de_referencia)


class LeitorDoLivro:
    """Lê glifos com os padrões do livro e, na falta deles, com a cadeia global.

    `ocr`, `rede` e `base` são o `OCRService`, o `NeuralPredictor` e o
    `CharacterLearner` global do PyBoxEditor. Ficam injetáveis para os testes
    rodarem sem o modelo de 2,8 MB; `LeitorDoLivro.com_modelos_globais` monta os
    três de verdade.
    """

    def __init__(self, pasta_de_padroes: str | Path, *, limiares: Optional[Limiares] = None,
                 ocr=None, rede=None, base=None, easyocr: bool = False,
                 aguardar: bool = False):
        self.pasta_de_padroes = Path(pasta_de_padroes)
        self.limiares = limiares or Limiares()
        # O limiar do livro é uma confiança na escala 1 - d/2000; o padrão o
        # quer em distância.
        self.padroes = PadroesDoLivro(
            self.pasta_de_padroes,
            distancia_maxima=(1.0 - self.limiares.livro) * ESCALA_DA_CONFIANCA)
        self.ocr = ocr
        self.rede = rede
        self.base = base
        self._leitor_easyocr = None if easyocr else _SemEasyOCR()
        #: O leitor da interface com servidor (§11): o que os padrões do livro não leem fica
        #: "aguardando leitura" (`FONTE_AGUARDANDO`), e não "ninguém leu".
        self.aguardar = aguardar
        #: O leitor de linha do itálico (`leitor_de_linha.LeitorDeLinha`), só no leitor com os
        #: modelos globais; sem ele, o que falta para tê-lo.
        self.linha = None
        self.falta_da_linha = ""
        #: Os leitores de linha dos idiomas com modelo próprio, abertos no primeiro uso; `None`
        #: no leitor sem os modelos globais, que não lê pela linha.
        self.linhas: Optional[dict] = None

    @classmethod
    def com_modelos_globais(cls, pasta_de_padroes: str | Path, *,
                            limiares: Optional[Limiares] = None,
                            easyocr: bool = False) -> "LeitorDoLivro":
        """O leitor com a rede e a base global do PyBoxEditor carregadas.

        Carregar a base global custa alguns segundos e a rede menos de um, então
        isto deve rodar fora da thread da interface.
        """
        from core.services.learning_service import LearningService
        from core.services.ocr_service import OCRService

        # Caminho absoluto, e não o padrão "training_data": o LearningService o
        # resolve no diretório atual, e aberto daqui ele criaria uma base vazia
        # na pasta do AbbyChessCraft em vez de ler a do PyBoxEditor.
        servico = LearningService(data_dir=str(base_global()))
        rede = servico._predictor if servico.load_predictor() else None
        leitor = cls(pasta_de_padroes, limiares=limiares, ocr=OCRService(),
                     rede=rede, base=servico._get_learner(), easyocr=easyocr)
        leitor.linha, leitor.linhas = leitor_de_linha.carregar(), {}
        leitor.falta_da_linha = "" if leitor.linha else leitor_de_linha.falta() or "abrir o modelo"
        return leitor

    def linha_do_idioma(self, idioma: str):
        """O leitor de linha que lê o `idioma` do livro. Sem o modelo próprio do russo, `None`, e
        não o de sempre: ele leria o cirílico como letras latinas."""
        if idioma not in leitor_de_linha.MODELOS:
            return self.linha
        if self.linhas is None:
            return None
        if idioma not in self.linhas:
            self.linhas[idioma] = leitor_de_linha.carregar(leitor_de_linha.pasta_do_modelo(idioma))
        return self.linhas[idioma]

    def para_propagar(self) -> "LeitorDoLivro":
        """Um leitor só com os padrões do livro de agora (`PadroesDoLivro.instantaneo`), para
        a propagação de um Enter rodar fora da interface enquanto o Enter seguinte ensina.
        Serve para `ler_pelo_livro` e para a fila de revisão; não lê pela cadeia global."""
        foto = object.__new__(LeitorDoLivro)
        foto.__dict__.update(self.__dict__)
        foto.padroes = self.padroes.instantaneo()
        foto.ocr = foto.rede = foto.base = foto.linha = None
        return foto

    def trocar_limiares(self, limiares: Limiares) -> None:
        """Passa a ler com outros limiares, sem recarregar os modelos."""
        self.limiares = limiares
        self.padroes.distancia_maxima = (1.0 - limiares.livro) * ESCALA_DA_CONFIANCA

    # ------------------------------------------------------------------
    # Ler
    # ------------------------------------------------------------------
    def ler_pelo_livro(self, recorte: np.ndarray, altura_de_referencia: Optional[float] = None,
                       efeito=None
                       ) -> Leitura:
        """Só os padrões do livro. É o que basta para propagar um padrão novo."""
        resposta = self.padroes.ler(recorte, altura_relativa(recorte, altura_de_referencia),
                                    efeito)
        if resposta.char:
            return Leitura(resposta.char, FONTE_LIVRO, resposta.confianca,
                           self.padroes.relativo(resposta.caminho))
        return Leitura("", FONTE_NENHUMA, 0.0)

    def ler(self, recorte: np.ndarray, *, altura_de_referencia: Optional[float] = None,
            efeito=None, base=None
            ) -> Leitura:
        """A leitura do recorte de um glifo, em pé e escuro sobre claro. `base`: a que responde
        no lugar da global (`base_em_lote`)."""
        if recorte is None or recorte.size == 0:
            return Leitura("", FONTE_NENHUMA, 0.0)
        pelo_livro = self.ler_pelo_livro(recorte, altura_de_referencia, efeito)
        if pelo_livro.char:
            return pelo_livro
        return self._ler_global(recorte, altura_de_referencia, base or self.base)

    def _ler_global(self, recorte, altura_de_referencia, base) -> Leitura:
        if self.ocr is None:
            return Leitura("", FONTE_AGUARDANDO if self.aguardar else FONTE_NENHUMA, 0.0)
        rede = None if getattr(base, "depois_da_rede", False) else self.rede
        leitura = self.ocr.fallback_chain_detalhado(
            recorte, predictor=rede, learner=base, reader=self._leitor_easyocr,
            neural_threshold=self.limiares.rede, learner_threshold=self.limiares.base,
            altura_de_referencia=altura_de_referencia)
        return Leitura(leitura.char, leitura.fonte, float(leitura.confianca))

    def sugerir(self, recorte: np.ndarray, altura_de_referencia: Optional[float] = None
                ) -> Optional[Tuple[str, float]]:
        """O palpite da rede para o glifo que ninguém leu, abaixo do limiar dela (§9.2): o
        primeiro dela que passe no veto de proporção, como na cadeia global, e com a confiança
        dela. Não é leitura: o painel o põe no campo para o Enter ensinar, se ele estiver
        certo. `None` sem rede ou sem palpite."""
        rede = self.rede
        if rede is None or not getattr(rede, "loaded", True) or recorte is None or recorte.size == 0:
            return None
        from core import proporcao

        char, confianca = rede.predict(recorte)
        largura, altura = proporcao.lados(recorte)
        if char and not proporcao.cabe(char, largura, altura, altura_de_referencia):
            escolhida = proporcao.escolher(rede.predict_topk(recorte, k=proporcao.CANDIDATAS),
                                           largura, altura, altura_de_referencia)
            if escolhida is None:
                return None
            char, confianca = escolhida
        return (char, float(confianca)) if char else None

    def alternativas(self, recorte: np.ndarray, k: int) -> Dict[str, float]:
        """As `k` classes que a rede mais vê no recorte, com a probabilidade; vazio sem rede."""
        rede = self.rede
        if rede is None or not getattr(rede, "loaded", True) or recorte is None or not recorte.size:
            return {}
        return dict(rede.predict_topk(recorte, k=k))

    def arbitro(self, recorte: np.ndarray):
        """`(char, confiança)` no formato que o separador de glifos colados e a junção de
        fragmentos do core pedem.

        **É a rede sozinha, quando ela está carregada, e não `ler`.** O árbitro compara a nota
        do box inteiro com a das partes, e as duas precisam estar na mesma escala. Com `ler`,
        o inteiro que um padrão do livro reconhece vinha com a confiança do padrão (1 - d/2000,
        uns 0,45 a 0,6), e as partes, que nenhum padrão reconhece, com a da rede (uns 0,99): o
        corte ganhava sempre. No Xadrez Básico o "O" de "Os" marcava 0,606 pelo padrão contra
        0,83 e 1,0 das metades "(" e ")", e saía partido; pela rede o inteiro marca 0,988 e
        fica. Ensinar o "O" ao livro piorava o corte do "O". A margem do core
        (`BoxService.MARGEM_ARBITRO`) foi medida com a rede como árbitro, que é o que isto
        volta a ser. Sem rede (o leitor da janela com servidor), fica o `ler` de antes."""
        rede = self.rede
        if (rede is not None and getattr(rede, "loaded", True)
                and recorte is not None and recorte.size):
            char, confianca = rede.predict(recorte)
            return char, float(confianca)
        leitura = self.ler(recorte)
        return leitura.char, leitura.confianca

    # ------------------------------------------------------------------
    # Ensinar e esquecer
    # ------------------------------------------------------------------
    def ensinar(self, recorte: np.ndarray, char: str, *,
                altura_de_referencia: Optional[float] = None, origem: str = "",
                efeito=None) -> Path:
        """Grava o recorte como padrão de `char` neste livro. Vale na hora."""
        return self.padroes.ensinar(recorte, char,
                                    altura_relativa(recorte, altura_de_referencia), origem, efeito)

    def esquecer(self, caminho: str | Path) -> None:
        """Apaga um padrão do livro; a leitura seguinte já não o usa."""
        self.padroes.esquecer(caminho)

    def esquecer_varios(self, caminhos) -> None:
        """Vários padrões de uma vez (a aba Padrões): os padrões são relidos uma vez só."""
        self.padroes.esquecer_varios(caminhos)

    def ensinar_varios(self, pedidos) -> List[Path]:
        """Vários `ensinar` de uma vez (a Galeria): [(recorte, char, altura de referência,
        origem[, efeito])]; os metadados são gravados uma vez."""
        return self.padroes.ensinar_varios(
            [(p[0], p[1], altura_relativa(p[0], p[2]), *p[3:]) for p in pedidos])

    def padroes_por_caractere(self) -> Dict[str, List[Path]]:
        """Os arquivos de padrão deste livro, agrupados pelo caractere."""
        return self.padroes.por_caractere()

    @property
    def total_de_padroes(self) -> int:
        return self.padroes.total

    def arquivos_de_padrao(self) -> int:
        return self.padroes.total


def precisa_revisao(char: str, fonte: str, confianca: float, limiares: Limiares) -> bool:
    """Se o box vai para a fila de revisão.

    O que o usuário confirmou e o que saiu de um padrão do livro não voltam: o
    padrão é uma decisão dele aplicada às repetições. O resto volta quando
    ninguém leu ou a confiança fica abaixo do limiar de revisão.
    """
    if fonte in FONTES_CONFIRMADAS:
        return False
    if not char or fonte == FONTE_NENHUMA:
        return True
    return confianca < limiares.revisao


def congelar_para_a_coleta_de_lixo() -> int:
    """Tira da coleta de lixo do Python tudo o que está vivo agora; devolve quantos objetos
    (0: não congelou).

    **Desligado desde o passo 2b**; `ABBY_CONGELAR=1` liga. No 1b ele tirava os picos do
    Enter que a reconciliação da janela causava (a rede e a base são centenas de milhares de
    objetos, e cada coleta completa os percorria); o 2a tirou a reconciliação, e nas rodadas
    do 2b (3 com e 3 sem, `docs/revisoes/passo-2b.md`) ele não ajudou em nada e ainda
    prendia a memória do que estivesse vivo na hora. Fica para medir de novo, se um passo
    voltar a ter coletas longas na thread da interface.

    Ligado: é para chamar logo depois de carregar os modelos globais. O congelamento de antes
    é desfeito primeiro, e o que morreu desde então é recolhido antes de congelar.
    """
    import gc
    import os

    if os.environ.get("ABBY_CONGELAR") != "1":
        return 0
    gc.unfreeze()
    gc.collect()
    gc.freeze()
    return gc.get_freeze_count()


_ORIGEM = re.compile(r"_p(\d{4,})_b\d+(?:_g([0-9a-f]+))?$")


def origem_de(origem: str) -> Optional[Tuple[int, Optional[int]]]:
    """(índice da página, gid ou None) da amostra, pelo nome de origem (`nome_de_origem`);
    None se o nome não diz."""
    casado = _ORIGEM.search(origem or "")
    if casado is None:
        return None
    return int(casado.group(1)) - 1, (int(casado.group(2), 16) if casado.group(2) else None)


def nome_de_origem(projeto_nome: str, pagina: int, indice_box: int,
                   gid: Optional[int] = None) -> str:
    """Nome do arquivo de padrão que diz de onde a amostra veio: o glifo de origem pelo gid
    (estável, §4.1), e a página e a posição só para quem lê o nome."""
    base = f"{nome_de_pasta(projeto_nome)}_p{pagina + 1:04d}_b{indice_box:05d}"
    return base if gid is None else f"{base}_g{gid:x}"
