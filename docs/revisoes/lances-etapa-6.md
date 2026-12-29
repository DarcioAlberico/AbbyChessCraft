# Lances, etapa 6: o Stockfish como conselheiro (2026-12-23)

Plano: `plans/plano-lances.md`. Código: `abbychess/motor_de_xadrez.py` (o processo), `mate_anunciado.py` (o
"mate em 3"), `avaliacao_impressa.py` (os sinais), `conferencia_com_motor.py` (o livro inteiro) e
`app/conferencia_na_janela.py` (o comando). A leitura livro adentro da etapa 5 virou `percurso_do_livro.py`,
usado pelas duas.

## O que mudou no programa

O programa **não traz o Stockfish**: usa o que a pessoa aponta, em Ferramentas ▸ Opções ou no primeiro uso do
comando (ou a variável `ABBY_STOCKFISH`). Sem ele, nada disto aparece. Com ele:

- **Mate anunciado, no editor Diagrama.** O livro diz "mate em 3" junto do diagrama. Se o motor o acha, o
  editor diz isso. Se não acha, procura entre as peças que a rede também via a troca de **uma** casa em que o
  mate aparece, e a oferece ("Pôr ♕ em f3"). Sem troca que sirva, só avisa. Só o Conferido grava.
- **Ferramentas ▸ Conferir mates e avaliações.** Percorre o livro e lista em Resultados os mates que o motor
  não acha e os sinais (`±`, `+–`, `=`) que ele contradiz com clareza. Não troca nada.
- **Desempate, na fila Lances.** Entre sugestões que a letra e a continuação deixaram iguais, vem antes a que o
  motor prefere por 1 peão ou mais. Se o livro critica o lance com `?`, o motor não opina.

Os lances vêm antes do motor: onde eles já confirmam ou consertam o diagrama, o mate não é perguntado. Achar o
mate também **não confirma** as 64 casas, porque um peão longe do rei não muda o mate.

## A medida

Stockfish 17, uma thread, 60 mil nós por pergunta (400 mil quando o mate não aparece).

### Mate anunciado: é o que valeu a pena

Grau I, 47 diagramas com mate anunciado:

| | Diagramas |
|---|---|
| Os lances já confirmavam | 11 |
| Os lances já consertavam | 6 |
| O motor acha o mate na posição lida | 18 |
| **O motor acha o conserto** (os lances não diziam nada) | **8** |
| Não acha, e só avisa | 4 |

Os 8 consertos são damas brancas lidas pretas, e **os 8 estão certos** na imagem. Dos 4 avisos, um é erro de
leitura sem conserto (p. 76) e três são do livro, que conta a defesa jogada e não a melhor (p. 79, 82 e 95).

A prova fabricada troca uma peça em 43 diagramas certos e põe três peças-isca na dúvida da rede:

| 291 casos | |
|---|---|
| Conserto certo | 139 |
| Conserto errado | **0** |
| Só avisa | 7 |
| O mate é o mesmo com a peça errada: nada se nota | 145 |

A primeira versão aceitava trocas de até três casas e o tabuleiro girado. Dava 2 consertos errados na prova e
um giro falso no Grau (p. 76), e por isso as duas saíram.

### Sinais: servem de alarme para o lance de antes

- **Nenhum sinal do Berg foi lido trocado**, em uns 235 pareados com o PGN. Dez se perderam na leitura, e isso
  o motor não vê.
- A conferência lista **18 lugares** no Berg. Numa versão anterior eram 21, vistos um a um: o sinal estava
  certo em todos, e em pelo menos 14 havia um lance estragado logo antes (`12.l13` por `12.h3`). Os outros
  podem ser engano da nossa busca de posição.
- O limite de 1,5 peão (3 no `=`) vem dos autores: nos PGNs de Berg, Dvoretsky e Informador eles discordam do
  motor até uns 1,3 no `⩱` e 1,6 no `=`. Um caso do Dvoretsky passa muito disso.
- No Aagaard não há sinais, e a lista sai vazia. No Grau são 7, sem posição conhecida.

### Desempate: ajuda pouco

- **Reais** (Aagaard, 108 com verdade): a primeira opção certa vai de 103 para **104**. O motor só desempatou 2
  vezes: numa acertou (`hxg4`), na outra nenhuma das opções era a certa.
- **Fabricados** (400 empates): com 1 peão de folga o motor opina em 198 e acerta 191 (96 %). Por isso ele só
  muda a ordem das sugestões, e nunca o texto.

**Tempo:** 3 s por página com mate anunciado, em segundo plano. O livro inteiro leva de 1 a 5 min de uma
thread, quase todo na busca da posição.

## Limites

- **Um livro só tem mates bastantes.** A regra foi feita vendo o Grau I; falta a prova cega num livro de mates.
- **O mate acha metade dos erros de peça.** Na outra metade, a peça errada não muda o mate.
- A frase precisa dizer "mate em N" perto do diagrama e na coluna dele. O enunciado de uma seção inteira
  ("Mate em dois", e seis diagramas embaixo) vale só para o mais perto.
- `=∞` e `∞` não são conferidos: não dizem quem está melhor.
- Na janela, testado em projeto sintético com o Stockfish 17; falta usar num livro real.
