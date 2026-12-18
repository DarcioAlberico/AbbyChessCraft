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

**Estado em 18/12.** A grade abre com 994 linhas. Só as 166 de validação já têm leitura, e 26
delas discordam do gabarito; essas vêm primeiro. As 828 de treino ainda não foram lidas. A
tradução do Ratica deixou o llama-server ocupando de 4 a 13 GB, com o commit livre abaixo de
1 GB, e o vigia parou a dobra 0 na época 4. Ela esperou uma hora pela carga baixar e desistiu.
`ler_fora_da_dobra.py` grava as leituras a cada dobra e pula as dobras já lidas. Rodá-lo com
a máquina livre retoma de onde parou. Depois disso, as linhas de treino discordantes vão para o
começo da fila quando a grade for reaberta. As decisões já gravadas valem, porque são por nome.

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
- **O sintético desenha com fontes**, não cola glifos do treino. A **prosa vem da camada de
  texto de PDFs de xadrez** da máquina, não de domínio público. O texto fica só em
  `%LOCALAPPDATA%`, e o modelo não o reproduz. Os livros do teste e da Seleção ficam de fora
  pelo nome. Colar glifos do treino continua pendente.
- **O marcador no lugar do glifo de xadrez** não foi feito: a CRNN lê as figurinas. O marcador
  depende do voto verde dos votantes de glifo, que espera a quarentena.
- **O exportador dinâmico do torch só exporta um LSTM por processo:** a segunda exportação, no
  mesmo processo, falha com uma dimensão simbólica errada. O `exportar_linha.py` exporta uma vez
  por execução, então isso não o afeta.

## O que falta na KC8

- [ ] Colar glifos do treino no sintético (KL-1), e o marcador no lugar do glifo de xadrez.
- [ ] Conferir a verdade das linhas na grade (o ruído passa para a rede), refazer o pacote e retreinar.
- [ ] Pontuar as combinações do comitê nos dois leitores (KG-3, passo 1). Isso espera o voto da KC7.
- [ ] CA-KL1.1 a 1.3 e CA-KL2.1, na Seleção.
- [ ] Dec-K7, com a CA-KL1.3.
