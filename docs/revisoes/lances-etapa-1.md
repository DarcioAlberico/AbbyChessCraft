# Lances, etapa 1: a régua (2026-12-23)

Plano: `plans/plano-lances.md`. Medida: `docs/medidas/2026-12-23-lances-aagaard.json`.

## O gabarito

O PGN de *A Matter of Endgame Technique* traz 21 partidas com variantes, 7.681 lances sem os nulos,
cada um com a posição. Alinhado ao texto, cobre 165 das 898 páginas. As correções de 22/12 no
livro não o usaram: ele é independente da leitura. A leitura **crua** é a de antes delas.

## A linha de base

| | Ajuste (partidas pares) | Validação (ímpares) |
|---|---|---|
| Lances certos na leitura crua | 4.040 | 3.408 |
| Lances errados na leitura crua | 28 | 31 |
| … sem forma de lance | 20 | 16 |
| … com forma: marcados ilegais / legais / sem posição | 2 / 3 / 3 | 4 / 3 / 8 |
| Certos com posição conhecida, com volta | 82,2 % | 81,1 % |
| **Alarme:** certos marcados ilegais | **18,9 %** | **14,9 %** |
| **Posição errada:** certos, legais, noutra posição | **21,4 %** | **20,9 %** |

No livro inteiro, a cobertura é de 21,9 % no programa de hoje e de 75,5 % com a volta.

## O que isso diz

- **Cobertura não basta.** De cada cinco lances com posição, um está na posição errada, em silêncio,
  e outro, quase, é marcado à toa. A volta simples não pode ir para o programa.
- **O portão de 5 % de alarme era frouxo.** Com 0,8 % de lances errados, ele daria muito mais marca
  falsa que erro. A meta passa a 0,5 %.
- **Neste livro o ganho é pequeno:** 36 dos 59 erros nem forma de lance têm, e se acham sem posição
  nenhuma. Sobram 23, 0,3 % dos lances. Em livro que o OCR lê pior o ganho deve ser maior: em
  05/11, 48 dos 107 errados tinham forma válida, em 422 lances de quatro livros.

## Limites

- Um livro só, de PDF bem lido, e o PGN cobre as partidas do fim, não os capítulos de teoria.
- "Errado" é o que difere do PGN: parte pode ser diferença entre ele e o livro. A folha os mostra.
- 174 lances do PGN não foram achados na leitura crua: uns o livro não imprime, outros a leitura
  perdeu. Os erros são, por isso, um piso.
- As sugestões foram 4 na leitura crua: pouco para dizer se acertam.

## A folha

`ferramentas/folha_de_lances.py`: 150 lances sorteados fora das páginas do PGN (70 ilegais, 40
legais, 40 sem posição) e os 35 que o PGN desmente na leitura gravada. Quem confere não vê o
estrato. Fica em `.rotulagem/lances-aagaard/`, fora do git. **Por conferir.**
