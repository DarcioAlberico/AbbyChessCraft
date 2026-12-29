"""Integração fina do workspace editorial com a janela principal.

O documento editorial nasce do mesmo texto que o Documento mostra: a exportação das páginas
com as margens (cabeçalho, rodapé) e com o negrito, o itálico e o sublinhado de cada
parágrafo. As linhas entram **corridas** (o parágrafo refluído, justificado) ou como
**impressas** (uma quebra em cada uma): a edição nova segue a última escolha feita ao
recriar o livro, e a gravada guarda a dela. Um documento gravado por um importador
antigo (sem formatação) e nunca editado é recriado sozinho ao abrir; editado, o programa
pergunta.
"""
from __future__ import annotations
import logging
from dataclasses import replace
from functools import partial
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
from abbychess.app.imagens import pixmap_da_pagina
from abbychess.modelo_editorial import (LINHAS_CORRIDAS, LINHAS_IMPRESSAS, abrir,
                                        mudou_desde_origem, novo_documento, salvar)
from abbychess.importador_editorial import (VERSAO_DO_IMPORTADOR, elementos_da_pagina,
                                            importar_paginas)
from abbychess import exportador_editorial as ee
from abbychess import gravacao as gv
from abbychess import exportar
from abbychess.app.paragrafos_na_edicao import reconhecer_paragrafos
from abbychess.app.preparo_da_edicao import PreparoDaEdicao
from abbychess.app.rascunho_da_edicao import Rascunho, caminho_antes_de_recriar, recuperar
from abbychess.pagina_mudada import revisao_da_leitura
from abbychess.app.workspace_edicao_texto import JanelaEdicaoTexto

log = logging.getLogger(__name__)


#: Onde a última escolha das linhas (corridas ou impressas) fica no `QSettings`.
CHAVE_DAS_LINHAS = "edicao_de_texto/linhas"


def _opcoes_do_editorial(linhas: str):
    return exportar.Opcoes(manter_margens=True, manter_quebras=linhas == LINHAS_IMPRESSAS,
                           paginas_separadas=True)


def linhas_da_edicao_nova(config) -> str:
    """A última escolha feita ao recriar um livro; sem nenhuma, o texto corrido."""
    escolha = config.value(CHAVE_DAS_LINHAS, LINHAS_CORRIDAS)
    return LINHAS_IMPRESSAS if escolha == LINHAS_IMPRESSAS else LINHAS_CORRIDAS


def documento_de_importador_antigo(documento) -> bool:
    """Se o documento veio de um importador que não trazia formatação nem quebras."""
    textuais = [e for e in documento.elements if e.origem and e.tipo in
                {"paragraph", "heading", "note", "caption"}]
    return bool(textuais) and not any(int(e.metadados.get("importador", 1) or 1) >= VERSAO_DO_IMPORTADOR
                                      for e in documento.elements)


_COMO_FICAM = {LINHAS_CORRIDAS: "em texto corrido e justificado",
               LINHAS_IMPRESSAS: "com as linhas do impresso"}


class EdicaoTextoNaJanela:
    def abrir_modo_edicao_texto(self):
        if getattr(self, "_janela_edicao_texto", None) is not None:
            self._janela_edicao_texto.raise_()
            self._janela_edicao_texto.activateWindow()
            return
        preparo = getattr(self, "preparo_da_edicao", None)
        if preparo is None:
            preparo = self.preparo_da_edicao = PreparoDaEdicao(self.pagina)
        if preparo.em_curso():
            self.statusBar().showMessage("A edição do livro está sendo preparada…", 4000)
            return
        project_id, caminho = _caminho_da_edicao(self.projeto)
        if self.projeto is None or caminho is None or caminho.is_file():
            self._abrir_edicao_gravada(project_id, caminho)
            return
        self.statusBar().showMessage("Preparando a edição do livro…", 4000)
        linhas = linhas_da_edicao_nova(self.config)
        preparo.comecar(project_id, caminho, _opcoes_do_editorial(linhas), linhas,
                        gravar_recursos=self._gravar_recursos, mostrar=self._mostrar_edicao,
                        avisar=lambda m: QMessageBox.warning(self, "Edição de Texto", m))

    def _abrir_edicao_gravada(self, project_id: str, caminho):
        rascunho = None if caminho is None else recuperar(self, caminho)
        if rascunho is not None:
            self._mostrar_edicao(rascunho)
            self._janela_edicao_texto.workspace.marcar_alterado(
                "Alterações recuperadas: salve para guardá-las")
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            if caminho and caminho.is_file():
                documento = abrir(caminho)
                if documento_de_importador_antigo(documento):
                    documento = self._atualizar_documento_antigo(documento, project_id, caminho)
            else:
                documento = novo_documento(project_id)
        except (OSError, ValueError) as erro:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Edição de Texto", str(erro))
            return
        finally:
            if QApplication.overrideCursor() is not None:
                QApplication.restoreOverrideCursor()
        self._mostrar_edicao(documento)

    def _mostrar_edicao(self, documento):
        janela = JanelaEdicaoTexto(documento, self, self._pixmap_da_pagina_editorial,
                                   self._recurso_editorial)
        janela.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        janela.destroyed.connect(partial(_esquecer_a_janela, self, janela))
        self._janela_edicao_texto = janela
        #: O livro da edição: é nele que ela grava, mesmo que a principal já esteja em outro.
        janela.projeto = self.projeto
        ws = janela.workspace
        janela.rascunho = _rascunho_de(janela)
        _ler_a_revisao(ws, self.projeto, self.fonte)
        ws.origem_solicitada.connect(self._ir_para_origem_editorial)
        ws.corrigir_na_origem_solicitada.connect(self._corrigir_na_origem_editorial)
        ws.voltar_ocr_solicitado.connect(self._voltar_ao_ocr)
        ws.salvar_solicitado.connect(self.salvar_modo_edicao_texto)
        ws.reimportar_solicitado.connect(self._reimportar_editorial)
        ws.paragrafos_solicitados.connect(partial(reconhecer_paragrafos, self, janela))
        ws.exportar_solicitado.connect(self._exportar_editorial)
        ws.recurso_criado.connect(lambda nome, dados: self._gravar_recursos({nome: dados}))
        janela.showMaximized()

    # ------------------------------------------------------------ importar

    def _pasta_de_recursos(self):
        pasta = getattr(self.projeto, "pasta", None)
        return None if pasta is None else Path(pasta) / "edicao" / "recursos"

    def _gravar_recursos(self, recursos: dict):
        destino = self._pasta_de_recursos()
        if destino is None or not recursos:
            return
        if gv.protegida(destino):
            _so_na_memoria(self, destino).update(recursos)
            return
        for nome, dados in recursos.items():
            arquivo = destino / nome
            if not arquivo.is_file() or arquivo.read_bytes() != dados:
                gv.gravar_bytes(arquivo, dados)

    def _importar_livro(self, project_id: str, linhas: str):
        paginas = exportar.paginas_do_projeto(self.projeto, self.fonte,
                                              opcoes=_opcoes_do_editorial(linhas))
        recursos: dict = {}
        documento = importar_paginas(project_id, paginas, recursos, linhas)
        self._gravar_recursos(recursos)
        return documento

    def _atualizar_documento_antigo(self, documento, project_id: str, caminho: Path):
        editado = any(mudou_desde_origem(e) for e in documento.elements)
        if editado:
            resposta = QMessageBox.question(
                self, "Edição de Texto",
                "Este documento editorial foi criado por uma versão que não trazia o negrito, "
                "o itálico nem as quebras de linha do Documento.\n\n"
                "Recriá-lo agora a partir do OCR? As edições feitas nele serão perdidas "
                "(a versão de agora fica em documento-editorial.antes-de-recriar.json).",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes)
            if resposta != QMessageBox.StandardButton.Yes:
                return documento
        if not gv.protegida(caminho):
            salvar(documento.clonar(), caminho_antes_de_recriar(caminho), backup=False)
        novo = self._importar_livro(project_id, documento.linhas)
        if not gv.protegida(caminho):
            salvar(novo, caminho, backup=True)
        return novo

    def _reimportar_editorial(self, pagina):
        janela = getattr(self, "_janela_edicao_texto", None)
        projeto = self.projeto
        if janela is None or projeto is None:
            return
        ws = janela.workspace
        project_id = Path(projeto.pasta).name if getattr(projeto, "pasta", None) else "sem-projeto"
        if not isinstance(pagina, int):
            linhas = pagina or ws.documento.linhas
            if not _confirmar_o_recriar(
                    janela, f"Recriar o livro todo a partir do texto do OCR, {_COMO_FICAM[linhas]}? "
                    "As edições do documento editorial serão substituídas (Desfazer volta ao de "
                    "antes)."):
                return
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                ws.substituir_documento(self._importar_livro(project_id, linhas))
                self.config.setValue(CHAVE_DAS_LINHAS, linhas)
            finally:
                QApplication.restoreOverrideCursor()
            return
        pid = ws.pid_da_pagina(pagina)
        if pid is None:
            QMessageBox.information(janela, "Recriar a partir do OCR",
                                    "Não sei de que página do livro esta página veio.")
            return
        if not _confirmar_o_recriar(
                janela, f"Recriar a página {pagina + 1} a partir do texto do OCR (página {pid + 1} "
                "do livro)? As edições desta página serão substituídas (Desfazer volta ao de "
                "antes)."):
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            extraida = _pagina_da_leitura(projeto, self.fonte, pid, ws.documento.linhas)
            recursos: dict = {}
            elementos = elementos_da_pagina(project_id, extraida, recursos)
            self._gravar_recursos(recursos)
            ws.aviso_de_origem.esquecer()
            ws.substituir_pagina(pagina, elementos, revisao=revisao_da_leitura(extraida))
        finally:
            QApplication.restoreOverrideCursor()


    def _recurso_editorial(self, nome: str):
        pasta = self._pasta_de_recursos()
        if pasta is None or Path(nome).name != nome:
            return None
        na_memoria = _so_na_memoria(self, pasta).get(nome)
        if na_memoria is not None:
            return na_memoria
        arquivo = pasta / nome
        return arquivo.read_bytes() if arquivo.is_file() else None

    # ------------------------------------------------------------ visor e origem

    def _pixmap_da_pagina_editorial(self, indice):
        """Reutiliza o cache/renderizador do OCR para mostrar a página PDF real."""
        pagina = getattr(self, "pagina", None)
        if pagina is None or pagina.cache is None:
            return None
        imagem, _matriz = pagina.cache.pagina(indice)
        return pixmap_da_pagina(imagem)

    def _ir_para_origem_editorial(self, pid, _origem):
        if getattr(self, "pagina", None) is not None and self.pagina.ir_para(pid):
            self.statusBar().showMessage(f"Origem editorial: página {pid + 1}", 5000)

    def _corrigir_na_origem_editorial(self, pid, _origem):
        self._ir_para_origem_editorial(pid, _origem)
        self.statusBar().showMessage("Corrija o texto no modo OCR; a edição editorial não altera a origem.", 7000)

    # ------------------------------------------------------------ salvar, exportar, voltar

    def salvar_modo_edicao_texto(self):
        janela = getattr(self, "_janela_edicao_texto", None)
        if janela is None:
            return
        projeto = janela.projeto
        if getattr(projeto, "pasta", None) is None:
            janela.workspace.marcar_falha_ao_salvar("não há projeto aberto onde gravar a edição")
            return
        try:
            salvar(janela.workspace.documento, Path(projeto.pasta) / "edicao" / "documento-editorial.json")
        except (OSError, ValueError) as erro:
            janela.workspace.marcar_falha_ao_salvar(str(erro))
            QMessageBox.warning(janela, "Salvar o documento editorial", str(erro))
            return
        if janela.rascunho is not None:
            janela.rascunho.apagar()

    def _exportar_editorial(self, formato: str):
        janela = getattr(self, "_janela_edicao_texto", None)
        projeto = self.projeto
        if janela is None:
            return
        documento = janela.workspace.documento
        pasta = Path(getattr(projeto, "pasta", ".") or ".")
        titulo = pasta.name
        filtros = {"docx": "Documento do Word (*.docx)", "epub": "EPUB (*.epub)",
                   "html": "Página HTML (*.html)", "pdf": "PDF (*.pdf)"}
        caminho, _ = QFileDialog.getSaveFileName(janela, f"Exportar {formato.upper()}",
                                                 str(pasta / f"{titulo}.{formato}"), filtros[formato])
        if not caminho:
            return
        recursos = {}
        if self._pasta_de_recursos() is not None:
            recursos = ee.carregar_recursos(self._pasta_de_recursos(), documento)
            recursos.update(_so_na_memoria(self, self._pasta_de_recursos()))
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            if formato == "docx":
                ee.exportar_docx(documento, caminho, titulo=titulo, recursos=recursos)
            elif formato == "epub":
                ee.exportar_epub(documento, caminho, titulo=titulo, recursos=recursos)
            elif formato == "html":
                ee.gravar_html(documento, caminho, titulo=titulo, recursos=recursos)
            else:
                janela.workspace.impressao.gravar_pdf(caminho)
        except Exception as erro:          # o exportador diz o porquê; a janela não cai
            log.warning("exportar o editorial em %s falhou: %s", formato, erro, exc_info=True)
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(janela, "Exportar", f"Não foi possível exportar: {erro}")
            return
        QApplication.restoreOverrideCursor()
        janela.workspace.estado.setText(f"Exportado: {caminho}")

    def _voltar_ao_ocr(self, indice):
        janela = getattr(self, "_janela_edicao_texto", None)
        pid = janela.workspace.pid_da_pagina(indice) if janela is not None else None
        if getattr(self, "pagina", None) is not None:
            self.pagina.ir_para(indice if pid is None else pid)
        if janela is not None:
            janela.close()


def fechar_a_edicao(principal) -> bool:
    """Fecha a edição junto com o projeto dela; com alterações, a janela dela pergunta.
    Falso se o usuário cancela (ou se o salvar falha): a edição continua aberta."""
    janela = getattr(principal, "_janela_edicao_texto", None)
    if janela is None:
        return True
    if janela.workspace.sujo:
        janela.raise_()
        janela.activateWindow()
    if not janela.close():
        return False
    principal._janela_edicao_texto = None
    return True


def _esquecer_a_janela(principal, janela, *_):
    """A janela da edição foi destruída; se já há outra aberta, é ela que vale."""
    if getattr(principal, "_janela_edicao_texto", None) is janela:
        principal._janela_edicao_texto = None


def _so_na_memoria(principal, pasta: Path) -> dict:
    """Os recursos de um projeto só para leitura, que não vão ao disco: por pasta, para os de
    um livro não aparecerem em outro."""
    todos = getattr(principal, "recursos_so_na_memoria", None)
    if todos is None:
        todos = principal.recursos_so_na_memoria = {}
    return todos.setdefault(pasta, {})


def _rascunho_de(janela):
    """O rascunho contra a queda, da janela de um projeto; sem projeto, nenhum."""
    _id, caminho = _caminho_da_edicao(janela.projeto)
    return None if caminho is None else Rascunho(janela, caminho)


def _confirmar_o_recriar(janela, pergunta: str) -> bool:
    """O usuário quer recriar do OCR, e a cópia do que há agora ficou gravada."""
    resposta = QMessageBox.question(janela, "Recriar a partir do OCR", pergunta)
    return resposta == QMessageBox.StandardButton.Yes and _guardar_o_que_ha(janela)


def _guardar_o_que_ha(janela) -> bool:
    """A cópia do documento da tela antes de recriar do OCR; sem ela, não se recria."""
    _id, caminho = _caminho_da_edicao(janela.projeto)
    if caminho is None or gv.protegida(caminho):
        return True
    try:
        salvar(janela.workspace.documento.clonar(), caminho_antes_de_recriar(caminho),
               backup=False)
    except (OSError, ValueError) as erro:
        QMessageBox.warning(janela, "Recriar a partir do OCR",
                            f"Não recriei: a cópia do que há agora falhou ({erro}).")
        return False
    return True


def _caminho_da_edicao(projeto):
    """(o id do projeto, o arquivo da edição); sem projeto, nenhum arquivo."""
    pasta = getattr(projeto, "pasta", None)
    if pasta is None:
        return "sem-projeto", None
    return Path(pasta).name, Path(pasta) / "edicao" / "documento-editorial.json"


# ------------------------------------------------------------ a página mudada (M6)
# Funções, e não métodos: a `JanelaPrincipal` está no teto de métodos da MRO.

def _pagina_da_leitura(projeto, fonte, pid: int, linhas: str, **outras):
    opcoes = replace(_opcoes_do_editorial(linhas), **outras)
    [extraida] = exportar.paginas_do_projeto(projeto, fonte, indices=[pid], opcoes=opcoes)
    return extraida


def _revisao_da_leitura(projeto, fonte, ws, pid: int):
    """A revisão da página `pid` como a leitura a dá agora, com as linhas da edição; None se
    ela não sai. Se a gravada é a mesma leitura montada de outro jeito (com as outras linhas, ou
    sem os parágrafos pela forma, que a edição de antes não tinha), a página não mudou, e a
    revisão é a gravada."""
    gravada = ws.documento.source_revision.get(pid)
    linhas = ws.documento.linhas
    outras = LINHAS_IMPRESSAS if linhas == LINHAS_CORRIDAS else LINHAS_CORRIDAS
    try:
        agora = revisao_da_leitura(_pagina_da_leitura(projeto, fonte, pid, linhas))
        if gravada is None or agora == gravada:
            return agora
        for modo, pela_forma in ((linhas, False), (outras, True), (outras, False)):
            if gravada == revisao_da_leitura(_pagina_da_leitura(
                    projeto, fonte, pid, modo, reconhecer_paragrafos=pela_forma)):
                return gravada
        return agora
    except (ValueError, exportar.NadaParaExportar):
        return None


def _ler_a_revisao(ws, projeto, fonte):
    """A revisão da leitura de cada página, para o aviso de página mudada."""
    if projeto is not None:
        ws.ler_revisao = partial(_revisao_da_leitura, projeto, fonte, ws)
        ws.aviso_de_origem.conferir()
