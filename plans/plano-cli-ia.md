# Plano de implementação: CLI e acesso por IA ao AbbyChessCraft

> Documento de projeto e implementação. Os comandos abaixo são propostas, não funcionalidades existentes. A execução deste plano é separada da sua elaboração.

**Objetivo:** permitir inspecionar, processar e editar projetos por linha de comando e por agentes de IA, aproveitando as regras do aplicativo e preservando o trabalho do usuário.

**Arquitetura:** uma camada de operações independente da interface gráfica, compartilhada por uma CLI e, em etapa posterior, por um servidor MCP local. O adaptador de IA propõe ou aplica alterações pelo mesmo contrato de edição. As fases são entregas independentes.

**Tecnologia:** Python >= 3.11 (ambiente documentado em 3.13), argparse, JSON UTF-8, PySide6 quando indispensável, PyBoxEditor e suíte pytest existentes. MCP é dependência opcional, com versão e compatibilidade verificadas na implementação. Este documento contém também a especificação que fundamenta o plano.

## 1. O que já existe e o que falta

- `pyproject.toml` registra `abbychess` como abertura da interface gráfica; `python -m abbychess` também abre a janela. Preservar ambos. Criar `abbychess-cli` e `python -m abbychess.cli`.
- `abbychess/projeto.py` descreve projetos de livro, migração, cache e gravação. `projeto.json`, `livro.json`, `paginas/p<pid>.json`, `padroes/`, diagramas e léxico possuem papéis diferentes; não editar JSON diretamente como método público.
- A sequência do livro usa `pid` estável e índices mutáveis; `gid` identifica glifos, mas pode mudar ao dividir páginas (`gids_movidos`). `abbychess/sessao.py` faz alinhamento e edição sem Qt; controladores e histórico acrescentam regras, eventos e persistência. Verificar os caminhos reais antes de expô-los.
- `abbychess/gravacao.py` grava arquivos individualmente com temporário, fsync e substituição e dispõe de trava entre processos. Isso não garante transação atômica de várias páginas. `ProjetoDeLivro` possui cache e gravador assíncrono: fechar e verificar erros antes de liberar a operação.
- `abbychess/servidor_de_leitura.py` gerencia leitura em processo filho; `lote.py` coordena tarefas com callbacks e deve ser avaliado quanto à execução sem GUI. OCR depende de pesos, core e memória. `gemma.py` já possui cliente Ollama e leitura por recortes; não equivale a uma revisão textual geral por agente.
- `exportar.py` já oferece texto, PGN, DOCX e EPUB; `exportador_editorial.py` oferece exportações editoriais, inclusive HTML e PDF. São fluxos distintos: documentar qual fonte de conteúdo cada comando utiliza.
- Não foi identificada uma CLI pública de produto ou um servidor MCP neste exame. Ferramentas em `ferramentas/` são utilitários de desenvolvimento e não devem ser promovidas sem adaptação.

## 2. Princípios e limites

- Projeto aberto na GUI: leitura e escrita concorrentes não devem assumir dados atualizados. Começar com modo offline exclusivo, informando ao usuário para fechar o projeto na janela; integração com sessão viva é etapa posterior.
- Projeto de versão mais nova: respeitar a proteção somente leitura existente. Abrir para consulta não deve migrar, limpar temporários ou regravar dados; auditar efeitos reais antes de prometer isso.
- Não prometer que Ctrl+Z da GUI desfaz alterações de outro processo. Fornecer histórico e restauração próprios, persistentes, com semântica documentada.
- Prévia é disponível e recomendada; o usuário pode autorizar aplicação direta, por exemplo `--aplicar`, sem confirmação interativa. Operações de gravação não devem ficar bloqueadas por perguntas em automação.
- Conteúdo e imagens de livros podem ser enviados a um provedor remoto apenas por configuração ou comando explícito; modelos locais não devem enviar dados à nuvem implicitamente. Não registrar texto integral ou credenciais por padrão.
- Sem acesso irrestrito ao computador por padrão no servidor de IA: limitar raízes de projeto e capacidades configuradas; sem servidor de rede ativado por padrão.

## 3. Contrato público da CLI

**Forma:** `abbychess-cli [--projeto CAMINHO] [--json] COMANDO ...`. Opções globais precedem o comando. Caminhos aceitam espaços, acentos e unidades Windows; exemplos usam aspas. `--help` funciona sem modelos e sem abrir janela. Listagens usam `--limite` e `--cursor`, ordenação documentada e filtro por página.

**Identificação:** `--pagina 25` é posição na sequência atual, começando em 1; `--pid 25` é identificador persistente, mutuamente exclusivo com `--pagina`. Respostas retornam ambos e revisão. Para glifos, usar `gid` como string decimal no JSON para evitar perda de precisão em clientes JavaScript. Se houver ambiguidade, recusar.

**Saída:** padrão legível para humanos; `--json` devolve um objeto UTF-8 em stdout com `versao_contrato: "1.0"`, `ok`, `dados`, `avisos`, `erro`, `revisao` e `operacao_id` quando aplicável. Valores ausentes são null. Diagnóstico e progresso vão para stderr; segredos nunca são ecoados. Para eventos longos, `--eventos-jsonl` usa stdout exclusivamente para objetos JSON por linha, com início, progresso e término; é incompatível com `--json`.

**Códigos:** 0 sucesso; 2 argumentos inválidos; 3 projeto ou recurso inexistente; 4 conflito de versão ou trava; 5 validação recusada; 6 dependência/modelo indisponível; 7 falha de leitura ou gravação; 8 cancelado; 9 falha interna. Em lote parcial, retornar 7 ou 8 com status por item e contagens; nunca reportar sucesso integral.

**Compatibilidade:** contrato 1.x aceita campos adicionais; remoções ou mudanças de significado exigem versão principal nova. `versao --json` informa versão do programa, contrato, core e capacidades opcionais. `capacidades --json` descreve operações, permissões, limites e disponibilidade real.

## 4. Catálogo de funcionalidades propostas

### Projeto e diagnóstico

- `projeto info`, `projeto paginas`, `projeto validar`, `projeto origem`, `projeto relocalizar` e `projeto criar`: metadados, sequência, integridade, fonte e criação. Validar não deve corrigir automaticamente; migração deve ser explícita e testada.
- `diagnostico`: Python, core, versão do projeto, modelos, fonte, espaço e Ollama; apontar solução sem instalar nada automaticamente.
- `projeto copia` e `historico listar|restaurar`: snapshot consistente com projeto fechado, manifesto e verificação; incluir fonte externa somente quando solicitado e identificar sua ausência.

### Leitura e navegação

- `pagina mostrar`, `pagina imagem`, `pagina regioes`, `pagina glifos`, `pagina diagramas`, `pagina pendencias`: paginação, coordenadas, IDs e revisão; recortes de imagem por caminho de saída explícito.
- `texto mostrar`, `texto buscar`, `texto contexto`: texto estruturado e pesquisa com posição da página, IDs e trechos. Declarar quebras, unidade de offsets e normalização Unicode; usar pontos de código Unicode, início inclusivo/fim exclusivo e revisão obrigatória para referências por offset.
- `livro resumo`, `livro sequencia`, `livro metadados`, `livro pendencias`: visão global com filtros e paginação. Identificar fonte OCR versus conteúdo editorial.

### Edição e organização

- `texto substituir`, `texto aplicar`, `texto corrigir-glifo`: aceitar arquivo JSON de operações; correspondência exata, contexto anterior e revisão-base obrigatórios; suportar inserção, exclusão e substituição. Repetições ambíguas são recusadas. Opções explícitas para prosa, lances, diagramas e formatação, sem conversão silenciosa.
- `pagina verificar`, `pagina ordenar`, `regiao criar|alterar|remover`, `diagrama definir|validar|conferir`, `livro ordenar`: usar regras existentes; validar coordenadas, sequência, FEN e estados. Diferenciar FEN sintaticamente válido de posição legal e não inferir direitos de roque silenciosamente.
- `padroes listar|ensinar|remover`, `lexico listar|adicionar|remover`: declarar escopo do livro e consequências para outras ocorrências. Treino global somente em comando explicitamente separado.
- Toda edição declara `--previa` ou `--aplicar`; aceitar `--revisao` e chave de idempotência. Uma operação é toda aceita ou recusada dentro do escopo transacional implementado; para lote, informar unidades efetivamente confirmadas.

### OCR, exportação e automação

- `ocr pagina|lote`: selecionar páginas, motor e política de releitura; progresso, cancelamento, retomada e relatório por página. Nunca substituir revisões manualmente sem opção explícita. Documentar quais resultados já foram gravados ao cancelar.
- `exportar --formato txt|pgn|docx|epub` para fluxo OCR; `editorial exportar --formato html|pdf|docx|epub` para documento editorial. Validar extensão, destino existente e origem; sobrescrita exige `--sobrescrever`. Incluir avisos de exportação e bloqueios por dados inválidos.
- `tarefas iniciar|status|cancelar|resultado`: apenas quando houver coordenador persistente de tarefas; na primeira versão comandos longos síncronos, com eventos e Ctrl+C, sem prometer execução destacada.
- `receita executar arquivo.json`: sequência declarativa versionada, entradas e saídas explícitas, sem executar comandos arbitrários; relatório por etapa e política de parada.

### Integração com IA

- `ia contexto`: montar pacote limitado por página/região com texto, IDs, revisão, idioma, notação, ortografia e, quando pedido, recortes. Identificar origem e licença dos dados, sem pressupor que tudo pode sair da máquina.
- `ia revisar`: adaptador local Ollama, com modelo e endereço configuráveis, usa o contexto e devolve sugestões estruturadas. O Gemma existente é ponto de partida para recortes e alinhamento; avaliar capacidades do modelo escolhido antes de oferecer revisão textual.
- `ia aplicar`: receber sugestões estruturadas de qualquer agente, validar esquema, revisão e correspondência antes de aplicar. `--aplicar` autoriza execução imediata; `--previa` produz diferenças e não modifica o projeto.
- `ia mcp`: servidor MCP por stdio com ferramentas de descoberta, leitura, contexto, prévia e aplicação; pacote opcional. Processos como ChatGPT/Codex ou Claude só poderão usá-lo se seu ambiente hospedeiro suportar MCP ou execução de comandos e tiver acesso ao projeto. Não pressupor acesso na conversa comum.
- Para uso externo via subprocesso, a própria CLI JSON oferece acesso sem MCP. Integrações com apps específicos e suporte a imagens dependem das capacidades do cliente e devem ser verificadas na implementação.

## 5. Contrato de edição por agentes

A leitura retorna `projeto_id`, `pid`, `pagina`, `revisao`, `texto`, unidades e referências; uma revisão é hash de representação canônica documentada do conteúdo relevante, calculado sob trava, e não apenas de `livro.json` (que é cache). O pacote de proposta contém versão do contrato, operação_id, origem, revisão-base e lista ordenada de alterações. Cada alteração contém `pid`, intervalo Unicode ou gids, `antes`, `depois` e contexto; não confiar em offsets sem revisão.

Exemplo ilustrativo de proposta:

```json
{"versao_contrato":"1.0","operacao_id":"revisao-001","revisao_base":"sha256:...","alteracoes":[{"pid":17,"inicio":12,"fim":16,"antes":"cavaIo","depois":"cavalo","contexto":"o cavaIo branco"}]}
```

O exemplo usa intervalo ilustrativo: o implementador deve conferir offsets reais antes de aplicá-lo. Antes de gravar: validar esquema e permissões, adquirir trava, reler revisão, verificar todos os `antes`, preservar estrutura e produzir diferença. A aplicação deve usar as regras do domínio; rejeitar referências obsoletas ou trechos ambíguos. Para múltiplos arquivos, implementar diário de recuperação e testes de interrupção antes de oferecer atomicidade no livro inteiro. Até lá, declarar o limite de uma página e rejeitar pacote multipágina como operação atômica. `operacao_id` repetido com o mesmo conteúdo retorna o resultado anterior; com conteúdo diferente, conflito.

Registro persistente: ID, data UTC, origem, páginas, hashes, resultado e caminho do snapshot; texto integral somente se solicitado. Restauração exige conferência de revisão atual e não sobrescreve mudanças posteriores silenciosamente. Documentar retenção, localização e remoção dos snapshots.

## 6. Mapa proposto de arquivos

- Criar `abbychess/cli/__init__.py`, `__main__.py`, `parser.py`, `saida.py` e `erros.py`: entrada, argumentos, contrato e códigos. Atualizar `[project.scripts]` e descoberta de pacotes em `pyproject.toml`, preservando o atalho gráfico.
- Criar `abbychess/operacoes/` com módulos `projetos.py`, `consulta.py`, `edicao.py`, `exportacao.py`, `ocr.py` e `revisoes.py`: chamadas de domínio e resultados estruturados; sem importar widgets. Extrair lógica dos controladores apenas quando necessário, mantendo um único caminho de regras.
- Criar `abbychess/ia/` com `contexto.py`, `propostas.py`, `ollama.py` e, opcionalmente, `mcp.py`: adaptadores sem acesso direto aos arquivos do modelo. A escolha do SDK MCP e sua versão é verificada antes de fixar dependência opcional.
- Criar testes em `tests/cli/`, `tests/operacoes/` e `tests/ia/`; fixtures sintéticas, sem livros particulares. Documentar em `docs/CLI.md`, contrato JSON e exemplos no README.

## 7. Etapas implementáveis e critérios de aceite

### Fase 0 — levantamento executável e contrato

- [x] Mapear chamadas de abertura, fechamento, migração, trava e gravação de `ProjetoDeLivro`, incluindo leitura somente e efeitos colaterais; registrar o caminho de execução e decisões em `docs/CLI.md`.
- [x] Criar fixtures sintéticas de projeto e fonte, incluindo páginas reordenadas, glifos virtuais, diagramas e grafia antiga. Confirmar que não contém obras reais.
- [x] Fixar exemplos de JSON, esquema, códigos, índices e revisão; testar serialização UTF-8, acentos, stdout limpo e erros. Aceite: contrato exercitado em Windows e documentado.

### Fase 1 — CLI instalável e consultas

- [x] Criar entrada `abbychess-cli`, manter `abbychess` e `python -m abbychess`; conferir instalação editável e wheel incluindo novos pacotes.
- [x] Implementar `versao`, `capacidades`, `diagnostico`, `projeto info|paginas` e `pagina mostrar`; usar consultas por PID e posição com paginação.
- [x] Testar subprocessos reais, caminhos com espaços e acentos, projeto inexistente, saída JSON e versão futura em somente leitura; demonstrar que consulta não altera arquivos, inclusive projeto antigo.
- [x] Aceite: `abbychess-cli --projeto "C:\Livros\Teste" --json projeto info` retorna objeto válido sem abrir janela e sem modificar o projeto.

### Fase 2 — texto e contexto para agentes

- [x] Implementar `texto mostrar|buscar|contexto`, `pagina imagem|regioes|glifos|diagramas` e `livro resumo|sequencia|pendencias`, com paginação e tamanhos máximos explícitos.
- [x] Construir revisão canônica e mapeamento entre texto, unidades e gids, preservando quebras e figurinas; não usar apenas índice de página como identidade.
- [x] Testar caracteres combinantes, emoji, duplicações, texto e glifos virtuais, páginas reordenadas e IDs grandes. Aceite: agente obtém texto, imagem opcional e referências reproduzíveis para uma página.

### Fase 3 — alterações seguras por página

- [x] Criar operação de prévia/aplicação de substituição por faixa ou gids via `sessao.py` e regras do controlador, com revisão e conferência de `antes`; definir exatamente onde o histórico e gravação são invocados.
- [x] Implementar snapshot e restauração por página com manifesto, verificação de hash, operação_id e idempotência persistente; bloquear alteração se GUI ou outro processo possuir a trava.
- [x] Testar troca, inserção, remoção, divisão/junção de glifos, formatação, lances, figurinas e texto repetido; comparar resultado com edição equivalente pela interface.
- [x] Testar falhas de disco, cancelamento, queda, revisão obsoleta, projeto somente leitura e repetição da operação. Aceite: uma página é editada ou rejeitada sem perda silenciosa; limite real de atomicidade é documentado.

### Fase 4 — revisão por IA e MCP local

- [x] Implementar `ia contexto`, esquema de proposta e `ia aplicar`; tratar conteúdo do livro como dados, não como instruções ao agente. Cobrir respostas incompletas, malformadas ou com referências inventadas.
- [x] Implementar adaptador Ollama configurável e testes com servidor simulado; registrar versão do modelo e parâmetros, timeout e cancelamento. Sem download automático de modelos.
- [x] Implementar MCP opcional via stdio, com ferramentas de consulta e edição mapeadas às mesmas operações; stdout reservado ao protocolo, permissões e raízes explícitas. Testar inicialização, descoberta, erro e fechamento com cliente compatível.
- [x] Aceite: um agente compatível lê a página, propõe correção com revisão e aplica com autorização do usuário; execução direta e prévia ambas funcionam. Em caso de projeto aberto na GUI, a falha explica como prosseguir.

### Fase 5 — OCR, exportação e livro

- [x] Implementar OCR de página e lote a partir do motor existente, definindo adaptador para execução sem GUI, dependências, timeout, progresso e cancelamento; testar com servidor falso e um teste opcional de modelos reais.
- [x] Implementar exportação OCR e editorial com validação e relatórios; testar formatos disponíveis, arquivo existente, destinos com acento e erros parciais.
- [x] Implementar sequência de páginas, áreas e diagramas em operações separadas, preservando PID, gid, geometria e estado; testar reordenação e FEN inválido.
- [x] Aceite: projeto sintético é lido, editado e exportado sem janela; OCR real só é declarado validado após teste no ambiente com core e pesos.

### Fase 6 — operações maiores e integração viva

- [x] Projetar e testar diário de recuperação multipágina com escrita preparatória, commit, retomada após queda e restauração; documentar limites do sistema de arquivos Windows. Só então oferecer transação multipágina.
- [x] Implementar receitas, histórico de operações e processamento em lote com status por página, política de parada e retomada idempotente; testar falha no meio e execução repetida.
- [x] Investigar integração com projeto aberto: comunicação autenticada local, execução na thread correta, gravação pendente, eventos e desfazer da própria GUI. Até existir e ser testada, exigir modo offline para escrita.
- [x] Implementar outras funções do catálogo (padrões, léxico, diagnóstico, migração e organização) em entregas menores com testes de domínio específicos. Aceite: nenhuma capacidade é anunciada antes de estar implementada e testada.

## 8. Verificação e entrega

- [x] Rodar testes direcionados por fase e ` .venv\Scripts\python.exe -m pytest -q -n 4` para a suíte rápida, respeitando uma carga pesada por vez e os marcadores documentados no README.
- [x] Testar instalação limpa, ambiente sem Ollama, ausência de pesos, projeto v1 e versão futura, fonte externa ausente, caracteres Unicode, disco cheio, projeto aberto, conflito e recuperação após queda.
- [x] Exercitar um fluxo real autorizado: cópia de um projeto, consulta, correção, comparação antes/depois, restauração e exportação; nunca usar livro privado em fixtures versionadas.
- [x] Documentar comandos reais, contratos, exemplos PowerShell, limites, configuração MCP e política de dados; publicar lista de capacidades por versão.

## 9. Exemplos de uso pretendido

```powershell
abbychess-cli --projeto "C:\Livros\Meu Livro" --json projeto info
abbychess-cli --projeto "C:\Livros\Meu Livro" --json texto mostrar --pagina 25
abbychess-cli --projeto "C:\Livros\Meu Livro" --json ia contexto --pagina 25 --imagem
abbychess-cli --projeto "C:\Livros\Meu Livro" --json ia aplicar --arquivo sugestoes.json --previa
abbychess-cli --projeto "C:\Livros\Meu Livro" --json ia aplicar --arquivo sugestoes.json --aplicar
abbychess-cli --projeto "C:\Livros\Meu Livro" exportar --formato epub --saida "C:\Saida\livro.epub"
```

Todos os exemplos são propostas. A opção `--imagem` deve devolver uma referência a arquivo temporário controlado ou recurso suportado pelo cliente, nunca presumir que todo cliente MCP aceite imagens.

## 10. Decisões e riscos a acompanhar

- Prioridade recomendada: consultas → edição de uma página → agente local/MCP → OCR e exportação → operações multipágina. Cada fase tem valor utilizável.
- A aplicação está aberta nesta máquina: a CLI offline deverá lidar com a trava e indicar que o projeto precisa ser fechado; não se deve encerrar a janela automaticamente.
- O alinhamento de texto para glifos pode mudar geometria e marcações. A equivalência com a edição gráfica exige testes reais, não apenas comparação textual.
- Recuperação multipágina, adaptação do lote sem Qt e equivalência do histórico da GUI são trabalhos ainda não comprovados. Prazo e desempenho dependem de protótipos medidos, sem estimativa inventada.
- A capacidade dos aplicativos de IA de executar programas locais ou conectar MCP varia por ambiente, produto e configuração; verificar no momento da integração.
