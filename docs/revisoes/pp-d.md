# Passo PPD: a notação descritiva (fora dos marcos)

**Pedido em 2026-12-08** ("Suporte completo"), depois de CA-F2.3: o Xadrez Básico é todo em notação descritiva, e só o juízo da palavra a conhecia. No mesmo dia o usuário pediu também a descritiva inglesa. Ramo `notacao-descritiva`, da main com o PR #17.

| Parte | Ação | Prova | O que ficou |
|---|---|---|---|
| 1 | `abbychess/descritiva.py`: o lance com as letras em inglês ("P4K", "N3BK", "BxPB") vira o movimento legal da posição. A fileira conta do lado de quem joga; a coluna tem o nome da peça; a peça tomada, a coluna do peão e a casa filtram; o lado da peça ("TR") só desempata; a promoção sem peça é a dama | `tests/test_descritiva.py`: as aberturas, as pretas, as tomadas, o en passant, as promoções, os ambíguos e os sem movimento | — |
| 2 | `lances._em_san` reconhece a descritiva latina nos idiomas em que o rei é R (português, espanhol, francês); `lances.jogada` joga o SAN pelo python-chess e a descritiva pelo resolvedor; o "desc." e o "e.p." vão com a avaliação | `tests/test_lances_descritivos.py`: a Ruy Lopez valida o diagrama e sai no PGN em algébrico; o espanhol com o A; o ilegal, o ambíguo e o xeque que não é; o token da fila | — |
| 3 | O decodificador (fila Lances, F-3) joga por `lances.jogada`; o juízo da palavra aceita o A do alfil espanhol e o F do fou francês | `tests/test_decodificador_de_lances.py`, `tests/test_contexto.py` | — |
| Xadrez Básico | As reticências soltas ("1. . . .", "1. .. .", "1. …", "Se 1. . . .,T2R") juntam-se ao número, e o lance é das pretas, na linha, no F-3 e na fila (`lances.juntar_palavras`); a casa de onde a peça sai ("T(7C)7TR+!", ou só a fileira, "T(1)1D") filtra; na fila, o ")" e o ";" antes de haver posição não perdem o diagrama | Os mesmos arquivos, com as palavras das p. 251 e 252 | Abaixo |
| Inglesa | `descritiva` reescreve a inglesa na ordem latina ("N-KB3" é "N3BK"): o hífen, o lado antes do nome, o "Kt", a casa da tomada com "/" ou parênteses. Na linha, no token e na fila: o xeque e o mate por extenso ("ch", "dis.ch", "mate", colados ou soltos), o roque "Castles", "Castles QR" e "Castles(Q)", e o número sem ponto ("1 P-K4", "12 ... N-B3"). O juízo da palavra aceita a inglesa. Só nos livros com as letras inglesas; cada idioma lê só a ordem dele | Os mesmos quatro arquivos de teste | Abaixo |
| Parêntese do lance | O ")" que fecha um "(" do próprio lance ("P-R8(Q)", "P8T(C)", "Castles(Q)") não fecha variante: a linha acabava ali, e a fila perdia a posição | Os mesmos arquivos | — |

**Nenhum teste do algébrico mudou.** Três mudanças alcançam o algébrico, com teste:

- "1. ... e5" era lido como "1.e5" das brancas, e agora é "1...e5";
- o número sem ponto antes de um lance é número em qualquer notação ("1 e4 e5", "27 ♔xh2"), mas antes de prosa segue prosa. Ele não começa por 0 (o "o" do espanhol lido como "0") nem leva o peão que chega à primeira ou à última fileira sem promover ("del 1 al 8" lido "del 1 a1 8");
- o ")" da promoção entre parênteses.

A lista de linhas da fila mostra o texto como está: só a passada que joga junta as palavras.

## A medida

Numa cópia de cada projeto (o original não foi aberto), a validação de cada diagrama lido e a passada da fila, antes (main) e depois.

**Xadrez Básico (descritiva latina), as 5 páginas lidas (251, 252, 301, 302, 542):**

| Medida | Antes | Depois |
|---|---|---|
| Diagramas com validação | 1 de 5 | 5 de 5 |
| Confiável pelos lances | 1 (p. 301, só pelo "12.O-O-O") | 1 (p. 251, 5 de 5 lances) |
| Lance ilegal | 0 | 4 |
| Tokens de lance na fila | 1 | 92 (8 legais, 3 ilegais, 81 sem posição) |

**Os 4 ilegais são erros da leitura do tabuleiro, e não da notação:**

- **p. 251 d1:** falta o bispo branco que "TxB" toma, e o OCR perdeu o número de "1. B8C!".
- **p. 252 d0:** a posição não é legal com as brancas a jogar.
- **p. 252 d1:** "1...D6T+" passa, mas falta o cavalo preto do "C6R+desc.", e o peão de g4 protege h3.
- **p. 301 d0:** o diagrama tem quatro torres brancas, e o texto que o segue é de lances anteriores. Na main ele era o confiável, só pelo roque.

Os 3 ilegais da fila caem nos mesmos diagramas. Os 81 sem posição vêm:

- da partida que começa numa página não lida (p. 542);
- da posição ilegal da p. 252 d0;
- do texto da p. 301, que volta a lances de antes do diagrama.

**Grau, *Rudimentos* (algébrico espanhol; as p. 25 a 27 explicam a descritiva), 211 páginas, 192 com algo:**

| Medida | Antes | Depois |
|---|---|---|
| Confiável pelos lances | 92 | 92 |
| Lance ilegal | 57 | 59 |
| Sem validação | 339 | 337 |
| Lances legais na fila | 1.346 | 1.374 |
| Lances ilegais na fila | 32 | 35 |
| Sem posição na fila | 5.970 | 5.956 |

**O que mudou, diagrama a diagrama:**

- **p. 27:** "5.CxPA", na lição da descritiva, valida o diagrama.
- **p. 162:** o terceiro diagrama passa de 1 para 2 lances.
- **p. 194:** sai de confiável para ilegal porque o livro imprime "27 ♔xh2" sem ponto e o OCR perdeu o rei. O número agora conta, e o erro do texto aparece.
- **p. 26:** o exemplo didático "1.P4R P4R" fica sob um diagrama que não é a posição dele, e sai ilegal.

**Na fila:**

- **Os 28 legais a mais** vêm dos números sem ponto do livro (p. 77, 95, 107, 154).
- **Dos 3 ilegais a mais, 2 são erros reais do OCR:** o "xa2" sem a dama, na p. 110, e o "xh2" da p. 194.
- **O terceiro é falso alarme:** na p. 24, uma página de tutorial, o ";" da prosa já não apaga o diagrama de mate, e o exemplo "Así, 6.♘c3" é jogado nele.

Duas leituras falsas que a medida achou foram consertadas antes desta tabela: o "o" lido como "0" (p. 180, que tirava um confiável) e o "del 1 a1 8" (p. 25).

## Os livros da pasta de descritiva (F1 a F7)

Uma análise de 15 livros em descritiva (português, espanhol e inglês; fora do git, porque o repositório é público) achou sete falhas no ramo, com sondas reproduzíveis. Cada uma teve um commit vermelho e um verde:

| Falha | Ação | Prova |
|---|---|---|
| F1 | O ";" separa um par do seguinte ("1. P4R, P3R; 2. P4D, P4D;"): na linha e na fila ele espera o token seguinte, e só o número esperado continua. Outro número, prosa, variante ou lance sem número acabam a linha, como antes; "12...Ta6; 12...Ta7" segue cortando | `tests/test_lances_descritivos.py`, `tests/test_decodificador_de_lances.py` |
| F2 | O número com travessão do Fischer em português ("7 — P4TD", "7— P4TD", "1—P4R", "10 — ... CD3B"): `lances._com_o_travessao` troca o travessão pelo ponto, com o gid dele, só antes de um lance ou das reticências | Os mesmos, e `tests/test_contexto.py` |
| F3 | O travessão e o "--" entre a peça e a casa da inglesa ("P—K4", "P--K4"; o OCR do Internet Archive lê o travessão "--") | `tests/test_descritiva.py` e os mesmos |
| F4 | A peça pela coluna onde está ("TC×P"): depois de T, C e B, o nome de outra coluna filtra, como a coluna do peão; o R e a D seguem lado, que só desempata | `tests/test_descritiva.py`, `tests/test_lances_descritivos.py` |
| F5 | O en passant espanhol "a.p." e o colado antes do xeque ("fxg3a.p.+"), no algébrico e nas duas descritivas; solto, "a.p.+" passa o xeque ao lance anterior | `tests/test_lances_descritivos.py` |
| F6 | O juízo da palavra conhece o "×", a origem entre parênteses e a peça pela coluna da descritiva latina ("D×C3T+!", "C(4)2R", "TC×P") | `tests/test_contexto.py` |
| F7 | O juízo sugere as trocas do OCR na inglesa: O por Q, I, l, \| ou i por 1, S por 5 ("O--Kt3", "R--BI", "Q-KS"), só quando a palavra trocada é lance inglês | `tests/test_contexto.py` |

`_na_palavra` (decodificador) e `_em_san` (lances) tinham passado de complexidade 10 com o passo; ambos foram divididos.

**As sondas da análise:** todas passam, menos duas, que ficam como estão:

- **"1. P4R, P4R; ... 3. A5C, P3TD; 4. ..., C3A":** o texto pula o 4º lance das brancas, e a linha para em 6, como manda a regra do número que não é o esperado. A sonda pedia 8 lances, e o texto tem 7.
- **"2 O-R5" na linha:** a troca do O pelo Q é do juízo (F7), como a análise pediu, e não do resolvedor. O juízo sugere o Q, e a linha lê o lance depois da correção.

**A medida não muda:** no Xadrez Básico e no Grau, F1 a F7 dão os mesmos números, página a página, que a tabela acima.

## As sobras da análise (2026-12-09)

Do que a análise dos 15 livros deixou "fora do lance", três itens não pediam decisão do usuário e entraram, cada um com um commit vermelho e um verde, no ramo `descritiva-legenda`:

| Item | Ação | Prova |
|---|---|---|
| A legenda que diz o lado | "Posición después de 30. ...P×P", "Posição após 7 — P4TD", "Position after 12 N-B3", "después de la jugada 17 de las negras", "after Black's 17th move": a vez é do outro lado (`diagramas.ler_legenda`, depois do core e do verbo). O que segue o número precisa ser lance em algum idioma; a frase precisa ter cara de legenda: "Posição", "Position" ou "Diagrama" logo antes do "após", ou o "após" no começo, e o lance ou a cor fechando a frase | `tests/test_diagramas.py` |
| O en passant descritivo no primeiro lance | "1. PxP a.p." logo depois do diagrama: quando o lance não é jogável sem a casa do en passant, e só uma casa possível o faz en passant, ela entra (`lances._com_en_passant`, o mesmo da linha e da fila). O "PxP" que já é jogável sem ela não a ganha | `tests/test_lances_descritivos.py`, `tests/test_decodificador_de_lances.py` |
| A casa solta da inglesa na prosa | "a pawn on QB4", "the knight on KB3": a casa sozinha é provável no juízo, como a latina ("em 3CD") e a algébrica ("pawn on c6"), que já passavam. Para virar casa, só o O troca pelo Q ("OB4"): com o algarismo trocado, "OS", "Ol" e "OBS" virariam casas | `tests/test_contexto.py` |

**A legenda contra a prosa.** A primeira versão lia "after N lance" em qualquer lugar da linha. Nos três PDFs ingleses com camada de texto da pasta (Eagan, *Chess Strategy*; Horowitz e Reinfeld, *Chess Traps* e *The Macmillan Handbook*), 59 das 79 linhas com "after N" eram prosa e ganhavam um lado ("After 4 NxQ White is two Pawns up"). A prosa encostada no tabuleiro entra em `legendas_dos_boxes`, e o lado da legenda vale como dito. Com a cara de legenda, as 79 linhas não dizem nada. Os livros em espanhol e o Fischer não têm camada de texto: as legendas deles vêm só das transcrições da análise, nos testes.

**As manobras e as casas soltas** ("C(1C)2D-3C", "em 3CD", "hacia 4AD", "en 2C") já acabavam a linha antes delas: ficou um teste de guarda.

**A medida:** nos dois livros, nenhuma legenda diz o lado pelo lance (o Xadrez Básico tem 5 diagramas, todos com legenda; o Grau, 488, 395 com legenda), e o lado de nenhum diagrama muda. A validação e a fila dão os mesmos números, página a página, que a medida de F1 a F7.

## O que não foi verificado

- **A inglesa num livro real:** não há livro inglês em descritiva entre os projetos; a regra vem dos testes. Ficaram de fora:
  - o "x" com espaços ("P x P", três palavras);
  - a barra na origem ("R/1-K1");
  - a conferência do "ch" solto na fila: ele conta como sinal, mas não confere o xeque (na validação, confere).
- **O francês** (R D T F C) entra pelas mesmas regras, sem livro real.
- **Os 15 livros da análise não foram lidos pelo programa:** quase todos são só imagem. F1 a F7 foram vistos pelas sondas e pelos testes, sobre lances soltos. Ficaram de fora o "P K4" (o traço perdido, que viraria prosa demais), as duas páginas por imagem (Fischer e Pachman em espanhol), as tabelas de duas colunas. A legenda que diz o lado e a casa solta na prosa entraram depois (seção acima).
- **Na tela:** a fila e o F-3 foram vistos pelos testes e pela medida, não por captura.
- **A legenda pelo lance nos livros em espanhol e português:** sem camada de texto, só pelas transcrições da análise. O "Diagrama núm. 113" sozinho não diz nada.
