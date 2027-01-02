"""As ações, a barra e os menus da janela principal, e quando cada ação vale.

Cada ação chama um comando de controlador (`abbychess.controlador`) ou um método da
janela que abre um diálogo antes. Os atalhos vêm de `abbychess/atalhos.yaml`, pelo id da ação
(`app/teclado.py`): só os de `desde_passo` até o passo do programa têm tecla.
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QLabel, QSpinBox, QToolBar

from abbychess.app import conferencia_na_janela, correcao_na_janela, icones, snip_na_imagem, teclado


def montar(janela) -> None:
    """Cria as ações (`janela.acao_*`), a barra principal e os menus."""
    j, p, livro = janela, janela.pagina, janela.livro
    acao = teclado.acao
    barra = QToolBar("Principal")
    barra.setObjectName("barra_principal")
    barra.setMovable(False)
    barra.setIconSize(QSize(20, 20))            # com a margem do botão, o alvo de 24 px
    j.addToolBar(barra)

    # --- Projeto e Editar ----------------------------------------------------------
    j.acao_novo = acao(j, "novo_projeto", j.novo_projeto, texto="Novo projeto…", barra=barra)
    j.acao_abrir = acao(j, "abrir_projeto", j.abrir_projeto, texto="Abrir projeto…", barra=barra)
    j.acao_exportar = acao(j, "exportar", j.exportar, texto="Exportar…")
    j.acao_modo_edicao_texto = acao(
        j, "modo_edicao_texto", getattr(j, "abrir_modo_edicao_texto", lambda: None),
        texto="Modo de Edição de Texto")
    j.acao_localizar = acao(j, "localizar", j.localizar, texto="Localizar…")
    j.acao_proxima_ocorrencia = acao(j, "proxima_ocorrencia", j.proxima_ocorrencia)
    j.acao_ocorrencia_anterior = acao(j, "ocorrencia_anterior", j.ocorrencia_anterior)
    j.acao_todas_em_resultados = acao(j, "todas_em_resultados", j.todas_em_resultados)
    j.acao_buscar_glifo = teclado.sem_atalho(j, "Buscar glifo…", j.buscar_glifo)
    j.acao_substituir = acao(j, "substituir", j.substituir, texto="Substituir…")
    j.acao_galeria = acao(j, "galeria_do_caractere", lambda: j.abrir_galeria(),
                          texto="Galeria do caractere")
    j.acao_opcoes = acao(j, "opcoes", j.opcoes, texto="Opções…")
    j.acao_sair = acao(j, "sair", j.close, texto="Sair")
    j.acao_cancelar_lote = acao(j, "cancelar_lote", livro.cancelar, texto="Cancelar o lote")
    j.acao_retomar_lote = acao(j, "retomar_lote", j.retomar_lote, texto="Retomar o lote")
    j.acao_desfazer = acao(j, "desfazer", j.desfazer)
    j.acao_refazer = acao(j, "refazer", j.refazer)
    barra.addSeparator()

    # --- Página e livro ------------------------------------------------------------
    j.acao_anterior = acao(j, "pagina_anterior", lambda: p.navegador.vizinha(-1),
                           texto="Página anterior", barra=barra)
    j.seletor = QSpinBox()
    j.seletor.setMinimum(1)
    j.seletor.setKeyboardTracking(False)
    j.seletor.setAccessibleName("Página aberta")
    j.seletor.valueChanged.connect(lambda valor: j.ir_para_pagina(valor - 1))
    barra.addWidget(j.seletor)
    j.total_de_paginas = QLabel(" de 0 ")
    barra.addWidget(j.total_de_paginas)
    j.acao_seguinte = acao(j, "pagina_seguinte", lambda: p.navegador.vizinha(+1),
                           texto="Página seguinte", barra=barra)
    j.acao_primeira = acao(j, "primeira_pagina", p.navegador.primeira, texto="Primeira página")
    j.acao_ultima = acao(j, "ultima_pagina", p.navegador.ultima, texto="Última página")
    j.acao_ir_para = acao(j, "ir_para_pagina", j.ir_para_a_pagina_pedida,
                          texto="Ir para a página…")
    j.acao_voltar_visita = acao(j, "voltar_visita", p.navegador.voltar_visita,
                                texto="Página visitada antes")
    j.acao_avancar_visita = acao(j, "avancar_visita", p.navegador.avancar_visita,
                                 texto="Página visitada depois")
    j.acao_rolar_acima = acao(j, "rolar_tela_acima", lambda: j.visor.rolar_tela(-1),
                              widgets=[j.visor])
    j.acao_rolar_abaixo = acao(j, "rolar_tela_abaixo", lambda: j.visor.rolar_tela(+1),
                               widgets=[j.visor])
    barra.addSeparator()
    j.acao_reconhecer = acao(j, "reconhecer_pagina", j.reconhecer,
                             texto="Reconhecer página", barra=barra)
    j.acao_reler = acao(j, "reler_pendentes", lambda: p.leitura.reler_pendentes(),
                        texto="Reler pendentes", barra=barra)
    j.acao_lote = acao(j, "reconhecer_livro", j.reconhecer_livro, texto="Reconhecer o livro…")
    j.acao_proximo_do_livro = acao(j, "proxima_pagina_pendente", livro.proximo_pendente,
                                   texto="Próxima página com pendentes")
    j.acao_verificada = acao(j, "pagina_verificada", j.verificar_pagina,
                             texto="Página verificada (abre a próxima)")
    j.acao_antes_do_lote = acao(j, "voltar_antes_do_lote", j.voltar_ao_antes_do_lote,
                                texto="Voltar ao estado antes do lote…")
    # As operações de página (§12.4, passo L): sem tecla, no menu Página e na gaveta.
    j.acao_mover_paginas = teclado.sem_atalho(j, "Mover páginas…", lambda: j.mover_paginas())
    j.acao_apagar_paginas = teclado.sem_atalho(j, "Apagar páginas…", lambda: j.apagar_paginas())
    j.acao_inserir_paginas = teclado.sem_atalho(j, "Inserir páginas…", j.inserir_paginas)
    j.acao_paginas_apagadas = teclado.sem_atalho(j, "Páginas apagadas…", j.paginas_apagadas)
    # No perfil de teclado sem tecla padrão (Ctrl+Shift+< e > dependem do teclado, ABNT2):
    # a tecla se atribui em Ferramentas › Teclado.
    j.acao_girar_a_direita = acao(j, "girar_a_direita", lambda: j.girar_a_direita(),
                                  texto="Girar à direita")
    j.acao_girar_a_esquerda = acao(j, "girar_a_esquerda", lambda: j.girar_a_esquerda(),
                                   texto="Girar à esquerda")
    j.acao_girar_paginas = teclado.sem_atalho(j, "Girar páginas…", lambda: j.girar_paginas())
    j.acao_cortar_paginas = teclado.sem_atalho(j, "Cortar páginas…", lambda: j.cortar_paginas())
    j.acao_tirar_o_corte = teclado.sem_atalho(j, "Tirar o corte…", lambda: j.tirar_o_corte())
    j.acao_tirar_as_borrachas = teclado.sem_atalho(j, "Tirar a borracha…",
                                                   lambda: j.tirar_as_borrachas())
    j.acao_tirar_as_coordenadas = teclado.sem_atalho(j, "Tirar as coordenadas…",
                                                     lambda: j.tirar_as_coordenadas())
    j.acao_dividir_paginas = teclado.sem_atalho(j, "Dividir páginas…",
                                                lambda: j.dividir_paginas())
    j.acao_endireitar_paginas = teclado.sem_atalho(j, "Endireitar páginas…",
                                                   lambda: j.endireitar_paginas())
    j.acoes_de_paginas = (j.acao_mover_paginas, j.acao_apagar_paginas, j.acao_inserir_paginas,
                          j.acao_paginas_apagadas, j.acao_girar_a_direita,
                          j.acao_girar_a_esquerda, j.acao_girar_paginas, j.acao_cortar_paginas,
                          j.acao_tirar_o_corte, j.acao_tirar_as_borrachas,
                          j.acao_tirar_as_coordenadas, j.acao_dividir_paginas,
                          j.acao_endireitar_paginas)
    barra.addSeparator()

    # --- A fila ----------------------------------------------------------------
    j.acao_proximo_da_fila = acao(j, "proximo_da_fila", lambda: j.fila.andar(+1),
                                  texto="Próximo da fila")
    j.acao_anterior_da_fila = acao(j, "anterior_da_fila", lambda: j.fila.andar(-1),
                                   texto="Anterior da fila")
    j.acao_fila_lances = acao(j, "fila_lances", j.fila.ir_aos_lances, texto="Fila Lances")
    j.acao_relatorio_de_lances = acao(j, "relatorio_de_lances", j.relatorio_de_lances,
                                      texto="Relatório de lances")
    j.acao_corrigir_lances = acao(j, "corrigir_lances", j.correcao.corrigir,
                                  texto="Corrigir os lances quebrados")
    j.acao_corrigir_lances.setToolTip(correcao_na_janela.DICA)
    j.acao_conferir_com_motor = acao(j, "conferir_com_motor", j.conferencia_com_motor.conferir,
                                     texto="Conferir mates e avaliações")
    j.acao_conferir_com_motor.setToolTip(conferencia_na_janela.DICA)
    j.acao_lances_suspeitos = acao(j, "lances_suspeitos", j.conferencia_com_motor.procurar_suspeitos,
                                   texto="Procurar lances suspeitos")
    j.acao_lances_suspeitos.setToolTip(conferencia_na_janela.DICA_DOS_SUSPEITOS)
    j.acao_ler_como_texto = acao(j, "ler_como_texto", lambda: p.leitura.ler_como_texto(),
                                 texto="Ler como texto")
    j.acao_listar_as_imagens = acao(j, "listar_as_imagens", j.listar_as_tratadas_como_imagem,
                                    texto="Páginas tratadas como imagem")
    j.acao_ciclar_fila = acao(j, "ciclar_modo_da_fila", j.fila.ciclar,
                              texto="Modo seguinte da fila")
    j.acao_escopo_da_fila = acao(j, "alternar_escopo_da_fila", j.fila.alternar_escopo,
                                 texto="Escopo da fila: página ou livro")
    j.acao_diagramas = acao(j, "proximo_diagrama", lambda: j.conferencia.proximo_do_livro(),
                            texto="Próximo diagrama por conferir")
    j.acao_diagramas.setToolTip("O próximo diagrama do livro ainda não conferido (o desta "
                                "página primeiro); também abre com um clique no diagrama.")
    # O editor Diagrama do Inspetor (§10): valem com o foco dentro dele.
    editor = [j.editor_diagrama]
    j.acao_conferir_diagrama = acao(j, "conferir_diagrama", j.editor_diagrama.confirmar,
                                    widgets=editor)
    j.acao_diagrama_anterior = acao(j, "diagrama_anterior", lambda: j.editor_diagrama.ir(-1),
                                    widgets=editor)
    j.acao_lado_brancas = acao(j, "lado_brancas", lambda: j.editor_diagrama.definir_lado("w"),
                               widgets=editor)
    j.acao_lado_pretas = acao(j, "lado_pretas", lambda: j.editor_diagrama.definir_lado("b"),
                              widgets=editor)
    j.acao_aceitar_dos_lances = acao(j, "aceitar_dos_lances", j.editor_diagrama.pelos_lances.aceitar,
                                     widgets=editor)
    j.acao_diagrama_seguinte = acao(j, "diagrama_seguinte", lambda: j.editor_diagrama.ir(+1),
                                    widgets=editor)
    j.acao_verificar = acao(j, "fila_em_palavras", lambda: j.fila.definir("palavras"),
                            texto="Verificação de texto (fila de palavras)")

    # --- Exibir: arranjos, painéis, foco, zoom -------------------------------------------
    j.acao_so_imagem = acao(j, "arranjo_so_imagem", lambda: j.arranjar("so_imagem"),
                            texto="Só a Imagem")
    j.acao_lado_a_lado = acao(j, "arranjo_lado_a_lado", lambda: j.arranjar("lado_a_lado"),
                              texto="Lado a lado")
    j.acao_empilhado = acao(j, "arranjo_empilhado", lambda: j.arranjar("empilhado"),
                            texto="Empilhado")
    j.acao_so_vista = acao(j, "arranjo_so_vista", lambda: j.arranjar("so_vista"),
                           texto="Só a vista direita")
    j.acao_paginas = acao(j, "mostrar_paginas", j.alternar_paginas, texto="Páginas")
    j.acoes_de_foco = [acao(j, f"foco_{nome}", lambda _=False, n=n: j.focar(n), texto=texto)
                       for n, (nome, texto) in enumerate(
                           (("paginas", "Ir às Páginas"), ("imagem", "Ir à Imagem"),
                            ("vista", "Ir à vista direita (de novo: a aba seguinte)"),
                            ("inspetor", "Ir ao Inspetor"), ("resultados", "Ir a Resultados")),
                           start=1)]
    j.acao_foco_linha = acao(j, "foco_linha", j.focar_linha, texto="Ir à Linha")
    j.acao_painel_seguinte = acao(j, "painel_seguinte", lambda: j.focar_vizinho(+1),
                                  texto="Painel seguinte")
    j.acao_painel_anterior = acao(j, "painel_anterior", lambda: j.focar_vizinho(-1),
                                  texto="Painel anterior")
    j.acao_teclado = teclado.sem_atalho(j, "Teclado…", j.configurar_teclado)
    j.acao_teclado.setToolTip("O perfil de teclado (padrão ou FineReader) e a troca de atalhos")
    j.caixa_de_zoom.valueChanged.connect(lambda valor: j.visor.definir_zoom(valor / 100))
    # O Enter na caixa devolve o foco ao visor (os atalhos voltam). Não pelo editingFinished,
    # que também vem quando a caixa perde o foco: roubaria o clique dado noutro campo.
    j.caixa_de_zoom.lineEdit().returnPressed.connect(lambda: j.visor.setFocus())
    j.acao_seguir = acao(j, "seguir", lambda: None, texto="Seguir o item atual", marcavel=True)
    j.acao_seguir.setChecked(True)
    imagem_e_glifo = [j.visor, j.treino]        # o zoom vale também com o foco no treino
    com_o_documento = [*imagem_e_glifo, j.texto]   # e, no Documento, muda o corpo
    j.acao_ajustar = acao(j, "zoom_pagina", j.zoom_padrao, texto="Página inteira",
                          widgets=com_o_documento, barra=barra)
    teclado.dica(j.acao_ajustar, "Página inteira na Imagem; no Documento, o corpo padrão "
                                 "({zoom_pagina})")
    j.acao_zoom_mais = acao(j, "zoom_mais", j.aproximar, texto="Aproximar",
                            widgets=com_o_documento)
    j.acao_zoom_menos = acao(j, "zoom_menos", j.afastar, texto="Afastar",
                             widgets=com_o_documento)
    j.acao_zoom_largura = acao(j, "zoom_largura", lambda: j.zoom_de_pagina(j.visor.zoom_largura),
                               texto="Largura da página", widgets=com_o_documento)
    j.acao_zoom_100 = acao(j, "zoom_100", lambda: j.zoom_de_pagina(j.visor.zoom_100),
                           texto="100%", widgets=com_o_documento)
    j.acao_zoom_item = acao(j, "zoom_item", lambda: j.zoom_de_pagina(j.visor.zoom_item),
                            texto="Zoom no item atual", widgets=com_o_documento)
    j.acao_origem = acao(j, "mostrar_origem", j.visor.definir_origem,
                         texto="Mostrar a origem das leituras", widgets=[j.visor],
                         marcavel=True)
    j.acao_padroes = teclado.sem_atalho(j, "Padrões do livro",
                                        lambda: j.vista.setCurrentWidget(j.padroes))
    teclado.dica(j.acao_padroes, "Padrões do livro ({foco_vista} de novo cicla as abas)")
    j.acao_fechar = acao(j, "fechar_sobreposicao", j.fechar_sobreposicao,
                         texto="Fechar o que está por cima")
    j.acao_linha = acao(j, "mostrar_linha", j.alternar_linha, texto="Linha", marcavel=True)
    j.acao_linha.setChecked(True)
    j.linha.acoes_do_menu.append(j.acao_linha)        # o menu de contexto da Linha (§3.2)
    j.acao_margens = acao(j, "ocultar_cabecalhos", j.texto.alternar_margens,
                          texto="Cabeçalhos e rodapés", widgets=[j.texto], marcavel=True)
    j.acao_margens.setChecked(True)
    j.acao_realce = teclado.sem_atalho(j, "Realce", j.texto.definir_realce)
    j.acao_realce.setCheckable(True)
    j.acao_realce.setChecked(True)
    j.acao_realce.setToolTip("Baixa confiança, fora do léxico, virtual e aguardando leitura")
    for q in (j.acao_realce, j.acao_margens):
        j.barra_do_documento.addAction(q)

    # --- Ferramentas -------------------------------------------------------------
    j.acao_modo_treino = acao(j, "marcar_glifo", j.modo_treino,
                              texto="Marcar glifo à mão", barra=barra, marcavel=True)
    teclado.dica(j.acao_modo_treino, "Marcar glifo à mão ({marcar_glifo}): arraste na página "
                                     "para marcar um glifo; Ctrl+clique junta glifos na seleção.")
    j.acao_areas = acao(j, "modo_areas", j.modo_areas, texto="Editor de áreas",
                        barra=barra, marcavel=True)
    teclado.dica(j.acao_areas, "Editor de áreas ({modo_areas}): arraste para desenhar uma área; "
                               "arraste dentro dela para mover e na borda para esticar. A "
                               "letra da função a troca (T, H, C, R, P, N, L, D, I, X; o botão "
                               "direito mostra a lista), Del apaga.")
    j.acao_borracha = acao(j, "borracha", j.modo_borracha, texto="Borracha", barra=barra,
                           marcavel=True)
    teclado.dica(j.acao_borracha, "Borracha ({borracha}): arraste em volta de uma mancha do "
                                  "scanner para apagá-la da imagem, com o glifo lido nela; "
                                  "{desfazer} devolve os dois, e Página › Tirar a borracha… "
                                  "volta a imagem como era.")
    j.acao_snip = acao(j, "snip", j.modo_snip, texto="Snip", barra=barra, marcavel=True)
    teclado.dica(j.acao_snip, "Snip ({snip}): arraste em volta de cada pedaço da página na "
                              "ordem em que ela se lê; Enter aplica, Backspace tira o último, "
                              "ou desligue o Snip para gravar automaticamente; "
                              "{fechar_sobreposicao} cancela. Cada pedaço vira uma área, e o "
                              "Documento passa a ler nessa ordem; {desfazer} desfaz. A seta "
                              "ao lado escolhe a função dos próximos pedaços (capítulo, "
                              "título, título do diagrama, legenda…).")
    snip_na_imagem.montar_o_menu(j, barra)
    # Com o Snip ligado, o Delete tira o pedaço escolhido (sem escolha, o último). Só fica
    # habilitada com ele ligado (`redesenhar_o_snip`): no modo Áreas o Delete apaga a área.
    j.acao_snip_tirar = acao(j, "snip_tirar_pedaco", j.snip.tirar, widgets=[j.visor])
    j.acao_snip_tirar.setEnabled(False)
    j.acao_areas_auto = acao(j, "areas_automaticas", j.areas.automaticas,
                             texto="Refazer as áreas automáticas")
    j.acao_reconhecer_zona = acao(j, "reconhecer_zona", j.areas.reconhecer_atual,
                                  widgets=[j.visor])
    j.acao_ordenar_areas = acao(j, "ordenar_areas", j.areas.iniciar_ordenacao,
                                widgets=[j.visor])
    j.acao_salvar_modelo_areas = acao(j, "salvar_modelo_areas", j.areas.salvar_modelo,
                                      widgets=[j.visor])
    j.acao_aplicar_modelo_areas = acao(j, "aplicar_modelo_areas", j.aplicar_modelo_de_areas,
                                       widgets=[j.visor])
    funcoes = (("funcao_texto", "texto"), ("funcao_capitulo", "capitulo"),
               ("funcao_titulo", "titulo"), ("funcao_subtitulo", "subtitulo"),
               ("funcao_cabecalho", "cabecalho"),
               ("funcao_rodape", "rodape"), ("funcao_numero", "numero_de_pagina"),
               ("funcao_nota", "nota"), ("funcao_titulo_do_diagrama", "titulo_do_diagrama"),
               ("funcao_legenda", "legenda"), ("funcao_diagrama", "diagrama"),
               ("funcao_imagem", "figura"), ("funcao_tabela", "tabela"),
               ("funcao_ignorar", "ignorar"))
    j.acoes_das_funcoes = [acao(j, id_, lambda _=False, f=f: j.areas.trocar_funcao_atual(f),
                                widgets=[j.visor]) for id_, f in funcoes]
    # O tipo da zona por Ctrl+1…5, como no FineReader (só nesse perfil, passo K).
    tipos = (("tipo_texto", "texto"), ("tipo_diagrama", "diagrama"), ("tipo_tabela", "tabela"),
             ("tipo_imagem", "figura"), ("tipo_ignorar", "ignorar"))
    j.acoes_dos_tipos = [acao(j, id_, lambda _=False, f=f: j.areas.trocar_funcao_atual(f),
                              widgets=[j.visor]) for id_, f in tipos]

    # --- O Glifo e a Palavra (escopos de painel) -----------------------------------------
    t, campo = j.treino, j.treino.campo
    j.acao_ensinar = acao(j, "ensinar", t.pedir_ensinar, texto="Ensinar padrão", widgets=[campo])
    j.acao_so_corrigir = acao(j, "so_corrigir", t.pedir_so_corrigir,
                              texto="Só esta ocorrência", widgets=[campo])
    j.acao_ensinar_em_lote = acao(j, "ensinar_em_lote", t.pedir_ensinar_em_lote,
                                  texto="Ensinar e corrigir em lote", widgets=[campo])
    t.ensinar_em_lote.connect(p.leitura.ensinar_em_lote)
    j.acao_descartar = acao(j, "descartar_box", t.pedir_descartar, texto="Não é caractere",
                            widgets=[t])
    j.acao_dividir = acao(j, "dividir", t.pedir_dividir, texto="Dividir o glifo", widgets=[t])
    j.acao_juntar_seguinte = acao(j, "juntar_seguinte", lambda: j.treino.pedir_juntar(+1),
                                  widgets=[t])
    j.acao_juntar_anterior = acao(j, "juntar_anterior", lambda: j.treino.pedir_juntar(-1),
                                  widgets=[t])
    bordas = (("borda_direita_esq", (0, 0, -1, 0)), ("borda_direita_dir", (0, 0, 1, 0)),
              ("borda_baixo_cima", (0, 0, 0, -1)), ("borda_baixo_baixo", (0, 0, 0, 1)),
              ("borda_esquerda_esq", (-1, 0, 0, 0)), ("borda_esquerda_dir", (1, 0, 0, 0)),
              ("borda_topo_cima", (0, -1, 0, 0)), ("borda_topo_baixo", (0, 1, 0, 0)))
    j.acoes_das_bordas = [acao(j, id_, lambda _=False, d=d: j.treino.pedir_ajustar(*d),
                               widgets=[j.visor, campo]) for id_, d in bordas]
    for q in (j.acao_ensinar, j.acao_so_corrigir, j.acao_ensinar_em_lote, j.acao_descartar,
              *j.acoes_das_bordas):
        campo.teclas.ligar(q)                   # no campo, a tecla é dele (exceção 6, §3.4)
    j.acao_paleta = acao(j, "paleta", j.abrir_paleta, texto="Símbolos…",
                         widgets=[t, j.texto, j.galeria])
    _documento(j)
    palavra = j.verificacao.campo
    j.acao_corrigir_palavra = acao(j, "corrigir_palavra", j.verificacao.pedir_corrigir,
                                   widgets=[j.verificacao])
    j.acao_ensinar_palavra = acao(j, "corrigir_e_ensinar_palavra", j.verificacao.pedir_ensinar,
                                  widgets=[j.verificacao])
    j.acao_sugestao_do_lance = acao(j, "sugestao_do_lance", j.verificacao.opcoes.proxima,
                                    widgets=[j.verificacao])
    for q in (j.acao_corrigir_palavra, j.acao_ensinar_palavra, j.acao_sugestao_do_lance):
        palavra.teclas.ligar(q)
    j.acao_ignorar = acao(j, "ignorar_palavra", j.verificacao.pedir_ignorar_todas,
                          widgets=[j.verificacao])
    j.acao_adicionar = acao(j, "adicionar_ao_lexico", j.verificacao.pedir_adicionar,
                            widgets=[j.verificacao])

    _menus(j)


def _documento(j) -> None:
    """As teclas da edição no Documento (§6.3, §6.4, passo D1). Enter, Shift+Enter, Ctrl+Z e
    Ctrl+Y são do `QTextEdit`: a vista as entrega às ações (a exceção "redireciona")."""
    acao, d = teclado.acao, j.texto
    j.acao_confirmar = acao(j, "confirmar_e_avancar",
                            lambda: j.confirmar_no_documento(avancar=True), widgets=[d])
    j.acao_confirmar_sem_avancar = acao(j, "confirmar_sem_avancar", j.confirmar_no_documento,
                                        widgets=[d])
    j.acao_ensinar_no_documento = acao(j, "ensinar_no_documento",
                                       lambda: j.confirmar_no_documento(ensinar=True),
                                       widgets=[d])
    j.acao_novo_paragrafo = acao(j, "novo_paragrafo", j.novo_paragrafo, widgets=[d])
    j.acao_aceitar_sugestao = acao(j, "aceitar_sugestao", j.aceitar_sugestao_no_documento,
                                   widgets=[d])
    j.acao_gemma_no_documento = teclado.sem_atalho(
        j, "Perguntar ao Gemma sobre a seleção", lambda: j.perguntar_ao_gemma_pela_selecao(True))
    j.acao_gemma_na_imagem = teclado.sem_atalho(
        j, "Perguntar ao Gemma sobre a seleção", lambda: j.perguntar_ao_gemma_pela_selecao(False))
    d.acoes_do_menu = [j.acao_aceitar_sugestao, j.acao_gemma_no_documento]
    j.visor.acoes_do_menu_do_box = [j.acao_gemma_na_imagem]
    d.antes_do_menu = j._sugestao_no_menu
    j.acao_negrito = acao(j, "negrito", lambda: j.alternar_estilo("negrito"), widgets=[d])
    j.acao_italico = acao(j, "italico", lambda: j.alternar_estilo("italico"), widgets=[d])
    j.acao_sublinhado = acao(j, "sublinhado", lambda: j.alternar_estilo("sublinhado"),
                             widgets=[d])
    j.acoes_das_figurinas = [acao(j, id_, lambda _=False, f=f: j.inserir_figurina(f),
                                  widgets=[d, j.treino, j.galeria])
                             for id_, f in (("figurina_rei", "♔"), ("figurina_dama", "♕"),
                                            ("figurina_torre", "♖"), ("figurina_bispo", "♗"),
                                            ("figurina_cavalo", "♘"), ("figurina_peao", "♙"))]
    for q in (j.acao_confirmar, j.acao_confirmar_sem_avancar, j.acao_novo_paragrafo,
              j.acao_negrito, j.acao_italico, j.acao_sublinhado,
              j.acao_desfazer, j.acao_refazer):
        d.teclas.ligar(q)


def _encher(menu, acoes) -> None:
    """As ações no menu, na ordem; None é um separador."""
    for acao in acoes:
        menu.addSeparator() if acao is None else menu.addAction(acao)


def _menus(j) -> None:
    menu = j.menuBar().addMenu("&Projeto")
    _encher(menu, (j.acao_novo, j.acao_abrir))
    j.menu_recentes = menu.addMenu("Recentes")
    j.menu_recentes.aboutToShow.connect(j.encher_os_recentes)
    _encher(menu, (None, j.acao_exportar, None, j.acao_lote, j.acao_cancelar_lote,
                   j.acao_retomar_lote, None, j.acao_sair))
    menu = j.menuBar().addMenu("&Editar")
    _encher(menu, (j.acao_desfazer, j.acao_refazer,
                   None,                        # localizar (§7.1)
                   j.acao_localizar, j.acao_substituir, j.acao_proxima_ocorrencia,
                   j.acao_ocorrencia_anterior, j.acao_todas_em_resultados, j.acao_buscar_glifo,
                   j.acao_galeria,
                   None,                        # a sessão do Documento (§6.3)
                   j.acao_confirmar, j.acao_confirmar_sem_avancar, j.acao_ensinar_no_documento,
                   j.acao_aceitar_sugestao,
                   j.acao_novo_paragrafo, j.acao_negrito, j.acao_italico,
                   j.acao_sublinhado,
                   None,
                   j.acao_paleta))
    _encher(menu.addMenu("Figurinas"), j.acoes_das_figurinas)
    _encher(j.menuBar().addMenu("P&ágina"),
            (j.acao_anterior, j.acao_seguinte, j.acao_primeira, j.acao_ultima,
             j.acao_ir_para, j.acao_voltar_visita, j.acao_avancar_visita, None,
             j.acao_reconhecer, j.acao_reler, j.acao_ler_como_texto, j.acao_verificada,
             j.acao_antes_do_lote,
             None, *j.acoes_de_paginas[:4], None, *j.acoes_de_paginas[4:], None,
             j.acao_proximo_da_fila, j.acao_anterior_da_fila, j.acao_fila_lances,
             j.acao_ciclar_fila,
             j.acao_escopo_da_fila, j.acao_proximo_do_livro, j.acao_diagramas))
    _encher(j.menuBar().addMenu("E&xibir"),
            (j.acao_lado_a_lado, j.acao_empilhado, j.acao_so_imagem, j.acao_so_vista,
             None, j.acao_paginas, j.doca_inspetor.toggleViewAction(),
             j.doca_resultados.toggleViewAction(), j.acao_linha, j.acao_padroes, None,
             j.acao_realce, j.acao_margens, None, *j.acoes_de_foco,
             None, j.acao_ajustar, j.acao_zoom_largura, j.acao_zoom_100, j.acao_zoom_item,
             j.acao_zoom_mais, j.acao_zoom_menos, j.acao_origem, j.acao_seguir))
    j.menu_ferramentas = j.menuBar().addMenu("&Ferramentas")
    _encher(j.menu_ferramentas,
            (j.acao_modo_treino, j.acao_areas, j.acao_borracha, j.acao_snip,
             j.acao_areas_auto,
             j.acao_reconhecer_zona, j.acao_ordenar_areas,
             j.acao_salvar_modelo_areas, j.acao_aplicar_modelo_areas,
             j.acao_modo_edicao_texto, j.acao_verificar, j.acao_relatorio_de_lances,
             j.acao_corrigir_lances, j.acao_conferir_com_motor, j.acao_lances_suspeitos,
             j.acao_listar_as_imagens, None,
             j.acao_lote, None,
             j.acao_opcoes, j.acao_teclado))
    menu = j.menuBar().addMenu("Aj&uda")
    menu.addAction("Atalhos do teclado", j.mostrar_atalhos)
    menu.addAction("Sobre o AbbyChessCraft", j.sobre)
    icones.aplicar(j)                            # Lucide, na cor do tema (§18.5)
    barra = j.findChild(QToolBar, "barra_principal")
    for q in (j.acao_reconhecer, j.acao_reler):  # os dois comandos principais, com o nome
        barra.widgetForAction(q).setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)


def atualizar(janela) -> None:
    """Aplica nas ações o estado da janela (`estado_da_janela.calcular`): quem decide é ele."""
    from abbychess import estado_da_janela as ej

    j = janela
    vista = ej.Vista(areas_ligadas=j.acao_areas.isChecked(), area_atual=j.areas.atual is not None,
                     tem_zonas=bool(j.areas.zonas), tem_modelo=j.areas.modelo is not None,
                     sessao=j.texto.tem_sessao, pode_reaplicar=j.texto.pode_reaplicar,
                     no_diagrama=j.editor_diagrama.aberto and j.editor_diagrama.isVisible(),
                     snip_desfaz=j.snip.pode_desfazer, snip_refaz=j.snip.pode_refazer)
    estado = ej.calcular(j.pagina, j.livro, vista)
    for nome, motivo in estado.habilitadas.items():
        alvo = getattr(j, nome)
        for q in alvo if isinstance(alvo, (list, tuple)) else (alvo,):
            q.setEnabled(motivo is None)
    for q, (motivo, dica) in zip(j.acoes_de_paginas, estado.paginas):
        q.setEnabled(motivo is None)
        q.setToolTip(dica)
    j.paginas.paginas_mudam = estado.paginas_mudam
    j.paginas.botao_aumentar_amostra.setEnabled(j.acao_lote.isEnabled())
    j.acao_desfazer.setText(estado.texto_do_desfazer)
    j.acao_refazer.setText(estado.texto_do_refazer)
