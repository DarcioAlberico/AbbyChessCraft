"""Execução do OCR em processo isolado e gravação independente por página."""
import json
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from abbychess.gravacao import ConflitoDeTrava
from abbychess.operacoes import projetos, revisoes
from abbychess.pagina_em_json import pagina_de_json, pagina_para_json


def _trabalho(caminho, pid, timeout):
    with tempfile.TemporaryDirectory(prefix="abby-ocr-") as pasta:
        saida = Path(pasta) / "resultado.json"
        comando = [sys.executable, "-m", "abbychess.operacoes.ocr_worker", str(caminho), str(pid), str(saida)]
        processo = subprocess.Popen(comando, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL)
        try:
            processo.wait(timeout=timeout)
        except BaseException:
            processo.kill()
            processo.wait()
            raise
        if processo.returncode != 0 or not saida.is_file():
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


def _ler_pagina(caminho, numero, pid, timeout, aplicar):
    dados = _trabalho(caminho, pid, timeout)
    if aplicar:
        return _gravar(caminho, dados)
    return {"pagina": numero, "pid": pid, "revisao": dados["revisao"],
            "gravado": False, "glifos": len(dados["pagina"]["boxes"]),
            "decisoes_caidas": dados["decisoes_caidas"], "modelos": dados.get("modelos")}


def _mensagem(erro):
    return "Tempo limite do OCR excedido" if isinstance(erro, subprocess.TimeoutExpired) else str(erro)


def executar(caminho, inicio, fim, timeout, aplicar):
    pids = _pids_do_intervalo(caminho, inicio, fim, timeout)
    resultados = []
    for numero, pid in enumerate(pids, inicio):
        print(f"OCR: página {numero} ({len(resultados)}/{len(pids)})", file=sys.stderr, flush=True)
        try:
            resultados.append(_ler_pagina(caminho, numero, pid, timeout, aplicar))
        except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired, ConflitoDeTrava) as erro:
            return {"concluida": False, "itens": resultados,
                    "erro": {"pagina": numero, "pid": pid, "mensagem": _mensagem(erro)}}
    return {"concluida": True, "itens": resultados, "erro": None}
