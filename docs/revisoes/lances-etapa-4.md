# Lances, etapa 4: os diagramas (2026-12-23)

Plano: `plans/plano-lances.md`; X-2 da SPEC da página perfeita. Código: `abbychess/diagrama_pelos_lances.py`
(a regra), `juizos_na_pagina.py` (a conta da página aberta, sobre `conta_da_pagina.py`, que a etapa 3 agora
também usa) e `app/juizo_dos_lances.py` (o quadro no editor). Medida: `ferramentas/medir_diagramas_pelos_lances.py`.

## O que mudou no programa

No editor Diagrama (F8), logo abaixo do **Conferido**, aparece o que os lances do texto dizem:

- **Confirmado pelos lances:** as 64 casas são as de uma posição a que os lances anteriores chegam. Os avisos
  de orientação suposta e de leitura duvidosa somem. Se o lance impresso depois não se joga, o aviso diz que
  o problema é do lance, e não da posição.
- **Pôr ♕ em d2:** a peça que os lances dizem, no lugar da lida.
- **Girar o tabuleiro:** a leitura saiu de cabeça para baixo. Até aqui não havia como virar um diagrama.
- **Jogam as pretas:** quando a página não diz o lado, ou o número do lance diz outro.

O clique, ou **Ctrl+Shift+S**, muda só o tabuleiro do editor; **quem grava é o Conferido**. O giro muda a
página, num passo do desfazer, e o diagrama continua por conferir. O lado impresso (`△`, `▼`) ou escolhido
por alguém não é contestado, nem o diagrama já conferido.

## A regra

Só os lances não bastam para acusar uma peça. No Aagaard, em seis diagramas a posição mais próxima ficava a
uma ou duas peças da lida; nos seis o diagrama estava certo, e a posição era de outra variante. O que separa
os casos é a rede: nesses seis ela dava no máximo 0,004 % à troca, e nos erros reais do Grau, de 0,2 % a 38 %.
Por isso a peça só é proposta com as duas testemunhas:

- a rede dava ao menos 0,1 % à outra peça naquela casa (até três casas trocadas);
- a posição consertada é uma das dos lances (60 de cada lado), ou está a um lance de uma delas, ou a linha
  impressa depois, que não se joga na posição lida, se joga inteira **só** nesse conserto.

O giro não precisa da rede.

## A medida

**Pelo caminho do programa** (a página com duas antes e uma depois), nas páginas gravadas:

| | Aagaard | Grau I |
|---|---|---|
| Diagramas lidos | 2.634 | 488 |
| Confirmados nas 64 casas | 1.978 (75 %) | 41 (8 %) |
| Entre eles, com lado novo ou diferente | 199 | 16 |
| Peça trocada proposta | 0 | **15, todas certas** |
| Tabuleiro girado proposto | 0 | 0 |

- **As 15 do Grau** são a mesma troca: a dama branca lida como preta. Conferidas na imagem, ao lado de uma
  dama preta do mesmo diagrama. Com o livro inteiro de contexto são 16.
- **O que fica no Grau:** 48 diagramas têm duas damas pretas e nenhuma branca, sinal do mesmo erro. Sem
  proposta ficam uns 30: são problemas ou fins de partida em que a leitura não seguiu os lances de antes.
- **Os 9 erros do Aagaard** que o PGN mostra estão nos exercícios (p. 731 a 738), sem lances por perto.
  Nenhum ganha proposta. A leitura já os marcava como duvidosos.
- **O lado:** a posição concordou com o PGN em 398 de 398; o número do lance seguinte, que o programa usa
  hoje, em 418 de 425. Onde os dois discordam, 22 dos 35 casos do Aagaard foram olhados pelo texto em volta:
  um parece errado (p. 77). Outro contradizia o `▼` impresso (p. 565), e por isso o impresso não é contestado.
- **Tempo:** 0,6 s por página na mediana, até 3 s, em segundo plano.

**Erros fabricados**, num terço dos diagramas do Aagaard (860), porque os reais são quase todos de um tipo:

| | Consertado | Sem proposta | Errado |
|---|---|---|---|
| Uma peça trocada, com 10 % na rede para a certa | 786 | 74 | **0** |
| Tabuleiro girado | 782 | 78 | **0** |
| Diagrama certo, orientação suposta | — | 860 | **0** |

A primeira linha supõe que a rede hesitou; se ela tiver certeza do erro, não há proposta. Não houve nenhum
diagrama girado de verdade nos dois livros.

## Limites

- Dois livros. O limite de 0,1 % foi escolhido vendo estes mesmos casos: não é prova cega.
- "Confirmado" não marca o diagrama como conferido nem o tira do F8.
- A exportação ainda usa a validação antiga: um diagrama confirmado aqui, mas com a linha seguinte ilegal
  (71 no Aagaard), continua saindo como recorte da página se ninguém o conferir.
- Falta da X-2: o xeque do lado que não joga.
- Na janela, testado em projeto sintético; falta usar num livro real.
