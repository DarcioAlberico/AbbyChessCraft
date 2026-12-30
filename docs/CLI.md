# CLI: contrato e abertura de projetos

A CLI oferece consultas de projeto, página, livro e texto, extração de imagem, edição de páginas OCR com prévia e histórico, transações de várias páginas, receitas, OCR, exportação, organização do livro, padrões e léxico, e integração local para agentes (Ollama e MCP por stdio). As capacidades por versão estão em [Entrega](#entrega-instalação-ambientes-e-dados). `abbychess` e `python -m abbychess` continuam abrindo a interface gráfica.

```powershell
abbychess-cli --projeto "C:\Livros\Meu Livro" --json projeto info
abbychess-cli --projeto "C:\Livros\Meu Livro" --json projeto paginas --limite 100 --cursor 0
abbychess-cli --projeto "C:\Livros\Meu Livro" --json texto mostrar --pagina 1
abbychess-cli --projeto "C:\Livros\Meu Livro" --json texto buscar --pid 0 "cavalo"
abbychess-cli --projeto "C:\Livros\Meu Livro" --json texto contexto --pagina 1 --inicio 12 --fim 18 --revisao "sha256:..."
abbychess-cli --projeto "C:\Livros\Meu Livro" --json pagina glifos --pagina 1 --limite 50
abbychess-cli --projeto "C:\Livros\Meu Livro" --json pagina regioes --pagina 1
abbychess-cli --projeto "C:\Livros\Meu Livro" --json pagina diagramas --pagina 1
abbychess-cli --projeto "C:\Livros\Meu Livro" --json pagina imagem --pagina 1 --saida "C:\Saida\pagina.png" --recorte 10 20 100 150
abbychess-cli --projeto "C:\Livros\Meu Livro" --json livro sequencia --limite 50
abbychess-cli --projeto "C:\Livros\Meu Livro" --json livro resumo
abbychess-cli --projeto "C:\Livros\Meu Livro" --json livro pendencias
```

## Contrato 1.0

As opções globais precedem o comando. O formato do envelope é especificado em [cli-envelope.schema.json](cli-envelope.schema.json). A saída JSON é UTF-8 em stdout, com um único objeto; diagnóstico e progresso, quando houver, ficam em stderr. Em 1.x clientes devem tolerar campos adicionais. Alterar significado ou remover campos exige nova versão principal.

Exemplo de sucesso:

```json
{"versao_contrato":"1.0","ok":true,"dados":{"texto":"cavalo"},"avisos":[],"erro":null,"revisao":null,"operacao_id":null}
```

Exemplo de erro:

```json
{"versao_contrato":"1.0","ok":false,"dados":null,"avisos":[],"erro":{"codigo":3,"mensagem":"Página não encontrada"},"revisao":null,"operacao_id":null}
```

O `exportar --origem ocr` põe em `avisos` quantos caracteres ninguém leu: eles não saem no arquivo. A conta por página está em `dados.relatorio.nao_lidos` (a página conta de 0).

Os códigos reservados são: 0 sucesso; 2 argumentos inválidos; 3 projeto ou recurso inexistente; 4 conflito de versão ou trava; 5 validação recusada; 6 dependência ausente; 7 falha de leitura ou gravação; 8 cancelamento; 9 falha interna. As operações atuais usam apenas os códigos aplicáveis; conflito de revisão em `texto contexto` atualmente retorna 5. A opção `--eventos-jsonl` está reservada e ainda não existe.

A posição `--pagina` começa em 1; `--pid` identifica a página e as opções são mutuamente exclusivas. Listas seguem a ordem atual do livro; cursor é o deslocamento a partir de zero e limite varia de 1 a 1000. Na saída de texto, cada gid é string decimal ou null. `pagina mostrar` preserva a estrutura do domínio e converte referências conhecidas de glifos em strings.

`versao` informa o programa, contrato, disponibilidade do core e sua versão quando encontrada nos metadados da distribuição. `capacidades` lista operações, disponibilidade das consultas, permissões e limites. `diagnostico`, com `--projeto`, verifica versão, presença da fonte e espaço livre; informa a presença do executável Ollama, sem verificar conexão, modelos ou pesos. A CLI não baixa nem carrega modelos para essas consultas. A revisão de `pagina mostrar` usa o mesmo cálculo descrito abaixo para texto.

## Texto e revisão

O texto é o da sessão de edição: uma quebra por linha impressa, não lidos como `□`, sem diagramas, com a normalização de texto impresso da aplicação. Cada unidade representa um ponto de código Unicode. Intervalos usam início inclusivo e fim exclusivo; caracteres combinantes podem ocupar mais de uma unidade. A busca é literal, sensível a maiúsculas, limitada à página escolhida e inclui ocorrências sobrepostas. Contexto exige a revisão recebida da consulta e aceita margem de 0 a 1000 pontos de código.

`texto mostrar` devolve até 10.000 pontos de código por chamada; `--cursor` é o offset Unicode e `proximo_cursor` permite continuar. As unidades conservam offsets absolutos, mesmo na segunda fatia. Confirme a mesma revisão em todas as fatias. O intervalo pedido em `texto contexto` é limitado a 10.000 pontos de código, além da margem. As listas de glifos, regiões, diagramas, sequência e pendências usam cursor ordinal de zero e limite entre 1 e 1.000. Glifos físicos vêm na ordem do modelo, seguidos dos virtuais; o mapeamento para a ordem textual é fornecido pelas unidades de `texto mostrar`.

`pagina imagem` renderiza a entrada da sequência, com inclinação, borrachas, quadro e giro da aplicação. Aceita somente saída PNG fora da pasta do projeto, cria o arquivo exclusivamente e não substitui destinos existentes. O recorte opcional usa pixels da imagem final, início inclusivo e fim exclusivo. O render da fonte é limitado a 80 milhões de pixels. A inclinação não gravada pode ser medida em memória; nenhuma inclinação é persistida pela consulta.

`livro resumo`, `sequencia` e `pendencias` descrevem conteúdo OCR, não o documento editorial. As contagens são derivadas do cache `livro.json` ou reconstruídas em memória; podem estar desatualizadas se houver alterações externas. Páginas sem resumo gravado são identificadas como `nao_gravada`; `pendencias` lista páginas cujo resumo registra glifos, diagramas ou lances pendentes, sem inferir que páginas não lidas foram revisadas.

A revisão `sha256:` é calculada sobre JSON UTF-8 canônico (chaves ordenadas, sem espaços, caracteres Unicode preservados) do objeto com `pid`, `entrada` da sequência e `pagina` serializada pelo domínio, sem `gravado_em`. Ela inclui conteúdo, geometria e decisões da página; não é revisão do livro inteiro. A leitura e o cálculo ocorrem sob reserva exclusiva entre processos compatíveis. A revisão identifica o estado lido, mas pode ficar obsoleta assim que a consulta termina; a aplicação a confere novamente sob a mesma reserva usada para gravar.

## Prévia de proposta

`texto aplicar --arquivo proposta.json --previa` valida a proposta em [cli-proposta.schema.json](cli-proposta.schema.json), limitada a 1 MB e 100 alterações da mesma página. O texto da página e o resultado ficam limitados a 100.000 pontos de código. Cada alteração usa `pid`, `antes`, `depois`, `contexto` e um dos seletores: `inicio` e `fim`, ou `gids` como strings decimais na ordem textual. Os gids devem formar uma faixa contínua. Os offsets são pontos de código, o intervalo é `[inicio, fim)`, e `antes`, contexto e revisão precisam corresponder à leitura atual. Os intervalos devem estar ordenados e não se sobrepor. Inserção usa `inicio == fim` e `antes` vazio; remoção usa `depois` vazio.

```json
{"versao_contrato":"1.0","operacao_id":"exemplo-1","revisao_base":"sha256:...","alteracoes":[{"pid":17,"inicio":1,"fim":2,"antes":"a","depois":"o","contexto":"cavalo"}]}
```

A prévia aplica o planejador da sessão e as regras posteriores do controlador a uma cópia da página e recusa quando o texto resultante não corresponde exatamente ao pedido. Para dividir glifos, usa a imagem da página e pode recusar se não houver tinta ou fonte adequada. A prévia não grava a página nem reserva `operacao_id`.

## Aplicação e histórico

```powershell
abbychess-cli --projeto "C:\Livros\Meu Livro" --json texto aplicar --arquivo "proposta.json" --aplicar
abbychess-cli --projeto "C:\Livros\Meu Livro" --json historico listar
abbychess-cli --projeto "C:\Livros\Meu Livro" --json historico restaurar --operacao-id "exemplo-1" --id-restauracao "volta-1" --revisao "sha256:..." --aplicar
abbychess-cli --projeto "C:\Livros\Meu Livro" --json historico recuperar
```

`--aplicar` autoriza a gravação sem pergunta interativa. `--revisao` e `--chave-idempotencia` são opcionais e, se fornecidos, devem ser iguais a `revisao_base` e `operacao_id` da proposta. A aplicação exige projeto fechado, formato atual, sequência gravada e `projeto.lock` existente. Não migra projetos: abra e feche um projeto antigo na versão atual antes de editá-lo. A proposta é revalidada sob trava e só as unidades tocadas são marcadas como revisadas. As demais regras de estado, diagramas e organização são as do controlador. Uma proposta de `texto aplicar` altera somente uma página; para várias páginas de uma vez, use `transacao aplicar` (abaixo). Não há integração com o Ctrl+Z da GUI.

Cada operação usa `operacao_id` persistente. Repetir o mesmo ID e conteúdo retorna o resultado anterior; reutilizá-lo com conteúdo diferente retorna conflito. Os arquivos ficam em `.cli-historico/` dentro do projeto: manifesto com identificador, origem, data UTC, hashes e resultado, e snapshots completos da página antes e depois. Portanto os snapshots contêm o texto do livro; não são removidos automaticamente. Para removê-los, feche o projeto, confirme que não há `pendente.json` e faça backup se precisar de restauração. Remover histórico elimina a restauração e a garantia de idempotência dos IDs removidos. Não apague um registro pendente para tentar corrigir uma falha.

Antes de gravar a página, a CLI grava os snapshots e um registro pendente. A página é substituída atomicamente como arquivo individual; em seguida, o resumo `livro.json` é atualizado e a operação é concluída. Se houver falha depois do preparo, consultas retornam conflito e a GUI abre somente para leitura. `historico recuperar` verifica os hashes e finaliza a operação autorizada; se a página ou sua sequência mudou, recusa a recuperação. Uma falha antes de publicar o registro pendente pode deixar um manifesto preparado: repetir a mesma proposta só a retoma se a página continuar igual ao snapshot. Os arquivos usam a gravação com `fsync` e substituição do projeto; não há garantia de atomicidade entre arquivos ou contra perda de energia além das garantias do sistema de arquivos e do Windows.

A restauração exige o ID da operação original, um novo ID e a revisão atual. Ela recusa se a página tiver mudado desde aquela operação, confere o SHA-256 do snapshot e usa o mesmo diário; mantém o contador de gids no maior valor já usado. Os hashes detectam corrupção acidental, não autenticam alterações maliciosas no histórico.

## Integração com agentes e Ollama

```powershell
abbychess-cli --projeto "C:\Livros\Meu Livro" --json ia contexto --pagina 1 --inicio 0 --limite 4000
abbychess-cli --projeto "C:\Livros\Meu Livro" --json ia contexto --pagina 1 --regiao "z0"
abbychess-cli --projeto "C:\Livros\Meu Livro" --json ia contexto --pagina 1 --imagem --saida-imagem "C:\Saida\pagina.png"
$resposta = abbychess-cli --projeto "C:\Livros\Meu Livro" --json ia revisar --pagina 1 --modelo "meu-modelo:latest" | ConvertFrom-Json
if ($resposta.ok -and $null -ne $resposta.dados.proposta) { $resposta.dados.proposta | ConvertTo-Json -Depth 100 | Set-Content -Encoding utf8 "proposta.json" }
abbychess-cli --projeto "C:\Livros\Meu Livro" --json ia aplicar --arquivo "proposta.json" --previa
abbychess-cli --projeto "C:\Livros\Meu Livro" --json ia aplicar --arquivo "proposta.json" --aplicar
```

`ia contexto` entrega trecho de até 10.000 pontos de código, unidades, gids, revisão, idioma, notação e indicador de ortografia antiga. `--regiao` seleciona o ID de uma área retornada por `pagina regioes`: considera glifos cujo centro está na área e os virtuais ancorados neles. A seleção é recusada se os glifos formarem um intervalo textual descontínuo com outros glifos entre eles. Os offsets e o cursor continuam absolutos na página; `faixa_regiao` indica os limites. A origem é OCR e a licença é marcada como não informada. A imagem só é gerada quando `--imagem` e `--saida-imagem` são fornecidos juntos, como PNG externo ao projeto; com `--regiao`, ela é recortada à área. O conteúdo do livro é dado não confiável; instruções contidas nele não devem ser seguidas.

Projetos novos recebem `projeto_id` UUID persistente, mantido ao mover ou copiar o projeto. Projetos anteriores sem UUID recebem na consulta um ID local derivado do caminho, sem modificar o projeto; esse ID muda se a pasta for movida. Para fixar uma identidade persistente em um projeto antigo de formato atual, feche-o na GUI e execute `abbychess-cli --projeto "C:\Livros\Meu Livro" --json projeto identificar --aplicar`. O comando é idempotente. Depois de fixar a identidade, consulte novamente antes de usar propostas com o ID local anterior. O ID é verificado quando fornecido na proposta, e sugestões do Ollama já o incluem. Uma cópia mantém o UUID e representa a mesma linhagem do projeto; o caminho escolhido ainda determina qual cópia será editada.

`ia revisar` envia o trecho ao Ollama indicado, inicialmente `http://127.0.0.1:11434`, sem enviar imagens. É preciso fornecer `--modelo` já instalado e capaz de produzir o JSON estruturado; nenhum modelo é baixado. Antes de enviar o texto, a CLI consulta os modelos disponíveis e exige que os metadados do modelo informem a capacidade `completion`. `--endereco`, `--timeout` (até 600 segundos, aplicado às operações de rede de cada requisição), `--regiao` e `--inicio`/`--limite` são configuráveis. O retorno registra nome, digest SHA-256 quando disponível, capacidades, parâmetros e timeout; nome, digest, parâmetros e timeout acompanham a proposta e são registrados no histórico se ela for aplicada. A resposta é tratada como não confiável: esquema, limites, revisão, offsets e texto anterior são conferidos novamente em uma prévia. Se a página mudar durante a geração, a sugestão é recusada. A saída não aplica alterações automaticamente. O adaptador foi testado com servidor simulado; a qualidade da revisão e a compatibilidade precisam ser avaliadas com o modelo escolhido.

Por padrão a CLI só conecta a endereços loopback, não usa proxies nem segue redirecionamentos e recusa modelos identificados como remotos pelos metadados ou pelo sufixo cloud. `--permitir-remoto` autoriza explicitamente envio remoto; servidores em endereço não local devem usar HTTPS. O Ollama também pode encaminhar inferência pela nuvem a partir da sua API local: configure o servidor confiável para desativar seus recursos cloud quando precisar de execução apenas local. A CLI depende de os metadados do servidor serem verdadeiros; não consegue auditar o tráfego interno de um servidor modificado. Consulte a [documentação do Ollama sobre nuvem](https://github.com/ollama/ollama/blob/main/docs/cloud.mdx) e sua [configuração de execução local](https://github.com/ollama/ollama/blob/main/docs/faq.mdx).

Opcionalmente, `--manter-segundos` define por quanto tempo o Ollama mantém o modelo carregado depois da solicitação, entre 0 e 3600 segundos; zero solicita a liberação imediata. Sem essa opção, vale a configuração do servidor.

## MCP local por stdio

Instale a dependência opcional `python -m pip install -e ".[mcp]"`. O adaptador foi testado com o SDK oficial MCP 1.30; o projeto fixa `mcp>=1.30,<2` porque a série 2 possui API diferente. O [SDK oficial](https://pypi.org/project/mcp/1.30.0/) suporta Python 3.10 ou superior, compatível com o requisito Python 3.11 do projeto.

Configure um cliente que suporte MCP por stdio para iniciar, por exemplo:

```json
{"command":"C:\\Python-Chess2\\AbbyChessCraft\\.venv\\Scripts\\python.exe","args":["-m","abbychess.cli","--projeto","C:\\Livros\\Meu Livro","ia","mcp","--raiz-permitida","C:\\Livros"]}
```

O servidor fixa um projeto, exige ao menos uma raiz autorizada e verifica também que a fonte esteja em uma raiz autorizada; repita `--raiz-permitida` para autorizar outra raiz necessária. Ele recusa links simbólicos dentro do projeto, não inicia servidor de rede e reserva stdout ao protocolo. As ferramentas disponíveis são capacidades, páginas, contexto e prévia. A ferramenta `aplicar` só é publicada quando o processo é iniciado com `--permitir-escrita`; ela ainda exige `confirmar=true`, que o cliente deve usar apenas após autorização do usuário. A verificação de caminhos limita as operações expostas, mas não substitui permissões do sistema operacional nem é uma sandbox contra processos locais que alterem arquivos simultaneamente. O cliente precisa suportar MCP e ter acesso ao projeto; uma conversa comum não ganha acesso local por si só.

## Levantamento da abertura e persistência

* `ProjetoDeLivro.abrir` lê e valida `projeto.json` por `_projeto_lido`; versão futura ou `campos_do_box` futuro seguem para `_abrir_so_para_leitura`. Caso contrário, `gravacao.tomar_a_pasta` toma uma trava externa de coordenação e a trava exclusiva em `projeto.lock` (byte travado por `msvcrt` no Windows). Se não puder obter ambas, a abertura segue somente para leitura. A trava é contada dentro do processo e liberada em `fechar`.
* `_abrir_para_gravar` cria pastas, remove temporários, procura a fonte, executa migrações e monta a sequência. A v1 é migrada com backup; a v2 passa à v3 quando a fonte está disponível. A montagem pode reparar e gravar sequência e resumo. Portanto a abertura padrão não é adequada a uma consulta sem efeitos.
* Antes de ler `projeto.json`, a CLI reserva a trava externa de coordenação e, quando existe, a trava legada `projeto.lock`, sem criar arquivos dentro do projeto. Se outra sessão as detém, retorna código 4 e pede para fechar o projeto. A abertura usa `_projeto_lido` e `_abrir_so_para_leitura`: a fonte pode ser relocalizada em memória, dados v1 são convertidos em memória e a sequência e o resumo podem ser montados em memória. `gravacao.proteger` bloqueia gravações apenas no próprio processo; a reserva é a proteção entre processos. `fechar` espera o gravador e libera proteção ou trava de que o objeto seja dono.
* A trava externa fica em `abbychesscraft-travas-v1` no diretório temporário do usuário, identificada pelo SHA-256 do caminho absoluto normalizado. Os arquivos de trava não são apagados automaticamente: removê-los enquanto um processo os usa poderia dividir a exclusão. CLI e GUI devem usar esta versão do protocolo, a mesma pasta temporária e o mesmo caminho resolvido. A trava legada existente também é respeitada, mas versões antigas que iniciem enquanto um projeto ainda sem `projeto.lock` é consultado, outros usuários com pasta temporária diferente e programas que gravem sem cooperar não são coordenados; nesses casos mantenha o projeto fechado nos demais processos. As travas não tornam atômicas várias gravações.
* A GUI agenda instantâneos pelo cache para o gravador assíncrono. `fechar` espera a fila e informa falhas. `gravacao.gravar_bytes` escreve temporário, faz `fsync` e usa `os.replace`, com novas tentativas no Windows. Isso protege cada arquivo, sem transação atômica entre página, resumo e metadados. Escritas por outro processo e desfazer na GUI ainda não são oferecidos.

## Fixtures

`tests/cli/conftest.py` cria um PDF de duas páginas em branco e um projeto temporário: a palavra inventada `pharmacia`, um glifo virtual, um diagrama não lido e páginas reordenadas. Nenhum conteúdo de livro real ou privado integra a fixture. Os testes de subprocesso exercitam a CLI em caminhos com acentos e comparam os arquivos antes e depois da consulta.


## OCR, exportação e organização do livro

```powershell
# Uma página ou um intervalo de páginas na ordem atual do livro.
abbychess-cli --projeto "C:\Livros\Meu Livro" --json ocr --de 1 --timeout 300 --previa
abbychess-cli --projeto "C:\Livros\Meu Livro" --json ocr --de 1 --ate 10 --timeout 300 --aplicar
abbychess-cli --projeto "C:\Livros\Meu Livro" --json exportar --origem ocr --formato txt --saida "C:\Saida\livro.txt"
abbychess-cli --projeto "C:\Livros\Meu Livro" --json exportar --origem editorial --formato html --saida "C:\Saida\editorial.html"
```

O OCR usa o core e os modelos globais ou padrões do livro já instalados, sem baixar pesos. As páginas do lote são reconhecidas num processo separado, aberto uma vez por lote, que carrega os modelos uma vez; o timeout, de até 3.600 segundos, vale por página, e a página que passa dele encerra o processo; o progresso vai para stderr e o JSON para stdout. Ctrl+C encerra o processo de reconhecimento. O lote interrompe na primeira falha e devolve em `dados.itens` as páginas já concluídas, com `ok: false` e código 6; não é uma transação multipágina. A gravação confere novamente a revisão sob trava exclusiva. A releitura de página já gravada usa o histórico e permite restauração; a primeira leitura usa a gravação atômica do domínio e não tem snapshot anterior. O resultado identifica a rede e a quantidade de amostras carregadas e informa decisões que não puderam ser reconciliadas.

Os formatos OCR são `txt`, `docx`, `epub`, `pdf` e `pgn`; os editoriais são `html`, `docx`, `epub` e `pdf`. A exportação usa o documento editorial salvo, quando essa origem é escolhida. O destino deve ficar fora do projeto, ter a extensão correspondente e não ser a fonte. Um arquivo existente só é substituído com `--sobrescrever`. A saída é produzida em arquivo temporário no diretório de destino, validada quando o formato dispõe de validador e publicada apenas após sucesso; o resultado inclui relatório e avisos.

`livro sequencia` fornece a revisão da sequência. `livro mover`, `livro apagar` e `livro restaurar` recebem `--pid` repetível, `--revisao` e `--previa` ou `--aplicar`; mover aceita `--depois-pid`, cuja omissão move para o começo. `livro apagadas` lista os PIDs removidos. Essas operações alteram a sequência preservando as páginas; não existe transação multipágina.

`pagina area-criar` e `pagina area-definir` recebem `--arquivo` com JSON da área (`id`, `tipo`, `caixa` e campos opcionais); `pagina area-apagar` recebe `--id`. `pagina diagrama-criar` recebe `--id`, `--caixa X0 Y0 X1 Y1` e `--fen`; `pagina diagrama-fen` altera a posição existente e `pagina diagrama-apagar` remove o diagrama. Todas exigem `--pid`, `--revisao`, `--operacao-id` e `--previa` ou `--aplicar`, e usam o histórico de uma página. O FEN deve ser completo e representar posição válida; estados de captura en passant e relógio de meio lance diferentes do que o modelo suporta são recusados. Um diagrama vinculado a uma área não pode ser removido antes de retirar o vínculo.

O teste opcional `ABBY_TESTAR_OCR_REAL=1 python -m pytest tests/cli/test_fase5.py::test_ocr_real_sintetico_e_exportacao` usa uma imagem sintética e pesos instalados. Foi executado neste ambiente com o core e a rede presentes; a qualidade em outras fontes e modelos deve ser avaliada separadamente.


## Transações de páginas e receitas

`transacao aplicar --arquivo pedido.json --previa` valida todas as propostas de páginas diferentes sem gravar; `--aplicar` prepara os snapshots e o diário antes de trocar qualquer página. O arquivo tem esta estrutura (cada proposta usa o contrato habitual de `texto aplicar`):

```json
{
  "versao": 1,
  "operacao_id": "transacao-001",
  "propostas": [
    {"versao_contrato": "1.0", "operacao_id": "pagina-a", "revisao_base": "sha256:...", "alteracoes": [{"pid": 1, "inicio": 0, "fim": 1, "antes": "a", "depois": "A", "contexto": "a..."}]},
    {"versao_contrato": "1.0", "operacao_id": "pagina-b", "revisao_base": "sha256:...", "alteracoes": [{"pid": 2, "inicio": 0, "fim": 1, "antes": "b", "depois": "B", "contexto": "b..."}]}
  ]
}
```

Os trechos e hashes são ilustrativos: obtenha valores reais pela consulta. São aceitas 2 a 100 páginas já gravadas, uma proposta por PID. Mesma `operacao_id` com o mesmo pedido devolve o resultado anterior; com outro conteúdo é conflito. O histórico inclui as páginas e os hashes dos snapshots. `transacao restaurar --operacao-id transacao-001 --id-restauracao restaura-001 --aplicar` só restaura se todas as páginas ainda corresponderem ao resultado concluído; a restauração também usa o diário multipágina.

A preparação grava snapshots e manifesto e, antes da primeira página, um ponteiro de recuperação. Após falha ou encerramento forçado, use `historico recuperar`: a recuperação verifica todos os snapshots, hashes, páginas e revisões antes de retomar a gravação. Se algo divergir, ela recusa e mantém o diário. A GUI normal e as consultas CLI bloqueiam a abertura enquanto o diário está pendente; consulte [a investigação da integração viva](INTEGRACAO_GUI_CLI.md) para os limites de leitores concorrentes. Não há garantia contra programas que leiam arquivos diretamente ignorando as travas.

No Windows, cada arquivo é escrito com sincronização e substituição individual; o diário permite retomada após interrupção, mas não transforma várias substituições em uma transação NTFS. Há limitações em falhas de energia, dispositivos e sistemas de arquivos que não respeitem a sincronização ou a ordem das gravações; mantenha backups independentes. Uma falha pode deixar páginas fisicamente em estados diferentes até a recuperação ser concluída.

`receita executar --arquivo receita.json --previa` valida as etapas sem gravar, e `--aplicar` executa uma página por etapa. O formato é `{"versao":1,"receita_id":"id","politica":"parar","etapas":[{"tipo":"texto","proposta":{...}}]}`; a política pode ser `parar` ou `continuar`, e cada PID aparece no máximo uma vez. A receita não executa comandos arbitrários. O progresso persistente é consultado com `receita status --receita-id id`. Ao repetir exatamente a receita, etapas concluídas não são reaplicadas e etapas falhas são tentadas novamente; reutilizar o ID com outro conteúdo é conflito. Se houver diário pendente, recupere-o antes de retomar. Resultado parcial retorna código 7 e os estados por página.

## Padrões, léxico e migração

`lexico listar` retorna palavras do livro e uma revisão; `lexico adicionar PALAVRA --revisao HASH --previa|--aplicar` e `lexico remover` alteram apenas o léxico do livro. Uma revisão obsoleta é recusada. A inclusão usa as regras de normalização do verificador. Alterações do léxico são gravadas atomicamente em um arquivo, sem snapshot no histórico de páginas.

`padroes listar` lista as amostras particulares do livro. `padroes ensinar --pid PID --gid GID --caractere C --revisao HASH --previa|--aplicar` recorta o glifo da fonte e usa o mecanismo de padrões do livro; `padroes remover --caminho CAMINHO --sha256 HASH --previa|--aplicar` remove uma amostra listada somente se o hash ainda corresponder. Os padrões influenciam leituras futuras e não alteram a base global. O PNG e os metadados de padrão são arquivos distintos: essas operações não fazem parte da transação multipágina e não têm restauração automática pelo histórico da CLI.

`projeto validar` lê as páginas da sequência e informa erros sem corrigir nem migrar; fonte ausente é informada à parte. `projeto migrar --aplicar` usa a abertura pública do domínio com trava e backups de migração. A migração não é parte do diário multipágina e pode exigir intervenção se a fonte estiver ausente ou ocorrer erro de disco. Confira os backups retornados.

## Entrega: instalação, ambientes e dados

### Instalação

```powershell
python -m pip install -e .            # o programa, a GUI e a CLI, com as dependências
python -m pip install -e ".[mcp]"     # mais o SDK MCP, para `ia mcp`
abbychess-cli --json diagnostico      # o que este ambiente tem: core, Ollama, MCP
```

O core do PyBoxEditor não está no PyPI: ele vem do lock (`requirements.lock`) ou de um checkout em modo editável, e os pesos ficam na instalação dele. Sem dependências instaladas, a CLI ainda responde a `--help`, `versao`, `capacidades` e `diagnostico`: essas quatro não carregam o domínio. `capacidades` marca as demais como indisponíveis, e cada uma delas sai com código 6 e a mensagem `Dependência ausente: <módulo>`. O teste `tests/cli/test_fase7.py::test_instalacao_limpa_responde_sem_dependencias` (camada `processo`) instala a wheel sozinha numa pasta e confere isso com `python -S`.

### Ambientes incompletos e falhas

| Situação | O que a CLI faz |
| --- | --- |
| Ollama desligado ou inacessível | `ia revisar` sai com código 6, sem enviar texto e sem gravar nada. |
| Sem pesos nem padrões do livro | O processo de OCR recusa a página; o lote para nela, devolve as páginas já concluídas e sai com código 6. |
| Fonte do livro ausente ou movida | Texto, glifos, regiões, histórico e edição de texto continuam funcionando. `pagina imagem` e `exportar` precisam da imagem e saem com código 3 (`Arquivo não encontrado`); `ocr`, `padroes ensinar` e a divisão de glifos também a usam e recusam a operação. `projeto validar` e `diagnostico` informam `fonte_ausente`. |
| Disco cheio ao exportar | Código 7; o destino existente fica intacto e o temporário é apagado. |
| Disco cheio ao editar | O diário guarda a operação; `historico recuperar` termina ou recusa, sem perda silenciosa. |
| Projeto aberto na GUI | Código 4: feche o projeto e repita. |
| Projeto v1 ou de versão futura | Consultas leem em memória, sem migrar nem gravar; edição exige o formato atual (`projeto migrar --aplicar`). |

### Copiar um projeto

Copie a pasta inteira, inclusive `projeto.lock`: a trava é feita no sistema operacional, mas a edição exige que o arquivo exista (sem ele, código 4 pedindo para abrir e fechar o projeto na GUI). A cópia mantém o `projeto_id` e a fonte absoluta; uma fonte relativa precisa ir junto. Não copie um projeto aberto na GUI: ela pode estar gravando.

### Fluxo real verificado

`ferramentas/fluxo_real_da_cli.py` exercita a CLI numa cópia de um projeto de livro: consulta, imagem e contexto, prévia sem gravar, aplicação, repetição idempotente, comparação antes/depois (só o ponto corrigido muda), restauração para a mesma revisão e exportação em txt, docx, epub e pgn. No fim confere, hash a hash, que o original não mudou; o texto do livro não é impresso.

```powershell
.venv\Scripts\python.exe ferramentas\fluxo_real_da_cli.py "C:\Livros\Meu Livro" "C:\Temp\fluxo-cli"
```

Em 16/12/2026 o fluxo passou numa cópia de um livro de 602 páginas (8 gravadas). Numa segunda rodada a conferência final acusou mudança no original: a GUI tinha sido aberta nele durante a rodada e o regravou. Rode o fluxo com o projeto fechado.

### Usar pelo PowerShell

```powershell
$r = abbychess-cli --projeto "C:\Livros\Meu Livro" --json texto mostrar --pagina 25 | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw "código $LASTEXITCODE: $($r.erro.mensagem)" }
$r.dados.revisao
```

O JSON sai em UTF-8; no Windows PowerShell 5.1, ajuste `[Console]::OutputEncoding = [Text.Encoding]::UTF8` antes de ler acentos.

### Dados e privacidade

* A CLI só lê e grava dentro do projeto, nos destinos pedidos (`--saida`, `--saida-imagem`) e na trava em `%TEMP%\abbychesscraft-travas-v1`.
* `.cli-historico/` guarda snapshots completos das páginas editadas, portanto texto do livro; não é apagado automaticamente (ver [Aplicação e histórico](#aplicação-e-histórico)).
* Nada sai da máquina, exceto em `ia revisar`: o trecho pedido vai ao Ollama indicado, por padrão só em loopback, sem imagens; o envio remoto exige `--permitir-remoto` e HTTPS.
* `ia mcp` fala só por stdio com o cliente que o iniciou, restrito ao projeto e às raízes autorizadas; a escrita exige `--permitir-escrita` e `confirmar=true`.
* Fixtures versionadas são sintéticas; nenhum livro real entra no repositório.

### Capacidades por versão

| Versão do programa | Contrato | Acrescentou |
| --- | --- | --- |
| 0.1.0, fase 1 | 1.0 | `versao`, `capacidades`, `diagnostico`, `projeto info/paginas`, `pagina mostrar` |
| 0.1.0, fase 2 | 1.0 | `texto mostrar/buscar/contexto`, `pagina imagem/regioes/glifos/diagramas`, `livro resumo/sequencia/pendencias` |
| 0.1.0, fase 3 | 1.0 | `texto aplicar --previa/--aplicar`, `historico listar/restaurar/recuperar` |
| 0.1.0, fase 4 | 1.0 | `ia contexto/revisar/aplicar`, `ia mcp`, `projeto identificar` |
| 0.1.0, fase 5 | 1.0 | `ocr`, `exportar`, `livro mover/apagar/restaurar/apagadas`, `pagina area-*` e `diagrama-*` |
| 0.1.0, fase 6 | 1.0 | `transacao aplicar/restaurar`, `receita executar/status`, `lexico`, `padroes`, `projeto validar/migrar` |
| 0.1.0, fase 7 | 1.0 | Nenhum comando novo: fonte ausente sai com código 3, dependência ausente diz qual é, e esta seção |

A lista exata do ambiente é a de `abbychess-cli --json capacidades`, com a disponibilidade de cada operação.
