# Roadmap: o modo de edição de texto

Versão 0.2, de 2026-12-13. Plano de execução da `docs/SPEC-modo-edicao-texto.md`: um espaço editorial à parte do modo OCR, com a página impressa à esquerda e um editor rico à direita, para reorganizar, formatar e exportar o livro em DOCX, HTML, EPUB e PDF sem tocar na leitura corrigida.

**Como marcar.** Cada caixa `- [ ]` é uma coisa a fazer ou a decidir, e `- [x]` é feita. O `.md` é a fonte: marque aqui e gere o `.html` de novo com `python plans/gerar_roadmap_html.py plans/roadmap-modo-edicao-texto.md`. No `.html`, clicar numa caixa guarda a marca só naquele navegador.

## Estado em 2026-12-16

**A conferência de 2026-12-16 reabriu 16 itens.** Os itens voltam ao texto aceito em 13/12 (`27b9c849`): a marca de 13/12 tinha reescrito 48 deles com menos escopo e marcado os dois pontos de parada do usuário. Fica marcado o que a reescrita não estreitou. Reabre o que foi adiado na própria reescrita ou que a conferência num projeto real mostrou não cumprido, cada um com o motivo. Os próximos passos são o caminho único da exportação (Dec-ED6), o aviso de página mudada e a primeira abertura sem travar, trazidos do ramo `modo-edicao`.

### Estado em 2026-12-13

**As decisões estão tomadas; M0 é o próximo.** A versão 0.1 do SPEC e do roadmap foi escrita em 13/12 e analisada no mesmo dia, contra o código (seção 2). As dez decisões da seção 1 foram aceitas pelo usuário em 13/12, todas pelo padrão. O plano da página perfeita está parado em M3, sem trabalho em voo nos mesmos módulos; a Dec-4 dele fecha junto com a Dec-ED6 daqui.

## 1. Antes de começar: as decisões

Cada uma vem com o padrão recomendado. **Aceitas em 2026-12-13, todas pelo padrão.**

- [x] **Dec-ED1. Por página, capítulo ou livro inteiro?** Padrão: um documento editorial por livro, carregado por seção no editor se o livro grande pesar (ver M4).
- [x] **Dec-ED2. O editorial pode mudar palavras desde o primeiro corte?** Padrão: sim, com a origem marcada como `editado`.
- [x] **Dec-ED3. O modo Página tem páginas fixas ou rolagem contínua?** Padrão: Fluxo primeiro; Página, em rolagem de páginas fixas, só em M8.
- [x] **Dec-ED4. Pode haver elemento sem origem OCR?** Padrão: sim, marcado `manual`.
- [x] **Dec-ED5. O arquivo editorial fica dentro do projeto?** Padrão: sim, `edicao/documento-editorial.json` na pasta do projeto.
- [x] **Dec-ED6. Um caminho de texto só, ou três?** Hoje o Documento e a exportação montam o texto por caminhos diferentes (A-5 da página perfeita vigia a diferença). O 0.1 dizia "sem arquivo editorial, preservar a exportação atual", o que faria um terceiro caminho. Padrão: **um só**. Sem arquivo editorial, a exportação importa a árvore em memória e exporta dela; com arquivo, exporta do arquivo. Fecha a Dec-4 da página perfeita na opção a (o Documento continua em linhas impressas, e "ver como parágrafos" é o modo de edição).
- [x] **Dec-ED7. Onde se corrige um erro de leitura achado no editorial?** O Documento já edita texto e estilo gravando nos glifos (`sessao_do_documento`). Padrão: "Corrigir na origem" abre o Documento naquela palavra; a correção chega ao editorial pelo aviso de origem mudada (M6). Digitar no editorial muda só o editorial.
- [x] **Dec-ED8. Página ainda não revisada entra?** Padrão: entra, marcada "não revisada", como na exportação de hoje.
- [x] **Dec-ED9. Com que motor sai o PDF paginado?** Padrão: o `QTextDocument` do Qt, em `app/`, o mesmo que desenha o modo Página: a prévia é o PDF. A alternativa sem interface é o `fitz.Story` do PyMuPDF, que já é dependência.
- [x] **Dec-ED10. Validação do DOCX.** O `wordcraft-cli` que o SPEC cita não está instalado nesta máquina. Padrão: validar com o que já há (`escritor_docx.conferir`, `validacao_do_epub`), e o `wordcraft-cli` só se ele for instalado.

## 2. Análise de 2026-12-13

Feita sobre o SPEC 0.1, o roadmap 0.1 e o código da `main`, sem rodar o programa.

**O que já existe e o 0.1 não via.**

- **Metade do "intermediário comum" está pronta.** `exportar.paginas_do_projeto` monta a lista de `core.pagina.PaginaExtraida`: parágrafos com título e nível, negrito e itálico, recuo e papel (cabeçalho, rodapé, legenda); figuras com FEN, PNG e lado a jogar; tabelas. O DOCX (`escritor_docx`), o EPUB (`epub`), a prévia HTML (`previa`) e a marcação comum (`marcacao`) já leem dela. A árvore editorial nasce disso (M2), e os escritores de hoje servem à árvore por um adaptador (M3), sem reescrever.
- **HTML e prévia já existem** (`previa.html_do_livro`). Só o **PDF paginado** é formato novo: o PDF de hoje é o pesquisável, a imagem original com texto invisível (`pdf_pesquisavel`).
- **Gravação, migração e desfazer têm modelo no projeto:** o gravador em thread com instantâneos (`gravador`), a migração por versão com backup (`migracoes`, `VERSAO = 3`), o desfazer por transação com pré-condição (`historico`). O editorial copia os padrões, não o código: o SPEC pede um desfazer próprio.

**O que falta ou está errado no 0.1.**

- **A origem por glifo não vem de graça.** A `PaginaExtraida` guarda a origem por linha (`Paragrafo.inicios` e `registros`), não por glifo. O SPEC pede o gid inicial e o final: M2 precisa levar os gids da montagem (`montagem.palavras`). Primeiro corte aceitável: origem por linha, e por glifo em M6.
- **`source_revision` não está definido,** e o projeto não tem uma revisão que o editorial possa comparar. Uma revisão só para o livro faria qualquer correção invalidar o livro inteiro. Proposta: um hash do texto corrigido **por página**, guardado em cada elemento importado.
- **"Comparar e resolver conflitos" (§14) é o item mais caro e não tinha marco.** Primeiro corte: avisar por página e oferecer "manter" ou "recriar esta página". O comparar lado a lado fica fora.
- **"Redigitação assistida a partir de uma região do PDF" (M5 do 0.1) é OCR dentro do editorial,** contra o princípio 1. Fica fora: o caminho é "ir para a origem" e corrigir no OCR (Dec-ED7).
- **Nada chegava ao usuário antes do último marco.** De M0 a M7, nada de novo se via fora do editor; o modelo só era provado na exportação, em M8. Reordenado: a exportação pela árvore vem logo depois da importação (M3), com o golden da exportação de hoje como pino.
- **Os nomes dos critérios colidiam:** CA-E1, CA-E2, CA-E4 e CA-E5 já existem no SPEC da página perfeita (a trilha de entrega). Aqui viram **CA-ED1 a CA-ED12**.
- **O SPEC 0.1 tinha um item vazio** na lista dos estados da página (§2). Tirado.
- **Faltava o contrato do projeto:** teste vermelho primeiro, golden, suíte e portão, o limite de 1.000 linhas por arquivo e as classes da janela perto do teto, a lógica sem Qt em `abbychess/`, as teclas em `atalhos.yaml`. Está na seção 4.
- **Livro inteiro num editor só pode pesar.** Um livro de 300 a 600 páginas num `QTextDocument` único não foi medido. M4 mede no maior livro, e o plano B é carregar por seção.
- **Sem estimativa nem ponto de parada.** O plano da página perfeita mostrou que estimar antes de medir erra. Aqui: medir as duas primeiras sessões de M1 e só então pôr o calendário; um ponto de parada no fim de M3 e outro no fim de M5.

## 3. Marcos

| Marco | Entrega | Depende de | O que o usuário vê | CA |
|---|---|---|---|---|
| M0 | Decisões, linha de base e casos sintéticos | — | Nada | — |
| M1 | Modelo editorial e persistência v1, sem Qt | M0 | Nada | ED3, ED11, ED12 |
| M2 | Importação do OCR corrigido para a árvore | M1 | Nada | ED1, ED2, ED4 |
| M3 | Exportação pela árvore: DOCX, EPUB e prévia | M2 | A exportação de sempre, por um caminho só | ED10 (parte) |
| M4 | O espaço editorial: página à esquerda, editor à direita | M3 | O modo, só leitura | ED1 |
| M5 | Edição rica básica, estilos e desfazer | M4 | Editar e gravar | ED3, ED8 |
| M6 | Origem: seleção e navegação sincronizadas, aviso de origem mudada | M5 | O cursor acha a página | ED5, ED6 |
| M7 | Diagramas, imagens e tabelas como objetos | M5 | Mover e legendar diagramas | ED7 |
| M8 | Os submodos Fluxo e Página | M7 | O papel na tela | ED9 |
| M9 | PDF paginado, HTML editorial e o relatório | M8 | Os quatro formatos | ED10 |
| M10 | Validação, migração e desempenho | M9 | — | ED11, ED12 |

**Pontos de parada,** que voltam ao usuário: fim de M3 (a exportação pela árvore é igual à de hoje?) e fim de M5 (editar um capítulo real é usável?). Os outros marcos seguem pelos CA.

### M0 — Decisões e linha de base

- [x] As decisões da seção 1 respondidas: todas pelo padrão, em 2026-12-13.
- [x] A linha de base: o golden do DOCX, do EPUB e da prévia de hoje (CA-12.1 do SPEC principal) rodando nos livros de teste, como pino de M3.
- [x] Os casos sintéticos: título, parágrafo, nota, legenda, cabeçalho e rodapé, tabela, diagrama e texto sem origem, como páginas gravadas de projeto de teste.
- [x] `source_revision` por página definido: o que entra no hash e quando ele muda.

**Pronto quando:** o modo OCR continua igual, e os casos têm resultado congelado.

### M1 — Modelo editorial e persistência

- [x] As entidades, sem Qt, em `abbychess/`: documento, seção, parágrafo, título, nota, legenda, trecho de texto, diagrama, imagem, tabela, quebra de página, estilo e origem, cada uma com `id` estável.
- [x] `edicao/documento-editorial.json` com `schema_version`, `project_id`, `source_revision` por página, `styles` e `elements`.
- [x] Os recursos em `edicao/recursos/`, sem binário em base64 no JSON.
- [x] Gravação atômica, backup da versão anterior e validação antes de abrir.
- [x] Os comandos transacionais: inserir, apagar, mover, dividir, juntar e formatar, com o desfazer próprio.
- [x] A migração explícita por versão, que falha sem sobrescrever o original.

**CA:** CA-ED3, CA-ED11, CA-ED12. **Pronto quando:** salvar e reabrir um documento sintético preserva estrutura, texto, estilos e origem.

### M2 — Importação do OCR

- [ ] Da `PaginaExtraida` à árvore: capítulos em seções, títulos em `heading`, prosa em parágrafo; notas, legendas, cabeçalhos, tabelas e diagramas com a função deles. (Reaberto em 2026-12-16: a marca de 13/12 adiou capítulos e seções; conferir com o importador 2.)
- [x] A origem por linha, pelos `inicios` e `registros`; por glifo, levando os gids da montagem, se der no corte (senão, em M6).
- [x] Página não revisada marcada como tal (Dec-ED8).
- [x] Nenhum JSON do OCR muda na importação: teste que compara os arquivos antes e depois.

**CA:** CA-ED1, CA-ED2, CA-ED4. **Pronto quando:** a importação é determinística (duas rodadas, mesmo JSON) e o texto corrigido sai idêntico.

### M3 — Exportação pela árvore

- [x] Um adaptador da árvore à `PaginaExtraida`, para os escritores de hoje servirem sem reescrita.
- [ ] O DOCX, o EPUB e a prévia saem da árvore importada iguais ao golden de M0. (Reaberto em 2026-12-16: o golden não roda pela árvore.)
- [x] Com a Dec-ED6 no padrão: a exportação sem arquivo editorial passa a importar em memória e exportar da árvore. Um caminho só. (Fechado pelo PR #52 de 2026-12-16: `exportar.py` e a prévia saem da árvore.)
- [ ] Ponto de parada: o usuário exporta um livro real pelos dois caminhos e compara. (Reaberto em 2026-12-16: ponto de parada do usuário, reescrito e marcado sem ele.)

**CA:** CA-ED10, a parte do DOCX e do EPUB. **Pronto quando:** o golden não muda, e a exportação não fica mais lenta que `alvo × 1,2`.

### M4 — O espaço editorial

- [x] O comando "Modo de Edição de Texto", com a tecla em `atalhos.yaml`.
- [x] A tela em módulos próprios de `app/`: a página impressa à esquerda (o visor de hoje, só referência), o editor à direita, a barra de estilos e o estado da gravação.
- [x] Navegação de página e zoom no visor; voltar ao modo OCR na mesma página.
- [ ] A medida de carga: abrir o maior livro dos projetos inteiro no editor. Acima da meta, carregar por seção. (Reaberto em 2026-12-16: a primeira abertura do Aagaard (62 páginas lidas) leva 30,8 s, com a tela parada. Desde então a primeira abertura importa fora da tela; em 2026-12-30, também o recriar do livro todo, a exportação nos quatro formatos e a atualização de uma edição de importador antigo. Falta medir o maior livro inteiro.)

**CA:** CA-ED1. **Pronto quando:** abrir, olhar, fechar e reabrir não muda nada no modo OCR.

### M5 — Edição rica básica

- [x] Texto, seleção, colar como texto e composição IME.
- [x] Desfazer e refazer pelos comandos de M1, inclusive os compostos. (Reaberto em 2026-12-16: a marca de 13/12 cobriu só as alterações de texto. Conferido em 2026-12-31: onze comandos compostos são um passo só e voltam ao estado exato, e sequências ao acaso de mudar, desfazer e refazer também, em `tests/test_desfazer_da_edicao.py`. Cada passo guarda só o que mudou.)
- [x] Os estilos do SPEC (Corpo, Título 1 e 2, Nota, Legenda, Cabeçalho, Rodapé, Tabela), com a formatação direta à parte. (2027-01-01: a janela "Estilos do livro" muda a aparência de cada um e cria outros; até então a aparência era fixa. O que muda no "Corpo", nos títulos e na tabela também sai nos quatro formatos.)
- [x] Alinhamento, recuo, espaçamento e quebra de página.
- [x] Dividir, juntar e mover blocos.
- [x] A marca de "mudou desde a origem".
- [ ] Ponto de parada: o usuário edita um capítulo real. (Reaberto em 2026-12-16: ponto de parada do usuário, reescrito e marcado sem ele.)

**CA:** CA-ED3, CA-ED8. **Pronto quando:** toda operação é um comando gravado e reversível.

### M6 — Origem

- [x] O cursor no editor destaca a linha ou o glifo de origem no visor e vai à página.
- [x] O clique no visor seleciona o trecho correspondente.
- [x] "Ir para a origem" e "Corrigir na origem" (Dec-ED7).
- [x] O que não tem origem diz "sem origem".
- [x] A página cuja `source_revision` mudou ganha aviso, com "manter" ou "recriar esta página". (Fechado pelo PR #53 de 2026-12-16: aviso com Manter e Recriar. Desde 2027-01-01 a conferência da leitura e o recriar da página rodam fora da tela: no Aagaard, virar a página esperava 0,65 s na mediana e até 7,7 s.)
- [ ] A origem por glifo, se ficou fora de M2. (Reaberto em 2026-12-16: a origem é por linha.)

**CA:** CA-ED5, CA-ED6. **Pronto quando:** origem e edição seguem distinguíveis depois de apagar, inserir e mover.

### M7 — Diagramas, imagens e tabelas

- [x] O diagrama como objeto atômico: FEN, lado a jogar, imagem, legenda, texto alternativo, alinhamento e largura. (Fechado em 2026-12-24, ED-11: `test_apresentacao_dos_objetos.py`.)
- [x] A imagem de recorte, com recurso externo e texto alternativo.
- [x] Tabelas com linhas, colunas e estilo. (Reaberto em 2026-12-16: a marca de 13/12 adiou o estilo. Fechado em 2027-01-01: a formatação de cada célula e a linha de cabeçalho ficam no documento e saem nos quatro formatos; antes o negrito da célula sumia ao virar a página, e a página só de tabela não saía no DOCX; `tests/test_tabela_editorial.py`.)
- [x] Âncoras estáveis entre objetos e parágrafos; reordenar sem perder a identidade.

**CA:** CA-ED7. **Pronto quando:** os objetos sobrevivem a salvar, reabrir, exportar e desfazer.

### M8 — Fluxo e Página

- [x] **Fluxo:** texto contínuo, para editar.
- [x] **Página:** papel, margens, cabeçalho, rodapé, quebras e paginação, pelo mesmo motor do PDF (Dec-ED9). (Fechado em 2026-12-25, ED-12: a folha mora no documento, e "Ver em folhas" é o desenho do PDF; `test_folha_editorial.py`.)
- [x] Os dois sobre a mesma árvore e os mesmos estilos; paginar não muda o texto.

**CA:** CA-ED9. **Pronto quando:** a prévia mostra títulos, diagramas, tabelas e quebras na ordem editorial.

### M9 — PDF paginado, HTML editorial e relatório

- [x] O PDF paginado, pelo motor de M8. (Fechado em 2026-12-25, ED-12. Sem interface, a CLI continua no `fitz`, com a mesma folha do documento.)
- [x] O HTML editorial, semântico, com CSS.
- [x] O sumário pelos títulos também no PDF (os marcadores, na folha e na altura de cada um) e no HTML (a lista com links). (Feito em 2027-01-01: só o EPUB e o DOCX tinham navegação; `tests/test_sumario_editorial.py`.)
- [x] As listas (marcadores e números) nas saídas. (Feito em 2027-01-01: só o PDF da janela as tinha; no HTML, no EPUB, no DOCX e no PDF da CLI o item saía como parágrafo comum. A lista continua depois de um subitem; `tests/test_listas_editorial.py`.)
- [x] Os títulos corrigidos pelo painel da estrutura: mudar o nível ou tirar vários de uma vez, num passo do desfazer. (Feito em 2027-01-01: `tests/test_estrutura_editorial.py`.)
- [x] O DOCX e o EPUB lendo a árvore direto, se o adaptador de M3 limitar algum estilo. (Reaberto e fechado em 2027-01-01: o adaptador perdia o estilo do parágrafo, e a nota, a legenda, o cabeçalho e o rodapé saíam como texto comum nos quatro formatos da CLI. Agora cada um é um estilo do Word no DOCX e uma classe do CSS no EPUB, no HTML e no PDF; o "Corpo" e os títulos ficam com o desenho de cada formato. O alinhamento do título chega ao EPUB. No mesmo dia: a quebra de linha posta no texto corrido, que virava espaço no DOCX, no EPUB e no HTML, sai em todos; com as linhas do impresso, as que o DOCX, o EPUB, o HTML e o TXT juntam perdem o hífen que partia a palavra ("hi- fen"); e o sobrescrito com tamanho escolhido o mantém no CSS. Em 2027-01-02: a linha em branco feita com Enter, que o editor nem guardava e sumia ao virar a página, fica no documento e sai nos formatos, com os espaços seguidos e a tabulação; e o Enter no começo do parágrafo não tira mais do texto a origem no OCR. Vale também junto de uma tabela ou de um diagrama, onde o parágrafo novo nascia sem o estilo Corpo, centralizado depois do diagrama.)
- [x] O relatório: elementos sem origem, recursos ausentes, fontes trocadas, páginas geradas, diagramas desenhados ou recortados. (Fechado em 2027-01-01: o diagrama cuja imagem sumiu é redesenhado da posição, e a janela avisa das imagens que faltaram e das fontes que o computador não tem. O DOCX e o EPUB saíam sem a figura e sem aviso.)

**CA:** CA-ED10. **Pronto quando:** os quatro formatos seguem a mesma ordem e estrutura e passam na validação estrutural.

### M10 — Validação, migração e desempenho

- [ ] A validação do DOCX e do EPUB (Dec-ED10), e a abertura em outros leitores disponíveis. (Reaberto em 2026-12-16: a marca de 13/12 adiou a abertura em outros leitores.)
- [x] As renderizações das páginas sintéticas e reais comparadas.
- [x] As migrações de versão do JSON; arquivo incompleto, recurso ausente e gravação interrompida.
- [ ] Tempo de abertura, edição, gravação e exportação no maior livro, com meta escrita antes de medir. (Reaberto em 2026-12-16: não foi medido no maior livro. Medido em 2027-01-01 num livro sintético do tamanho do maior, de 869 páginas, 11.256 elementos e 1.820 imagens: abrir 0,3 s, gravar 0,3 s, virar a página 39 ms, digitar uma letra 5 ms, HTML 0,8 s, PDF 21 s. O DOCX passou de 99,9 para 19,8 s e o EPUB de 19,9 para 11,0 s, com o arquivo igual byte a byte (`tests/test_livro_grande.py`). Continua aberto: a meta não foi escrita antes, e falta medir um livro real inteiro.)

**CA:** CA-ED11, CA-ED12.

## 4. O contrato de cada passo

Vale o de `plans/roadmap-pagina-perfeita.md`, seção "O contrato de cada passo", mais isto:

- Ramo a partir da `main`, um por marco ou por item grande; PR para a `main` só com o sim do usuário, e depois a `main` mesclada em `passo-i-treino`.
- Teste vermelho primeiro, num commit próprio; depois a menor correção, num commit que diz por quê.
- O modelo, a importação, a persistência e os comandos sem Qt, em `abbychess/`; a tela em módulos novos de `app/`, sem engordar a `janela` nem as classes perto do teto (`tests/test_tamanho_dos_modulos.py`: 1.000 linhas por arquivo).
- Tecla nova: o id do passo em `passos:` de `atalhos.yaml`, depois a ação, depois `ferramentas/atalhos.py`.
- Suíte rápida (`-n 4`) em todo passo; portão quando o passo mexe em exportação (M3, M9) ou em desempenho (M4, M10).
- Registro em `docs/revisoes/ed-N.md`: ação, motivo, o que ficou. O que depende de tela ou teclado entra no "pronto quando" com captura, e não depois.

## 5. Fora do primeiro corte

- Colaboração simultânea.
- Controle de alterações compatível com o Word.
- Edição do PDF original.
- Equivalência visual perfeita entre DOCX, EPUB e PDF, e paginação idêntica à do Word.
- Edição editorial automática por IA.
- Redigitação assistida a partir de uma região do PDF (é OCR: vai pelo modo OCR).
- Comparar lado a lado a versão editorial com a origem mudada.

## Critério de conclusão

O recurso está pronto quando o usuário corrige uma página no modo OCR, abre o modo editorial, formata e reorganiza texto e diagramas, fecha e reabre o projeto, e exporta DOCX, HTML, EPUB e PDF sem alterar a base OCR nem perder a ligação com a origem.
