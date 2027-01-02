# Plano dos lances: python-chess no centro, Stockfish no fim

É o PP7 da página perfeita (`plans/roadmap-pagina-perfeita.md`), refeito em 2026-12-23. O
gargalo é saber em que posição cada lance foi jogado, e nisso o motor não ajuda.

- [x] **1. Régua.** `ferramentas/medir_lances.py`, com o PGN do livro como gabarito, e a folha de
  conferência para o resto do livro. Registro: `docs/revisoes/lances-etapa-1.md`.
  - [x] A conferência da folha, pelo usuário (185 lances, duas vezes; em `lances-etapa-3.md`).
- [x] **2. Posição certa na variante.** Várias posições possíveis ao mesmo tempo; a que explica
  melhor os lances seguintes e o próximo diagrama vence. **Portão, na validação:** alarme ≤ 0,5 %,
  e menos posição errada que a linha de base. O ajuste só olha as partidas pares. **Passou:** alarme
  0, posição errada de 1,6 a 2,6 % contra 20 %. Registro: `docs/revisoes/lances-etapa-2.md`.
- [x] **3. Sugestão na fila Lances.** Os lances legais, a dúvida do OCR em cada letra e a
  continuação da linha. Quem revisa aceita; nada é trocado sozinho. **Medido:** o lance certo é a 1ª
  opção em 103 de 108, mas só 36 % dos erros ganham sugestão. Registro:
  `docs/revisoes/lances-etapa-3.md`.
- [x] **4. Diagramas.** Os lances confirmam o diagrama ou acham peça lida errada, orientação e lado a
  jogar (X-2). Quem revisa aceita; nada é trocado sozinho. **Medido:** 1.978 de 2.634 diagramas do Aagaard
  confirmados e nenhuma proposta; no Grau I, 15 peças propostas, as 15 certas. Registro:
  `docs/revisoes/lances-etapa-4.md`.
- [x] **5. Correção automática (opcional).** Só com legalidade, imagem e continuação de acordo,
  ≥ 99,5 % de acerto medido, e desfazer. **Passou:** Ferramentas ▸ Corrigir os lances quebrados. Nenhum erro
  em 60 correções de três livros (um deles, prova cega) nem em 975 fabricadas (≥ 99,69 %). Corrige pouco: 35
  lances no Aagaard. Registro: `docs/revisoes/lances-etapa-5.md`.
- [x] **6. Stockfish (opcional).** Desempate entre lances legais, e conferir "mate em 3", `+–`, `±`.
  Nunca decide sozinho: o livro imprime lances ruins de propósito. **Medido:** no Grau I, o "mate em N"
  propõe 8 peças que os lances não viam, as 8 certas; na prova fabricada, 139 consertos certos e 0 errado. Os
  sinais só acusam lance estragado antes deles, e o desempate ganha 1 caso em 108. Registro:
  `docs/revisoes/lances-etapa-6.md`.
- [x] **7. Lance suspeito (opcional).** O lance que se joga e que o Stockfish estranha, com a imagem de acordo.
  **Medido:** acusa 34 % das trocas fabricadas, sem contar a imagem; com ela, nenhum alarme em 49.373 lances, e
  nenhum erro real achado ainda. Registro: `docs/revisoes/lances-etapa-7.md`.
