# KC4. Rótulos errados, primeira passada (17/12, em andamento)

Ramo `comite-kc4`, sobre `comite-kc3`. Spec KD-3 e KD-4; Dec-K6 e Dec-K8.

## O que foi feito

| Peça | O que faz |
|---|---|
| **Dec-K6 a** (`empacotar.py`) | A ligadura com menos de 20 recortes únicos sai do pacote; a classe deixa de existir. `--manter-ligaduras-raras` é a Dec-K6 b. O `pacote.json` lista as desfeitas |
| `dobras.py` | 5 dobras por grupo de estilo (o grupo do pacote já junta as duplicatas); um treino completo do V1 por dobra (`treinar.treinar`), com um décimo dos grupos das outras dobras como validação interna; a probabilidade fora da dobra de cada recorte. Retomável por dobra. Antes de treinar, a CA-KD3.3 |
| `suspeitos.py` | Aprendizagem confiante: o limiar da classe é a média da própria probabilidade nos recortes dela; suspeito é quem fica abaixo do próprio limiar e tem outra classe acima do limiar dela **e mais provável que a própria**. A amostra da grade: 300 suspeitos e 200 sem suspeita de alta confiança (a própria é a mais provável e passa de 0,9), sistemática na ordem (origem, classe), misturados e às cegas |
| `grade.py` | A grade em Qt: Enter confirma, 1/2/3 escolhe uma das três mais prováveis, T digita outro caractere, D descarta, Backspace volta. Não mostra se o recorte é suspeito nem as probabilidades. Grava cada decisão; abrir de novo continua |
| `quarentena.py` | A medida da CA-KD3.1 (fração errada por tipo, origem e classe, com IC95 de Wilson), o derruba e a `docs/medidas/comite-quarentena.jsonl` (só caminho, decisão e classe) |

## Os números

**O pacote com a Dec-K6:** 205.235 recortes únicos e **237 classes** (eram 323): 86 ligaduras, com 602 recortes, saíram.

**A validação cruzada** (RTX 5060, receita do core, paciência 5):

| Dobra | Fora da dobra | Melhor época | Macro-F1 interna | Acerto fora da dobra | Sem modelo | Tempo |
|---|---:|---:|---:|---:|---:|---:|
| 0 | 41.352 | 8 | 0,898 | 0,9918 | 12 | 163 s |
| 1 | 40.992 | 13 | 0,893 | 0,9779 | 139 | 250 s |
| 2 | 40.952 | 16 | 0,886 | 0,9921 | 3 | ~6 min, em três partes |
| 3 | 40.984 | 9 | 0,918 | 0,9838 | 39 | 250 s |
| 4 | 40.955 | 14 | 0,911 | 0,9863 | 32 | 318 s |
| **Todas** | 205.235 | | | **0,9864** | 225 | ~20 min de GPU |

"Sem modelo" é o recorte cuja classe não teve exemplo no treino da dobra: a probabilidade dele não diz nada e ele não é julgado.

**Os suspeitos:** **935** (0,46 %). Por origem do rótulo: `uuid` 687 de 95.975 (0,72 %), `coleta` 248 de 109.260 (0,23 %). O nome sem página e confiança tem três vezes mais suspeitos que o recorte colhido com nome. As classes com mais: a ligadura `č\t` (61, o rótulo de pasta tem um tab), `1` (56), `o` (53), `,` (53), `.` (50), `'` (39), `O` (35), `D` (30). Os pares mais comuns: `,`↔`'`, `o`→`0`, `1`→`l`, `D`→`0`, e as caixas (`s`/`S`, `O`/`o`, `k`/`K`, `C`/`c`).

**A amostra da grade:** 300 suspeitos (221 `uuid`, 79 `coleta`) e 200 sem suspeita (91 `uuid`, 109 `coleta`), misturados.

Uma folha de 72 suspeitos sorteados, vista aqui, tem rótulos errados à vista (`?` na pasta do `3`, `ü` na do `i`, `wn` na de `am`, `⇄` na do `g`, a ligadura `ft` na do `f`) e muitas dúvidas de caixa que só o recorte não resolve.

## O que a medida mudou

1. **A primeira regra de suspeito estava errada.** "Outra classe acima do limiar dela", sem mais nada, deu 10.792 suspeitos, quase todos com a `|` (`sym_124`) por candidata: o V1 nunca acerta a `|`, e o limiar dela é 0,0, logo qualquer recorte passa dele. A candidata agora tem de ser também mais provável que a própria classe (a margem é sempre positiva); com isso sobram 935. A `|` entra no relatório como classe que o V1 não aprende (limiar 0).
2. **O vigia parou a dobra 2 duas vezes** com o commit livre em 0,92 GB (limite de 1 GB): o Roblox e o fifine Genie, abertos, somavam 8 GB. O arquivo de paginação cresceu sozinho entre as tentativas, e o fifine foi fechado a pedido do usuário. A retomada pelo ponto funcionou nas duas vezes (épocas 18 e 19).

## O que falta

- **A conferência (Dec-K8 a, ~1,5 h do usuário):** `python ferramentas\comite\grade.py`. Depois, `python ferramentas\comite\quarentena.py` mede, aplica o derruba e grava a quarentena; e o empacotamento se refaz com `--quarentena docs\medidas\comite-quarentena.jsonl`.
- **CA-KD3.2** (a quarentena só entra se o silencioso na Seleção não piorar): espera a Seleção (KC2).
- **A pasta `ligature_hex_010d0009`** (`č` seguido de tab) parece um rótulo lixo no core; a grade decide os da amostra, e o resto pede uma olhada na pasta.

## Tempo real

Cerca de 1 h 30 de agente e ~20 min de GPU (a estimativa era de 1 a 2 sessões e 1 noite de GPU).
