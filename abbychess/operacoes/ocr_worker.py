"""Processo isolado de reconhecimento; nunca grava o projeto.

Duas formas: uma página por processo (`main`, com o pid e o arquivo de saída na linha de
comando) ou o lote inteiro num processo só (`--servir`), que carrega os modelos uma vez. No
Aagaard a carga (imports, projeto, rede e base global) leva uns 6,7 s, e a leitura da página uns
15 s: abrir um processo por página gastava um terço do lote em carregar a mesma coisa."""
import json
import sys
from pathlib import Path

try:
    from abbychess import arrumacao, editar_boxes, servidor_de_leitura
    from abbychess.leitor import LeitorDoLivro
    from abbychess.modelo import LIDAS, Pagina
    from abbychess.operacoes import navegacao, projetos
    from abbychess.pagina_em_json import pagina_para_json
except ImportError as erro:
    # A falta do motor (core, pesos) volta ao processo pai no JSON, como as outras falhas.
    _FALTA = erro
else:
    _FALTA = None

#: A linha que diz ao processo pai que o resultado do pedido está no arquivo dele. O resto do
#: que for escrito na saída (avisos de biblioteca) não começa com ela e é ignorado.
PRONTO = "abby-ocr-pronto "


def _pagina_a_ler(projeto, indice, pid, pagina):
    if pagina is not None:
        return pagina.instantaneo()
    entrada = projeto.sequencia.entrada_em(indice)
    nova = Pagina(pid=pid, indice=indice, geometria=entrada.geometria, tamanho=entrada.tamanho)
    nova.zonas = projeto.carregar_zonas(indice)
    return nova


def _leitor(projeto):
    leitor = LeitorDoLivro.com_modelos_globais(projeto.pasta_de_padroes, limiares=projeto.dados.limiares)
    base_total = getattr(leitor.base, "total", 0) if leitor.base is not None else 0
    if leitor.rede is None and not base_total and not leitor.total_de_padroes:
        raise RuntimeError("Nenhum modelo ou padrão OCR está disponível")
    servidor_de_leitura.uma_thread_na_rede()
    return leitor, base_total


def reconhecer(caminho, pid, leitores=None):
    """A página lida, sem gravar. `leitores` guarda o leitor carregado entre as páginas do lote."""
    if _FALTA is not None:
        raise _FALTA
    leitores = {} if leitores is None else leitores
    with projetos.abrir_consulta(caminho) as projeto:
        indice, pid, pagina = projetos.resolver_pagina(projeto, None, pid)
        revisao = projetos.revisao_pagina(projeto, indice, pid, pagina)
        pagina = _pagina_a_ler(projeto, indice, pid, pagina)
        imagem = navegacao.imagem_da_pagina(projeto, indice)
        if "leitor" not in leitores:
            leitores["leitor"] = _leitor(projeto)
        leitor, base_total = leitores["leitor"]
        marcados = editar_boxes.a_manter_na_releitura(pagina.boxes, pagina.estado in LIDAS)
        regua = projeto.resumo.regua_do_negrito(sem_o_pid=pid)
        lida = servidor_de_leitura.ler_pagina(
            imagem, list(pagina.zonas), marcados, leitor, regua_do_livro=regua,
            vocabulario=projeto.resumo.vocabulario_do_livro(sem_o_pid=pid),
            idioma=projeto.dados.idioma)
        caidas = arrumacao.aplicar_lida(pagina, lida, projeto.dados.chave_das_pecas, tamanho=imagem.size)
        return {"pid": pid, "revisao": revisao, "pagina": pagina_para_json(pagina), "decisoes_caidas": caidas,
                "modelos": {"rede": leitor.rede is not None, "amostras_globais": base_total,
                            "padroes_livro": leitor.total_de_padroes}}


def _atender(caminho, pid, saida, leitores):
    try:
        resultado = {"ok": True, "dados": reconhecer(caminho, pid, leitores)}
    except Exception as erro:
        resultado = {"ok": False, "erro": f"{type(erro).__name__}: {erro}"}
    Path(saida).write_text(json.dumps(resultado, ensure_ascii=False, allow_nan=False), encoding="utf-8")


def servir(caminho, entrada=None, saida=None):
    """Atende os pedidos do lote, um por linha (`{"pid": ..., "saida": ...}`), até a entrada
    fechar; depois de cada um, a linha `PRONTO` com o arquivo do resultado."""
    entrada = sys.stdin if entrada is None else entrada
    saida = sys.stdout if saida is None else saida
    leitores = {}
    for linha in entrada:
        if not linha.strip():
            continue
        pedido = json.loads(linha)
        _atender(caminho, int(pedido["pid"]), pedido["saida"], leitores)
        saida.write(PRONTO + pedido["saida"] + "\n")
        saida.flush()


def main():
    if sys.argv[1:2] == ["--servir"]:
        servir(sys.argv[2])
        return
    caminho, pid, saida = sys.argv[1:]
    _atender(caminho, int(pid), saida, None)


if __name__ == "__main__":
    main()
