# Lances, etapa 2: a posição certa na variante (2026-12-23)

Plano: `plans/plano-lances.md`. Código: `abbychess/busca_de_lances.py`
(na etapa 2, `ferramentas/lances_com_busca.py`). Medida:
`docs/medidas/2026-12-23-lances-aagaard-174058.json`. Na etapa 2 nada
disso estava ligado ao programa; a etapa 3 ligou.

## O portão passou

Validação: as partidas ímpares do PGN, medidas uma vez, depois de fechados os pesos nas pares.

| Validação | Volta simples, crua | Busca, crua | Volta simples, gravada | Busca, gravada |
|---|---|---|---|---|
| **Alarme** (meta: até 0,5 %) | 15,0 % | **0,0 %** | 13,8 % | **0,0 %** |
| **Posição errada** | 20,8 % | **2,6 %** | 20,4 % | **1,6 %** |
| Certos com posição conhecida | 81,1 % | 89,4 % | 83,1 % | 93,5 % |

A busca não passou calando: diz a posição de mais lances que a volta simples. No livro inteiro, a
leitura gravada vai de 75,6 % a 88,7 %. No ajuste, o alarme foi de 0,06 % (crua) e 0,03 % (gravada).

A linha de base muda um pouco da etapa 1 porque o `N` de novidade (`18.♗c4!!N`) não esconde mais o
lance, nas duas.

## Como decide

- Guarda até 24 hipóteses de onde cada linha sai; o que vem depois encarece as erradas.
- Onde o livro imprime a partida em negrito, o negrito diz qual linha ela é. Sem isso, ainda funciona:
  no ajuste, com pesos anteriores aos finais, a cobertura foi de 83 % em vez de 86 %.
- Só afirma quando a melhor explicação ganha com folga; senão, fica sem posição.

## O que ela ainda não faz

- **Quase não acha erro.** Na validação crua há 29 lances errados: 14 nem forma de lance têm, 11
  ficaram sem posição, 4 passaram por legais, **nenhum foi marcado**. A volta simples marcava 4, no
  meio de 414 marcas falsas. O portão mede o alarme, não isto.
- **As marcas são poucas, e quase todas boas.** No livro inteiro, leitura gravada, são 22. Conferidas
  na imagem: 17 erros de leitura, 16 deles com a sugestão certa; 1 que parece erro do livro (p. 328,
  `54.a6` e depois `55.a6`); 4 lidas como impressas (p. 362, 493 duas vezes, 871), as da p. 493 por
  causa de lances quebrados logo antes. As 30 da leitura crua não foram conferidas.
- **Posição errada em silêncio:** 1,6 a 2,6 %. Uma sugestão feita ali sairia errada.

## Limites

- Um livro só. No gabarito do Seirawan (p. 21 a 27, sem negrito) a busca não marcou nada, onde a volta
  simples marcava 24 à toa, mas só disse a posição de 75 dos 136 lances. São poucos lances.
- A validação já foi vista. Para mexer nos pesos de novo é preciso outro livro com PGN.
- O livro inteiro leva 44 s em quatro processos, 113 s em um. Dividido em partes, 2 de 41.226 lances
  saem diferentes.
