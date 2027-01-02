# Plano do russo: ler livros de xadrez em russo

Escrito em 2027-01-01. Meta: um livro russo com figurinas sair tão certo quanto um em português. O livro de referência é a série *Meus grandes predecessores*, do Kasparov, em russo.

## 1. A ideia

A rede de glifos continua dona dos boxes, das figurinas, das casas e dos números. A **prosa inteira** passa a ser lida pela linha, com o modelo `eslav_PP-OCRv5_mobile_rec`, e encaixada nos boxes. É o mesmo caminho do itálico (`plano-italico.md`, I2 e I3), com outro modelo e valendo para toda a prosa.

O modelo é o ONNX oficial da PaddlePaddle: 7,9 MB, Apache 2.0 declarada no cartão, em CPU. O `leitor_de_linha.LeitorDeLinha` já o abre e lê sem mudança.

## 2. Onde estamos (medido em 2027-01-01)

**O modelo sozinho**, em 492 linhas de 8 páginas do volume 1 de 2020 (PDF digital, com o texto exato), desenhadas a 300 dpi. Erro por caractere:

| Linhas | Eslavo | Tesseract `rus` | Tesseract `rus+eng` |
|---|---|---|---|
| Prosa | **0,72 %** | 1,02 % | 1,37 % |
| Com lances, sem contar as figurinas | **5,6 %** | 15,6 % | 9,0 % |

No escaneado de 2005, só as letras, 4 páginas: 0,51 % contra 0,70 % do Tesseract.

**O programa com o modelo encaixado**, num protótipo fora do código, em 2 páginas (146 e 291), pela imagem do DjVu e sem contar os espaços:

| Página | Linhas | Programa hoje | Com a linha encaixada |
|---|---|---|---|
| 146 | Prosa | 97,2 % | **2,4 %**; 1,5 % sem a trava da prosa |
| 146 | Com lances | 29,9 % | **9,8 %** |
| 291 | Prosa | 90,0 % | **6,1 %**; 3,8 % sem a trava da prosa |
| 291 | Com lances | 28,8 % | **3,5 %** |

- **Figurinas:** a rede atual já lê 85 de 87, e nenhuma falsa na prosa.
- **Segmentação:** só 36 de 119 linhas de prosa têm o número certo de boxes, e mesmo assim o encaixe acerta quase tudo: ele corta e junta.

**O que impede hoje, já localizado:**

1. `italico_pela_linha._do_livro` recusa todo caractere acima de U+0250, ou seja, o cirílico inteiro. Sem isso, nada encaixa.
2. O encaixe só olha a palavra marcada como itálica.
3. `efeitos.e_de_prosa` decide pelo que a rede leu. Em russo ela lê latim parecido ou algarismo ("Нью-Йорк" vira `Hb□-□opK`), e a palavra fica de fora.
4. Os dois-pontos da captura (`♕:b8`) são lidos como dois pontos seguidos (`..`).
5. `parece_lance` não conhece `♘:e5`, nem a captura curta de peão (`ed`, `gf`, `hg+`), comuns nesses livros. `contexto` e `texto` já aceitam os dois-pontos.
6. Não há russo em `idioma.IDIOMAS`, `COMUNS` e `modelo.PECAS`, nem dicionário. `PECAS` guarda 5 letras, e o rei russo tem duas (Кр).
7. A página leva cerca de 57 s, com duas em paralelo, contra 10 a 27 s num livro latino. A suspeita, ainda não medida, são os passos que insistem no glifo não lido.

**A camada de texto dos PDFs não serve de atalho.** Nos três testados (volume 1 de 2020 e de 2005, volume 5 de 2021), `nativo.oferta` recusou as 6 páginas amostradas. No de 2020, o motivo é a fonte de xadrez sem mapa (`ChessENormal`).

**Limites desta medida:**

- O encaixe foi visto em 2 páginas de um livro só, limpo e digital. O escaneado de 2005 não passou pelo encaixe.
- A medida do encaixe não conta os espaços, que são o erro mais comum do modelo.
- Todos os livros são da mesma série, com figurinas. Livro com letras de peça (Кр, Ф, Л, С, К) não foi testado.

## 3. Etapas

Cada etapa num ramo e num PR próprios. Uma medida pesada por vez.

- [x] **R0. A régua.** (01/01, ramo `russo-regua`; falta a conferência da folha)
  - [x] `ferramentas/medir_russo.py`: prosa, lances, figurinas e espaços, contados à parte, com o volume 1 de 2020 como gabarito. Perfis limpo e `escaneado`.
  - [x] Ajuste: 146, 200, 291 e 430. Validação, nunca olhadas: 90, 175, 320 e 455. As outras já vistas (60, 350, 480, 530) não entram na validação.
  - [ ] Escaneado real: a folha está pronta, com 100 linhas dos volumes 2 a 5. **Falta o usuário conferir** (Dec-R3).
  - **Pronto quando:** a linha de base está em `docs/medidas/`, sem texto de livro. (Está.)
  - **Resultado** (validação, 4 páginas, 310 linhas):

    | Perfil | Linhas | Programa | Modelo sozinho | Espaços, modelo | Figurinas, programa |
    |---|---|---|---|---|---|
    | Limpo | Prosa | 94,4 % | **0,32 %** | 1,2 % | |
    | Limpo | Lances | 35,7 % | 4,0 % | 12,3 % | 220 de 220 |
    | Escaneado | Prosa | 93,7 % | **0,31 %** | 2,3 % | |
    | Escaneado | Lances | 32,6 % | 3,7 % | 21,6 % | 205 de 220 |

    Nos lances, metade dos erros do modelo é letra gêmea (`с` por `c`), que a R2 resolve pela palavra. As páginas e a conta são outras que as da seção 2: os números das duas não se comparam.
- [x] **R1. O idioma e o modelo.** (01/01, ramo `russo-idioma`)
  - [x] Russo em `IDIOMAS`, `NOMES` e `COMUNS`, para o projeto novo já sugerir o idioma.
  - [x] `instalar_modelos.py --russo` baixa o eslavo de um commit preso e confere o SHA-256.
  - [x] `LeitorDoLivro.linha_do_idioma` escolhe o modelo pelo idioma do projeto, e o pedido ao servidor de leitura leva esse idioma. Sem o modelo, Avisos diz o que falta.
  - **Portão:** nenhum livro em outro idioma muda, byte a byte.
- [x] **R2. A prosa inteira pela linha.** (01/01, ramo `russo-prosa`; o que é do alfabeto está em `abbychess/escrita.py`)
  - [x] Aceitar o cirílico no encaixe, só no livro russo.
  - [x] Encaixar toda a prosa. Quem diz o que é prosa é a linha, e não a rede.
  - [x] Nunca mexer em figurina, lance, box revisado, manual ou nativo.
  - [x] Letras gêmeas: na palavra russa, o `a`, `c`, `e`, `o`, `p`, `x` latinos viram cirílicos; na casa e no lance, o contrário (`с5` → `c5`, `ь2` → `b2`).
  - [x] Larguras das letras cirílicas no casamento (`ш`, `щ`, `ж`, `ю`, `ы`), medidas nas páginas de ajuste.
  - **Portão, na validação:** prosa ≤ 1,5 % por caractere no limpo e ≤ 2 % no `escaneado`, com os espaços; nenhuma figurina perdida em relação à rede.
  - **Ponto de parada:** se não passar, o plano volta ao usuário.
  - **Resultado: passou.** Validação, medida uma vez, com as regras já fechadas (`docs/medidas/2027-01-01-leitura-do-russo-r2.json`); o erro conta os espaços:

    | Perfil | Linhas | Antes | Depois | Portão | Figurinas, antes e depois |
    |---|---|---|---|---|---|
    | Limpo | Prosa | 88,8 % | **0,43 %** | 1,5 % | |
    | Escaneado | Prosa | 89,2 % | **0,71 %** | 2 % | |
    | Limpo | Lances | 32,2 % | 6,4 % | (R3) | 220 e 220 de 220 |
    | Escaneado | Lances | 29,5 % | 4,5 % | (R3) | 205 e 205 de 220 |

    O número sem letra junto também é lido pela linha. O que sobra na prosa são aspas `«»` que o modelo não lê e espaços a mais em volta da vírgula decimal. É um livro só, em dois perfis: os escaneados de verdade dependem da folha (Dec-R3).
- [x] **R3. Os lances desses livros.** (02/01, ramo `russo-lances`)
  - [x] Juntar os dois pontos empilhados em `:` (também o `=` em pé, que é como a rede os lê às vezes).
  - [x] O lance que a rede não leu inteiro é completado pela linha, só se com isso passa a ser um lance (`lances_russos.py`): a casa sem leitura, o zero lido `o`, a vírgula lida `1` e a figurina colada à coluna. A figurina nunca vem da linha.
  - [x] `♘:e5`, `ed`, `gf`, `hg+` e `#` reconhecidos como lance no livro russo (`captura_curta.py`); o tabuleiro diz a casa. Na leitura, a captura curta só vale junto de lance: fora dele é palavra.
  - [x] Os lances legais na sequência da partida, com o PGN do volume (`medir_lances_russos.py`).
  - **Portão:** ≤ 3 % de erro por caractere nas linhas com lances, na validação. **Passou.**
  - **Resultado** (validação, 4 páginas, 89 linhas com lances, medida uma vez com as regras fechadas):

    | Perfil | Erro na R2, com espaços | Erro na R3, com espaços | Figurinas | Lances legais antes | Depois | No gabarito |
    |---|---|---|---|---|---|---|
    | Limpo | 6,4 % | **0,7 %** | 220 de 220 | 145 | **231** | 231 |
    | Escaneado | 4,5 % | **1,9 %** | 215 de 220 | 174 | **213** | 231 |

    "Antes" é a R2, com a gramática dela. A prosa não piorou (0,40 % e 0,66 %). Nas 8 páginas de ajuste, com a escrita latina, o encaixe dá o mesmo que antes. Sobram no escaneado o cavalo colado que a rede lê como bispo, o `27` lido `21` e as aspas `«»`. Continua sendo um livro só, em dois perfis.
- [x] **R4. O tempo.** Ramo `russo-tempo`, 02/01/2027. **O portão passa no limpo e perde por pouco no escaneado.**
  - [x] Medir em que passo vão os 57 s. Não era preciso ler a linha antes: o tempo ia em contas repetidas, e a leitura sai idêntica sem elas.
    - A base global era ordenada inteira para cada glifo e o glifo adiado passava duas vezes pela rede (`base_em_lote.py`).
    - O encaixe da linha refazia as mesmas contas, e a página inteira era convertida para cinza a cada corte (`italico_pela_linha.py`).
    - Os pares colados, que vieram da main, repetiam essa conversão mais de mil vezes por página russa: 2,6 s (`servidor_de_leitura._ver`).
    - Três linhas são lidas ao mesmo tempo.
  - **Portão:** a página russa no máximo 1,5 vez a página latina equivalente, medida sozinha na máquina.
  - **Resultado** (`medir_tempo_da_pagina.py`, quatro páginas de cada, a melhor de quatro voltas, segundos por mil glifos):

    | Perfil | Russa | Latina | Razão |
    |---|---|---|---|
    | Limpo | 2,70 | 2,57 | **1,05** |
    | Escaneado | 2,92 | 1,90 | **1,54** |

    A página russa foi de cerca de 20 s, no começo da R4, para 5 a 7 s. O que ela ainda paga a mais no escaneado é a leitura pela linha (cerca de 1,1 s, perto do piso do modelo) e mais glifos adiados para a base.
- [x] **R5. A verificação de texto.** Ramo `russo-dicionario`, 02/01/2027.
  - [x] Um dicionário russo no formato do português (hunspell). Licença conferida: do tipo BSD, de Alexander I. Lebedev, como o LibreOffice o publica. `instalar_modelos.py --russo` o baixa (3,5 MB, commit e SHA-256 presos) para `%LOCALAPPDATA%\AbbyChessCraft\lexicos\ru`, sem mudar nada nele. Sem o dicionário, o programa avisa.
  - [x] A palavra desconhecida ou lida com pouca confiança vai para a revisão, como no itálico.
  - [x] Grafia sem `ё` aceita como certa: o livro imprime `е`.
  - [x] Sobrenomes de enxadristas e termos do jogo que o dicionário não tem, com as flexões (`abbychess/vocabulario_russo.py`).
  - [x] O que fazia alarme falso não era o dicionário: as metades da palavra partida no fim da linha, o espaço que o core não via e as capturas curtas ("ed"). As duas primeiras correções valem para todos os idiomas.
  - **Resultado** (`medir_verificacao_russa.py`, palavras de prosa; validação medida uma vez):

    | Páginas | Perfil | Palavras certas | Estranhadas pelo dicionário | Na revisão, pelos dois motivos | Erradas | Marcadas |
    |---|---|---|---|---|---|---|
    | Ajuste | Limpo | 738 | 18 (2,4 %) | 117 (16 %) | 0 | – |
    | Ajuste | Escaneado | 739 | 18 (2,4 %) | 110 (15 %) | 1 | 1 |
    | Validação | Limpo | 904 | 31 (3,4 %) | 134 (15 %) | 3 | 3 |
    | Validação | Escaneado | 908 | 31 (3,4 %) | 127 (14 %) | 2 | 1 |

    Há erros de menos para dizer quanto a revisão pega. Trocando de propósito uma letra por outra parecida, o dicionário estranha 96 % das palavras de cinco letras ou mais (376 de 391) e 75 % das de três e quatro (113 de 150). A leitura é a mesma da R3. Os 15 % na revisão vêm quase todos do limiar de 0,9, que vale também para as letras da linha: é a régua do itálico.
- [x] **R6. A saída.** Ramo `russo-saida`, 02/01/2027. Falta o usuário conferir o capítulo.
  - [x] Cirílico no EPUB, no DOCX, no HTML e no PDF, com o idioma `ru` nos metadados e sem letra trocada por quadrado. As edições saíam todas como `pt-BR`, qualquer que fosse o livro: agora levam o idioma dele.
  - [x] Busca (`е` acha `ё`), parágrafos, legendas, cabeçalhos corridos, notas e títulos conferidos em russo (`tests/test_saida_russa.py`).
  - [x] O hífen do fim da linha, que a leitura dá como travessão ("чер—/ные"): das 56 palavras partidas assim no capítulo, sobrou uma.
  - [x] Os pedaços de palavra do fim da linha em que a rede via figurina ("фи-") ou algarismo ("по3и-").
  - [x] O PDF pesquisável de livro etiquetado: o Kasparov tem 145 mil objetos, e a gravação passava de 15 minutos. Agora leva segundos, e as páginas soltas não carregam mais as etiquetas do livro todo.
  - [x] Um capítulo inteiro lido e exportado (o 1 do volume 1, 90 páginas, fora do git).
  - **Resultado:** nas 39 páginas de texto do capítulo que não são de validação, comparadas com a camada do PDF, 8.286 de 8.550 palavras iguais. Boa parte das outras são os cabeçalhos, tirados de propósito, e pedaços de lances. Sobram 18 lugares com espaço perdido ("самыхлучших") e poucas palavras curtas. Na régua da R0 nenhum grupo piorou, e o limpo melhorou um pouco (`docs/medidas/2027-01-02-leitura-do-russo-r6.json`).
- [x] **R7. Letras das peças em russo.** Ramo `russo-letras`, 02/01/2027.
  - [x] Кр, Ф, Л, С, К em `PECAS`, com o rei de duas letras: nos lances e na partida, na busca ("Крe2" não acha "Кe2"), nas figurinas digitadas na edição, nas legendas, nos títulos e na verificação de texto.
  - [x] A leitura (`lances_com_letra.py`). A rede de glifos não conhece essas letras ("Kpd8", "□c7"); o lance vem da linha, com a peça em cirílico e a casa em latino. A página diz se é de letras ou de figurinas: no livro de figurinas o lance sem leitura continua sem leitura.
  - **Resultado** (erro por caractere nas linhas com lances; três livros digitais com letras, "Шахматные памятники" 14, 17 e 20, sem o fundo de pergaminho):

    | Páginas | Perfil | Antes | Depois |
    |---|---|---|---|
    | Validação (5) | Limpo | 16,1 % | **1,1 %** |
    | Validação (5) | Escaneado | 17,0 % | **3,9 %** |
    | Só as 3 em letra reta | Limpo | – | 0,2 % |
    | Só as 3 em letra reta | Escaneado | – | 0,7 % |

    A validação foi medida três vezes, sempre em números: a primeira mostrou que o itálico ia mal, e o conserto saiu de duas páginas de ajuste novas. De ponta a ponta, o programa leu 116 dos 117 lances de uma página. Nas 8 páginas do Kasparov nada mudou além de poucos caracteres.
  - **Fica de fora:** o lance longo ("Фc3–c7+") é lido certo, mas o validador não o joga em idioma nenhum (CA-X1.7). O fundo desenhado, como o pergaminho desses livros, vira borrões no texto. Falta a prova num livro escaneado de verdade com letras.

Ordem: R0, R1, R2, R3, depois R4 e R5 em qualquer ordem, e R6. Com R0 a R3 o livro já se lê; o resto é conforto e saída.

## 4. Decisões do usuário

| # | Quando | Pergunta | Recomendo |
|---|---|---|---|
| **Dec-R1** | Antes da R1 | O modelo eslavo (7,9 MB) entra para todos, ou só para quem abre um livro russo? | Só quando o livro é russo |
| **Dec-R2** | Antes da R5 | Posso baixar um dicionário russo, depois de conferir a licença e dizer o tamanho? | Sim. **Respondida em 02/01/2027: sim** |
| **Dec-R3** | Na R0 | Você confere cerca de 100 linhas dos volumes escaneados? | Sim, se você lê cirílico; senão, a prova fica no volume 1, que tem as duas edições para cruzar |
| **Dec-R4** | Antes da R7 | Há livro russo com letras em vez de figurinas? | Deixar fora até aparecer um. **Respondida em 02/01/2027: fazer** |

## 5. Riscos

- **O modelo erra com cara de certo**, sem □. Até a R5 pôr o dicionário, esses erros não aparecem na fila de revisão.
- **Espaços perdidos** (`зубцами»(Бронштейн)`). O espaço deve sair dos boxes sempre que houver vão, e não só da linha.
- **Letras gêmeas** não se veem na tela, mas quebram a busca e o lance. Precisam de teste próprio na R2.
- **Os padrões ensinados do livro** nunca foram usados com cirílico. A R2 precisa de um teste de ensinar e reler uma letra russa.

## 6. O que não fazer

- Treinar a rede de glifos em cirílico: o modelo pronto já lê a prosa.
- Usar o Tesseract no lugar do eslavo: perdeu na prosa e nos lances.
- Ler DjVu direto: cada DjVu da pasta tem um PDF do mesmo volume e edição.
- Aproveitar a camada de texto dos PDFs escaneados: os lances vêm estragados nela.

## 7. Fontes

- https://huggingface.co/PaddlePaddle/eslav_PP-OCRv5_mobile_rec_onnx (SHA-256 do `inference.onnx`: `b3018ef2b09a0250b6e0c8e871c927098363e5fd4df890cc68e8358eb0aaf1bd`)
- `plans/plano-italico.md` (o leitor de linha e o encaixe)
