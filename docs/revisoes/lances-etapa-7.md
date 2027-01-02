# Lances, etapa 7: o lance suspeito (2027-01-02)

Plano: `plans/plano-lances.md`. Código: `abbychess/lances_suspeitos.py` (a regra), `rede_no_livro.py` (a
imagem, agora comum à correção da etapa 5), `sugestoes_na_pagina.py` (a página) e
`conferencia_com_motor.py` (o livro). Régua: `ferramentas/medir_suspeitos.py`.

## O que mudou no programa

O lance lido com uma letra trocada costuma continuar legal (`Nh3` por `Nf3`), e nada o acusava. Com o
Stockfish escolhido:

- **Fila Lances:** o suspeito traz até três opções, como o lance que não se joga. Só o Enter grava.
- **Ferramentas ▸ Procurar lances suspeitos:** o livro inteiro, com a lista em Resultados. Nada é trocado.

## A regra

Todas as condições, juntas: o lance perde 1,5 peão ou mais; a resposta impressa devolve a vantagem; outro
lance legal, a uma letra e com a mesma continuação, não perde; o livro não o critica com `?`; e a rede,
vendo o glifo, dá ao menos 0,01 % à outra letra.

## A medida

**O motor, sem a imagem.** O limite foi escolhido em 18 páginas do Aagaard e do Odds & Ends, e medido em
outras 39. A troca é sorteada entre os vizinhos que a posição e a continuação aceitam:

| | |
|---|---|
| Trocas acusadas | 125 de 368 (34 %) |
| O certo é a 1ª opção | 119 de 125 (95 %) |
| Alarme no texto certo | 1 em 2.625 lances |

**O motor só não basta.** No Grau I, livro de iniciante, ele acusou 9 lances numa amostra, e os 9 estavam lidos
certo: o livro mostra lances ruins sem `?`. No Aagaard inteiro, 19, os 19 lidos certo. Vistos um a um na imagem.

**Com a imagem**, no Aagaard, no Grau I e no que há lido do Berg e do Yusupov: **nenhum alarme em 49.373
lances**. Em 519 lances certos do Aagaard, a rede admitiu um vizinho errado em 2.

**Tempo:** 9 min no Aagaard (898 páginas) e 1,5 min no Grau, com a máquina ocupada.

## Limites

- **Nenhum erro real foi achado ainda.** O texto desses livros já estava corrigido, ou é pouco. Os 34 % são de
  troca fabricada e não contam a imagem: o lance em que a rede erra com certeza não aparece.
- Só vale para o lance com posição conhecida, com resposta impressa e com vizinho a uma letra (uns 4 em 10 nos
  livros da medida). A troca que não muda a avaliação também passa.
- Na janela, testado em projeto sintético; falta usar num livro real recém-lido.
