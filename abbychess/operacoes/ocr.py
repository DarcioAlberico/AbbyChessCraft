"""Execução do OCR em processo isolado e gravação independente por página.

O lote abre um processo de reconhecimento só (`_Servidor`), que carrega os modelos uma vez; o
timeout continua por página: a que passa dele encerra o processo, e o lote para nela."""
import json
import queue
import subprocess
import sys
import tempfile
import threading
import uuid
from pathlib import Path

from abbychess.gravacao import ConflitoDeTrava
from abbychess.operacoes import projetos, revisoes
from abbychess.pagina_em_json import pagina_de_json, pagina_para_json


_WORKER = [sys.executable, "-m", "abbychess.operacoes.ocr_worker"]
#: A linha com que o processo de reconhecimento diz que o resultado está no arquivo
#: (`ocr_worker.PRONTO`, repetida aqui para o processo pai não importar o motor).
_PRONTO = "abby-ocr-pronto "


class _Servidor:
    """O processo de reconhecimento do lote: um pedido por linha na entrada dele, e a linha
    `_PRONTO` na saída quando o resultado está no arquivo. A saída é lida por uma thread o tempo
    todo: um pipe sem leitor enche e para o filho."""

    def __init__(self, caminho, comando=None):
        comando = (comando or _WORKER) + ["--servir", str(caminho)]
        self.processo = subprocess.Popen(comando, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                                         errors="replace")
        self.linhas = queue.Queue()
        threading.Thread(target=self._ler_a_saida, daemon=True).start()

    def _ler_a_saida(self):
        for linha in self.processo.stdout:
            self.linhas.put(linha.rstrip("\n"))
        self.linhas.put(None)                       # o processo fechou a saída: acabou

    def pedir(self, pid, saida, timeout):
        """Pede a página e espera o resultado no arquivo `saida` até `timeout` segundos."""
        try:
            self.processo.stdin.write(json.dumps({"pid": pid, "saida": str(saida)}) + "\n")
            self.processo.stdin.flush()
            self._esperar(_PRONTO + str(saida), timeout)
        except BaseException:
            self.encerrar()
            raise

    def _esperar(self, pronto, timeout):
        while True:
            try:
                linha = self.linhas.get(timeout=timeout)
            except queue.Empty:
                raise subprocess.TimeoutExpired("ocr", timeout) from None
            if linha is None:
                raise RuntimeError("O processo de OCR terminou sem resultado")
            if linha == pronto:
                return

    def encerrar(self):
        if self.processo.poll() is None:
            self.processo.kill()
        self.processo.wait()

    def fechar(self):
        """Fecha a entrada: o processo termina o laço e sai; se não sair, é encerrado."""
        try:
            self.processo.stdin.close()
            self.processo.wait(timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            self.encerrar()


def _uma_pagina(caminho, pid, saida, timeout):
    comando = _WORKER + [str(caminho), str(pid), str(saida)]
    processo = subprocess.Popen(comando, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
    try:
        processo.wait(timeout=timeout)
    except BaseException:
        processo.kill()
        processo.wait()
        raise
    if processo.returncode != 0:
        raise RuntimeError("O processo de OCR terminou sem resultado")


def _trabalho(caminho, pid, timeout, servidor=None):
    """A página lida pelo processo de reconhecimento: o do lote, se há, ou um só para ela."""
    with tempfile.TemporaryDirectory(prefix="abby-ocr-") as pasta:
        saida = Path(pasta) / "resultado.json"
        if servidor is None:
            _uma_pagina(caminho, pid, saida, timeout)
        else:
            servidor.pedir(pid, saida, timeout)
        if not saida.is_file():
            raise RuntimeError("O processo de OCR terminou sem resultado")
        resposta = json.loads(saida.read_text(encoding="utf-8"))
        if not resposta.get("ok"):
            raise RuntimeError(resposta.get("erro", "Falha no OCR"))
        return resposta["dados"]


def _gravar(caminho, dados):
    with projetos.abrir_edicao(caminho) as projeto:
        if revisoes.ha_pendente(projeto.pasta):
            raise ConflitoDeTrava("Há operação pendente; use historico recuperar")
        indice, pid, atual = projetos.resolver_pagina(projeto, None, dados["pid"])
        revisao = projetos.revisao_pagina(projeto, indice, pid, atual)
        if revisao != dados["revisao"]:
            raise ConflitoDeTrava("A página mudou durante o reconhecimento")
        pagina = pagina_de_json(dados["pagina"])
        if pagina.pid != pid:
            raise ValueError("O OCR devolveu outra página")
        pagina.indice = indice
        nova = projetos.revisao_pagina(projeto, indice, pid, pagina)
        resultado = {"pagina": indice + 1, "pid": pid, "revisao_anterior": revisao,
                     "revisao": nova, "gravado": True, "decisoes_caidas": dados["decisoes_caidas"],
                     "modelos": dados.get("modelos")}
        arquivo = revisoes.arquivo_pagina(projeto, pid)
        if atual is None:
            # A primeira leitura usa a gravação atômica de página do domínio.
            projeto.salvar_modelo(pagina)
            resultado["snapshot"] = None
        else:
            identificador = "ocr-" + uuid.uuid4().hex
            resultado["operacao_id"] = identificador
            resultado["snapshot"] = f"{revisoes.PASTA}/{revisoes.chave_de(identificador)}/antes.json"
            depois = revisoes.json_canonico(pagina_para_json(pagina, projeto.ordem.pagina_da_fonte(pagina)))
            assinatura = revisoes.hash_de(revisoes.json_canonico({"pid": pid, "revisao": revisao, "depois": dados["pagina"]}))
            revisoes.preparar(projeto, identificador, assinatura, pid, arquivo.read_bytes(), depois,
                              resultado, "ocr")
            resultado = revisoes.recuperar(projeto)["resultado"]
        return resultado


def _pids_do_intervalo(caminho, inicio, fim, timeout):
    if not 0 < timeout <= 3600 or inicio < 1 or fim < inicio or fim - inicio >= 1000:
        raise ValueError("Intervalo ou timeout OCR inválido")
    with projetos.abrir_consulta(caminho) as projeto:
        if fim > len(projeto.sequencia):
            raise ValueError("Intervalo ultrapassa o livro")
        return [projeto.ordem.pid_em(i) for i in range(inicio - 1, fim)]


def _ler_pagina(caminho, numero, pid, timeout, aplicar, servidor=None):
    dados = _trabalho(caminho, pid, timeout, servidor)
    if aplicar:
        return _gravar(caminho, dados)
    return {"pagina": numero, "pid": pid, "revisao": dados["revisao"],
            "gravado": False, "glifos": len(dados["pagina"]["boxes"]),
            "decisoes_caidas": dados["decisoes_caidas"], "modelos": dados.get("modelos")}


def _mensagem(erro):
    return "Tempo limite do OCR excedido" if isinstance(erro, subprocess.TimeoutExpired) else str(erro)


def executar(caminho, inicio, fim, timeout, aplicar):
    pids = _pids_do_intervalo(caminho, inicio, fim, timeout)
    servidor = _Servidor(caminho)
    try:
        return _executar(caminho, inicio, pids, timeout, aplicar, servidor)
    finally:
        servidor.fechar()


def _executar(caminho, inicio, pids, timeout, aplicar, servidor):
    resultados = []
    for numero, pid in enumerate(pids, inicio):
        print(f"OCR: página {numero} ({len(resultados)}/{len(pids)})", file=sys.stderr, flush=True)
        try:
            resultados.append(_ler_pagina(caminho, numero, pid, timeout, aplicar, servidor))
        except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired, ConflitoDeTrava) as erro:
            return {"concluida": False, "itens": resultados,
                    "erro": {"pagina": numero, "pid": pid, "mensagem": _mensagem(erro)}}
    return {"concluida": True, "itens": resultados, "erro": None}
