# Plano do itálico: ler certo a palavra inclinada

Escrito em 2026-12-31. Meta: a palavra em itálico sair tão certa quanto a redonda.

## 1. O que a pesquisa dizia, e o que é verdade

O trecho da internet junta duas coisas diferentes:

- **"Retificação automática de inclinação"** é da **página** torta ou deformada (foto, escâner). Não endireita a letra itálica. Nas quatro páginas oficiais lidas, o PaddleOCR não fala de itálico, nem devolve "isto é itálico".
- **O reconhecedor PP-OCRv6, porém, lê muito bem o itálico.** Isso não veio da página deles: foi medido aqui (seção 2).
- **O PaddleOCR-VL não serve para este caso.** As caixas dele são por região, não por letra; o programa precisa de um caractere por box. Os servidores rápidos dele também não rodam direto no Windows.

A escolha é o **PP-OCRv6 small em ONNX**: 21 MB, em CPU, 0,023 s por linha e 166 MB de pico (medida de 16/12).

## 2. Onde estamos (medido em 2026-12-31)

Quatro PDFs digitais, com o texto exato na camada, degradados como escaneado (perfil `escaneado` do `medir_efeitos.py`). São as 9 páginas com mais itálico desses livros. Erro por caractere, e entre parênteses as palavras com algum erro:

| Livro (fonte) | Palavras itálicas | Programa | Programa, página cisalhada | PP-OCRv6 small |
|---|---|---|---|---|
| Odds & Ends (Garamond Pro) | 436 | 41,8 % (74,5 %) | 27,9 % (67,9 %) | **0,00 %** (0 %) |
| Ulf (Times) | 557 | 25,4 % (66,8 %) | 19,6 % (59,6 %) | **0,00 %** (0 %) |
| Hansen (Liberation Serif) | 78 | 25,7 % (62,8 %) | 19,7 % (50,0 %) | **0,00 %** (0 %) |
| Meu Sistema, em português | 340 | 87,0 % (98,5 %) | 56,3 % (88,8 %) | **0,56 %** (2,9 %) |
| **Todos, itálico** | 1.411 | **47,2 %** (76,6 %) | 32,2 % (68,7 %) | **0,15 %** (0,7 %) |
| Todos, redondo | 357 | 10,8 % (34,7 %) | não se aplica | 0,23 % (1,1 %) |

Descontadas as trocas `0/o` e `1/l`, que o programa corrige num passo depois, ele ainda erra 44,0 % no itálico.

**O que está errado no programa:**

1. **A rede não conhece a letra itálica.** 28 % das letras saem □, e as trocas são do desenho inclinado: `e→f`, `a→d`, `l→/`, `c→f`.
2. **O corte falha menos.** O número de boxes está errado em 21 % das palavras; em 79 % está certo e a leitura é que falha.
3. **O detector do itálico depende da leitura.** `efeitos._letras_de_pe` só mede glifo já lido como letra. A palavra que saiu □ fica sem medida: só 48 % das itálicas foram marcadas, contra os 99 % de outubro, medidos com as letras do gabarito.
4. **Cisalhar a página ajuda pouco e estraga o redondo** (10,8 % → 44,8 %). O PP não precisa disso.

**Num escaneado de verdade** (Aagaard e Yusupov), 22 linhas itálicas lidas pelo PP e conferidas a olho: um erro, uma aspa perdida.

**Limites desta medida:**

- São páginas escolhidas por terem muito itálico, o pior caso.
- O programa leu sem padrões ensinados do livro; com eles, erra menos.
- A amostra redonda é pequena.
- O escaneado real tem só 22 linhas, e só de palavras que o programa já marcara como itálicas. Não dá para tirar dele o erro do programa.
- Quem julgou as 22 linhas fui eu, não o usuário.

## 3. O desenho

A rede de glifos continua dona dos boxes, dos lances e das figurinas. O PP entra como **leitor de linha da prosa em itálico**:

1. Achar as palavras itálicas pela tinta, sem depender da leitura.
2. Recortar a linha e ler com o PP small.
3. Encaixar o texto nos boxes. O core já tem `leitura_de_linha.distribuir`, para o número igual. Quando difere, a posição de cada letra na saída do CTC diz onde cortar ou juntar.
4. Trocar só a palavra de prosa. O resto fica como está.

**O PP nunca mexe em:** lance, figurina, sinal de avaliação, box revisado, manual ou nativo. Ele não tem as figurinas, e os 4 erros dele no redondo foram pedaços de lance (`dxe`, `exd`, `Bc`, `Nf`).

## 4. Etapas

Cada etapa num ramo e num PR próprios. Uma medida pesada por vez.

- [ ] **I0. A régua.**
  - [x] `ferramentas/medir_leitura_do_italico.py`, a partir dos rascunhos em `docs/pesquisa/italico-2026-12/`: itálico e redondo, com e sem padrões do livro, e a marcação do itálico pela leitura real.
  - [x] Livros separados: ajuste (Odds & Ends, Ulf, Meu Sistema) e validação (Hansen, Powerhouse Pawn Sacrifices, Modernized Catalan, Maximize Your Chess Potential). O Meu Sistema passou da validação ao ajuste em 31/12: as falhas dele foram olhadas para corrigir a regra. A validação ficou sem livro em português.
  - [ ] Gabarito de escaneado real: a folha está pronta (`ferramentas/folha_do_italico.py`), com 124 linhas do Aagaard, do Yusupov, do Xadrez Básico e do Grau, sorteadas também entre as que o programa **não** marcou. São menos que as 150 previstas porque as páginas já lidas têm pouco itálico. **Falta o usuário conferir** (Dec-I3).
  - **Pronto quando:** a linha de base está gravada em `docs/medidas/`, sem texto de livro. (Está.)
- [x] **I1. Achar o itálico sem depender da leitura.** (31/12, ramo `italico-regua`)
  - [x] Em `efeitos.py`, medir a inclinação pela forma do box (altura e proporção), aceitando o glifo □ ou mal lido. Os lances, as figurinas e o ½ continuam fora.
  - [x] Palavras de 1 e 2 letras herdam das vizinhas, quando as duas concordam e a tinta delas não decide.
  - **Portão, na validação:** ≥ 95 % das itálicas marcadas com a leitura real, e falsos ≤ 0,1 % das redondas.
  - **Resultado** (validação, escaneado): 99,3 % de 437 itálicas marcadas, contra 64,5 % antes; no preto e branco 99,3 %, no ruim 97,8 %. **Falsos: 0 em 4.696.** Os 6 que sobravam eram letras de outra linha coladas à palavra itálica; as palavras agora são as do texto do programa (`efeitos.linhas_de_palavras`), e o portão passa.
  - **Em escaneado real**, a olho: 54 marcas novas no Aagaard e no Yusupov, todas certas; 12 no Grau, 11 certas.
  - **Com 2 páginas ensinadas**, o erro de leitura do itálico na validação cai de 26 % para 12 %: é a base com que o PP se compara no uso normal.
- [x] **I2. O leitor de linha.** (31/12)
  - [x] `abbychess/leitor_de_linha.py`: por letra, o caractere, a confiança, a posição e as alternativas.
  - [x] Roda no processo da leitura. Sem o modelo ou sem o `onnxruntime`, o programa lê como antes e Avisos diz.
  - [x] `onnxruntime` no `pyproject.toml` e no `requirements.lock`. `ferramentas/instalar_modelos.py` baixa o modelo do Hugging Face oficial, de um commit preso, e confere o SHA-256. O cartão do modelo declara Apache 2.0.
- [x] **I3. Encaixar nos boxes.** (31/12, `abbychess/italico_pela_linha.py`)
  - [x] Um alinhamento só, pelo lugar e pela largura esperada de cada letra: um para um, box cortado, letra partida junta. `distribuir` não foi preciso.
  - [x] As ligaduras, a ponta do `f`, a letra que a segmentação perdeu e os espaços têm teste próprio.
  - [x] Fonte própria na procedência (`linha`), também no filtro da busca por glifo.
  - **Portão, na validação:** erro ≤ 1 % por caractere no itálico; nenhum lance nem figurina alterado; o redondo igual byte a byte.
  - **Resultado:** passa no simulado. Escaneado: 26,2 % → **0,5 %** (437 palavras); preto e branco: 30,8 → 0,5 %; com o livro ensinado: 11,9 → 0,3 %. No perfil `ruim` (borrado), 49,5 → 1,4 %, acima de 1 %. Nenhuma palavra redonda, lance ou número mudou nos livros de validação. Nos de ajuste, algumas redondas marcadas por engano como itálicas mudaram, todas para a leitura certa.
  - **Em escaneado real**, a olho (74 linhas marcadas de quatro livros, em inglês, espanhol e português): quase todas as palavras certas, com acento e espaço. Ficaram: "Middlegame" ilegível, porque a leitura gravada tem uma figurina ali, e a palavra com figurina não muda; palavras curtas não marcadas ("My", "A", "tomar"); um espaço a mais em duas palavras da capa do Yusupov; e duas palavras retas ("in", "por") marcadas por estarem coladas a uma itálica. A conta exata espera a conferência do usuário.
- [x] **I4. O que fazer na discordância** (Dec-I2). (31/12)
  - [x] Confiança alta e palavra no dicionário do idioma: troca sozinho.
  - [x] Palavra desconhecida ou confiança baixa: troca e marca uma letra para revisão. A leitura antiga **não** é guardada como sugestão.
  - [x] Padrão do livro que discorda: **mudou em relação ao plano.** Troca e marca, em vez de só marcar: nas 91 discordâncias medidas, a linha acertou 90 e o padrão nenhuma. Quando os dois concordam, a letra continua do livro.
  - **Portão:** ≥ 99,5 % das trocas automáticas certas.
  - **Resultado** (validação, todos os perfis): 937 de 938 trocas automáticas certas (99,9 %); o erro é uma aspa perdida. As 49 palavras marcadas para revisão também estavam certas.
- [ ] **I5. No programa.**
  - [x] F5, lote e CLI passam pela mesma `servidor_de_leitura.ler_pagina`. As páginas já lidas só melhoram relendo; as correções do usuário ficam.
  - [x] Tempo por página: o trecho novo custa 0,65 s numa página de 9,5 s e 1,1 a 1,4 s numa toda em itálico, de 20 a 27 s: até 7 %, dentro dos 10 %. Medido com dois outros processos ocupando a máquina.
  - [ ] Conferência do usuário em três páginas de um livro dele.
- [ ] **I6. Ensinar a rede de glifos (opcional).**
  - [ ] Juntar recortes itálicos com rótulo confirmado e treinar no comitê (KC5), para o itálico também sair certo sem o PP e dentro dos lances.
  - **Só se** o erro que sobrar depois da I5 estiver em lance itálico ou em figurina.

Ordem: I0, I1 e I2 (independentes entre si depois da I0), I3, I4, I5. **Ponto de parada depois da I3:** se o portão não passar no escaneado real, o plano volta ao usuário antes de entrar na leitura.

## 5. Decisões do usuário

| # | Quando | Pergunta | Recomendo |
|---|---|---|---|
| **Dec-I1** (sim, 31/12) | Antes da I2 | O programa pode ganhar o `onnxruntime` e o modelo de 21 MB? É parte da Dec-2 e da Dec-K1, que esperavam. O modelo vem da fonte oficial, e não da pasta do Ruru; o repositório é Apache 2.0, mas a licença dos pesos ainda não foi confirmada | Sim, confirmada a licença |
| **Dec-I2** (sim, 31/12) | Antes da I4 | A palavra itálica é trocada sozinha, ou só sugerida? | Trocar sozinha dentro do portão, com marca nas duvidosas |
| **Dec-I3** (sim, 31/12) | Na I0 | Você confere as 150 linhas do escaneado real? | Sim: sem isso, a prova fica só no simulado |

## 6. Riscos

- **O escaneado ruim de verdade** (borrado, 150 dpi) não foi medido no PP. A I0 inclui o perfil `ruim` e o preto e branco.
- **O PP erra com cara de certo:** devolve uma palavra plausível, sem □. Por isso a I4 marca o que o dicionário não conhece.
- **Linha mista** (itálico com lance no meio): só as palavras de prosa são trocadas. Precisa de teste próprio na I3.
- **O redondo também ganharia** (10,8 % contra 0,23 % nesta amostra), mas fica fora deste plano: a amostra é pequena, e o assunto é do comitê (KC8). Vale levar o número para lá.

## 7. O que não fazer

- PaddleOCR-VL, ou o pacote `paddleocr` inteiro.
- Cisalhar a página antes de ler.
- Treinar primeiro: o ganho grande já existe pronto no PP.

## 8. Fontes

- https://github.com/PaddlePaddle/PaddleOCR
- https://www.paddleocr.ai/latest/en/version3.x/algorithm/PP-OCRv6/PP-OCRv6.html
- https://www.paddleocr.ai/latest/en/version3.x/module_usage/text_recognition.html
- https://www.paddleocr.ai/latest/en/version3.x/pipeline_usage/PaddleOCR-VL.html
- `docs/pesquisa/checkup-2026-11.md`, §8 (tempo e memória do small)
