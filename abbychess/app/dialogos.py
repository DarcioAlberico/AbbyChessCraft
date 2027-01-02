"""Os diálogos da janela principal: criar e abrir projeto, a fonte sumida, o lote e a
exportação. Cada função pergunta o que precisa e chama os controladores com a resposta."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QInputDialog, QLabel, QLineEdit, QMessageBox, QProgressDialog, QWidget)

from abbychess import avisos as av
from abbychess import idioma as idm
from abbychess import leitor_de_linha
from abbychess import lexicos
from abbychess import livro
from abbychess import nativo
from abbychess.leitor import base_global
from abbychess import pagina as pg
from abbychess.controlador import AVISO_LONGO_MS
from abbychess.projeto import ProjetoDeLivro, ProjetoInvalido

FILTRO_DE_LIVROS = "Livros (*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.bmp)"
FILTROS_DE_EXPORTACAO = {"PDF pesquisável (*.pdf)": ".pdf", "Word (*.docx)": ".docx",
                         "EPUB (*.epub)": ".epub", "Texto (*.txt)": ".txt",
                         "PGN dos diagramas (*.pgn)": ".pgn"}

IDIOMAS = idm.IDIOMAS


@dataclass(frozen=True)
class OpcoesDoNovoProjeto:
    nome: str
    idioma: str
    intervalo: tuple[int, int]


def intervalo_do_corpo(texto: str, total: int) -> tuple[int, int]:
    """Um intervalo contínuo visível ao usuário, convertido para índices de zero."""
    indices = livro.interpretar_intervalo(texto, total)
    if not indices:
        raise ValueError("Informe ao menos uma página do corpo do livro.")
    if indices != list(range(indices[0], indices[-1] + 1)):
        raise ValueError("O corpo do livro deve ser um intervalo contínuo, como 5-230.")
    return indices[0], indices[-1]


class DialogoDeNovoProjeto(QDialog):
    """Nome, idioma e corpo num formulário só, depois da escolha do arquivo (§9.1)."""

    def __init__(self, parent, nome: str, total: int, idioma: Optional[str] = None):
        super().__init__(parent)
        self.setWindowTitle("Novo projeto")
        self.total = total
        self.nome = QLineEdit(nome)
        self.idioma = QComboBox()
        for rotulo, codigo in IDIOMAS:
            self.idioma.addItem(rotulo, codigo)
        if idioma is not None and self.idioma.findData(idioma) >= 0:
            # O idioma que a camada de texto do PDF diz (`idioma.da_camada_do_pdf`).
            self.idioma.setCurrentIndex(self.idioma.findData(idioma))
            self.idioma.setToolTip("Escolhido pelo texto do PDF. Ele decide o dicionário da "
                                   "verificação de texto e as letras das peças nos lances.")
        self.intervalo = QLineEdit(f"1-{total}")
        self.intervalo.setToolTip("Páginas do conteúdo, sem capa e sumário; por exemplo, 5-230")
        botoes = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                  QDialogButtonBox.StandardButton.Cancel)
        botoes.accepted.connect(self._aceitar)
        botoes.rejected.connect(self.reject)
        formulario = QFormLayout(self)
        formulario.addRow("Nome do livro:", self.nome)
        formulario.addRow("Idioma:", self.idioma)
        formulario.addRow(f"Corpo (páginas 1-{total}):", self.intervalo)
        aviso = QLabel("Páginas do conteúdo, sem capa e sumário. Ao criar, três páginas do "
                       "corpo (a 10%, 50% e 90% dele) são reconhecidas como amostra, para "
                       "você ensinar o livro por elas.")
        aviso.setWordWrap(True)
        formulario.addRow(aviso)
        formulario.addRow(botoes)
        self.opcoes: Optional[OpcoesDoNovoProjeto] = None

    def _aceitar(self) -> None:
        try:
            intervalo = intervalo_do_corpo(self.intervalo.text(), self.total)
        except ValueError as erro:
            QMessageBox.warning(self, "Intervalo do corpo", str(erro))
            self.intervalo.setFocus()
            return
        self.opcoes = OpcoesDoNovoProjeto(
            self.nome.text().strip(), str(self.idioma.currentData()), intervalo)
        self.accept()

    @classmethod
    def obter(cls, parent, nome: str, total: int,
              idioma: Optional[str] = None) -> Optional[OpcoesDoNovoProjeto]:
        dialogo = cls(parent, nome, total, idioma)
        return dialogo.opcoes if dialogo.exec() == QDialog.DialogCode.Accepted else None


def em_segundo_plano(janela, titulo: str, rotulo: str, funcao):
    """`funcao(progresso)` numa thread, com um diálogo de progresso modal: a janela continua
    pintando enquanto o PDF é lido (o livro inteiro a 300 dpi leva tempo). `progresso(feito,
    total)` pode ser chamado de lá. Devolve o resultado, ou levanta o erro dela aqui."""
    dialogo = QProgressDialog(janela if isinstance(janela, QWidget) else None)
    dialogo.setLabelText(rotulo)
    dialogo.setCancelButton(None)                # o core não para no meio de uma página
    dialogo.setRange(0, 0)
    dialogo.setWindowTitle(titulo)
    dialogo.setWindowModality(Qt.WindowModality.WindowModal)
    dialogo.setMinimumDuration(400)
    andamento, saida = [0, 0], {}

    def progresso(feito, total) -> None:
        andamento[:] = [feito, total]

    def rodar() -> None:
        try:
            saida["valor"] = funcao(progresso)
        except BaseException as erro:            # levantado de novo na thread da interface
            saida["erro"] = erro

    thread = threading.Thread(target=rodar, name="dialogo-em-segundo-plano", daemon=True)
    thread.start()
    laco, relogio = QEventLoop(), QTimer()

    def conferir() -> None:
        if andamento[1]:
            dialogo.setMaximum(andamento[1])
            dialogo.setValue(andamento[0])
        if not thread.is_alive():
            laco.quit()
    relogio.timeout.connect(conferir)
    relogio.start(50)
    laco.exec()
    relogio.stop()
    dialogo.close()
    if "erro" in saida:
        raise saida["erro"]
    return saida.get("valor")


def novo_projeto(janela) -> Optional[ProjetoDeLivro]:
    config = janela.config
    escolhida = _fonte_escolhida(janela, config)
    if escolhida is None:
        return None
    fonte, total = escolhida
    sugerido = _idioma_sugerido(janela, fonte)
    opcoes = DialogoDeNovoProjeto.obter(janela, Path(fonte).stem, total, sugerido)
    if opcoes is None:
        return None
    pasta_mae = _pasta_dos_projetos(janela, config)
    if not pasta_mae:
        return None
    projeto = _criar_o_projeto(janela, pasta_mae, opcoes, fonte)
    if projeto is None:
        return None
    importadas = _oferecer_o_texto_nativo(janela, projeto, fonte, opcoes)
    _guardar_a_amostra(projeto, opcoes.intervalo, importadas)
    config.setValue("pasta_dos_projetos", pasta_mae)
    return projeto


def _fonte_escolhida(janela, config) -> Optional[Tuple[str, int]]:
    """(o PDF ou a imagem do livro, quantas páginas tem); None se cancelou ou não abriu."""
    ultima = config.value("ultima_fonte", str(Path.home()))
    fonte, _ = QFileDialog.getOpenFileName(janela, "Livro (PDF ou imagem)", ultima,
                                           FILTRO_DE_LIVROS)
    if not fonte:
        return None
    config.setValue("ultima_fonte", str(Path(fonte).parent))
    try:
        return fonte, pg.FonteDePaginas(fonte).total
    except OSError as erro:
        QMessageBox.warning(janela, "Novo projeto", f"A fonte do livro não abriu:\n{erro}")
        return None


def _idioma_sugerido(janela, fonte: str) -> Optional[str]:
    """O idioma que a camada de texto do PDF diz; None numa imagem."""
    if Path(fonte).suffix.lower() != ".pdf":
        return None
    return em_segundo_plano(janela, "Novo projeto", "Lendo o idioma do livro…",
                            lambda _progresso: idm.da_camada_do_pdf(fonte))


def _pasta_dos_projetos(janela, config) -> str:
    """A pasta onde guardar o projeto ("" se cancelou), a partir da última usada."""
    padrao = config.value("pasta_dos_projetos", str(Path.home() / "AbbyChessCraft"))
    Path(padrao).mkdir(parents=True, exist_ok=True)
    return QFileDialog.getExistingDirectory(
        janela, "Pasta onde guardar o projeto (sem acentos no caminho)", padrao)


def _criar_o_projeto(janela, pasta_mae: str, opcoes, fonte: str) -> Optional[ProjetoDeLivro]:
    """O projeto criado e gravado com o idioma e o intervalo do corpo; None, com o aviso, se
    não deu."""
    try:
        projeto = ProjetoDeLivro.criar(pasta_mae, opcoes.nome, fonte)
    except ProjetoInvalido as erro:
        QMessageBox.warning(janela, "Novo projeto", str(erro))
        return None
    projeto.dados.idioma = opcoes.idioma
    # As listas de páginas vão por `pid` (§12.4): seguem a página que mudar de lugar.
    projeto.dados.extras["intervalo_do_corpo"] = projeto.ordem.paginas_para_gravar(opcoes.intervalo)
    projeto.salvar()
    return projeto


def _oferecer_o_texto_nativo(janela, projeto: ProjetoDeLivro, fonte: str, opcoes) -> tuple:
    """O texto tipográfico do PDF, se o usuário o aceita: as páginas importadas por ele."""
    try:
        camada = em_segundo_plano(janela, "Novo projeto", "Procurando texto nativo no PDF…",
                                  lambda _progresso: nativo.oferta(fonte))
        if camada.disponivel and _aceita_o_texto_nativo(janela, camada):
            return _importar_o_texto_nativo(janela, projeto, opcoes)
    except (OSError, ValueError, RuntimeError) as erro:
        # A oferta é uma otimização segura: se a camada não abre ou não monta, o projeto
        # continua novo e o caminho de OCR de sempre permanece disponível.
        QMessageBox.warning(janela, "Texto nativo",
                            f"A camada de texto não pôde ser usada ({erro}). O OCR continua disponível.")
    return ()


def _aceita_o_texto_nativo(janela, camada) -> bool:
    return QMessageBox.question(
        janela, "Texto nativo encontrado",
        (f"O PDF tem texto tipográfico confiável em {camada.aceitas} de "
         f"{camada.amostradas} página(s) examinada(s). Usar esse texto sem OCR?"),
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.Yes) == QMessageBox.StandardButton.Yes


def _importar_o_texto_nativo(janela, projeto: ProjetoDeLivro, opcoes) -> tuple:
    """As páginas pelo texto do PDF, com o que ficou para OCR na barra."""
    inicio, fim = opcoes.intervalo
    resultado = em_segundo_plano(
        janela, "Texto nativo", "Criando as páginas pelo texto do PDF…",
        lambda progresso: nativo.importar(projeto, idioma=opcoes.idioma,
                                          progresso=progresso))
    do_corpo = sum(1 for i in resultado.recusadas if inicio <= i <= fim)
    texto = (f"Texto nativo usado em {len(resultado.importadas)} página(s); "
             f"{do_corpo} do corpo ficaram para OCR.")
    janela.statusBar().showMessage(texto, 12000)
    # A janela a mostra de novo quando os modelos ficam prontos (o aviso deles a apagaria).
    janela.mensagem_depois_dos_modelos = texto
    return resultado.importadas


def _guardar_a_amostra(projeto: ProjetoDeLivro, intervalo, importadas) -> None:
    """As páginas do corpo que o texto nativo não criou: as candidatas da amostra guiada."""
    inicio, fim = intervalo
    candidatos = [i for i in range(inicio, fim + 1) if i not in set(importadas)]
    projeto.dados.extras["amostra_guiada_pendente"] = bool(candidatos)
    projeto.dados.extras[livro.CHAVE_DOS_CANDIDATOS_DA_AMOSTRA] = \
        projeto.ordem.paginas_para_gravar(candidatos)
    projeto.salvar()


def escolher_projeto(janela) -> Optional[ProjetoDeLivro]:
    padrao = janela.config.value("pasta_dos_projetos", str(Path.home()))
    pasta = QFileDialog.getExistingDirectory(janela, "Pasta do projeto", padrao)
    if not pasta:
        return None
    projeto = abrir_pasta(janela, pasta)
    if projeto is not None:
        janela.config.setValue("pasta_dos_projetos", str(Path(pasta).parent))
    return projeto


def abrir_pasta(janela, pasta: str) -> Optional[ProjetoDeLivro]:
    try:
        return ProjetoDeLivro.abrir(pasta)
    except ProjetoInvalido as erro:
        QMessageBox.warning(janela, "Abrir projeto", str(erro))
        return None


def preparar_abertura(janela, projeto: ProjetoDeLivro) -> Optional[pg.FonteDePaginas]:
    """A fonte do projeto, pedindo ao usuário se ela sumiu, e o aviso do só leitura.
    `None` (e o projeto fechado) se não deu: o projeto aberto antes continua."""
    if projeto.origem.ausente and not localizar_fonte(janela, projeto):
        projeto.fechar()
        janela.statusBar().showMessage("O projeto não foi aberto: a fonte do livro não foi "
                                       "indicada.", AVISO_LONGO_MS)
        return None
    try:
        fonte = pg.fonte_do_projeto(projeto)
    except OSError as erro:
        projeto.fechar()
        QMessageBox.warning(janela, "Abrir projeto", f"A fonte do livro não abriu:\n{erro}")
        return None
    if projeto.somente_leitura:
        QMessageBox.information(
            janela, "Abrir projeto",
            (projeto.motivo_so_leitura or
             f"O projeto é da versão {projeto.dados.versao} do formato, mais nova que a "
             "deste programa. Ele abre só para leitura.")
            + " Dá para ver as páginas, mas nada do que for feito aqui é gravado (nem o "
            "que você corrigir)." + ("" if projeto.motivo_so_leitura else
                                     " Para trabalhar nele, abra-o com a versão do "
                                     "programa que o gravou."))
    return fonte


def localizar_fonte(janela, projeto: ProjetoDeLivro) -> bool:
    """A fonte sumiu e não foi achada pelo SHA-256: o usuário diz onde ela está."""
    QMessageBox.warning(janela, "Abrir projeto",
                        f"A fonte do livro não está mais em\n{projeto.fonte}\n\nMostre "
                        "onde ela está agora; o programa confere que é o mesmo arquivo."
                        + ("\n\nComo o projeto é só para leitura, o lugar novo vale só "
                           "nesta sessão." if projeto.somente_leitura else ""))
    while True:
        caminho, _ = QFileDialog.getOpenFileName(
            janela, "Onde está a fonte do livro?", str(projeto.pasta.parent),
            "PDF ou imagem (*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.bmp)")
        if not caminho:
            return False
        try:
            projeto.origem.relocalizar(caminho)
            return True
        except (ProjetoInvalido, OSError) as erro:
            QMessageBox.warning(janela, "Abrir projeto", str(erro))


def avisos_da_abertura(janela, projeto: ProjetoDeLivro) -> None:
    """O que a abertura achou e o usuário precisa saber: migração, fonte movida."""
    if projeto.migrado:
        QMessageBox.information(
            janela, "Abrir projeto",
            "O projeto passou ao formato novo. Os programas de antes não o abrem mais "
            "para trabalhar (só para ver). A cópia dos arquivos de antes está em\n"
            + "\n".join(str(p) for p in projeto.backups_da_migracao))
    if projeto.fonte_relocalizada:
        QMessageBox.information(
            janela, "Abrir projeto", f"A fonte do livro não estava mais no lugar "
            f"gravado e foi achada (o mesmo arquivo, pelo conteúdo) em:\n{projeto.fonte}"
            + ("\n\nComo o projeto é só para leitura, isso vale nesta sessão, e a "
               "busca se repete a cada abertura." if projeto.somente_leitura else ""))


def avisos_dos_modelos(janela, estado: dict, padroes: int) -> None:
    """Os modelos globais carregaram (no servidor de leitura, §11, ou aqui): a rede ausente
    e a base vazia vão a Avisos, com o lugar onde os pesos são esperados (CA-E1), e o resumo
    à barra."""
    for texto in _faltas_dos_pesos(estado):
        janela.registrar_aviso(av.AVISO, "Modelos", texto)
    avisar_do_idioma(janela)
    if not estado.get("rede"):
        QMessageBox.warning(janela, "Modelo", "A rede de glifos do PyBoxEditor não "
                            "carregou. A leitura usa só os padrões e a base global.")
    janela.statusBar().showMessage(
        f"Modelos prontos. Base global com {estado.get('base', 0)} referências; "
        f"{padroes} padrões deste livro.", AVISO_LONGO_MS)


def avisar_do_idioma(janela) -> None:
    """O modelo próprio e o dicionário do idioma do livro que não estão instalados vão a Avisos."""
    idioma = janela.projeto.dados.idioma if janela.projeto is not None else ""
    if idioma in leitor_de_linha.MODELOS:
        falta = leitor_de_linha.falta(leitor_de_linha.pasta_do_modelo(idioma))
        if falta:
            janela.registrar_aviso(
                av.AVISO, "Modelos", f"O livro está em {idm.NOMES[idioma]}, e o leitor desse "
                f"idioma não abre: falta {falta}. "
                "ferramentas/instalar_modelos.py --russo o instala.")
    if lexicos.falta_o_dicionario(idioma):
        janela.registrar_aviso(
            av.AVISO, "Modelos", f"O livro está em {idm.NOMES[idioma]}, e falta o dicionário desse "
            "idioma: a verificação de texto não mostra as palavras desconhecidas. "
            "ferramentas/instalar_modelos.py --russo o instala.")


def _faltas_dos_pesos(estado: dict) -> List[str]:
    """O texto de cada peso que não carregou: a rede (`custom_model.pth`) e a base global
    (`training_data`), no checkout do core. O wheel do core não leva os pesos (E-5)."""
    base = base_global()
    conferir = "ferramentas/pesos.py conferir diz o que falta, contra o manifesto."
    faltas = []
    if not estado.get("rede"):
        faltas.append(f"A rede de glifos não carregou: o {base.parent / 'custom_model.pth'} "
                      f"falta ou não abre. {conferir}")
    if not estado.get("base"):
        faltas.append(f"A base global está vazia: nenhuma referência em {base} (training_data). "
                      f"O F5 só lê o que os padrões deste livro leem. {conferir}")
    if estado.get("falta_da_linha"):
        faltas.append("O leitor do itálico não abriu: falta " + estado["falta_da_linha"]
                      + ". As palavras em itálico saem com mais erros. "
                      "ferramentas/instalar_modelos.py o instala.")
    return faltas


def paginas_a_mais_na_amostra(janela, livres: int) -> int:
    """Quantas páginas a mais na amostra, de 1 a `livres`; 0 se cancelou."""
    quantas, ok = QInputDialog.getInt(
        janela, "Aumentar a amostra",
        f"Quantas páginas a mais ler e ensinar (até {livres} ainda não lidas)?",
        min(3, livres), 1, livres)
    return quantas if ok else 0


def tirar_da_amostra(janela, posicoes: List[int]) -> None:
    """O ✕ do cartão Saúde e o menu da gaveta: tira da amostra as páginas que não servem para
    ensinar (§9.1), depois de perguntar."""
    motivo = janela.livro.por_que_nao_tirar_da_amostra(posicoes)
    if motivo:
        janela.statusBar().showMessage(motivo, 8000)
        return
    nomes = ", ".join(str(i + 1) for i in sorted(posicoes))
    if not confirmar(janela, "Tirar da amostra",
                     f"Tirar da amostra: p. {nomes}?\n\nOs pendentes deixam de contar no cartão "
                     "Saúde, e não há como pôr de volta na amostra. Nada sai do livro: a leitura "
                     "e os padrões já ensinados ficam."):
        return
    livro.tirar_da_amostra(janela.projeto, posicoes)
    janela.atualizar_paginas()
    janela.statusBar().showMessage(f"Fora da amostra: p. {nomes}.", 8000)


def intervalo_do_lote(janela, projeto, total: int) -> Optional[Tuple[List[int], bool]]:
    """As páginas do lote e se as já lidas são lidas de novo; `None` se cancelou."""
    indices = _pedir_paginas(janela, "Reconhecer o livro",
                             f"Páginas a reconhecer (de 1 a {total}; por exemplo 26-27, 30):",
                             total)
    if indices is None:
        return None
    refazer = _ler_de_novo(janela, projeto, indices)
    if refazer is None:
        return None
    return indices, refazer


def _pedir_paginas(janela, titulo: str, rotulo: str, total: int) -> Optional[List[int]]:
    """As páginas que o usuário escreve (de 1 a `total`); None se cancelou ou, com o aviso, se
    não se entendeu."""
    texto, ok = QInputDialog.getText(janela, titulo, rotulo, text=f"1-{total}")
    if not ok:
        return None
    try:
        return livro.interpretar_intervalo(texto, total)
    except ValueError as erro:
        QMessageBox.warning(janela, titulo, str(erro))
        return None


def _ler_de_novo(janela, projeto, indices: List[int]) -> Optional[bool]:
    """Se o lote lê de novo as já lidas (não as verificadas, que ele pula sempre): pergunta
    quando há alguma; None se cancelou."""
    lidas, verificadas = _lidas_e_verificadas(projeto, indices)
    if not lidas:
        return False
    botoes = QMessageBox.StandardButton
    pulam = (f" ({len(verificadas)} verificada(s), que o lote pula sempre)"
             if verificadas else "")
    resposta = QMessageBox.question(
        janela, "Reconhecer o livro",
        f"{len(lidas)} das {len(indices)} páginas já foram reconhecidas{pulam}. Ler "
        "essas de novo?\n\nSim as lê de novo mantendo as correções manuais e os glifos "
        "revisados; a página de antes fica em Página › Voltar ao estado antes do lote. "
        "Não as pula e lê só as outras.",
        botoes.Yes | botoes.No | botoes.Cancel, botoes.No)
    if resposta == botoes.Cancel:
        return None
    return resposta == botoes.Yes


def _lidas_e_verificadas(projeto, indices: List[int]) -> Tuple[List[int], List[int]]:
    """(as já lidas que não estão verificadas, as verificadas) entre as páginas do lote."""
    from abbychess.modelo import VERIFICADA

    lidas = livro.ja_lidas(projeto, indices)
    verificadas = [i for i in lidas if projeto.resumo.estado_da_pagina(i) == VERIFICADA]
    return [i for i in lidas if i not in verificadas], verificadas   # essas o lote pula sempre


def paginas_do_modelo_de_areas(janela, total: int) -> Optional[List[int]]:
    """Intervalo e paridade em que aplicar um modelo de áreas."""
    indices = _pedir_paginas(janela, "Aplicar modelo de áreas",
                             f"As áreas destas páginas são trocadas pelas do modelo.\n"
                             f"Páginas (de 1 a {total}; por exemplo 5-20):", total)
    if indices is None:
        return None
    escolha, ok = QInputDialog.getItem(
        janela, "Aplicar modelo de áreas", "Aplicar a:",
        ["Todas", "Páginas ímpares", "Páginas pares"], 0, False)
    if not ok:
        return None
    return _da_paridade(indices, escolha)


def _da_paridade(indices: List[int], escolha: str) -> List[int]:
    """As páginas da paridade escolhida, pelo número que se vê (o índice mais 1)."""
    if escolha == "Páginas ímpares":
        return [i for i in indices if (i + 1) % 2 == 1]
    if escolha == "Páginas pares":
        return [i for i in indices if (i + 1) % 2 == 0]
    return indices


def reler_depois(janela, paginas, *, faltou: bool) -> Optional[bool]:
    """Retomar o lote com páginas que ele não sobrescreveu: lê-las também? None é cancelar.
    Sem nada que tenha faltado do lote, a pergunta é só "ler essas?" (Sim ou Cancelar)."""
    botoes = QMessageBox.StandardButton
    lista = ", ".join(str(i + 1) for i in paginas)
    efeito = ("Sim as lê de novo, a aberta também: as correções manuais e os glifos revisados "
              "ficam, as outras mudanças delas saem, e o Ctrl+Z delas deixa de valer.")
    if faltou:
        texto = (f"O lote não sobrescreveu as páginas {lista}, porque você as mudou. Ler essas "
                 f"também?\n\n{efeito} Não lê só o que faltou do lote.")
        opcoes, padrao = botoes.Yes | botoes.No | botoes.Cancel, botoes.No
    else:
        texto = (f"O lote não sobrescreveu as páginas {lista}, porque você as mudou. Ler "
                 f"essas agora?\n\n{efeito}")
        opcoes, padrao = botoes.Yes | botoes.Cancel, botoes.Cancel
    resposta = QMessageBox.question(janela, "Retomar o lote", texto, opcoes, padrao)
    if resposta == botoes.Cancel:
        return None
    return resposta == botoes.Yes


def destino_da_exportacao(janela, projeto) -> Optional[Path]:
    if not projeto.resumo.paginas_lidas():
        QMessageBox.information(janela, "Exportar", "Nenhuma página foi reconhecida ainda.")
        return None
    padrao = janela.config.value("pasta_de_exportacao", str(projeto.pasta))
    caminho, filtro = QFileDialog.getSaveFileName(
        janela, "Exportar o livro", str(Path(padrao) / projeto.pasta.name),
        ";;".join(FILTROS_DE_EXPORTACAO))
    if not caminho:
        return None
    destino = Path(caminho)
    if destino.suffix.lower() not in FILTROS_DE_EXPORTACAO.values():
        destino = destino.with_suffix(FILTROS_DE_EXPORTACAO.get(filtro, ".pdf"))
    janela.config.setValue("pasta_de_exportacao", str(destino.parent))
    return destino


def confirmar(janela, titulo: str, pergunta: str) -> bool:
    return QMessageBox.question(janela, titulo, pergunta) == QMessageBox.StandardButton.Yes
