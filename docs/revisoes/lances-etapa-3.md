# Lances, etapa 3: a sugestão na fila Lances (2026-12-23)

Plano: `plans/plano-lances.md`. Código: `abbychess/busca_de_lances.py` (a busca da etapa 2, agora no
pacote), `sugestao_de_lances.py` (a ordem das opções), `sugestoes_na_pagina.py` (a conta em segundo
plano) e `app/sugestoes_de_lance.py` (os botões).

## O que mudou no programa

Na fila Lances (F4), a linha com um lance que não se joga, ou que a leitura estragou (`4.Exg5`), mostra
abaixo do campo até três opções. O clique, ou **Ctrl+Shift+S**, põe a opção **no campo**; a tecla de novo
passa à seguinte, e no fim volta ao lido. **Só o Enter grava**, num passo do desfazer. A dica do botão diz
quantos dos lances seguintes se jogam depois dele.

- **Lances legais:** só entram os que se jogam na posição que a busca afirma.
- **Dúvida do OCR:** trocar uma letra custa menos se a rede também a considerou naquele glifo.
- **Continuação:** o lance que deixa a linha seguir vem antes.

A conta usa duas páginas antes e uma depois, só lidas: 0,4 s por página em média, 1,7 s na pior, numa
thread. O que se digitou no campo não se perde quando a sugestão chega.

Entraram na fila as linhas em que o lance numerado está sozinho e estragado (`27.Exg6?`). O número sem
ponto (`79♗d7`) passou a valer como lance, e a sugestão põe o ponto.

## A medida, no Aagaard inteiro

**Leitura crua**, contra a de hoje, que foi corrigida em 22/12 pela camada do PDF:

| | |
|---|---|
| Sugestões | 124 |
| Com verdade conhecida | 108 |
| O lance certo é a 1ª opção | **103 (95 %)** |
| Está entre as três | **106 (98 %)** |
| Alarme falso (o lido estava certo) | 9 |
| Sem verdade para comparar | 7 |

Na leitura de hoje são 31 sugestões. A verdade de 23 casos saiu da imagem ou da linha, julgada por quem
escreveu o código, e não por uma pessoa independente.

**Quantos erros ela apanha.** Dos 242 lances errados que se pareiam palavra a palavra com a leitura de
hoje, 86 ganham sugestão (36 %; eram 49 antes de olhar os vizinhos):

| Erro | Com sugestão |
|---|---|
| Estragado (`Exg4`) | 73 de 106 |
| Com forma de lance, ou só sem o ponto | 13 de 58 |
| Sem letras para comparar (`56.♔`, `12.`) | 0 de 78 |

Os do meio que faltam são quase todos `gh5` no lugar de `gxh5`: a busca joga a captura sem o x e a dá por
legal. Os trechos em que as duas leituras partem as palavras de outro jeito ficaram fora da conta.

**A busca não piorou** com o número sem ponto: na validação, alarme 0 nas duas leituras, posição errada de
2,2 % (crua) e 1,6 % (gravada). Essa validação já tinha sido vista na etapa 2: não é prova cega.

## A folha da etapa 1, conferida

O usuário respondeu os 185 lances duas vezes; 182 respostas iguais. As três diferentes foram
decididas na imagem (duas pela segunda vez, uma pela primeira).

- Os **70 lances que a régua da etapa 1 acusava estavam lidos certo**. A busca de agora não acusa nenhum:
  dá 66 por legais e deixa 4 sem posição.
- Dos 40 que ela dava por legais, 40 estavam certos. Dos 40 sem posição, 38.
- Dos 35 em que o PGN discordava, 23 estavam lidos certo, 11 errados e 1 nem é lance.
- Dos 13 erros, 2 têm sugestão hoje, 2 passam por legais (`22.g6`, `104...♔xf5`) e 9 ficam em silêncio
  (em 4 deles o lance está certo e o erro é só de pontuação ou de espaço).
- A única sugestão num lance conferido como certo é o `d8` da p. 553: o quadro pegou só o `d8`, e o livro
  imprime `♔d8`, que é o que ela propõe.

## Limites

- Um livro só. As constantes foram escolhidas vendo estes mesmos casos: em outro livro o acerto pode ser menor.
- Sugestão numa posição errada (cerca de 2 % dos lances) sai errada: por isso quem grava é o Enter.
- `fxg4` e `hxg4` empatam quando a rede não viu nem o f nem o h: a fila mostra os dois.
- Na janela, testada em projeto sintético; falta usar num livro real.
