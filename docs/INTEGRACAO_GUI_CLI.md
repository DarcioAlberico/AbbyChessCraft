# Investigação: integração da CLI com uma sessão aberta

A integração de escrita com uma janela aberta não está implementada. A CLI exige a trava exclusiva e pede que o projeto seja fechado. O servidor MCP usa as mesmas operações offline; ele não é um canal de comando da janela. Não há transporte local autenticado, nem integração com o desfazer da sessão.

Uma implementação futura deve iniciar o serviço dentro da própria aplicação, com um endpoint local de acesso restrito ao usuário e segredo aleatório por sessão, sem credenciais em argumentos de processo ou logs. O cliente deve descobrir o endpoint e comprovar o segredo antes de enviar operações. É necessário proteger também contra conexões de outros usuários e contra reutilização de segredos após o fechamento; o nome do projeto ou um PID não são autenticação. A escolha concreta de named pipes no Windows ou socket em outros sistemas exige testes nas plataformas suportadas.

O processamento deve entrar na thread proprietária do controlador da janela, usando o mecanismo de execução e eventos da aplicação. Antes de aceitar uma escrita, essa thread deve comparar a identidade e a revisão atuais, considerar alterações ainda em memória e gravações pendentes, e usar os mesmos comandos e histórico de desfazer/refazer da interface. O resultado só deve ser confirmado depois da política de gravação definida para a sessão; falhas e cancelamentos precisam ter estado recuperável. Uma alteração feita diretamente no disco não atualiza com segurança o cache, os eventos nem o histórico da janela.

O aceite precisa cobrir autenticação incorreta, desconexão e repetição, duas janelas ou clientes, perda de conexão após aplicação, edição local concorrente, gravação pendente, fechamento durante uma solicitação, entrega de eventos e equivalência de desfazer/refazer. Até esses testes existirem, não anunciar capacidade de edição viva.

## Isolamento do diário offline

A trava exclui escritores e as consultas da CLI enquanto uma transação está ativa. Um diário pendente bloqueia consultas da CLI e a abertura normal da GUI; instâncias da GUI já abertas em modo somente leitura recusam nova leitura de página gravada enquanto o diário está pendente. Instâncias antigas ou programas externos que leem os arquivos diretamente não obedecem a esse protocolo e podem observar páginas em momentos diferentes. A garantia não é uma transação do sistema de arquivos nem isolamento contra leitores que ignorem a trava e o diário.
