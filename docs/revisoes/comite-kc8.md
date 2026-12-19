# KC8. Os leitores de linha (18/12, começada)

Ramo `comite-kc8`, criado do `comite-kc4` (a grade da KC4 espera o usuário). Spec KL-1 e KL-2, KT-4.

**Tudo aqui é prévio.** A Seleção não existe (KC2), então nenhuma CA-KL1 é medida. As medidas
abaixo são da validação interna: páginas inteiras do mesmo livro do treino. A CRNN conhece a
fonte, e os números dizem só que a rede aprendeu, não que generaliza.

## O que foi feito

| Peça | O que faz |
|---|---|
| `ferramentas/comite/linhas.py` | O pacote das linhas reais. Só entram as do livro permitido. Validação por página inteira (11, 122, 606). A altura é 48 e o teto de largura 1.280. As imagens ficam num `npy` só, em `%LOCALAPPDATA%`, fora do git. O alfabeto é o mapa de classes, com as ligaduras expandidas, mais o que as linhas trazem |
| `ferramentas/comite/sintetico_de_linhas.py` | 60 mil linhas sintéticas: lances do `python-chess` com figurinas, prosa da camada de texto dos PDFs **sem os livros do teste e da Seleção**, réguas de diagrama. Fontes serifadas do Windows, com troca para a fonte de símbolos nas figurinas. Pontas das linhas vizinhas em cima e embaixo, como nos recortes justos das reais. Degradação no fim |
| `ferramentas/comite/treinar_linhas.py` | A CRNN do core, **com BatchNorm**, em CTC, no `.venv-treino`. Lotes de largura parecida. Reais repetidas 10× por época. Aumento no GPU. CER guloso na validação a cada época. Precisão mista, retomada, trava e vigia. A VRAM fica em metade da placa, com segmentos expansíveis |
| `ferramentas/comite/exportar_linha.py` | ONNX com lote e largura dinâmicos (opset 18), paridade nas 166 linhas de validação (log-probabilidade a 1e-4, o mesmo texto) e cartão. Grava também a leitura da validação pelo ONNX, com o tempo por linha em 1 thread |
| `abbychess/comite/ctc.py` | A decodificação em `numpy`. `gulosa` dá o texto e a confiança por caractere. `feixe` é a busca por prefixos, com `logaddexp`: o `_beam_ctc` do core usa `max` e não soma os caminhos. Testado contra a soma exata de todos os caminhos |
| `ferramentas/comite/medir_linhas.py` | CRNN contra Tesseract (`--psm 7`, `eng`, achado como a L-2 manda), no ambiente do app: CER, CER sem as linhas com figurina e token errado por classe pela régua de `abbychess.tokens`, com IC95 de Wilson. Mede também contra a verdade corrigida |
| `abbychess/comite/marcador.py` | O marcador da §8.1: o conjunto dos glifos de xadrez (as 12 figurinas e os sinais fora do ASCII do mapa), a troca no texto por `\ue000` e na imagem por dois blocos de tinta na diagonal. As caixas das linhas reais saem de `ferramentas/comite/caixas_de_xadrez.py`; as do sintético, do desenho |
| `ferramentas/comite/glifos_colados.py` | O banco dos recortes reais de figurinas e sinais, por classe e estilo, que o `sintetico_de_linhas.py --colar` cola nas linhas |
| `ferramentas/comite/medir_estilos.py` | As provas com figurina de estilo que a rede não viu, sem e com o marcador |
| `tests/test_comite_linhas.py` | 24 testes: feixe contra a probabilidade exata, repetição com branco, confiança, escolha do livro e das páginas, normalização, ida e volta do disco, livros proibidos, lances legais, desenho, troca de fonte, CRNN aprendendo um conjunto pequeno, a medida |

## As linhas reais: de onde vêm

As 1.301 linhas conferidas **misturam livros**, e o nome do arquivo não diz qual. Pelo PDF (a
`pagina_NNNN` é o índice NNNN−1 do PDF), as páginas 10 a 12, 121, 122, 450 e 600 a 610 são do
*A Matter of Endgame Technique*. As outras ficam fora:

- páginas 19, 20 e 23: *Calculation*, que é da Seleção;
- página 9: estilo Yusupov;
- página 6: parece Rubinstein, que é do teste;
- página 5: desconhecida.

Sobram 994 linhas: 828 de treino e 166 de validação. Largura mediana de 495 px; 277 linhas de
um caractere só (réguas de diagrama).

## A verdade das linhas tem erros

Das 166 linhas de validação, a CRNN discordou da verdade em 27. Pela imagem, a verdade errou
em 24 delas, e a CRNN leu 18 inteiras certas. Erros da verdade: `th roughout th is`, `recom mend`, `fo r`, `Fundzmental`, `mis is`,
`trancated`, `in-berween`, `me variations` (por *The*), vírgulas que faltam. Nas linhas sem
figurina em que só o Tesseract discordou, há mais duas: `rwo` (por *two*) e uma vírgula.

**O erro da verdade passa para a rede.** A CRNN leu `rwo` onde a imagem diz *two*, porque o
treino tem `White has rwo pawns`. E ela deixa de pôr as vírgulas de fim de oração que a verdade
também omite.

As 26 correções estão em `%LOCALAPPDATA%\AbbyChessCraft\comite\linhas\correcoes_validacao.json`
(texto de livro, fora do git). As linhas em que os dois leitores concordam com a verdade não
foram revistas.

**A verdade de treino tem o mesmo ruído.** Para corrigi-la há a grade das linhas (abaixo).

## A grade das linhas (18/12)

| Peça | O que faz |
|---|---|
| `ferramentas/comite/ler_fora_da_dobra.py` | Divide as páginas de treino em duas dobras de tamanho parecido. Cada dobra é lida por uma CRNN leve treinada com a outra e com as sintéticas (6 épocas). Assim a leitura não decora o erro da linha. As linhas de validação vêm da CRNN leve, que não as viu. Grava `linhas/grade/leituras.json` |
| `ferramentas/comite/grade_de_linhas.py` | A grade em Qt. Mostra a imagem original, o gabarito e a leitura com as diferenças em vermelho, e um campo com o gabarito para editar. Enter grava (`certa` ou `corrigida`), Ctrl+L põe a leitura no campo, Ctrl+D descarta, Page Up volta. Alt+K/Q/R/B/N/P e os botões põem as figurinas. As linhas em que a leitura discorda vêm primeiro |
| `linhas.py` | Aplica `linhas/grade/decisoes.jsonl` ao refazer o pacote. A corrigida leva o texto novo e a descartada sai. Cada registro diz como foi conferido |
| `tests/test_comite_grade_linhas.py` | A fila, a sessão (gravar, descartar, voltar, continuar), as marcas de diferença, o pacote com as decisões e as dobras |

As decisões são texto de livro: ficam em `%LOCALAPPDATA%`, fora do git. A grade **não é às
cegas**, ao contrário da dos glifos. O objetivo aqui é limpar o gabarito, não medir quantos
suspeitos são erros.

**Estado em 18/12.** Todas as 994 linhas têm leitura, e **166 discordam do gabarito**: 71 na
dobra 0, 69 na dobra 1 e 26 na validação. Essas vêm primeiro na grade. Duas coisas atrasaram a
leitura. Primeiro, a tradução do Ratica deixou o llama-server ocupando de 4 a 13 GB, com o commit
livre abaixo de 1 GB. Por isso o vigia parou a dobra 0 na época 4, e ela desistiu depois de uma
hora esperando. Na segunda vez, um laço tentou de 5 em 5 minutos, e a leitura rodou assim que a
máquina liberou: 8 épocas de ~52 s, contando o que faltava da dobra 0 e a dobra 1 inteira.
`ler_fora_da_dobra.py` grava as leituras a cada dobra e pula as que já foram lidas.

## As combinações (KG-3, passo 1)

`abbychess/comite/combinacoes.py` pontua, com a CRNN, as combinações de um token disputado:
`log P(linha | combinação)`, com a linha inteira e o token trocado. É a soma de todos os
alinhamentos do CTC, não a posição dos picos. A conta tem três partes:

- **`Linha`** faz uma vez por linha o alfa e o beta do texto que a página tem. O alfa dos
  primeiros estados não depende do que vem depois, e o beta dos últimos não depende do que vem
  antes. Por isso os dois servem ao prefixo e ao sufixo de qualquer token.
- **O miolo** anda só os caracteres da combinação. Todas as combinações do mesmo tamanho andam
  juntas, em espaço linear, com uma escala por combinação.
- **A janela** limita o miolo aos quadros em que o prefixo pode ter acabado e o sufixo pode
  começar, a até 25 (em log) do pico.

Os testes conferem a soma por força bruta em linhas curtas e conferem que trocar o token dá a
mesma verossimilhança que refazer a linha, com prefixo vazio, sufixo vazio e repetição na
emenda. Também conferem que a janela não muda o escore.

`enumerar` tira as 2 melhores classes de cada glifo. Se o produto cabe em 64, enumera todas;
se passa, usa a fila de prioridade e corta as menos prováveis.

**Medida fora do app** (`medir_combinacoes.py`, `docs/medidas/2026-12-18-comite-kc8-combinacoes.json`).
Foram as 166 linhas de validação, com a verdade corrigida e a CRNN leve. Ainda não há saída do
comitê de glifo nessas linhas, então a disputa é **simulada**. Um glifo com par confundível
(`l`/`1`/`I`, `d`/`cl`/`a`, `m`/`rn`, `e`/`c`...) fica disputado com chance de 1/2, até 6 por
token. O votante dá `p` à classe certa, com `p` entre 0,2 e 0,8.

| Glifos disputados no token | Tokens | Leitor de linha acerta | Só o glifo acerta |
|---:|---:|---:|---:|
| 1 | 417 | 417 | 210 |
| 2 | 286 | 286 | 76 |
| 3 | 146 | 146 | 17 |
| 4 | 84 | 84 | 5 |
| 5 | 44 | 44 | 1 |
| 6 | 29 | 29 | 1 |
| **todos** | **1.006** | **1.006** | **310** |

A folga mediana entre a primeira e a segunda combinação é de 14 em log.

**Tempo (CA-KG3.2), no pior caso:** um token por linha com 6 glifos disputados (64 combinações),
em 126 linhas. A mediana é 0,93 ms e o p95 é 1,78 ms. O máximo variou entre as rodadas: 4,2 ms
numa e 63 ms noutra, num token só. A causa dessa ponta não foi investigada; pode ser uma pausa da
máquina, que estava treinando as dobras. O alfa e o beta, feitos uma vez por linha, levam 2,1 ms na
mediana e 8,2 ms no p95. A primeira versão, em log com `logaddexp` a cada quadro, levava 3,2 ms
por token na mediana.

**O que a medida não diz.** Na simulação, o par confundível é de um glifo que a CRNN lê bem. Na
disputa de verdade, os glifos são os difíceis, e a CRNN pode estar em dúvida no mesmo lugar.
Além disso, o resto da linha é a verdade, e na página será a leitura de hoje, com os erros dela.
Quem decide é a CA-KL1.2 e a CA-KL1.3, na Seleção.

## O Tesseract como L2 (KL-2)

`abbychess/comite/tesseract.py` faz quatro coisas:

- **Localiza o motor** na ordem da L-2: `ABBY_TESSERACT`, o `PATH` e os dois `Program Files`.
- **Lê uma linha** por `subprocess`, com `--psm 7`, a imagem pelo `stdin`, `OMP_THREAD_LIMIT=1`
  e prazo. Motor que falha ou passa do prazo deixa a linha sem leitura.
- **Pontua as combinações** pela saída dele por caractere. Com `lstm_choice_mode=2`, o hOCR traz,
  em cada caractere escrito, as alternativas do LSTM e a confiança de cada uma; o espaço entre as
  palavras também vem como caractere. O texto da página é alinhado ao que ele leu, para achar o
  trecho do token. Cada combinação recebe o melhor alinhamento com as posições do trecho. Um
  caractere vale o log da confiança da alternativa igual a ele, com piso em 10⁻³, e pular uma
  posição ou um caractere custa o piso. O alinhamento anda em `numpy`, todas as combinações do
  mesmo tamanho de uma vez.
- **`SegundoLeitor`** localiza o motor uma vez por sessão. Sem ele, avisa uma vez, pelo
  `registrar_aviso` que o app passar, e `ler` devolve None. O comitê segue com os votantes de
  glifo e a CRNN (CA-KL2.1, nos testes; a ligação com o comitê no app é da KC9).

Os testes usam um executável falso por `ABBY_TESSERACT`, um `.cmd` que devolve um hOCR escrito
no teste, como a L-2 pede.

**Na mesma disputa simulada:** o Tesseract acerta 1.002 de 1.006 tokens, e a CRNN acerta 1.006.
Os dois concordam e acertam em 1.002. Nos 4 restantes, só a CRNN acerta, e o Tesseract nunca
acerta sozinho. Os 4 erros dele são lances com figurina ou com uma letra que ele não leu (ele
erra 55 dos 71 lances da validação). Ele lê uma linha em 139 ms na mediana e em 166 ms no p95,
contra 5 ms da CRNN.

**O que isso não diz.** A disputa simulada é fácil para os dois. Em particular, o Tesseract
nunca acertar sozinho aqui não quer dizer que ele não ajuda na página de verdade. A CA-KL1.3
decide, na Seleção, se a CRNN fica. Se ela sair, o L2 fica sozinho. A regra que junta os dois
leitores, e o peso de cada um no escore, saem da Seleção pela KG-5.

## O marcador no lugar do glifo de xadrez (§8.1)

**Como é.** Antes de a linha ir ao leitor, cada figurina ou sinal de xadrez que os votantes de
glifo leram com verde vira o marcador. No texto ele é `\ue000`, um caractere de uso privado que
nenhum livro traz. Na imagem, a caixa do glifo é apagada com o tom do papel (percentil 90 da
linha) e recebe dois blocos de tinta na diagonal, como `▚`, com 0,42 da altura e largura mínima de
0,21. A tinta é o percentil 2 da linha, e no máximo o papel menos 80. A troca é feita na imagem
já normalizada para 48 px, igual no treino e no app. `! ? + =` não entram: aparecem também na prosa.

**As caixas.** No sintético, saem exatas do desenho (`getbbox` da fonte), levadas pela rotação
e pela escala da degradação; as 60 mil linhas foram refeitas com as mesmas sementes, e as imagens
não mudaram. Nas linhas reais, saem do alinhamento forçado do CTC (`ctc.alinhamento`, Viterbi)
com a CRNN anterior, mais os componentes conexos da imagem: entra o componente cujo centro cai
entre os pontos médios das colunas vizinhas e que toca a faixa do meio da linha. Foram 640
glifos em 194 linhas, nenhum sem caixa e nenhuma linha sem alinhamento; a folha de conferência
ficou fora do git. Numa linha, a imagem tem um `♗` que a verdade não traz: é caso para a grade.
**Oito caixas saíram erradas** (visto em 19/12), todas de `♗` que encosta no `x` seguinte (`♗xd7`), em
linhas de treino: 5 pegam também o `x`, e 3 só a cruz dentro do bispo. O `♗` e o `x` formam um
componente só, e o centro dele cai perto do limite entre os dois. Corrigido no mesmo dia: o componente
que contém os dois centros, e em que a tinta afina entre eles (até 1/12 da altura), é cortado na coluna
mais fina. As 8 ficaram certas, conferidas a olho, as outras 632 não mudaram, e os dois modelos agora dão
as mesmas 640 caixas. O `xadrez.json` foi refeito, e o antigo ficou ao lado (`xadrez.antes-do-corte.json`).
Os treinos com o marcador (`kc8-marcador-leve` e `kc8-colada-leve`) usaram as caixas antigas; a validação
não tinha nenhuma das erradas, então as medidas valem.

**O treino.** Cada glifo com caixa vira o marcador com chance de 0,7, sorteado a cada exemplo.
Assim a rede aprende as duas formas: no app, o glifo que não for verde continua chegando a ela.
A validação é medida das duas maneiras (nada marcado e tudo marcado), e a melhor época é a da
média. O Tesseract não conhece o marcador; na pontuação das combinações, a posição dele casa com
qualquer coisa.

**Os números** (validação interna, verdade corrigida, `docs/medidas/2026-12-18-comite-kc8-marcador.json`):

| | CRNN anterior | CRNN com marcador, sem marcar | CRNN com marcador, marcada |
|---|---:|---:|---:|
| CER de validação do treino (verdade do pacote) | 0,59 % | 0,70 % | 0,69 % |
| Tokens disputados certos, CRNN | 1.006/1.006 | 1.006/1.006 | 1.006/1.006 |
| Tokens disputados certos, Tesseract | 1.002/1.006 | 1.002/1.006 | 1.004/1.006 |
| Linhas com glifo de xadrez, exatas fora do glifo | 22/22 | 19/22 | 18/22 |
| CER fora do glifo, nessas linhas | 0,00 % | 0,69 % | 0,93 % |

Com o marcador, o Tesseract lê a linha marcada e acerta 3 tokens a mais do que lendo o recorte
original (1.001 de 1.006, com o mesmo modelo).

**O que isso diz.** Neste livro, o marcador não ajuda: a CRNN anterior já lia o resto das linhas
com figurina sem erro. O modelo novo erra 4 dessas linhas, quase tudo por espaço perdido ou a
mais junto ao glifo ou às reticências (`c1=♕44.`, `allow...♔e2`, `5 1.f3`), e uma vez lê `=`
como `-` ao lado do marcador. A diferença total é de 0,1 ponto no CER, com um treino de cada
lado; não dá para separar da variação entre treinos (os dois modelos de dobra ficaram em 0,74 %
e 0,78 %, com metade das reais). Onde o marcador pode ajudar é na fonte que a rede nunca viu,
e isso só a Seleção mede. O modelo padrão das ferramentas continuou o `kc8-previa-leve` até 19/12.

## Os glifos do treino colados no sintético (KL-1, 19/12)

**Por quê.** As figurinas do sintético vinham de duas fontes de símbolos da máquina, e as das
linhas reais são de um livro só. Cada livro traz a sua. O pacote de glifos tem recortes reais de
muitos estilos, e a spec pede que eles sejam colados nas linhas.

**O banco** (`glifos_colados.py`): só a parte de treino do pacote, só recortes não esticados (o
esticado para 32×32 perdeu a proporção), sem os suspeitos e os recusados da KC4, sem os de
proporção fora do comum (cavalos com o topo cortado), até 150 por classe e grupo. São 9 estilos
com peças bastantes. `★`, `☆` e outros sinais que só têm recortes esticados continuam na fonte.

**A colagem.** Em 70 % das linhas, figurinas e sinais vêm do banco, um estilo por linha, pintados
com a tinta da linha e degradados com ela. O tamanho, o pé e o vão saem das 531 figurinas das
linhas reais de treino: altura de 1,0 a 1,3 vez a do algarismo, o pé na linha de base. O resto
da linha continua na fonte: colar só cobre os glifos de xadrez, não as letras. O texto, a fonte e a
degradação são os de antes, com as mesmas sementes; sem `--colar`, a saída é a antiga (conferida em
400 linhas).

**As provas** (`medir_estilos.py`): 2.000 linhas novas, 698 com glifo de xadrez e 1.882 figurinas, em
três versões que só diferem na figurina. Os **estilos guardados** são os da validação interna do
pacote, grupos que nenhum treino de linha usou; só um deles tem peças bastantes para ser o estilo
da linha. `docs/medidas/2026-12-19-comite-kc8-estilos.json`.

| Figurina da prova | | `kc8-previa-leve` | `kc8-marcador-leve` | `kc8-colada-leve` |
|---|---|---:|---:|---:|
| Da fonte do Windows | peças certas | 1.880 | 1.870 | 1.875 |
| | CER fora, sem / com marcador | 0,11 % / – | 0,24 % / 0,16 % | 0,09 % / 0,10 % |
| Estilos do treino (só a colada os viu) | peças certas | 1.813 | 1.750 | 1.882 |
| | CER fora, sem / com marcador | 0,41 % / – | 0,54 % / 0,21 % | 0,08 % / 0,06 % |
| Estilos guardados (nenhuma viu) | peças certas | 1.864 | 1.775 | 1.881 |
| | CER fora, sem / com marcador | 0,17 % / – | 0,35 % / 0,23 % | 0,08 % / 0,08 % |

"CER fora" é o do resto da linha, sem o glifo de xadrez.

Na validação interna (o livro das linhas reais), o CER contra o pacote é 0,61 %, contra 0,59 % da
prévia e 0,70 % da que só tem o marcador. Os 1.006 tokens disputados continuam certos. Das 22 linhas
com figurina, 21 saem exatas fora dela (20 com o marcador; a prévia, 22).

**O que isso diz.**

- **A figurina desconhecida estraga também o texto em volta.** Nos 9 estilos do treino, cujos recortes ela não
  viu, a prévia erra 69 figurinas em 1.882, e o CER do resto da linha vai de 0,11 % a 0,41 %.
- **A colagem resolve isso na prova.** Nos estilos guardados, ela erra 1 figurina (a prévia, 18), e
  o CER do resto cai de 0,17 % para 0,08 % (diferença de −0,17 a −0,02 ponto, IC95).
- **O marcador ajuda quando a figurina é desconhecida:** no mesmo modelo, o CER do resto cai de
  0,54 % para 0,21 % e de 0,35 % para 0,23 %. Com a colagem, o ganho dele some, porque a rede já
  lê a figurina.

**O que isso não diz.** A prova é sintética: a letra é de fontes que a rede conhece. Os estilos
guardados são, na prática, um só, e grupo de estilo não é fonte nem livro. É um treino de cada.
Nenhum recorte nomeia o livro (KC1), então o banco pode ter figurinas de livros da Seleção, com a
mesma ressalva dos votantes de glifo: se a CA-KD2.3 tirar recortes do treino, o banco e as linhas
se refazem. Quem decide é a Seleção.

**O padrão das ferramentas (19/12).** Por decisão do dono, `caixas_de_xadrez.py` e
`medir_combinacoes.py` usam o `kc8-colada-leve` quando não recebem `--modelo`; o nome fica num lugar
só, `MODELO_PADRAO` em `linhas.py`. Com ele, os 1.006 tokens disputados continuam certos, e 639 das 640
caixas das linhas reais saem iguais. A que muda é uma das oito erradas: antes pegava o `x`, agora pega
só a cruz do bispo (corrigidas depois, ver a seção do marcador). No app nada muda: ele ainda não usa
leitor de linha (KC9).

**A saída 127.** O treino grava tudo, escreve o resumo e só então o processo sai com 127, em vez
de 0, nas duas vezes em que treinou até o fim; retomado sem época a fazer, sai com 0. O
modelo exportado dá os mesmos textos que o treinado nas 166 linhas. A causa não foi investigada.

## Os números (validação interna, 166 linhas, 3 páginas)

A rede do core **sem BatchNorm não aprende**: em 12 épocas, a perda para em 3,4 e o CER fica
em 99 %. Com BatchNorm, um subconjunto de 8 mil sintéticas chega a 0,9 % com lote 16 e Adam
1e-3, e a 1,1 % com lote 32 e 3e-3.

| Leitor | Verdade | CER | CER sem figurina | Linha exata | Token de Prosa errado (IC95) | Token de Lance errado |
|---|---|---:|---:|---:|---|---|
| CRNN completa (64-128-256) | do pacote | 0,59 % | 0,56 % | 83,7 % | 40/1.149 = 3,5 % (2,6–4,7) | 1/71 |
| CRNN completa | corrigida | 0,19 % | 0,20 % | 93,4 % | 12/1.141 = 1,1 % (0,6–1,8) | 0/71 |
| CRNN leve (24-48-96) | do pacote | 0,59 % | 0,56 % | 84,3 % | 41/1.149 = 3,6 % (2,6–4,8) | 1/71 |
| CRNN leve | corrigida | 0,14 % | 0,15 % | 94,6 % | 9/1.141 = 0,8 % (0,4–1,5) | 0/71 |
| Tesseract 5.5 | do pacote | 2,63 % | 1,20 % | 66,9 % | 76/1.149 = 6,6 % (5,3–8,2) | 55/71 |
| Tesseract 5.5 | corrigida | 2,03 % | 0,64 % | 78,9 % | 34/1.141 = 3,0 % (2,1–4,1) | 55/71 |

O Tesseract erra o Lance porque não tem as figurinas: ele lê `♔e4` como `e4` ou `He4`.
O primeiro do feixe (largura 8) é igual ao guloso nas 166 linhas.

**Os erros que sobram na CRNN** (verdade corrigida):

- vírgulas de fim de oração;
- `’` lido como `,` (`Don,t`);
- as aspas curvas (`“computer analysis”` saiu `ccomputer analysis,`);
- dois espaços a mais (`j ustification`, `unanno tated`).

**Tempo por linha** (ONNX Runtime CPU, largura mediana 559 px, decodificação fora):

| Variante | 1 thread | 4 threads | Lotes de 16, 1 thread | Lotes de 16, 4 threads | ONNX |
|---|---:|---:|---:|---:|---:|
| Completa | 16,8 ms | 9,1 ms | 18,7 ms | 8,8 ms | 4,9 MB |
| Leve | 5,3 ms | 3,6 ms | 5,9 ms | 3,2 ms | 3,0 MB |

Ler em lote não ajuda. Com pesos aleatórios e largura de 496 px, a convolução 1D no lugar do
LSTM (32-64-128, 4 dilatações) leu em 4,35 ms; não foi treinada. Os detalhes estão em
`docs/medidas/2026-12-18-comite-kc8-previa.json`.

## Onde se afasta da spec

- **A rede tem BatchNorm.** A do core como está não aprendeu nada; `--sem-bn` a mantém. As
  convoluções da variante leve são 24-48-96. O BiLSTM 2×128 é o do core.
- **5 ms por linha:** a variante leve passa um pouco (5,3 ms) em 1 thread e fica dentro (3,6 ms)
  em 4. A spec não diz quantas threads; se for 1, a convolução 1D é a saída que ela prevê.
- **O sintético desenha as letras com fontes** e só cola do treino as figurinas e os sinais. A **prosa vem da camada de
  texto de PDFs de xadrez** da máquina, não de domínio público. O texto fica só em
  `%LOCALAPPDATA%`, e o modelo não o reproduz. Os livros do teste e da Seleção ficam de fora
  pelo nome.
- **O marcador** está pronto e treinado, mas no app depende do voto verde dos votantes de
  glifo, que espera a quarentena (KC7) e a ligação do comitê (KC9). O modelo treinado com ele
  também lê figurinas, porque no app nem todo glifo será verde.
- **O exportador dinâmico do torch só exporta um LSTM por processo:** a segunda exportação, no
  mesmo processo, falha com uma dimensão simbólica errada. O `exportar_linha.py` exporta uma vez
  por execução, então isso não o afeta.

## O que falta na KC8

- [x] Colar as figurinas e os sinais do treino no sintético (KL-1). As letras continuam nas fontes.
- [x] O marcador no lugar do glifo de xadrez (§8.1), treinado e medido. Falta ligá-lo ao voto verde no app.
- [x] Separar o `♗` do `x` quando se tocam, nas caixas das linhas reais (8 de 640). O próximo treino já as usa.
- [ ] Conferir a verdade das linhas na grade (o ruído passa para a rede), refazer o pacote e retreinar.
- [ ] Pontuar as combinações do comitê nos dois leitores (KG-3, passo 1). Isso espera o voto da KC7.
- [ ] CA-KL1.1 a 1.3 e CA-KL2.1, na Seleção.
- [ ] Dec-K7, com a CA-KL1.3.
