"""Processo isolado de reconhecimento; nunca grava o projeto."""
import json
import sys
from pathlib import Path


def reconhecer(caminho, pid):
    from abbychess import arrumacao, editar_boxes, servidor_de_leitura
    from abbychess.leitor import LeitorDoLivro
    from abbychess.modelo import LIDAS, Pagina
    from abbychess.operacoes import consulta, navegacao, projetos
    from abbychess.pagina_em_json import pagina_para_json

    with projetos.abrir_consulta(caminho) as projeto:
        indice, pid, pagina = projetos.resolver_pagina(projeto, None, pid)
        revisao = consulta.revisao_pagina(projeto, indice, pid, pagina)
        entrada = projeto.sequencia.entrada_em(indice)
        if pagina is None:
            pagina = Pagina(pid=pid, indice=indice, geometria=entrada.geometria, tamanho=entrada.tamanho)
            pagina.zonas = projeto.carregar_zonas(indice)
        else:
            pagina = pagina.instantaneo()
        imagem = navegacao.imagem_da_pagina(projeto, indice)
        leitor = LeitorDoLivro.com_modelos_globais(projeto.pasta_de_padroes, limiares=projeto.dados.limiares)
        base_total = getattr(leitor.base, "total", 0) if leitor.base is not None else 0
        if leitor.rede is None and not base_total and not leitor.total_de_padroes:
            raise RuntimeError("Nenhum modelo ou padrão OCR está disponível")
        marcados = editar_boxes.a_manter_na_releitura(pagina.boxes, pagina.estado in LIDAS)
        regua = projeto.resumo.regua_do_negrito(sem_o_pid=pid)
        lida = servidor_de_leitura.ler_pagina(imagem, list(pagina.zonas), marcados, leitor,
                                              regua_do_livro=regua)
        caidas = arrumacao.aplicar_lida(pagina, lida, projeto.dados.chave_das_pecas, tamanho=imagem.size)
        return {"pid": pid, "revisao": revisao, "pagina": pagina_para_json(pagina), "decisoes_caidas": caidas,
                "modelos": {"rede": leitor.rede is not None, "amostras_globais": base_total,
                            "padroes_livro": leitor.total_de_padroes}}


def main():
    caminho, pid, saida = sys.argv[1:]
    try:
        resultado = {"ok": True, "dados": reconhecer(caminho, int(pid))}
    except Exception as erro:
        resultado = {"ok": False, "erro": f"{type(erro).__name__}: {erro}"}
    Path(saida).write_text(json.dumps(resultado, ensure_ascii=False, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main()
