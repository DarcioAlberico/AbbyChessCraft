# Lances, etapa 5: a correção automática (2026-12-23)

Plano: `plans/plano-lances.md`. Código: `abbychess/correcao_de_lances.py` (a regra),
`abbychess/correcao_do_livro.py` (o livro inteiro, numa thread) e `app/correcao_na_janela.py` (o comando).

## O que mudou no programa

**Ferramentas ▸ Corrigir os lances quebrados** percorre as páginas lidas e troca, sem perguntar, os lances
que a leitura estragou e que têm prova: `Exg4` vira `hxg4`, `o—o` vira `0—0`. Só roda quando alguém pede.

- **O rastro:** a lista do que mudou fica em Resultados (`p. 66: Exg5 → hxg5`), e o Enter vai ao lance. O
  glifo trocado leva a fonte própria, "corrigido pelos lances", que a busca por glifo também filtra.
- **O desfazer:** um Ctrl+Z devolve o livro inteiro ao que era.
- **Ninguém conferiu:** o lance corrigido continua por conferir na fila Lances, e nada é ensinado.
- **Não toca** no glifo revisado, digitado à mão ou do texto do PDF, nem na página verificada. A página que
  mudou enquanto o livro era percorrido fica de fora, com aviso.
- **As edições continuam livres** durante a procura, que leva alguns minutos num livro grande.

## A regra

Todas as condições, juntas:

1. **A forma.** O token nem lance é. O lance de forma válida nunca muda, mesmo ilegal: o livro pode ter erro
   de impressão. Isso já tira os 9 alarmes falsos que sobravam no Aagaard, todos de forma válida.
2. **A legalidade.** O lance certo é legal ali, tem o mesmo comprimento e difere em uma letra, no máximo.
3. **A continuação.** Há pelo menos um lance depois dele no texto, e todos se jogam.
4. **A imagem.** A rede dá ao menos 0,01 % à letra nova. Se dois lances passam pelas três condições de cima,
   ela precisa dar 90 % a um deles e não ao outro.

A troca é glifo por glifo. O glifo colado (`Ex`, que é um `hx`) é cortado pela tinta, e a rede responde por
cada letra: no glifo inteiro ela diz `Ex` com 98 % de certeza; nas metades, `h` e `x` com mais de 96 %.

## A medida

**Nos livros**, cada correção conferida na imagem:

| | Páginas | Corrigidos | Errados | O que eram |
|---|---|---|---|---|
| Aagaard | 898 | 35 | **0** | 30 `Ex` por `hx`, 2 roques, 3 outros |
| Grau I | 211 | 17 | **0** | 14 roques com a letra o, 3 damas lidas `W` |
| Berg, prova cega | 315 | 8 | **0** | 5 roques, `♖17`, `4.ead5`, `6...guh6` |

O Berg foi lido depois de a regra estar fechada. O PGN dele confirma 6 das 8; as outras duas são roques em
posição que ele não traz, e a imagem os confirma.

**Sessenta correções não provam 99,5 %.** Zero erro em 60 só garante uns 95 %. A prova maior é fabricada:
estragar 2.717 lances do Aagaard, refazer a busca no texto estragado (com as posições erradas que isso causa),
e deixar a rede decidir na imagem verdadeira.

| | Corrigidos | Errados |
|---|---|---|
| Com a imagem | 975 | **0** |
| Sem a imagem, com um só lance possível | 703 | 22 (3,1 %) |

Zero em 975 garante, com 95 % de confiança, acerto de **99,69 % ou mais**: o portão de 99,5 % passou. A
segunda linha mostra por que a imagem é obrigatória: quando a posição está errada, o único lance possível
também está.

**Tempo:** 5 min no Aagaard e 1 min no Grau, em dois processos e um, com a máquina ocupada; no programa é
uma thread só, e o Aagaard deve levar o dobro.

## Limites

- **Corrige pouco.** No Aagaard são 35 de uns 240 erros de leitura em lances. Ficam de fora, de propósito, o
  lance de forma válida, o que perdeu ou ganhou letra, o que tem duas letras erradas e o último da linha.
  Para esses, a fila Lances continua sugerindo.
- **O erro fabricado é mais fácil para a rede** do que o real, porque ali ela lê bem o glifo. Nos reais ela já
  errou uma vez. O que há de real são os 60 casos.
- O limite de 0,01 % foi escolhido vendo o Aagaard e o Grau; o Berg o confirma com poucos casos.
- O roque leva o zero ou a letra que o livro mais usa. O traço fica o que foi lido.
- O glifo lido por um padrão do livro também muda (os roques do Grau): ele é leitura, e não decisão de alguém.
- Na janela, testado em projeto sintético; falta usar num livro real.
