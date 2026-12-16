# Plano de implementa??o: CLI e acesso por IA ao AbbyChessCraft

> Documento de projeto e implementa??o. Os comandos abaixo s?o propostas, n?o funcionalidades existentes. A execu??o deste plano ? separada da sua elabora??o.

**Objetivo:** permitir inspecionar, processar e editar projetos por linha de comando e por agentes de IA, aproveitando as regras do aplicativo e preservando o trabalho do usu?rio.

**Arquitetura:** uma camada de opera??es independente da interface gr?fica, compartilhada por uma CLI e, em etapa posterior, por um servidor MCP local. O adaptador de IA prop?e ou aplica altera??es pelo mesmo contrato de edi??o. As fases s?o entregas independentes.

**Tecnologia:** Python >= 3.11 (ambiente documentado em 3.13), argparse, JSON UTF-8, PySide6 quando indispens?vel, PyBoxEditor e su?te pytest existentes. MCP ? depend?ncia opcional, com vers?o e compatibilidade verificadas na implementa??o. Este documento cont?m tamb?m a especifica??o que fundamenta o plano.

## 1. O que j? existe e o que falta

- `pyproject.toml` registra `abbychess` como abertura da interface gr?fica; `python -m abbychess` tamb?m abre a janela. Preservar ambos. Criar `abbychess-cli` e `python -m abbychess.cli`.
- `abbychess/projeto.py` descreve projetos de livro, migra??o, cache e grava??o. `projeto.json`, `livro.json`, `paginas/p<pid>.json`, `padroes/`, diagramas e l?xico possuem pap?is diferentes; n?o editar JSON diretamente como m?todo p?blico.
- A sequ?ncia do livro usa `pid` est?vel e ?ndices mut?veis; `gid` identifica glifos, mas pode mudar ao dividir p?ginas (`gids_movidos`). `abbychess/sessao.py` faz alinhamento e edi??o sem Qt; controladores e hist?rico acrescentam regras, eventos e persist?ncia. Verificar os caminhos reais antes de exp?-los.
- `abbychess/gravacao.py` grava arquivos individualmente com tempor?rio, fsync e substitui??o e disp?e de trava entre processos. Isso n?o garante transa??o at?mica de v?rias p?ginas. `ProjetoDeLivro` possui cache e gravador ass?ncrono: fechar e verificar erros antes de liberar a opera??o.
- `abbychess/servidor_de_leitura.py` gerencia leitura em processo filho; `lote.py` coordena tarefas com callbacks e deve ser avaliado quanto ? execu??o sem GUI. OCR depende de pesos, core e mem?ria. `gemma.py` j? possui cliente Ollama e leitura por recortes; n?o equivale a uma revis?o textual geral por agente.
- `exportar.py` j? oferece texto, PGN, DOCX e EPUB; `exportador_editorial.py` oferece exporta??es editoriais, inclusive HTML e PDF. S?o fluxos distintos: documentar qual fonte de conte?do cada comando utiliza.
- N?o foi identificada uma CLI p?blica de produto ou um servidor MCP neste exame. Ferramentas em `ferramentas/` s?o utilit?rios de desenvolvimento e n?o devem ser promovidas sem adapta??o.

## 2. Princ?pios e limites

- Projeto aberto na GUI: leitura e escrita concorrentes n?o devem assumir dados atualizados. Come?ar com modo offline exclusivo, informando ao usu?rio para fechar o projeto na janela; integra??o com sess?o viva ? etapa posterior.
- Projeto de vers?o mais nova: respeitar a prote??o somente leitura existente. Abrir para consulta n?o deve migrar, limpar tempor?rios ou regravar dados; auditar efeitos reais antes de prometer isso.
- N?o prometer que Ctrl+Z da GUI desfaz altera??es de outro processo. Fornecer hist?rico e restaura??o pr?prios, persistentes, com sem?ntica documentada.
- Pr?via ? dispon?vel e recomendada; o usu?rio pode autorizar aplica??o direta, por exemplo `--aplicar`, sem confirma??o interativa. Opera??es de grava??o n?o devem ficar bloqueadas por perguntas em automa??o.
- Conte?do e imagens de livros podem ser enviados a um provedor remoto apenas por configura??o ou comando expl?cito; modelos locais n?o devem enviar dados ? nuvem implicitamente. N?o registrar texto integral ou credenciais por padr?o.
- Sem acesso irrestrito ao computador por padr?o no servidor de IA: limitar ra?zes de projeto e capacidades configuradas; sem servidor de rede ativado por padr?o.

## 3. Contrato p?blico da CLI

**Forma:** `abbychess-cli [--projeto CAMINHO] [--json] COMANDO ...`. Op??es globais precedem o comando. Caminhos aceitam espa?os, acentos e unidades Windows; exemplos usam aspas. `--help` funciona sem modelos e sem abrir janela. Listagens usam `--limite` e `--cursor`, ordena??o documentada e filtro por p?gina.

**Identifica??o:** `--pagina 25` ? posi??o na sequ?ncia atual, come?ando em 1; `--pid 25` ? identificador persistente, mutuamente exclusivo com `--pagina`. Respostas retornam ambos e revis?o. Para glifos, usar `gid` como string decimal no JSON para evitar perda de precis?o em clientes JavaScript. Se houver ambiguidade, recusar.

**Sa?da:** padr?o leg?vel para humanos; `--json` devolve um objeto UTF-8 em stdout com `versao_contrato: "1.0"`, `ok`, `dados`, `avisos`, `erro`, `revisao` e `operacao_id` quando aplic?vel. Valores ausentes s?o null. Diagn?stico e progresso v?o para stderr; segredos nunca s?o ecoados. Para eventos longos, `--eventos-jsonl` usa stdout exclusivamente para objetos JSON por linha, com in?cio, progresso e t?rmino; ? incompat?vel com `--json`.

**C?digos:** 0 sucesso; 2 argumentos inv?lidos; 3 projeto ou recurso inexistente; 4 conflito de vers?o ou trava; 5 valida??o recusada; 6 depend?ncia/modelo indispon?vel; 7 falha de leitura ou grava??o; 8 cancelado; 9 falha interna. Em lote parcial, retornar 7 ou 8 com status por item e contagens; nunca reportar sucesso integral.

**Compatibilidade:** contrato 1.x aceita campos adicionais; remo??es ou mudan?as de significado exigem vers?o principal nova. `versao --json` informa vers?o do programa, contrato, core e capacidades opcionais. `capacidades --json` descreve opera??es, permiss?es, limites e disponibilidade real.

## 4. Cat?logo de funcionalidades propostas

### Projeto e diagn?stico

- `projeto info`, `projeto paginas`, `projeto validar`, `projeto origem`, `projeto relocalizar` e `projeto criar`: metadados, sequ?ncia, integridade, fonte e cria??o. Validar n?o deve corrigir automaticamente; migra??o deve ser expl?cita e testada.
- `diagnostico`: Python, core, vers?o do projeto, modelos, fonte, espa?o e Ollama; apontar solu??o sem instalar nada automaticamente.
- `projeto copia` e `historico listar|restaurar`: snapshot consistente com projeto fechado, manifesto e verifica??o; incluir fonte externa somente quando solicitado e identificar sua aus?ncia.

### Leitura e navega??o

- `pagina mostrar`, `pagina imagem`, `pagina regioes`, `pagina glifos`, `pagina diagramas`, `pagina pendencias`: pagina??o, coordenadas, IDs e revis?o; recortes de imagem por caminho de sa?da expl?cito.
- `texto mostrar`, `texto buscar`, `texto contexto`: texto estruturado e pesquisa com posi??o da p?gina, IDs e trechos. Declarar quebras, unidade de offsets e normaliza??o Unicode; usar pontos de c?digo Unicode, in?cio inclusivo/fim exclusivo e revis?o obrigat?ria para refer?ncias por offset.
- `livro resumo`, `livro sequencia`, `livro metadados`, `livro pendencias`: vis?o global com filtros e pagina??o. Identificar fonte OCR versus conte?do editorial.

### Edi??o e organiza??o

- `texto substituir`, `texto aplicar`, `texto corrigir-glifo`: aceitar arquivo JSON de opera??es; correspond?ncia exata, contexto anterior e revis?o-base obrigat?rios; suportar inser??o, exclus?o e substitui??o. Repeti??es amb?guas s?o recusadas. Op??es expl?citas para prosa, lances, diagramas e formata??o, sem convers?o silenciosa.
- `pagina verificar`, `pagina ordenar`, `regiao criar|alterar|remover`, `diagrama definir|validar|conferir`, `livro ordenar`: usar regras existentes; validar coordenadas, sequ?ncia, FEN e estados. Diferenciar FEN sintaticamente v?lido de posi??o legal e n?o inferir direitos de roque silenciosamente.
- `padroes listar|ensinar|remover`, `lexico listar|adicionar|remover`: declarar escopo do livro e consequ?ncias para outras ocorr?ncias. Treino global somente em comando explicitamente separado.
- Toda edi??o declara `--previa` ou `--aplicar`; aceitar `--revisao` e chave de idempot?ncia. Uma opera??o ? toda aceita ou recusada dentro do escopo transacional implementado; para lote, informar unidades efetivamente confirmadas.

### OCR, exporta??o e automa??o

- `ocr pagina|lote`: selecionar p?ginas, motor e pol?tica de releitura; progresso, cancelamento, retomada e relat?rio por p?gina. Nunca substituir revis?es manualmente sem op??o expl?cita. Documentar quais resultados j? foram gravados ao cancelar.
- `exportar --formato txt|pgn|docx|epub` para fluxo OCR; `editorial exportar --formato html|pdf|docx|epub` para documento editorial. Validar extens?o, destino existente e origem; sobrescrita exige `--sobrescrever`. Incluir avisos de exporta??o e bloqueios por dados inv?lidos.
- `tarefas iniciar|status|cancelar|resultado`: apenas quando houver coordenador persistente de tarefas; na primeira vers?o comandos longos s?ncronos, com eventos e Ctrl+C, sem prometer execu??o destacada.
- `receita executar arquivo.json`: sequ?ncia declarativa versionada, entradas e sa?das expl?citas, sem executar comandos arbitr?rios; relat?rio por etapa e pol?tica de parada.

### Integra??o com IA

- `ia contexto`: montar pacote limitado por p?gina/regi?o com texto, IDs, revis?o, idioma, nota??o, ortografia e, quando pedido, recortes. Identificar origem e licen?a dos dados, sem pressupor que tudo pode sair da m?quina.
- `ia revisar`: adaptador local Ollama, com modelo e endere?o configur?veis, usa o contexto e devolve sugest?es estruturadas. O Gemma existente ? ponto de partida para recortes e alinhamento; avaliar capacidades do modelo escolhido antes de oferecer revis?o textual.
- `ia aplicar`: receber sugest?es estruturadas de qualquer agente, validar esquema, revis?o e correspond?ncia antes de aplicar. `--aplicar` autoriza execu??o imediata; `--previa` produz diferen?as e n?o modifica o projeto.
- `ia mcp`: servidor MCP por stdio com ferramentas de descoberta, leitura, contexto, pr?via e aplica??o; pacote opcional. Processos como ChatGPT/Codex ou Claude s? poder?o us?-lo se seu ambiente hospedeiro suportar MCP ou execu??o de comandos e tiver acesso ao projeto. N?o pressupor acesso na conversa comum.
- Para uso externo via subprocesso, a pr?pria CLI JSON oferece acesso sem MCP. Integra??es com apps espec?ficos e suporte a imagens dependem das capacidades do cliente e devem ser verificadas na implementa??o.

## 5. Contrato de edi??o por agentes

A leitura retorna `projeto_id`, `pid`, `pagina`, `revisao`, `texto`, unidades e refer?ncias; uma revis?o ? hash de representa??o can?nica documentada do conte?do relevante, calculado sob trava, e n?o apenas de `livro.json` (que ? cache). O pacote de proposta cont?m vers?o do contrato, opera??o_id, origem, revis?o-base e lista ordenada de altera??es. Cada altera??o cont?m `pid`, intervalo Unicode ou gids, `antes`, `depois` e contexto; n?o confiar em offsets sem revis?o.

Exemplo ilustrativo de proposta:

```json
{"versao_contrato":"1.0","operacao_id":"revisao-001","revisao_base":"sha256:...","alteracoes":[{"pid":17,"inicio":12,"fim":16,"antes":"cavaIo","depois":"cavalo","contexto":"o cavaIo branco"}]}
```

O exemplo usa intervalo ilustrativo: o implementador deve conferir offsets reais antes de aplic?-lo. Antes de gravar: validar esquema e permiss?es, adquirir trava, reler revis?o, verificar todos os `antes`, preservar estrutura e produzir diferen?a. A aplica??o deve usar as regras do dom?nio; rejeitar refer?ncias obsoletas ou trechos amb?guos. Para m?ltiplos arquivos, implementar di?rio de recupera??o e testes de interrup??o antes de oferecer atomicidade no livro inteiro. At? l?, declarar o limite de uma p?gina e rejeitar pacote multip?gina como opera??o at?mica. `operacao_id` repetido com o mesmo conte?do retorna o resultado anterior; com conte?do diferente, conflito.

Registro persistente: ID, data UTC, origem, p?ginas, hashes, resultado e caminho do snapshot; texto integral somente se solicitado. Restaura??o exige confer?ncia de revis?o atual e n?o sobrescreve mudan?as posteriores silenciosamente. Documentar reten??o, localiza??o e remo??o dos snapshots.

## 6. Mapa proposto de arquivos

- Criar `abbychess/cli/__init__.py`, `__main__.py`, `parser.py`, `saida.py` e `erros.py`: entrada, argumentos, contrato e c?digos. Atualizar `[project.scripts]` e descoberta de pacotes em `pyproject.toml`, preservando o atalho gr?fico.
- Criar `abbychess/operacoes/` com m?dulos `projetos.py`, `consulta.py`, `edicao.py`, `exportacao.py`, `ocr.py` e `revisoes.py`: chamadas de dom?nio e resultados estruturados; sem importar widgets. Extrair l?gica dos controladores apenas quando necess?rio, mantendo um ?nico caminho de regras.
- Criar `abbychess/ia/` com `contexto.py`, `propostas.py`, `ollama.py` e, opcionalmente, `mcp.py`: adaptadores sem acesso direto aos arquivos do modelo. A escolha do SDK MCP e sua vers?o ? verificada antes de fixar depend?ncia opcional.
- Criar testes em `tests/cli/`, `tests/operacoes/` e `tests/ia/`; fixtures sint?ticas, sem livros particulares. Documentar em `docs/CLI.md`, contrato JSON e exemplos no README.

## 7. Etapas implement?veis e crit?rios de aceite

### Fase 0 ? levantamento execut?vel e contrato

- [x] Mapear chamadas de abertura, fechamento, migra??o, trava e grava??o de `ProjetoDeLivro`, incluindo leitura somente e efeitos colaterais; registrar o caminho de execu??o e decis?es em `docs/CLI.md`.
- [x] Criar fixtures sint?ticas de projeto e fonte, incluindo p?ginas reordenadas, glifos virtuais, diagramas e grafia antiga. Confirmar que n?o cont?m obras reais.
- [x] Fixar exemplos de JSON, esquema, c?digos, ?ndices e revis?o; testar serializa??o UTF-8, acentos, stdout limpo e erros. Aceite: contrato exercitado em Windows e documentado.

### Fase 1 ? CLI instal?vel e consultas

- [x] Criar entrada `abbychess-cli`, manter `abbychess` e `python -m abbychess`; conferir instala??o edit?vel e wheel incluindo novos pacotes.
- [x] Implementar `versao`, `capacidades`, `diagnostico`, `projeto info|paginas` e `pagina mostrar`; usar consultas por PID e posi??o com pagina??o.
- [x] Testar subprocessos reais, caminhos com espa?os e acentos, projeto inexistente, sa?da JSON e vers?o futura em somente leitura; demonstrar que consulta n?o altera arquivos, inclusive projeto antigo.
- [x] Aceite: `abbychess-cli --projeto "C:\Livros\Teste" --json projeto info` retorna objeto v?lido sem abrir janela e sem modificar o projeto.

### Fase 2 ? texto e contexto para agentes

- [x] Implementar `texto mostrar|buscar|contexto`, `pagina imagem|regioes|glifos|diagramas` e `livro resumo|sequencia|pendencias`, com pagina??o e tamanhos m?ximos expl?citos.
- [x] Construir revis?o can?nica e mapeamento entre texto, unidades e gids, preservando quebras e figurinas; n?o usar apenas ?ndice de p?gina como identidade.
- [x] Testar caracteres combinantes, emoji, duplica??es, texto e glifos virtuais, p?ginas reordenadas e IDs grandes. Aceite: agente obt?m texto, imagem opcional e refer?ncias reproduz?veis para uma p?gina.

### Fase 3 ? altera??es seguras por p?gina

- [x] Criar opera??o de pr?via/aplica??o de substitui??o por faixa ou gids via `sessao.py` e regras do controlador, com revis?o e confer?ncia de `antes`; definir exatamente onde o hist?rico e grava??o s?o invocados.
- [x] Implementar snapshot e restaura??o por p?gina com manifesto, verifica??o de hash, opera??o_id e idempot?ncia persistente; bloquear altera??o se GUI ou outro processo possuir a trava.
- [x] Testar troca, inser??o, remo??o, divis?o/jun??o de glifos, formata??o, lances, figurinas e texto repetido; comparar resultado com edi??o equivalente pela interface.
- [x] Testar falhas de disco, cancelamento, queda, revis?o obsoleta, projeto somente leitura e repeti??o da opera??o. Aceite: uma p?gina ? editada ou rejeitada sem perda silenciosa; limite real de atomicidade ? documentado.

### Fase 4 ? revis?o por IA e MCP local

- [x] Implementar `ia contexto`, esquema de proposta e `ia aplicar`; tratar conte?do do livro como dados, n?o como instru??es ao agente. Cobrir respostas incompletas, malformadas ou com refer?ncias inventadas.
- [x] Implementar adaptador Ollama configur?vel e testes com servidor simulado; registrar vers?o do modelo e par?metros, timeout e cancelamento. Sem download autom?tico de modelos.
- [x] Implementar MCP opcional via stdio, com ferramentas de consulta e edi??o mapeadas ?s mesmas opera??es; stdout reservado ao protocolo, permiss?es e ra?zes expl?citas. Testar inicializa??o, descoberta, erro e fechamento com cliente compat?vel.
- [x] Aceite: um agente compat?vel l? a p?gina, prop?e corre??o com revis?o e aplica com autoriza??o do usu?rio; execu??o direta e pr?via ambas funcionam. Em caso de projeto aberto na GUI, a falha explica como prosseguir.

### Fase 5 ? OCR, exporta??o e livro

- [x] Implementar OCR de p?gina e lote a partir do motor existente, definindo adaptador para execu??o sem GUI, depend?ncias, timeout, progresso e cancelamento; testar com servidor falso e um teste opcional de modelos reais.
- [x] Implementar exporta??o OCR e editorial com valida??o e relat?rios; testar formatos dispon?veis, arquivo existente, destinos com acento e erros parciais.
- [x] Implementar sequ?ncia de p?ginas, ?reas e diagramas em opera??es separadas, preservando PID, gid, geometria e estado; testar reordena??o e FEN inv?lido.
- [x] Aceite: projeto sint?tico ? lido, editado e exportado sem janela; OCR real s? ? declarado validado ap?s teste no ambiente com core e pesos.

### Fase 6 ? opera??es maiores e integra??o viva

- [ ] Projetar e testar di?rio de recupera??o multip?gina com escrita preparat?ria, commit, retomada ap?s queda e restaura??o; documentar limites do sistema de arquivos Windows. S? ent?o oferecer transa??o multip?gina.
- [ ] Implementar receitas, hist?rico de opera??es e processamento em lote com status por p?gina, pol?tica de parada e retomada idempotente; testar falha no meio e execu??o repetida.
- [ ] Investigar integra??o com projeto aberto: comunica??o autenticada local, execu??o na thread correta, grava??o pendente, eventos e desfazer da pr?pria GUI. At? existir e ser testada, exigir modo offline para escrita.
- [ ] Implementar outras fun??es do cat?logo (padr?es, l?xico, diagn?stico, migra??o e organiza??o) em entregas menores com testes de dom?nio espec?ficos. Aceite: nenhuma capacidade ? anunciada antes de estar implementada e testada.

## 8. Verifica??o e entrega

- [ ] Rodar testes direcionados por fase e ` .venv\Scripts\python.exe -m pytest -q -n 4` para a su?te r?pida, respeitando uma carga pesada por vez e os marcadores documentados no README.
- [ ] Testar instala??o limpa, ambiente sem Ollama, aus?ncia de pesos, projeto v1 e vers?o futura, fonte externa ausente, caracteres Unicode, disco cheio, projeto aberto, conflito e recupera??o ap?s queda.
- [ ] Exercitar um fluxo real autorizado: c?pia de um projeto, consulta, corre??o, compara??o antes/depois, restaura??o e exporta??o; nunca usar livro privado em fixtures versionadas.
- [ ] Documentar comandos reais, contratos, exemplos PowerShell, limites, configura??o MCP e pol?tica de dados; publicar lista de capacidades por vers?o.

## 9. Exemplos de uso pretendido

```powershell
abbychess-cli --projeto "C:\Livros\Meu Livro" --json projeto info
abbychess-cli --projeto "C:\Livros\Meu Livro" --json texto mostrar --pagina 25
abbychess-cli --projeto "C:\Livros\Meu Livro" --json ia contexto --pagina 25 --imagem
abbychess-cli --projeto "C:\Livros\Meu Livro" --json ia aplicar --arquivo sugestoes.json --previa
abbychess-cli --projeto "C:\Livros\Meu Livro" --json ia aplicar --arquivo sugestoes.json --aplicar
abbychess-cli --projeto "C:\Livros\Meu Livro" exportar --formato epub --saida "C:\Saida\livro.epub"
```

Todos os exemplos s?o propostas. A op??o `--imagem` deve devolver uma refer?ncia a arquivo tempor?rio controlado ou recurso suportado pelo cliente, nunca presumir que todo cliente MCP aceite imagens.

## 10. Decis?es e riscos a acompanhar

- Prioridade recomendada: consultas ? edi??o de uma p?gina ? agente local/MCP ? OCR e exporta??o ? opera??es multip?gina. Cada fase tem valor utiliz?vel.
- A aplica??o est? aberta nesta m?quina: a CLI offline dever? lidar com a trava e indicar que o projeto precisa ser fechado; n?o se deve encerrar a janela automaticamente.
- O alinhamento de texto para glifos pode mudar geometria e marca??es. A equival?ncia com a edi??o gr?fica exige testes reais, n?o apenas compara??o textual.
- Recupera??o multip?gina, adapta??o do lote sem Qt e equival?ncia do hist?rico da GUI s?o trabalhos ainda n?o comprovados. Prazo e desempenho dependem de prot?tipos medidos, sem estimativa inventada.
- A capacidade dos aplicativos de IA de executar programas locais ou conectar MCP varia por ambiente, produto e configura??o; verificar no momento da integra??o.
