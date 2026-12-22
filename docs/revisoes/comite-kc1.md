# KC1. A régua e o inventário

2026-12-16, na máquina DESKTOP-E025G20 (GTX 750, sem GPU para treino; a KC1 é toda CPU). Ramo `comite-kc1`, sobre o `comite-kc0`. Medidas com a árvore limpa no `cfcb011`.

## A régua R-1 (KM-0): `ferramentas/medir_motores.py`

**O que mede.** Por classe, por livro e por motor:
- o erro bruto por tipo (troca, falta, espaço, sumiu);
- o lance errado de forma válida, à parte, como gravidade máxima;
- o **erro silencioso a `m`**: o token conta como sinalizado quando um token lido alinhado a ele tem glifo com marca forte. A marca forte vem de `evidencia.da_pagina` (□, palavra que desmente, lance ilegal); o realce de confiança não conta. No `sumiu`, valem os vizinhos;
- o ambiente da medida: o commit do programa, o commit e o estado sujo do core, o SHA-256 do modelo, as versões e o N de cada classe.

**De onde vem cada peça.** A classe, a normalização e o alinhamento são os de `abbychess/tokens.py`, os mesmos de `medir_sincronia` e da fila. Os gabaritos também são os de `medir_sincronia`: 7 páginas do Seirawan (`verdade/xv`) e 4 do `corpus_v2` do core (Aagaard, Nunn, Yusupov).

**Testes** (`tests/test_medir_motores.py`, 13): CA-R1.1, R1.2 (incluindo "o realce de hoje não sinaliza"), R1.3, R1.4, R1.5 e R1.7. Há ainda um teste do caminho por `Documento` montado. A CA-R1.6 já estava em `tests/test_tokens.py` desde a PPL.

**CA-KM0.1.** Os 395 tokens de Lance de 05/11 saíram de uma regra solta: a `SAN` de `docs/pesquisa/checkup-2026-11/experimentos/final_resumo.py`, que está no histórico e não no checkout.
- Aplicada aos gabaritos que a régua lê, essa regra dá **exatamente 135 + 74 + 44 + 142 = 395**.
- `classificar_token`, a regra única desde a PPL, dá **136 + 77 + 55 + 154 = 422**.
- Todo lance de 05/11 continua lance. Os 27 a mais são:
  - 11 com parêntese antes do número, como `(1...Ra2!)`;
  - 13 com figurina ou letra que a regra de 05/11 não aceitava;
  - 2 com sinal colado;
  - 1 `++-`.

  As duas contas estão em teste. A conta de 05/11 é reproduzida exatamente, e a diferença para hoje está explicada token a token.

**Primeira medida** (`docs/medidas/2026-12-16-motores.json`), programa com modelos globais e padrões do livro vazios:

| Livro | `m` | Lance: N | errados | silenciosos | silencioso | forma válida (silenciosos) | Prosa: N | errados | silencioso |
|---|---|---|---|---|---|---|---|---|---|
| Seirawan | 5,8 % | 136 | 28 | 19 | 14,0 % | 7 (6) | 1.879 | 190 | 5,1 % |
| Aagaard | 5,0 % | 77 | 28 | 21 | 27,3 % | 10 (5) | 207 | 160 | 70,1 % |
| Nunn | 8,1 % | 55 | 23 | 20 | 36,4 % | 14 (12) | 182 | 78 | 30,2 % |
| Yusupov | 3,8 % | 154 | 18 | 15 | 9,7 % | 10 (7) | 391 | 89 | 18,2 % |
| nestes livros | 5,6 % | 422 | 97 | 75 | 17,8 % | 41 (30) | 2.659 | 517 | 13,8 % |

**Como ler.**
- **É exploratório.** O Seirawan já foi visto, e o `corpus_v2` não foi auditado.
- **O alinhamento desta tabela é sequencial na página inteira.** A §1 só aceita isso como exploratório; sem caixa de linha, ela pede a comparação flexível (FCA). A FCA veio depois e está na seção abaixo: os 70 % do Aagaard **não** eram desalinhamento.
- **No Seirawan a régua bate com 05/11:** 28 lances errados em 136, contra 26 em 135.
- **O `m` de 5,6 % conta só marcas fortes.** Os "59 % de tokens marcados" de 05/11 incluíam o realce de confiança.
- **Simplificação desta versão:** o erro conta na classe do token inteiro, não na do subtoken (§1), e o único motor é o programa.

## O inventário (KD-1): `ferramentas/comite/inventario.py`

O inventário lê cada PNG uma vez, em 4 processos, e grava fora do git, em `%LOCALAPPDATA%\AbbyChessCraft\comite\inventario\`:
- o `manifesto.jsonl`, uma linha por arquivo;
- o `pixels32.npy`, o cache de pixels em 32×32, com 664 MB.

O relatório está em `docs/medidas/2026-12-16-comite-inventario.json`, sem caminho de arquivo nem texto de livro.

**CA-KD1.1.**
- O manifesto cobre os 649.012 arquivos.
- A segunda passada reaproveitou tudo (0 arquivos lidos de novo, 56 s contra 207 s) e deu o **mesmo `sha256`** (`a5238ab5…`).
- Na pasta-fixture (`tests/test_comite_inventario.py`), mudar um arquivo relê só ele e muda o `sha256`.

**CA-KD1.3:** o teste confere o `sha1` e o `mtime` de cada arquivo da fixture antes e depois. O inventário não grava na pasta de origem.

**CA-KD1.2, os números:**

| Coisa | Valor |
|---|---|
| Arquivos e classes | 649.012 em 326 pastas (a spec contou 646.984: o disco mudou) |
| Classes do modelo / novas | 314 / **12** (a spec dizia 9): `ligature_0-`, `ligature_b8`, `ligature_fy`, duas `ligature_hex_*`, `ligature_kn`, `ligature_rf`, `ligature_xh`, `sym_186`, `sym_60`, `sym_62`, `sym_8515` |
| Classes com menos de 20 | **121** (a spec dizia 118) |
| Nomes | 377.399 UUID; 243.032 `pNNNN_cNNN`; 28.581 `cNNN_pNNNN`; **nenhum traz o `_o<sha>`** do livro |
| Esticados (32×32 sem metadado) | **54,9 %**, cerca de 356 mil (a spec dizia ~608 mil): 94 % dos UUID e menos de 1 % dos com nome |
| Origem do rótulo | 271.613 "coleta" (o nome traz a confiança do modelo); 377.399 desconhecida (UUID) |
| Com livro | **0**: nenhum recorte nomeia o livro, e por isso nenhum dos 6 livros recusados é identificável num recorte |
| Só com rodada | 129.922, em 35 rodadas |
| Dias de cópia em massa | 2026-02-16 (242.350), 2026-08-12 (177.193), 2026-08-18 (70.270), 2026-08-20 (29.277): sem procedência por data |
| Só com grupo | 519.090 |
| Grupos de estilo | k = 45; o maior tem 70.097 |
| Pureza contra a rodada | acerto 38,8 %, contra 13,2 % do acaso, com margem registrada de 10 pontos: **o grupo prevê a rodada melhor que o acaso** |
| **Duplicatas exatas** | **441.464 arquivos a mais**, em 29.573 grupos de pixels idênticos. Numa amostra de 200 grupos, os bytes eram iguais nos 200. Há um `e` repetido 9.925 vezes. **Sobram cerca de 207,5 mil recortes únicos** |
| Pixels iguais em classes diferentes | 90 grupos: o mesmo recorte com dois rótulos |
| Quase duplicatas (pHash ≤ 2 na classe) | 553.259 a mais, e 1.116 componentes com mais de 2 % da classe |

## A FCA e a deduplicação (ramo `comite-kc1-fca`)

Pedido do usuário antes da KC2: "FCA e dedup antes".

### A FCA na régua

- **Como casa.** Cada linha da verdade casa com os trechos lidos que mais se parecem com ela, por caractere (não por palavra: uma linha de lances com erro em todo token ainda casa), em qualquer linha lida e em qualquer ordem. Gulosa, melhores pares primeiro, em até 3 passadas; uma palavra lida serve a uma linha só. Uma linha da referência às vezes é um parágrafo (até 80 palavras no `corpus_v2`) e junta muitos trechos.
- **É o padrão.** `--alinhamento sequencial` continua para comparar, e o JSON diz qual foi (`"alinhamento"` no topo e em cada livro). A medida sequencial de 16/12 passou a `2026-12-16-motores-sequencial.json` e foi refeita no mesmo commit.
- **Casar pela caixa** (o Seirawan tem `caixa_rel`) fica para depois.

Medido no commit `bc50edf`, árvore limpa:

| Livro | Lances | Errados FCA | Sequencial | Silenciosos FCA (seq.) | Prosa | Errados FCA | Sequencial | Inventados FCA (seq.) |
|---|---|---|---|---|---|---|---|---|
| Seirawan | 136 | 28 | 28 | 19 (19) | 1.879 | 204 | 190 | 56 (47) |
| Aagaard | 77 | 28 | 28 | 21 (21) | 207 | 160 | 160 | 1 (1) |
| Nunn | 55 | 23 | 23 | 21 (20) | 182 | 81 | 78 | 13 (12) |
| Yusupov | 154 | 25 | 18 | 20 (15) | 391 | 106 | 89 | 29 (9) |
| **Todos** | **422** | **104** | 97 | **81 (75)**: 19,2 % | 2.659 | **551** | 517 | 99 (69) |

**O que isso diz.**
- **A FCA não absolve o Aagaard.** Os 160 erros em 207 de prosa ficam iguais nos dois alinhamentos: não era desalinhamento. São faltas e espaços (51 e 70), ou seja, a leitura ou a referência; vale abrir a página antes da KC2.
- **A FCA é um pouco mais dura** (+7 lances, +34 de prosa), quase toda no Yusupov, onde a linha da referência tem mediana de 3 palavras: uma linha curta casa com palavras soltas de outro lugar, e a ordem, que o sequencial usava, não ajuda mais. Nenhum dos dois decide sozinho; a FCA é o que a §1 pede.
- **O lance silencioso fica em 19 %** nos quatro livros (17,8 % no sequencial). O `m` não muda (5,6 %).

### A deduplicação no inventário

- **Exata:** `copia_de` aponta o primeiro recorte com os mesmos pixels **na classe**. Os mesmos pixels noutra classe não são cópia: são `rotulo_em_conflito`.
- **Quase:** os pares de pHash a até 2 (o índice multibloco de antes) só valem se a **diferença média dos pixels 32×32** for até 2,0 (`DIFERENCA_QUASE`). As componentes saem de um grafo esparso, por classe; `duplicata_de` aponta o primeiro da componente, e é o grupo de partição da KC2.
- **Por que 2,0.** Medi antes: nos pares de mesmo pHash a diferença média tem mediana 3,4; em pares sorteados da mesma classe, 40. Até 2,0 ficam 44 % dos pares de mesmo pHash e 0,45 % dos sorteados.

| Medida (manifesto `97dd8c4c…`, 82 s, 0 PNG relidos) | Valor |
|---|---|
| Cópias exatas na classe | **441.372 arquivos a mais**, em 29.572 grupos; **207.640 únicos** |
| Pixels em mais de uma classe | 90 grupos, 1.581 recortes com rótulo em conflito |
| Pares candidatos pelo pHash ≤ 2 | 4.546.909 |
| Confirmados nos pixels | 934.115 |
| **Quase duplicatas** | **41.029 a mais: sobram 166.611 recortes** |
| Maior componente | 449 (`lower_e`, 7 % dos 6.051 únicos da classe), contra 27 mil no `lower_a` só pelo pHash |
| Componentes com mais de 2 % da classe | 430, quase todas de classes pequenas |

As 92 cópias exatas a menos que na primeira passada são os recortes repetidos noutra classe, que agora contam como conflito de rótulo.

## O que os números mudam no plano

1. **A base é um terço do que parecia.** As cópias exatas parecem ser a sobreamostragem das classes gravada em disco. Isso precisa ser confirmado no core; os dias de cópia em massa são suspeitos. Deduplicar pelos pixels vem antes de qualquer partição (KD-2): uma cópia no treino e outra no teste é vazamento puro.
2. **O pHash ≤ 2 não serve para quase duplicata de glifo.** O pHash de 8×8 frequências junta recortes diferentes da mesma letra: a componente do `lower_a` tem 27 mil. A quebra pela rodada, que a spec manda, não resolve isso. Trocado pela confirmação nos pixels 32×32 do cache (seção acima): sobram 166,6 mil recortes.
3. **Sem livro no nome, a procedência é rodada ou grupo.** Os 80 % sem rodada (dias de cópia) dependem do grupo de estilo. A pureza passou a margem contra a rodada, mas a rodada só aproxima o livro. G0 continua no risco que a spec previu.
4. **Os 90 recortes com dois rótulos** entram na fila de rótulos errados (KD-3, KC4).

## O que ficou aberto

- **Casar pela caixa** no Seirawan (a FCA casa pelo texto) e **abrir o Aagaard**: a prosa erra igual nos dois alinhamentos.
- **O erro por subtoken**, e os outros motores (Tesseract), quando a L-2 chegar.
- **A catraca** com os gabaritos continua sem rodar nesta máquina, e o `corpus_v2/` de `verdade` não está aqui. A régua usou o `corpus_v2` do core, que é o mesmo.
- **Refazer a estimativa dos marcos:** está abaixo.

## Tempo real e a estimativa

- **KC0:** cerca de 30 min de agente (18:20 às 18:50).
- **KC1:** cerca de 1 h 20 (18:55 às 20:15), das quais ~5 min de máquina (régua, 2 × 1,5 min; inventário, 3,5 min).
- **Juntas:** cerca de 1 h 50, numa sessão só, contra **3 a 4 sessões** estimadas.

A KC1 saiu mais barata por três razões:
- `tokens.py` e `medir_sincronia.py` já tinham a classificação, o alinhamento e a leitura dos gabaritos;
- a FCA e o subtoken ficaram para depois;
- o inventário rodou em minutos.

**A conta dos marcos não muda por isso.** O que domina M1 é a Dec-K5 (12 a 25 h do usuário) e o que domina M2 é a GPU. A KC2 e a KC3 dependem da máquina de casa.
