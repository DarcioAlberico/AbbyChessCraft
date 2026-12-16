# AbbyChessCraft — spec do OCR por comitê

Versão 0.2, 2026-12-16, sobre o commit `6a5ca72c` (core `d40b533`). A 0.1 passou por cinco revisões independentes no mesmo dia (ML, código, medida, máquina, execução); os 75 achados e o destino de cada um estão em `docs/revisoes/comite-revisoes-0.1.md`. Complementa a `docs/SPEC.md`, a `docs/SPEC-pagina-perfeita.md` (régua R, leitura L, fila F, xadrez X) e a `docs/SPEC-qualidade.md`. O plano está em `plans/roadmap-ocr-comite.md`.

## 0. Como ler

- **Ids:** `KD` dados, `KT` treino, `KV` votantes de glifo, `KG` o voto, `KL` leitores de linha, `KI` integração, `KF` fila de revisão, `KA` aprender com as correções, `KM` medida. Cada item tem **critérios de aceitação** (`CA-…`), que viram teste ou medida antes do código.
- **Evidência:** **Medido**, **Confirmado** (lido no código ou no disco), **Inferido**, **Hipótese**. Item com hipótese traz o que a **derruba**; se o experimento a derrubar, o item sai, com o registro.
- **Prioridade:** **P1** sem ele a medida não vale ou o comitê pode piorar a página em silêncio; **P2** muda o que o revisor recebe; **P3** custo ou conforto.
- **Caixas.** Na spec, a caixa de um CA é marcada quando o teste ou a medida que o prova está na `main`; no roadmap, a caixa é marcada ao fechar o passo. O roadmap é o andamento; a spec, a prova. O `.md` é a fonte; o `.html` sai de `python plans/gerar_roadmap_html.py docs/SPEC-ocr-comite.md`.
- **Decisões do usuário** ficam na §13; o glossário, na §16. Toda decisão tem padrão: sem resposta, o plano segue por ele, e nada de irreversível acontece.
- **Só local.** Nenhum treino, recorte ou modelo sai da máquina (§14).

### 0.1 O pedido e as conversas

**O pedido (2026-12-16).** Várias abordagens de OCR treinadas localmente, cada uma num arquivo de modelo; quatro ou cinco votam em cada caractere; quando não concordam, o caractere vai para revisão. Roadmap e spec em HTML e MD, com caixas.

**As conversas com o Google AI Mode** (os quatro links são as quatro respostas de uma conversa só, lida no Chrome em 2026-12-16). O que foi recomendado lá, e o que esta spec faz com isso:

| Recomendação | Aqui |
|---|---|
| Treinar no Kaggle (30 h de GPU por semana, upload compactado) | **Fora, por pedido do usuário** (§14). A RTX 5060 local basta: 1 a 2 noites de GPU para tudo (KT-2) |
| Três modelos, cada um num terço estratificado dos recortes | **Trocado por bagging estratificado** (KV-1): 118 classes têm menos de 20 recortes, e um terço delas some de algum votante |
| Variar a arquitetura, não só os dados (MobileNetV3, ResNet18, EfficientNet-B0) | **Adotado** (KV-1), com versões encolhidas para caber no tempo do CPU (KI-3: a ResNet18 cheia leva ~5 s por página) |
| 3 de 3 aceita; 2 de 3 em amarelo; todos diferentes em vermelho | **Adotado como cores** (KG-1, KF-2), com cinco votantes |
| PyTorch e `timm` com pesos pré-treinados | PyTorch, sim. Pesos pré-treinados só pela Dec-K4 (padrão: do zero) |
| Redimensionar com proporção e margem, sem esticar `l`, `!`, `.` | Certo, mas **~608 mil recortes já foram gravados esticados** (`core/learner.py:474`): a proporção só volta nos recortes novos (KD-5, KV-4) |
| Pesos de classe ou teto por pasta contra o desequilíbrio | **Adotado** (KD-4): teto 4.000, piso 300 |
| **"Os glifos estão ótimos; o problema é o texto normal"** (o usuário), e a resposta: um leitor de linha (CRNN) para a prosa, com o glifo de xadrez trocado por marcador antes | **Adotado como caminho principal, não opcional** (KL, fase KC8 do roadmap). É a evidência mais forte do plano: noutro projeto do usuário, o glifo erra 3,61 % dos caracteres de prosa e o Tesseract nas mesmas linhas, 1,33 % (Medido lá, skill `ocr-texto-preciso`) |
| Correção final por um modelo de linguagem local | O Gemma já faz isso (G-2 a G-7), e fica fora do voto (KL-3) |

### 0.2 O que esta spec reabre, e onde se afasta do pedido

**Reabre, a pedido do usuário:** a §11 da página perfeita ("trocar a rede de glifos": aqui o comitê a substitui só depois de G2 e da Dec-K3); a L-8 (treino do motor de linha: KL); e a Dec-5 A, porque o teste congelado pede conferência nova (Dec-K5). A régua R-1, que o PP2 adormecido construiria, é construída aqui (KM-0).

**Onde se afasta do pedido.** Ler o pedido ao pé da letra ("não concordam → revisão") é mandar à revisão toda discordância, mesmo 4 contra 1 (Dec-K2 b). O padrão é a opção c: nenhuma discordância fica sem marca, mas 4 contra 1 recebe marca fraca e só sobe para forte pelo escore, porque a b pode passar de 15 % dos tokens marcados. G2 mostra as duas curvas, e o usuário escolhe.

## 1. O que o comitê é

**Definição.** Dois níveis de votantes, treinados nesta máquina:

- **Cinco votantes de glifo** (`V1` a `V5`), classificadores independentes do recorte isolado, em ONNX, com o mesmo mapa de classes. Cada um dá as 3 classes mais prováveis com probabilidade calibrada.
- **Leitores de linha** (`L1`, uma CRNN própria; `L2`, o Tesseract), que leem a linha inteira e veem o que o glifo não vê: `l`/`1`/`I` decididos pela palavra, e o corte errado (`m` lido como `rn`).

Um **agregador** puro (sem disco, sem Qt) transforma os votos numa **decisão** por glifo: verde (aceito, sem marca), amarelo (marca fraca ou forte, com sugestão), vermelho (revisão obrigatória). Os leitores de linha e a legalidade dos lances (X-1) **desempatam e vetam**; não contam como votos de glifo.

**Por que vários.** Um classificador só erra com confiança alta onde o dado é pobre ou o rótulo está errado, e a confiança não avisa (k-NN global: erro de calibração 0,391, L-5). Modelos **diferentes de verdade** erram em lugares diferentes. **Isso só vale se os erros forem pouco correlacionados,** e há uma razão concreta para temer o contrário: parte dos recortes foi rotulada pelo próprio modelo antigo (§2). Por isso a diversidade é medida e é condição de entrada (KM-3), e os rótulos são conferidos antes (KD-3).

**Por que cinco.** Com cinco, 3 contra 2 tem maioria, e 2 contra 2 contra 1 é "sem maioria" (vermelho). Com quatro (um votante ausente), 2 contra 2 precisa de regra própria (KG-1).

**O que o comitê não é.**

- Não é segmentação nova (L-7). O corte errado é visto pelo leitor de linha, não consertado.
- Não toca em glifo `manual`, `revisado` ou `nativa` (como CA-L2.3).
- Não é o Gemma: sem caixa nem confiança por caractere, ele fica fora do voto (KL-3).
- Não começa trocando a leitura. Até a Dec-K3, ele **marca e sugere**; o texto continua vindo da cascata de hoje.

**Objetivo, na régua da casa.** Menos **erro silencioso** (token errado sem marca forte ÷ tokens da classe) com o **mesmo orçamento de marcas `m`** (KM-1), em Prosa e em Lance, sem piorar nenhuma classe e sem passar de 15 % de tokens marcados. **Meta:** metade. **Corte para entrar no app (G2):** pelo menos 30 % a menos no ponto, sem piorar no limite do intervalo, com as condições da KM-5.

**Viabilidade (Inferido; medir antes de G0).** Com `m` fixo, o silencioso nunca fica abaixo de `e − p·m` (`e` = erro bruto de token, `p` = precisão das marcas). Cortar pela metade em `m` = 10 % exige `e ≤ (2·p_comitê − p_hoje)·m`: com `p_hoje` ≈ 0,1 e `p_comitê` = 0,5, só se `e ≤ 9 %`. A Prosa, com ~93 % de acerto de glifo na página, pode passar disso. KM-1 mede `e` e `p_hoje` na Seleção; acima do limite, a meta da classe passa a "≥ 20 % menos silenciosos" (CA-F1.1 a), e a curva diz em que `m` a metade fica possível. A troca entra no pré-registro (princípio 8).

## 2. O ponto de partida (Confirmado em 2026-12-16)

| Coisa | Estado | Onde |
|---|---|---|
| Recortes de glifo | **646.984 PNG cinza em 323 pastas.** 375 mil com nome UUID; **271.618 (42 %) com nome `pNNNN_cNNN_*` ou `cNNN_pNNNN_*`** (página e confiança da coleta), concentrados em poucos dias de agosto (173 mil em 2026-08-12): rodadas de coleta, ~1 livro cada (Inferido) | `PyBoxEditor_Tkinter\training_data\`; `core/coleta.py:500-514` |
| **Recortes esticados** | **~608 mil foram gravados já esticados em 32×32**; a proporção e a altura relativa "não voltam" (o core diz). Só os ~39 mil fora de 32×32 (desde a F107 o disco guarda o recorte cru) e as amostras dos projetos têm a forma original | core `core/learner.py:474-477`, `core/altura_relativa.py:15-20` |
| **Origem dos rótulos** | **Parte dos recortes foi rotulada pelo próprio modelo:** o aprendizado grava o recorte na pasta da classe **prevista**, sem revisão. Cada erro do modelo antigo pode ter virado rótulo | core `core/services/learning_service.py:413-428` |
| Desequilíbrio | Mediana 63 por pasta; **118 pastas com menos de 20**, 183 com menos de 100, 236 com menos de 500; várias ligaduras com 1. Maiores: `lower_a` 64.771, `lower_e` 36.014, `digit_1` 27.108, `sym_9814` (torre) 25.305, `sym_46` (ponto) 23.204, `sym_9816` (cavalo) 21.477. Com teto 4.000 e piso 300, uma época tem ~311 mil amostras | contagem em disco |
| Classificador atual | `SimpleCNN`: ~620 mil parâmetros, 3 blocos conv 3×3 (32/64/128) com maxpool, FC 2048→256, dropout 0,5, sem BatchNorm. Entrada 1×32×32 **esticada**. **314 classes**, mas o disco tem 323 pastas com recortes: 9 classes novas desde o treino de 2026-08-25. Temperatura 1,825, ajustada em 10 páginas rotuladas à mão (~10,5 mil caracteres): nos recortes, acerto de 99,93 % e ECE 0,0003; **na página, ~93 % e ECE ~0,033** (Medido no core). Treino só pela interface do core, aumento com rotação de ±15° | core `core/neural_model.py:5`, `core/neural_trainer.py:98,366,918`, `core/calibracao_de_pagina.py` |
| Cascata de leitura | Padrão do livro (k-NN L2, distância ≤ 1.500) → CNN (≥ 0,80) → k-NN global (≥ 0,30, pixels crus, ~700 MB no processo de leitura) → sem leitura. **O primeiro que passa responde sozinho: não há voto por caractere.** Revisão se ninguém leu ou se a confiança fica abaixo de 0,90 (`precisa_revisao`) | `abbychess/leitor.py:177-241`, `dados_do_projeto.py:26`, `padroes.py:191` |
| k-NN global | Lê 11,5 % dos caracteres e faz 52 % dos erros no Seirawan | L-5 |
| Evidência e fila | Motivos de **glifo**: sem leitura, palavra desmente, lance ilegal (`evidencia.py:21-22`), recalculados da página em `EvidenciaNaPagina` (`fila_de_lances.py:199-219`). `gemma` e `camada` são motivos de **palavra** da verificação F7. Modos da fila: Lances, Confiança, Ordem de leitura, Por caractere, Palavras desconhecidas, Diagramas por conferir. **Não há fila "Dúvidas"** | `evidencia.py`, `verificacao.py:47-48`, `controladores.py:366` |
| **Só especificado, não implementado** | **Régua R-1** (`medir_motores.py`, PP2 adormecido pela Dec-5 A), **F-1** (`escore.py`, `ajustar_fila.py`), `opinioes/`, `opiniao.comparar`, `PICO_DO_MOTOR`, `FONTE_OPINIAO`, Tesseract no app (L-2), PP-OCRv6 (Dec-2) | `SPEC-pagina-perfeita.md`; `roadmap-pagina-perfeita.md` |
| Leitores de linha no core | Treinador CRNN-CTC pronto (3 conv + BiLSTM 2×128, altura 48, `CTCLoss`, feixe), **nunca treinado até o fim** (sem `text_line_model.pth`); 1.301 linhas conferidas e gerador sintético (`core/linha_sintetica.py`). Consenso de linha (`EnsembleLineReader`) só no caminho editorial do core, que o app não usa | core `core/linha_trainer.py`, `core/ocr_engines.py:266` |
| Ferramentas do core reaproveitáveis | `scripts/erros_confiantes.py` (confusões confiantes, com quarentena), `scripts/medidas/medir_confusao.py`, `core/portao_por_classe.py` (McNemar exato com Holm, n mínimo pelo poder), `core/ocr14.py` (alinhamento leitura × referência), `benchmarks/proveniencia_recusada.json` (livros que não podem estar no treino) | core |
| Processo de leitura | `servidor_de_leitura` com duas prioridades (`INTERATIVO`, `LOTE`), uma thread de lote, torch com `núcleos − 2` = 10 threads em 6 núcleos físicos, prioridade abaixo do normal. **O escritor único dos arquivos do projeto é a interface** | `servidor_de_leitura.py:59,81,241`; `docs/SPEC.md` §11 |
| Gabaritos | `%LOCALAPPDATA%\AbbyChessCraft\verdade\` (a catraca lê `verdade/xv/`; há também `corpus_v2/`), fora do git. **A pasta não existe nesta máquina hoje** | `ferramentas/comum.py:21`, `ferramentas/catraca.py:39` |
| Máquina | Ryzen 5 3600 (6 núcleos, 12 threads, AVX2 sem VNNI), **15,9 GB de RAM**, **RTX 5060 8 GB** (Blackwell, `sm_120`; ~1,9 GB já ocupados pela área de trabalho e pelo LM Studio), **disco C: com 38 GB livres**. O `maquina.json` cadastra outra máquina (`DESKTOP-E025G20`, Windows 10): **nenhuma meta de tempo reprova hoje** (`tests/desempenho/conftest.py:95`). Venv do app: `torch==2.14.0+cpu`; nenhum ONNX em lugar nenhum. Em 2026-12-16 havia **54 `python.exe` órfãos de testes**, 4 a 100 % de CPU | `docs/medidas/maquina.json`, `requirements.lock`, revisão R4 |
| **Repositório** | **Público. Contra a Dec-1, o commit `48fa5c25` (2026-12-14) versionou `training_data_linhas/` (1.301 linhas, com o texto em `rec_gt.txt`) e ~51 mil recortes de diagrama e ocupação.** O `pre-push` só barra `tests/verdade` e `tests/dados/fatia`. Recorte de glifo é pedaço de livro | `git show 48fa5c25`, `ferramentas/ganchos/pre-push:22`; Dec-K0 |

**Consequência para o plano.** Antes do segundo modelo: (1) a régua R-1 existir (KM-0); (2) saber de que livro vem cada recorte, ou o teste mede memória (KD-1); (3) separar o que é rótulo humano do que é rótulo do modelo (KD-3); (4) ter páginas com verdade por token para ajustar (Seleção) e outras para provar (teste congelado), longe do treino (KD-2, KD-6); (5) medir o modelo de hoje nelas (KM-4).

## 3. Princípios

1. **Medir antes, medir igual.** Nenhum votante entra, e nenhuma regra muda, sem o antes e o depois no mesmo JSON, pela régua KM-1.
2. **Diversidade exigida, não esperada.** Cada votante muda pelo menos três eixos em relação aos outros (arquitetura, pré-processamento, perda, aumento, entrada escalar, semente); bagging não conta como eixo. E prova, em KM-3, que baixa o erro conjunto.
3. **O teste não ensina.** Livros do teste congelado nunca entram em treino, Seleção, ajuste de limiar, pool de correções nem dado sintético.
4. **Nada muda em silêncio.** Discordância vira marca; troca de caractere só por regra medida e pela Dec-K3, com fonte própria e um passo do desfazer.
5. **Sem os modelos, o programa é o de hoje.** Comitê ausente, incompleto ou incompatível desliga e avisa uma vez.
6. **Uma carga pesada por vez,** pela trava de carga (KT-2).
7. **Tudo reproduzível.** Cada modelo tem cartão (KT-3).
8. **Pré-registro.** Antes de rotular o teste, `docs/medidas/comite-preregistro.json` (versionado, com o `sha256` no `particao.json`) fixa: a métrica (KM-1), `m`, as linhas de base `B0` e `B1`, os critérios de G2, intervalo unilateral de 95 %, o bootstrap e a semente, as margens de não-inferioridade, o tamanho e o poder (CA-KD6.1), o instantâneo T0 (KD-6), o máximo de 3 usos do teste e a regra para "não decidido". **Decidem só Prosa e Lance;** Sinal, Número e Estrutura são de não-inferioridade com margem, ou descritivos com o N.

## 4. Dados (KD)

### 4.1 KD-1. Inventário e procedência (P1, Confirmado o problema)

**Fazer.** `ferramentas/comite/inventario.py` lê os PNG **uma vez**, em 4 processos, e grava um cache de pixels e o `manifesto.jsonl`, uma linha por arquivo: caminho, `sha1` dos bytes e dos pixels, pHash 64 bits, classe, tamanho, modo, `mtime`, **`esticado`** (32×32 exato sem metadado), **`origem_do_rotulo`** (quando se souber) e **livro** ou **grupo**.

**Fontes de procedência, nesta ordem:**

1. O nome `pNNNN_cNNN` / `cNNN_pNNNN` (42 % dos arquivos): página e confiança da coleta.
2. A data de modificação agrupada em **rodadas de coleta** (lacunas de mais de 6 h separam rodadas); uma rodada ≈ um livro, a confirmar pelo item 1. **Só fora de dias de cópia em massa:** 2026-02-16 tem 242 mil arquivos UUID num dia só, o que é cópia, não livro. O relatório lista os dias com mais de 20 mil arquivos e os trata como sem procedência por data.
3. `benchmarks/proveniencia_recusada.json` do core: livros que não podem estar no treino.
4. Para o resto, **grupo por estilo, não por classe**: um vetor independente do rótulo (espessura do traço ÷ altura, tom do fundo e do traço, nitidez, tamanho original quando não esticado, ruído), agrupado sobre todas as classes juntas (k de 30 a 60), mais a rodada de coleta. A pureza do agrupamento é conferida contra os recortes de procedência conhecida (itens 1 e 2): se o grupo não prever o livro melhor que o acaso por uma margem registrada, o grupo não substitui o livro, e G0 sai "não decidido".

**Duplicatas** (`sha1` de pixels, ou pHash ≤ 2 **dentro da classe**, por índice multi-bloco) servem para deduplicar, não para agrupar. Componente com mais de 2 % da classe é listado e quebrado pela rodada de coleta. **As amostras dos padrões dos projetos não estão em `training_data`:** entram como dado novo com livro (KA-1), não como procedência.

**Critérios.**

- [ ] **CA-KD1.1.** O manifesto cobre 100 % dos arquivos; rodar de novo sem mudança no disco dá o mesmo `sha256` (comparação pelo cache e por `mtime`/tamanho, com `sha1` dos bytes numa amostra de 1 %, e completo no teste com pasta-fixture).
- [ ] **CA-KD1.2.** O relatório lista: recortes por classe; duplicatas exatas e quase; recortes com livro, só com rodada, só com grupo; a fração `esticado`; o maior grupo; a pureza do agrupamento; as 9 classes novas; as 118 com menos de 20.
- [ ] **CA-KD1.3.** O inventário não move, não apaga e não reescreve nenhum recorte.

### 4.2 KD-2. As quatro partes (P1)

**Por livro (ou grupo puro), nunca por recorte:**

| Parte | O que é | Para que serve |
|---|---|---|
| **Treino** | ~90 % dos livros/grupos dos recortes | Pesos dos votantes |
| **Validação interna** | ~10 % dos grupos do treino, em recortes | Só parada antecipada, escolha de hiperparâmetro e KD-7 |
| **Seleção** | **Páginas com verdade por token**, de livros fora do treino: as 10 páginas do core (condições em KD-6), as do gabarito que não forem ao teste e páginas novas, se faltar. Mínimo: **4 livros e 50 tokens errados por classe que decide** | Temperatura e prior (KV-2), `τ_u`, abstenção do V5, pesos do voto, escore (KF-1), ablação (KM-3), Dec-K2. Sempre **deixando um livro de fora**, aninhado: ajusta em k−1 livros, mede no que sobra; o número que decide é o de fora da dobra |
| **Teste congelado** | Páginas de livros que **nunca entraram** na pasta de recortes, conferidas pelo revisor (KD-6) | Só os portões (KM-5), no máximo 3 vezes |

Abaixo do mínimo da Seleção, as CA que dependem dela dão "não decidido", e vale o padrão (Dec-K2 c; os cinco votantes de maior acerto de glifo na validação interna).

**Sorteio antes de ler.** A lista de livros de cada parte e a semente vão para `particao.json`, com o `sha256` do manifesto, **antes** de qualquer treino. Recortes que batem (pHash, imersão) com páginas da Seleção ou do teste **saem do treino**.

**Critérios.**

- [ ] **CA-KD2.1.** Nenhum `sha1` de pixels nem grupo de duplicatas aparece em duas partes.
- [ ] **CA-KD2.2.** Toda classe com ≥ 20 recortes tem ≥ 3 na validação interna; as que não têm são "sem validação", e o comitê nunca as aceita em silêncio (KG-1).
- [ ] **CA-KD2.3.** **Contaminação com controles:** a taxa de vizinho no treino abaixo do limiar de duplicata, por classe, em três grupos: controle negativo (2 livros sabidamente novos), controle positivo (≥ 200 recortes sabidamente do treino, recortados de novo pela segmentação do app; detecção ≥ 95 %, senão o limiar é refeito) e cada livro candidato. Contaminação = taxa do livro − taxa do controle negativo, com IC. Livro acima de 1 ponto, ou com procedência conhecida no treino, fica "provisório (livro visto)": reportado, não decide portão.
- [ ] **CA-KD2.4.** Um teste falha se algum script de treino ou de ajuste abrir um caminho do teste congelado (contador de `open`).
- [ ] **CA-KD2.5.** **Votos do teste lacrados:** ficam em `votos_teste_<versao>.npz`, numa pasta à parte, e só `ferramentas/comite/portao.py` os lê. Ele recusa rodar sem o pré-registro (com o `sha256` dos ONNX, do agregador e do escore) e grava cada leitura em `docs/medidas/uso-da-avaliacao.json` (CA-R2.1). Na 4.ª leitura, sorteiam-se livros novos, e o teste antigo passa à Seleção.

### 4.3 KD-3. Rótulos errados (P1, Confirmado que há rótulos do modelo)

**Por que importa.** O rótulo que o modelo antigo pôs, e que ninguém conferiu, ensinado aos cinco votantes, dá o erro que o comitê nunca vê: unânime e errado. A detecção pelo V1 sozinho acha só o ruído que o V1 enxerga, porque ele é da família do modelo que o gerou.

**Fazer.** Partir de `scripts/erros_confiantes.py` do core.

1. **Primeira passada:** validação cruzada em 5 dobras **por grupo**, com o V1 retreinado (cinco treinos completos). Suspeito: a probabilidade fora da dobra da própria classe abaixo do limiar da classe, e outra classe acima.
2. **Segunda passada, obrigatória:** depois de KV, com os cinco votantes, fora da dobra.
3. **Amostra sem suspeita:** 200 recortes de alta confiança, estratificados por classe e pela `origem_do_rotulo`, para medir o ruído que a detecção não vê.

A grade de conferência (`ferramentas/comite/grade.py`, ferramenta nova em Qt; `rotular.py` é só linha de comando) mostra o recorte, a classe da pasta e as três mais votadas, com teclas para confirmar, trocar ou descartar.

**Nunca apaga.** As decisões vão a `quarentena.jsonl` (só ids e decisões, sem imagem). **A quarentena vale só no treino:** Seleção e teste usam a verdade de página, e ela não pode limpar justamente os casos difíceis da medida. O empacotamento pula, como o core, as pastas com `_`.

**Derruba:** se, em 300 suspeitos conferidos, menos de 10 % estiverem errados **e** a amostra sem suspeita tiver menos de 1 % de erro, a grade sai, e a quarentena fica só com as duplicatas.

**Critérios.**

- [ ] **CA-KD3.1.** O relatório traz, por classe e por origem do rótulo, os suspeitos, os conferidos, a fração confirmada e o erro da amostra sem suspeita, com IC95.
- [ ] **CA-KD3.2.** A quarentena entra se o silencioso @ `m` na Seleção não piorar (limite superior da diferença pareada ≤ 0) com o mesmo votante e semente; senão, fica só com duplicatas.
- [ ] **CA-KD3.3.** A lista de entrada da validação cruzada não contém nenhum caminho do teste congelado nem da Seleção.

### 4.4 KD-4. Desequilíbrio e classes raras (P1)

**Fazer.** Por época, **teto por classe** (4.000, sorteados de novo) e **piso por sobreamostragem com aumento** (300). Classes com menos de 20 recortes reais são **raras**: treinam, mas nunca são aceitas em silêncio (KG-1). Ligaduras com 1 a 5 recortes: Dec-K6.

**O risco que a regra "rara nunca em silêncio" não cobre:** o glifo raro lido como classe comum, por unanimidade, porque ninguém o aprendeu. **Teste de classe desconhecida:** em 30 classes com 20 a 60 recortes, treinar uma cópia do V1 sem a classe e medir a fração dos glifos dela lidos como "verde" por outra classe. É descritivo; e a massa de tokens das classes raras nas páginas da Seleção diz se o risco importa (abaixo de 0,1 % dos tokens, vira nota).

**Critérios.**

- [ ] **CA-KD4.1.** O cartão de cada votante traz revocação por classe, a macro e a macro das raras, esta em validação cruzada por grupo **dentro do treino** (classe com menos de 5 exemplos fora da dobra não entra, e o relatório diz quantas).
- [ ] **CA-KD4.2.** Com o teto, uma época leva menos de 1/5 da época com todos os recortes, e a diferença pareada da macro na validação interna tem limite superior ≤ 0,5 ponto.
- [ ] **CA-KD4.3.** O relatório do teste de classe desconhecida e a massa de tokens das raras na Seleção.

### 4.5 KD-5. Empacotamento (P1)

**Fazer.** `ferramentas/comite/empacotar.py` normaliza cada recorte uma vez por **receita**:

- `r32e`: 32×32 **esticado**, idêntico ao `cv2.resize` do core (`neural_trainer.py:918`);
- `r32b`: o mesmo, binarizado (Sauvola);
- `r32p` e `r40p`: com proporção preservada e margem, **só para os recortes não esticados**;
- escalares por recorte: proporção e altura relativa, **só onde existem**.

**Recortes esticados.** Para os ~608 mil esticados, `r32p`, `r40p` e os escalares não existem, e reamostrar 32→40 não traz resolução nova. Por isso os votantes da primeira rodada usam `r32e`/`r32b`, e a diversidade vem de arquitetura, perda, aumento e binarização (KV-1). O votante com proporção (KV-4) treina só no que não é esticado.

**Onde mora:** `%LOCALAPPDATA%\AbbyChessCraft\comite\dados\<sha256 do manifesto>\`, fora do git. Os ONNX e os cartões vão para `models/comite/<versao>/`. ~3,5 GB de disco por manifesto; `rodada.py` apaga os arquivados.

**Carga no treino.** As receitas (`uint8`, 0,66 GB a de 32×32) vão inteiras para a **VRAM**; o sorteio com teto e piso e o aumento de documento rodam no GPU, em lote (`grid_sample`, convolução para desfoque, `max_pool` para erosão e dilatação, ruído e limiar em tensor); o JPEG vira variante pré-calculada no empacotamento. `num_workers = 0`. Isso evita o `spawn` do Windows, que reimporta o torch CUDA em cada trabalhador (centenas de MB e o `WinError 1455`), e o `memmap` serializado inteiro.

**Critérios.**

- [ ] **CA-KD5.1.** Uma época do V1 leva ≤ 60 s na RTX 5060 com o GPU ≥ 70 % ocupado; a árvore de processos do treino soma ≤ 3 GB de bytes privados (USS de todos os processos), e o commit fica ≥ 2 GB abaixo do limite.
- [ ] **CA-KD5.2.** Cada receita do empacotamento e a do app na hora de votar (KI-1) dão os mesmos bytes (1.000 recortes por receita); a `r32e` dá os mesmos bytes que o core.
- [ ] **CA-KD5.3.** Nenhum caminho de `dados/` do comitê está sob a pasta do repositório, e o `pre-push` recusa `*.png`, `*.npy`, `*.npz`, `votos_*`, `correcoes.jsonl` e o que não for `.onnx` ou `.json` em `models/comite/` (teste com um push de fumaça).
- [ ] **CA-KD5.4.** No app, um votante treinado em recortes esticados recebe o recorte esticado (a receita vem do cartão).

### 4.6 KD-6. A Seleção e o teste congelado (P1, custo do usuário)

**Tamanho em erros, não em glifos.** O comitê só marca: o texto da página é fixo. O que dá poder à comparação é o número de **silenciosos da linha de base**. Com diferença pareada e efeito de 50 %, são precisos **≥ 160 silenciosos de `B0` em `m` = 10 %, em Prosa e em Lance**, para 80 % de poder por classe (Inferido, R3-4). Com o Lance a 3 % de silencioso, são ~5.300 tokens de Lance: 30 a 60 páginas, não 18. O tamanho sai de um **piloto na Seleção**, e `ferramentas/comite/amostra.py` simula G2 antes de abrir o teste.

**Como se faz a verdade (contra a ancoragem).** As páginas são lidas **uma vez, em T0** (padrões do livro vazios, banco do V5 sem o livro), e o instantâneo das hipóteses vai para o pré-registro. A verdade é **por linha**: o revisor corrige no Documento, **numa cópia do projeto**, com realce e marcas desligados (R-2); depois, dupla leitura contra uma leitura independente (Tesseract ou V1 retreinado, **nunca o comitê**), em ordem sorteada e sem dizer a origem; amostra cega de 1 página por livro, 7 dias depois. O rótulo por glifo sai do alinhamento 1:1 da linha (`core/ocr14.py`); linha sem 1:1 fica fora do nível de glifo e é contada, mas entra no nível de token. Páginas sorteadas dentro do livro, estratificadas pela contagem de lances, sem vizinhas (5 páginas). Livros escolhidos por cobertura (figurinas, algébrica com letras, um scan ruim), declarados como tal.

**As 10 páginas do core vão para a Seleção** se a CA-KD2.3 não as acusar e se o livro delas tirar do treino os recortes de procedência conhecida; senão, ficam como "Seleção provisória". Número do modelo de hoje nelas é dentro da amostra (a temperatura dele saiu delas).

**O gabarito existente** (`verdade/xv/`, `corpus_v2/`, ~11 páginas, 395 tokens de Lance com verdade em quatro livros) **quase certamente é livro visto:** serve à Seleção, não decide G2 sozinho. Precisa voltar do backup (KC0).

**Critérios.**

- [ ] **CA-KD6.1.** O teste tem ≥ 160 silenciosos de `B0` em `m` = 10 % em Prosa e em Lance (extrapolados do piloto), com o poder simulado ≥ 80 % para efeito de 50 %; mínimos de apoio: 30.000 glifos e 1.500 tokens de Lance. Abaixo disso, mais páginas antes de abrir o teste (só as linhas de lance nas extras, como o nível C da Dec-5).
- [ ] **CA-KD6.2.** Páginas, caixas e verdade em `%LOCALAPPDATA%\AbbyChessCraft\verdade\comite\`, com `verdade_versao`; o backup é lembrado em Avisos.
- [ ] **CA-KD6.3.** `erro_do_gabarito_estimado` por classe (da dupla leitura e da amostra cega); acima de 1/5 da taxa silenciosa de `B0`, G2 sai "limitado pelo gabarito".

### 4.7 KD-7. Recortes sintéticos (P2, Hipótese)

**Fazer.** Renderizar glifos das fontes na máquina (`C:\Python-Chess2\craft-fonts`, as fontes de diagrama do core), em vários corpos, espessuras e ruídos, só para raras e figurinas. **Nunca com as fontes dos livros do teste**, e nunca na Seleção nem no teste.

**Derruba:** se a macro das raras (validação cruzada com recortes **reais** das raras, deixando um grupo de fora) não subir 3 pontos, ou a das comuns cair mais de 0,3.

- [ ] **CA-KD7.1.** O relatório do votante com e sem sintético traz as duas macros com IC95.

## 5. Treino local (KT)

### 5.1 KT-1. Ambiente de treino (P1)

**Fazer.** `.venv-treino` (no `.gitignore`), com `torch==2.14.0` (a versão do app) da linha **cu128 ou cu130** (a cu126 não tem `sm_120`), `onnx`, `onnxruntime`, `numpy`, `Pillow`, `PyYAML`; `timm` só pela Dec-K4. Instalar com `--no-cache-dir` (~5 GB). Preso em `requirements-treino.lock`. **O venv do app não ganha torch CUDA;** ganha só `onnxruntime` CPU, pela Dec-K1.

- [ ] **CA-KT1.1.** `ferramentas/comite/conferir_gpu.py` exige `'sm_120' in torch.cuda.get_arch_list()` (a capacidade `(12, 0)` aparece mesmo sem os kernels), roda um `conv2d` de verdade e 10 s de treino em precisão mista, e diz GPU, memória livre e disco livre. Treino na CPU só com `--cpu`.
- [ ] **CA-KT1.2.** A suíte rápida do app passa sem o `.venv-treino`.

### 5.2 KT-2. O treinador único e a trava de carga (P1)

**Fazer.** `ferramentas/comite/treinar.py --config ferramentas/comite/configs/<votante>.yaml`: arquitetura, receita, aumento, perda, otimizador, épocas, teto e piso, semente, subconjunto. Precisão mista, retomada a cada época (`--retomar`), parada antecipada pela macro-F1 da **validação interna** (paciência 5; 15 para o transformer). **O V1 repete a receita do `NeuralTrainer`** (Adam 1e-3, `StepLR(7, 0,5)`, lote 64, peso 1/√n com teto 50, o aumento de `neural_trainer.py:98-181`), mudando só a partição: a diferença entre o modelo de hoje e o V1 mede o vazamento.

**Trava de carga e vigia.**

1. Trava em `%LOCALAPPDATA%\AbbyChessCraft\carga.lock` (pid, tipo, início), pega por treino, suíte (`pre-push`), `portao.py`, `medir.py`, `catraca.py` e lote; pid morto libera.
2. Procura por **linha de comando** (`pytest`, `ferramentas\medir|catraca|portao`, `ollama`, `llama-server`, LM Studio), não por nome de processo (tudo é `python.exe`), e por `python.exe` do projeto com CPU acima de 50 % por 10 s (órfãos).
3. Para começar: RAM disponível ≥ 6 GB, commit livre ≥ 4 GB, VRAM livre ≥ 4 GB (`nvidia-smi --query-gpu=memory.free`), CPU total abaixo de 25 % por 10 s, disco livre ≥ 15 GB.
4. A cada 5 s, numa thread: RAM abaixo de 1,5 GB, commit abaixo de 1 GB ou VRAM abaixo de 0,5 GB salva o ponto e para; `torch.cuda.set_per_process_memory_fraction(0.8)` contra o transbordo da VRAM para a RAM que o driver faz em silêncio.

**Custo estimado (Inferido, R4-14):** com os dados na VRAM, 10 a 30 s por época; KC4 (cinco dobras do V1) mais KC5 (seis candidatos e variantes) ≈ 6 a 12 h de GPU, 1 a 2 noites. A fumaça de KC3 refaz a conta.

**Critérios.**

- [ ] **CA-KT2.1.** Duas execuções com a mesma configuração e semente dão acerto de validação a menos de 0,1 ponto (`--reproduzir`: `cudnn.deterministic`, `torch.use_deterministic_algorithms(True)`, `CUBLAS_WORKSPACE_CONFIG=:4096:8`).
- [ ] **CA-KT2.2.** Matar o treino e rodar `--retomar` termina na mesma época, com métrica a menos de 0,2 ponto.
- [ ] **CA-KT2.3.** O vigia recusa começar com a trava tomada ou com um órfão a 100 %, e para o treino quando a RAM, o commit ou a VRAM caem do limite; a mensagem diz o motivo.

### 5.3 KT-3. O cartão do modelo (P1)

Cada votante sai com `models/comite/<versao>/<votante>.onnx` e `<votante>.json`:

- `classes_sha256` (igual em todos da versão), `idx_to_char`, `num_classes`, **`classes_vistas`** (as que o saco do votante cobriu);
- receita de entrada (de KD-5), aplicável sem torch;
- prior de treino por classe, ajuste de prior e temperatura (KV-2), com ECE adaptativo antes e depois;
- `sha256` do ONNX, do manifesto e da partição, commit, configuração, semente, duração, GPU;
- métricas na validação interna e na Seleção (fora da dobra): acerto, macro-F1, macro das raras, revocação por classe, as 30 confusões principais;
- custo em MMACs por glifo, latência por lote de 256 e por página de 2.500 no ONNX Runtime CPU, com 1 e 4 threads, e o pico de bytes privados da sessão.

- [ ] **CA-KT3.1.** O carregador recusa um votante cujo cartão não bate com o `sha256` do ONNX, ou cujo `classes_sha256` difere dos outros, e diz qual.

### 5.4 KT-4. Exportação e paridade (P1)

**Fazer.** `torch.onnx.export(..., dynamo=True, opset_version=18)`, com o lote em `dynamic_shapes`. **Fora do ONNX, em `numpy`:** temperatura, softmax, top-3, a cabeça ArcFace, o k-NN e o feixe do CTC. Quantização INT8 estática (QDQ por canal, `reduce_range=True`, primeira e última camada em FP32) só como variante medida: o Ryzen 5 3600 não tem VNNI, e o ganho esperado é de 1,2 a 2× nas convoluções densas e quase nada nas separáveis.

- [ ] **CA-KT4.1.** Paridade FP32 em 10.000 recortes, com `ORT_ENABLE_ALL`: top-1 igual onde a margem top-1 − top-2 ≥ 1e-4 (empates listados), logit a ≤ 1e-4; V5, cosseno da imersão ≥ 0,9999.
- [ ] **CA-KT4.2.** INT8 só substitui a FP32 se a top-1 concordar em ≥ 99,9 % e o silencioso @ `m` na Seleção não subir.

## 6. Os votantes de glifo (KV)

### 6.1 KV-1. O elenco da primeira rodada (P1 o conjunto; cada votante, Hipótese)

São treinados **seis candidatos** para que **cinco** entrem pela ablação (KM-3). **Custo máximo por votante: 10 MMACs (multiplica-soma) por glifo e ≤ 0,6 s por 2.500 glifos** no cartão (KI-3); convolução separável conta em dobro, porque rende ~1/4 no CPU.

| Votante | Família | Entrada | Perda e aumento | Custo medido (R4) |
|---|---|---|---|---|
| **V1** | A `SimpleCNN` de hoje, retreinada | `r32e` | Entropia cruzada, a receita do core (rotação ±15°) | 9,7 MMACs; 0,64 a 0,95 s/página |
| **V2** | ResNet pequena (ResNet-8 largura 16, ou ResNet-14 largura 8) | `r32e`, ampliado ×1,5 dentro da rede | Suavização 0,1; rotação ±3°; sem mixup se piorar o ECE | 15 a 27 MMACs: **medir**; se passar, largura menor |
| **V3** | MobileNetV3-Small com passo 2 na entrada | `r32b` (binarizado) | Focal (γ = 2); limiar de binarização variado | ~4 MMACs (conta 8); 1,4 s/página: **medir no ORT** |
| **V4** | Transformer pequeno (ViT d=64, 4 camadas, 4 cabeças, patch 4) **ou** ConvNeXt-Atto com largura ÷ 2 | `r32e` com contraste equalizado | Entropia cruzada, aumento forte de documento | ~15 MMACs; 1,3 s/página (o ViT-Tiny, 359 MMACs, fica fora) |
| **V5** | Imersão métrica (CNN + cabeça ArcFace só no treino) e k-NN em protótipos | `r32e` | ArcFace (margem 0,3, escala 30); classes com menos de 10 recortes sem cabeça própria | como o V1 + k-NN 0,13 s |
| **V6** (reserva) | HOG (`cv2.HOGDescriptor`) + classificador linear (exportado como `Gemm`), calibrado por Platt | `r32b` | — | barato; sem Zernike (0,5 a 1,2 s/página em Python) |

**Bagging estratificado.** Cada votante treina em 80 % dos grupos do treino, com a própria semente; **classes com menos de 50 recortes ou menos de 5 grupos entram inteiras em todos os sacos.** Classe fora do saco de um votante é "não cobre" (abstenção), nunca voto. O bagging descorrelaciona pouco e não conta como eixo de diversidade.

**Aumento, declarado por votante** no cartão (rotação, escala, deslocamento). **Nunca** espelhar nem girar 90° (`b`/`d`, `p`/`q`, `6`/`9` e as figurinas mudam). Para `. , ' · ° - — _`, o aumento não mexe em escala nem em deslocamento vertical. O V1 mantém ±15° como linha de base, e um V1 com ±3° entra como variante medida.

**Critérios.**

- [ ] **CA-KV1.1.** Cada candidato tem cartão completo (KT-3) e passa a paridade (KT-4).
- [ ] **CA-KV1.2.** Nenhum candidato fica mais de 2 pontos abaixo do V1 em acerto na validação interna, nem mais de 3 em Lance na Seleção; nem passa de 10 MMACs ou de 0,6 s por 2.500 glifos. O que falhar sai antes de KM-3.
- [ ] **CA-KV1.3.** Nenhuma configuração tem espelho nem giro de 90°; a revocação do grupo `. , ' · ° - — _` não cai mais de 1 ponto com o aumento ligado.

### 6.2 KV-2. Probabilidade calibrada e abstenção (P1)

**Duas etapas, nos votos gravados da Seleção.** (1) **Ajuste de prior:** `logit_c − log(π_treino,c / π_uso,c)`, com `π_uso` da frequência de tokens nas páginas da Seleção (suavizado, com piso para as raras): o teto e o piso desfizeram o prior real. (2) **Temperatura** por votante, na página, como `calibracao_de_pagina.py`. O ECE em recorte vai só para o cartão: lá ele é 0,0003 e não diz nada.

**Abstenção.** O V5 se abstém quando a similaridade ao protótipo mais próximo fica abaixo do limiar da Seleção. Qualquer votante se abstém com entrada degenerada (vazia, toda preta, proporção acima de 6:1) ou com a classe fora do seu saco.

**O banco do V5.** Até 64 protótipos por classe (k-means das imersões do treino), ≤ 21 mil × 128 `float16` (≤ 6 MB), em `%LOCALAPPDATA%\AbbyChessCraft\comite\banco\`, **só imersões, nunca recortes**; mais as amostras do livro aberto (teto 5.000). k-NN em `numpy`, em blocos de 256 consultas com `argpartition`, **sem formar a matriz 2.500 × banco** (com o banco inteiro, ela teria 5,5 GB). Sem o banco, o V5 se abstém, e o comitê fica desfalcado.

**Critérios.**

- [ ] **CA-KV2.1.** ECE adaptativo (faixas de mesma massa) ≤ 0,03 **na página** (Seleção, fora da dobra) e ≤ 0,05 no teste; o cartão traz também o NLL e o ECE por grupo confundível.
- [ ] **CA-KV2.2.** Fora da distribuição, em três tipos (pedaços de diagrama e tabela; manchas e ruído; **classes retidas**, glifos reais de classes fora do banco): o V5 se abstém em ≥ 80 %. Nos glifos certos de livro novo, a abstenção é reportada **por livro**, no teste (alvo ≤ 3 %).

### 6.3 KV-3. Os padrões do livro no comitê (P2, Hipótese)

Os padrões ensinados pelo revisor continuam valendo como hoje. **No comitê**, as amostras do livro entram no banco do V5 com peso maior. Com isso o V5 deixa de ser independente da leitura (concorda com o padrão por construção): **quando o V5 decide pelo banco do livro, ele não conta para "verde"**, só para desempate. O padrão do livro deixa de ser isento (como F-1): glifo lido pelo padrão que o comitê, por maioria qualificada, lê como outra coisa recebe marca.

- [ ] **CA-KV3.1.** Em T1 (padrões ensinados nas páginas anteriores do mesmo livro) contra T0 (padrões vazios), a taxa de "sem maioria" nas figurinas cai ≥ 20 % relativo, com limite superior abaixo de 1.
- [ ] **CA-KV3.2.** Ensinar um padrão no livro A não muda nenhum voto no livro B.

### 6.4 KV-4. O votante com proporção (P2, depois da primeira rodada)

Quando houver **pelo menos 200 recortes não esticados em cada classe comum** (os ~39 mil de hoje, mais o que a coleta crua e o pool de KA juntarem), treina-se um votante em `r32p`/`r40p` com a proporção e a altura relativa como entradas escalares. Ele entra na rodada seguinte pela mesma ablação (KM-3). Até lá, a proporção só chega pelos vetos do core, como hoje.

- [ ] **CA-KV4.1.** O inventário de cada rodada conta os recortes não esticados por classe e diz se o KV-4 já pode treinar.

## 7. O voto (KG)

### 7.1 KG-1. Os desfechos (P1)

`comite.decidir(votos, contexto) -> Decisao`, em `abbychess/comite/agregador.py`: função pura, sem torch, sem disco. `n` = votantes válidos (não abstidos, cobrindo a classe).

| Cor | Desfecho | Regra com `n` = 5 | O que acontece |
|---|---|---|---|
| verde | **Unânime firme** | Os 5 iguais, a vencedora pela contagem e pela média dos log-probabilidades coincide, e a menor probabilidade calibrada ≥ `τ_u` do grupo da classe (KG-2) | Sem marca. Se a leitura de hoje difere: KG-4 |
| amarelo | **Qualificada** | 5 iguais abaixo de `τ_u`; **ou** 4 iguais e o dissidente com a classe no seu top-3 | Marca **fraca**: só vira forte pelo escore, no orçamento `m` (KF-1) |
| amarelo | **Simples** | 3 iguais; **ou** 4 iguais com o dissidente sem a classe no top-3; **ou** contagem e média dos log-probabilidades discordando | Marca **forte** `comitê dividido`, fora do orçamento, com a maioria como sugestão |
| vermelho | **Sem maioria** | Nenhuma classe com 3 votos (inclusive 2-2-1) | **Revisão obrigatória**, fora do orçamento, como □ e lance ilegal |
| vermelho | **Fora do padrão** | 4 ou mais iguais e o **V5 abstido por distância** | Marca **forte** `fora do padrão`: os votantes de conjunto fechado dão unanimidade confiante até em mancha |
| — | **Rara ou sem validação** | A vencedora é rara (KD-4) ou sem validação (CA-KD2.2) | Nunca verde: no mínimo amarelo fraco |

**Com 4 votantes** (um ausente ou recusado): nenhum verde (o máximo é fraca); 3 de 4 é simples; 2 contra 2 é sem maioria. **Com 3 ou menos**, o comitê desliga e avisa. **Os limiares** (`τ_u`, pesos, escore) são ajustados para **cada subconjunto** possível de 5 e de 4 votantes, a partir dos votos gravados; nunca se reaproveita o ajuste de 5 com 4.

**Voto suave.** A média (não a soma) dos log-probabilidades calibrados, com pesos ≥ 0 somando 1, ajustados na Seleção: somar cinco modelos correlacionados multiplicaria cada prior por cinco. O V6 só vota com a calibração de Platt no cartão.

**Linha de base que o voto precisa vencer.** A média das probabilidades calibradas com um limiar no mesmo `m`. Se as regras de contagem não a vencerem na Seleção, elas saem, e fica a média (registro).

**Critérios.**

- [ ] **CA-KG1.1.** Tabela de casos, em teste de unidade: 5×`a` firme → verde; 4×`l` + `1` com `l` no top-3 do dissidente → fraca; 4×`a` + `b` com `a` fora do top-3 de `b` → forte; 3×`l` 1×`1` 1×`I` → forte com sugestão `l`; `l`,`1`,`I`,`|`,`!` → vermelho; 2×`a` 2×`b` 1×`c` → vermelho; 4×`a` + V5 abstido → forte `fora do padrão`; com 4 votantes, `a a b b` → vermelho; 5×`ligature_fy` (rara) → amarelo no mínimo.
- [ ] **CA-KG1.2.** `decidir` é determinística e sem efeito colateral; a ordem dos votantes não muda o desfecho (teste de propriedade com `hypothesis`).
- [ ] **CA-KG1.3.** Com 4 votantes, a versão diz "desfalcado" e usa os limiares do subconjunto; com 3 ou menos, desliga e avisa.
- [ ] **CA-KG1.4.** Na Seleção, fora da dobra, o voto da tabela vence a média de probabilidades no mesmo `m`; senão, a tabela sai.

### 7.2 KG-2. Classes confundíveis (P1)

Grupos que mudam o sentido e que o glifo sozinho mal separa: `l 1 I | !`, `O 0 o ○`, `rn m`, `cl d`, `S 5 s`, `Z 2 z`, `B 8`, `, . ;`, figurina contra maiúscula da mesma forma (`K`/♔ em livro com as duas), `+ †`, os sinais Informator parecidos (`±`/`∓`, `⩲`/`⩱`, `□` caixa contra `□` lance único). A lista sai das matrizes de confusão da Seleção (`ferramentas/comite/confusoes.py`, reaproveitando `scripts/medidas/medir_confusao.py` do core), não de opinião.

**No grupo, a concordância vale menos.** `τ_u` próprio por grupo (com encolhimento ao global quando o grupo tem menos de 30 exemplos na Seleção). Unanimidade num grupo confundível com o leitor de linha discordando vira marca fraca; **sem leitor de linha instalado, a unanimidade num grupo confundível é sempre fraca.**

- [ ] **CA-KG2.1.** A lista é gerada a partir das matrizes da Seleção e gravada na versão; editar à mão exige registro.

### 7.3 KG-3. O contexto que desempata (P2)

Ordem, aplicada em **simples**, **sem maioria** e **fora do padrão**:

1. **Leitor de linha (KL).** A CRNN e o Tesseract **pontuam as combinações** candidatas: para cada token, as 2 melhores classes de cada glifo (no máximo 64 combinações), `log P(linha | combinação)`. A combinação que o leitor prefere vira a sugestão. Não se usa a posição dos picos do CTC (eles não alinham ao glifo, sobretudo nos estreitos).
2. **Legalidade do lance (X-1), Hipótese fraca:** a X-1 marcou 0 de 107 lances errados por falta de posição (`docs/revisoes/pp-l.md`). Onde houver posição, a combinação que forma lance legal único vira a sugestão.
3. **Léxico do livro**, na prosa.

**O desempate escolhe a sugestão, nunca aceita sozinho.** Aceitar por desempate só com a Dec-K3.

- [ ] **CA-KG3.1.** `Cd5` com o `d` disputado entre `d`, `cl` e `a`, numa posição em que só `Cd5` é legal, sugere `d`; com `Cd5` e `Ca5` legais, nenhuma sugestão por legalidade.
- [ ] **CA-KG3.2.** A enumeração corta pelas menos prováveis acima de 64 combinações, e o tempo por token fica abaixo de 2 ms (pior caso: 6 glifos em disputa).
- [ ] **CA-KG3.3.** Na Seleção, a fração dos tokens disputados com posição conhecida; abaixo de 10 %, o passo 2 sai do código.

### 7.4 KG-4. O comitê contra a leitura de hoje (P1)

O texto continua vindo da cascata (padrão do livro → CNN → k-NN global).

- **Verde igual à leitura:** nada.
- **Verde diferente da leitura:** marca forte `comitê discorda`, fora do orçamento, com a sugestão do comitê. É o candidato principal à troca da Dec-K3.
- **Glifo que a cascata deixou sem leitura:** o desfecho do comitê vira a sugestão, e a marca de "sem leitura" continua. O k-NN global (metade dos erros do Seirawan com 11,5 % das leituras, L-5) é o primeiro candidato a sair da cascata em favor do comitê, pela Dec-K3.
- **Outro desfecho:** a marca dele, com a leitura de hoje entre as alternativas.

- [ ] **CA-KG4.1.** Um glifo `neural` com discordância do comitê não é relido no Enter nem no Ctrl+R: `char`, `source` e `confidence` iguais depois de dez Enters (como CA-F1.5).
- [ ] **CA-KG4.2.** Glifo `manual`, `revisado` ou `nativa` não aparece na saída do comitê.

### 7.5 KG-5. Ajuste dos limiares (P1)

`τ_u` por grupo, o limiar de abstenção do V5, os pesos do voto suave e o escore saem **só da Seleção**, aninhado e deixando um livro de fora, por grade registrada, otimizando silencioso @ `m` em `m` = 10 %.

- [ ] **CA-KG5.1.** `ferramentas/comite/ajustar.py` grava a grade, a escolha e a curva `(m, silencioso @ m)` em `docs/medidas/AAAA-MM-DD-comite-ajuste.json`, e recusa rodar se um caminho do teste estiver entre as entradas.

## 8. Leitores de linha (KL, P1, Hipótese forte: pegam o que o glifo não vê)

**Por que no caminho principal.** O usuário diz que os glifos de xadrez estão bons e que o problema é o texto normal; a conversa com o Google chega à mesma conclusão (leitor de linha para a prosa); e noutro projeto o glifo erra quase 3 vezes mais que o Tesseract na prosa (§0.1). O votante de glifo não vê vizinhos: `l`, `1` e `I` na mesma fonte podem ser idênticos, e só a palavra decide; o corte errado não tem conserto no glifo.

### 8.1 KL-1. CRNN-CTC própria (L1)

**Fazer.** Treinar o que o core já tem (`core/linha_trainer.py`: 3 conv + BiLSTM 2×128, altura 48, `CTCLoss`, feixe), em `.venv-treino`, sobre as 1.301 linhas conferidas (que voltam ao lugar certo, fora do git, pela Dec-K0) e, porque é pouco, sobre **linhas sintéticas**: o gerador `core/linha_sintetica.py`, glifos **só do treino** colados com espaçamento realista, lances gerados pelo `python-chess`, prosa de domínio público, as fontes de KD-7. **Linhas de livros da Seleção e do teste não entram.** Alfabeto: o mapa de classes, com as ligaduras expandidas.

**O glifo de xadrez sai antes.** Antes de a linha ir ao leitor, as figurinas e os sinais que os votantes leram com verde viram um marcador único (a substituição por marcador da conversa com o Google); o leitor de linha não vota nesses glifos.

**Exportação.** Largura dinâmica, sem estado inicial explícito; se o LSTM não exportar, ou passar de 5 ms por linha, convoluções 1D no lugar. O feixe fica em `numpy`.

**Critérios.**

- [ ] **CA-KL1.1.** CER de linha da CRNN, por classe (Prosa, Lance, Sinal), contra o Tesseract nas mesmas linhas, na Seleção, com IC95.
- [ ] **CA-KL1.2.** Descritiva, não aprova: na Seleção, a fração dos silenciosos do comitê de glifo que o leitor de linha marca e a fração das marcas dele que são falsas, também em livros que a CRNN nunca viu.
- [ ] **CA-KL1.3.** **Derruba:** se a CRNN não baixar o silencioso @ `m` do comitê em ≥ 10 % relativo na **Prosa**, na Seleção, ela sai, e o L2 fica sozinho.

### 8.2 KL-2. Tesseract (L2)

O Tesseract entra como segundo leitor de linha, pelo mesmo desenho (pontuar combinações; a pontuação é a da sua saída por caractere, com as alternativas). Localizar como a L-2 manda (`ABBY_TESSERACT`, `PATH`, `Program Files`). **Ajuste fino local** (`tesstrain`, a partir de `por`/`eng` `best`) só depois da CA-KL1.3 e pela Dec-K7.

- [ ] **CA-KL2.1.** Sem o Tesseract, o comitê funciona com os votantes de glifo e a CRNN, e Avisos diz uma vez.

### 8.3 KL-3. O Gemma fica fora do voto

Sem caixa nem confiança por caractere, e o erro dele é plausível (paráfrase, palavra pulada; G-3). Continua como opinião sob demanda e depois do lote, como hoje.

## 9. Integração no app (KI)

### 9.1 KI-1. Onde roda (P1)

**Num processo próprio, `servidor_do_comite`,** aberto sob demanda, **sem torch** (`numpy`, `cv2`, `onnxruntime`; ~150 a 250 MB), em `IDLE_PRIORITY_CLASS`. Por quê: a prioridade do Windows é por processo, e dentro do `servidor_de_leitura` o comitê não ficaria abaixo do lote; e três reservas de threads no mesmo processo (torch com 10, OpenBLAS com 12, ONNX) se atropelam. Medido (R4): o mesmo votante leva 0,64 s com 4 threads sozinho e 4,2 s ao lado de um trabalho de 10 threads.

**Como conversa.** O servidor de leitura manda os recortes normalizados da página (~5,8 MB, por memória compartilhada) numa operação nova, `votar_recortes`, que entra em `PESADAS` (o Gemma não roda junto). O comitê devolve **os votos** (top-3 por votante) e a `Decisao` de cada glifo **à interface**, que grava (escritor único). A interface não importa `onnxruntime`.

**Threads.** No comitê: sessões **em série**, `intra_op_num_threads = físicos − 2`, `inter_op_num_threads = 1`, `allow_spinning = 0`, `OPENBLAS_NUM_THREADS` igual, no ambiente, antes do `numpy`. No servidor de leitura: `torch.set_num_threads(físicos − 1)` e `KMP_BLOCKTIME=0` no ambiente do `spawn`, medidos antes e depois. Lote de inferência fixo em **256**; `enable_cpu_mem_arena = False` (cada sessão guarda o pico da sua arena para sempre).

**Quando.** Depois da leitura de cada página (F5, lote), em segundo plano; a página aberta passa à frente; as marcas chegam pela `geracao` da página. **Nunca no fio do lote.**

**Pacote** `abbychess/comite/`: `versao.py` (acha e confere a versão), `entrada.py` (receitas, sem torch), `votantes.py` (sessões ONNX), `agregador.py` (KG), `banco_do_livro.py` (KV-3), `servidor.py` (o processo).

**Critérios.**

- [ ] **CA-KI1.1.** Sem `models/comite/`, sem `onnxruntime` ou sem o banco, o programa funciona como hoje; a etiqueta da fila diz `sem comitê` ou `comitê desfalcado`, e Avisos diz o motivo (`ImportError` não se confunde com escolha).
- [ ] **CA-KI1.2.** A interface não importa `onnxruntime` nem `torch` (como `tests/test_servidor.py:126`, `docs/SPEC.md` §11).
- [ ] **CA-KI1.3.** Trocar de projeto com o comitê votando não grava nem mostra nada do projeto anterior no novo.
- [ ] **CA-KI1.4.** Matar `servidor_do_comite` no meio não muda a leitura; a página fica sem decisão e é votada de novo depois.

### 9.2 KI-2. O que se grava (P1)

`comite/p<pid>.npz` no projeto, sem pickle: `gid` `uint32[n]`, `classe` `uint16[n,5,3]`, `prob` `float16[n,5,3]`, `estado` `uint8[n]`; a chave num JSON pequeno ao lado: `sha1` da receita da imagem da página (pelo desenho de `opinioes/` da L-2), `sha256` da versão do comitê e `sha1` do conjunto de caixas. Gravado pela interface. Descartável, fora de `paginas/`. **O formato da página (`BoxEntry`) não muda.**

- [ ] **CA-KI2.1.** Na mesma imagem e versão, a segunda leitura não chama os votantes, mesmo depois de F5, dividir e desfazer, **para as caixas que não mudaram**; caixa dividida ou ajustada é votada de novo, só ela.
- [ ] **CA-KI2.2.** O comitê de 300 páginas ocupa ≤ 60 MB (medido; ~165 KB por página de 2.500 glifos); apagar `comite/` só faz votar de novo.

### 9.3 KI-3. Tempo e memória (P1)

**Orçamento (tempo de parede, não de CPU):** os votantes em série, numa página de 2.500 glifos, em **≤ 3 s** com 4 threads, máquina ociosa, ORT CPU, lote 256; **≤ 1,8 s** na página típica (1.450 caixas, `2026-10-16-linha-de-base.json`). **≤ 400 MB** de bytes privados no `servidor_do_comite` depois de 20 páginas. Se não couber: lote e threads certos, largura menor, INT8, nessa ordem. **DirectML fica fora** (§14).

**Critérios.**

- [ ] **CA-KI3.1.** Em `tests/desempenho`, gravado em `docs/medidas/`: mediana e p95 do comitê por página em 20 páginas reais, na máquina ociosa **e durante o lote** (≤ 2× a ociosa); o lote de 50 páginas com e sem comitê, **com o comitê correndo ao mesmo tempo** (diferença ≤ 10 %). Vale só depois de recadastrar a máquina (`maquina.json`).
- [ ] **CA-KI3.2.** `PICO_DO_MOTOR` passa a existir (CA-L2.5), com a chave `comite` escrita pela medida (RSS e bytes privados depois de 20 páginas); antes de abrir o comitê, `psutil.virtual_memory().available` ≥ pico + 1.024 MB; senão, não abre, e Avisos diz o motivo.
- [ ] **CA-KI3.3.** Enter em p95 ≤ 100 ms com a decisão carregada, sem abrir arquivo (contador de `open`, como CA-L2.7).

## 10. Fila de revisão (KF)

### 10.1 KF-1. O escore (P1)

**O comitê constrói o escore da F-1** (que não existe no app): regressão logística, no máximo 8 parâmetros, ajuste na Seleção deixando um livro de fora, coeficientes em `models/comite/<versao>/escore.json`, aplicados com `numpy` (soma e `exp`). Variáveis: votos da vencedora, entropia dos votos, menor probabilidade calibrada da vencedora, abstenções, grupo confundível, preferência do leitor de linha, fonte da leitura de hoje, token com figurina.

**Fora do orçamento** (sempre forte): sem maioria, simples, fora do padrão, comitê discorda, □, sem leitura, lance ilegal. **No orçamento** (forte só se o escore alcançar): as fracas.

**Critérios.**

- [ ] **CA-KF1.1.** Na Seleção, fora da dobra, a curva `(m, silencioso @ m)` por classe, contra `B0` e `B1` (KM-1).
- [ ] **CA-KF1.2.** Marcas fortes, com as fora do orçamento, ≤ 15 % dos tokens (CA-F1.2). Se as fora do orçamento do comitê passarem de 5 % **dos tokens** em qualquer classe, o relatório aponta, e a Dec-K2 volta ao usuário. (5 % dos glifos em vermelho, independentes, marcariam ~19 % dos tokens de Lance.)
- [ ] **CA-KF1.3.** Nas páginas de uma fatia, as marcas fortes do app são as mesmas da medida offline de G2 (diferença 0).

### 10.2 KF-2. O que o revisor vê (P2)

**Onde.** `evidencia.da_pagina` ganha o argumento `comite: {gid: Decisao}`, e a chave de `EvidenciaNaPagina` ganha a geração das decisões do comitê; assim a marca aparece em todos os modos. E um modo novo, **Comitê**, em `ControladorDaFila.MODOS`, percorre as marcas fortes do comitê na ordem de leitura.

**Na Linha**, o glifo marcado mostra os votos de uma vez, com a cor do desfecho: `comitê: l l 1 I l · linha: l · lance: —`, e a sugestão em destaque. Teclas:

- **Enter** aceita a sugestão (ou a leitura, se não houver), como hoje;
- **Ctrl+1 a Ctrl+5** escolhem a alternativa na ordem mostrada (escopo `linha`, no `atalhos.yaml`; dígito e letra soltos escrevem, como hoje, porque `1` é classe);
- **Ctrl+Shift+V** mostra o detalhe por votante (`V` já é `mostrar_origem` na Imagem).

O aceito ganha `revisado = True` e ensina os padrões do livro como o Enter de hoje.

**Critérios.**

- [ ] **CA-KF2.1.** Num livro real, em pelo menos 200 glifos marcados, a razão das medianas pareada por sessão (tempo por glifo do comitê ÷ fila de hoje) tem limite superior ≤ 1,10 (`tempo_da_fatia.py` ganha `--por-glifo --motivo comite`).
- [ ] **CA-KF2.2.** Captura da Linha com votos, a 1366 px, sem corte; as teclas novas passam no teste de conflito de atalhos.
- [ ] **CA-KF2.3.** Foco e teclado à mão, 10 min do usuário: Tab entre os painéis, Ctrl+1 a 5 e Ctrl+Shift+V no modo Comitê, Esc saindo do modo.

### 10.3 KF-3. Em lote, pelo padrão da discordância (P2, Dec-K3)

A gaveta agrupa os glifos marcados pelo **padrão de votos** (`l×1, maioria l`), com a contagem no livro, e a prévia da L-4 (antes, depois, caixa de marcar, `Aplicar 37`). Só 1:1, nunca em token com figurina nem em lance de forma válida (como CA-L4.2), um passo do desfazer. `FONTE_COMITE` entra em `FONTES_CONFIRMADAS`, `busca.grupo_da_fonte`, `NOMES_DAS_FONTES`, `resumo_do_livro.py` e `medir_descritor.py`, e fica fora de `volta_pelo_contexto`.

- [ ] **CA-KF3.1.** Um Ctrl+Z volta `char`, `source`, `confidence` e `revisado` de todos os glifos do lote.
- [ ] **CA-KF3.2.** Certo → errado pelo lote, na Seleção e em páginas próprias, com limite superior ≤ 1 % em pelo menos 600 tokens alterados; abaixo de 600, "não decidido".

## 11. Aprender com as correções (KA, P2)

### 11.1 KA-1. O pool

Cada decisão do revisor num glifo marcado pelo comitê grava, por projeto, em `comite/correcoes.jsonl`: o **recorte original** (não a receita), a classe final, os votos, o desfecho, livro, página, data e a **`origem`**: `digitado`, `trocou por Ctrl+1 a 5`, `Enter na sugestão`, `Enter na leitura`. Só `digitado` e `trocou` entram no treino com peso inteiro; o `Enter` copia a sugestão (viés de automação, a mesma auto-rotulagem de §2) e entra com peso 0,3. **O pool nunca entra na Seleção nem no teste,** e livro do teste não entra no pool.

**Auditoria do que não foi marcado.** 1 % dos glifos **verdes** de cada livro vão à grade, sorteados: é a única estimativa do silencioso real em uso, e dá dados sem o viés da marcação.

`ferramentas/comite/colher.py` junta os pools em `%LOCALAPPDATA%\AbbyChessCraft\comite\pool\`, sem duplicatas, com o livro como grupo.

- [ ] **CA-KA1.1.** Os recortes do pool levam livro e origem, e a partição da rodada seguinte os põe por livro, sem atravessar partes.

### 11.2 KA-2. A rodada de retreino (sempre à mão)

**Nunca automático.** `ferramentas/comite/rodada.py`: inventário (com o pool), quarentena, empacotamento, treino, exportação, ajuste, e a medida no teste. A versão nova vai para `models/comite/<versao>/` ao lado da anterior e só vira padrão pela catraca (G5), com o teste pareado de `core/portao_por_classe.py`.

- [ ] **CA-KA2.1.** Versão nova que piora o silencioso @ `m` no teste, em Prosa ou Lance, mais de 0,5 ponto no limite superior da diferença pareada, não vira padrão, e o relatório diz onde.
- [ ] **CA-KA2.2.** O projeto pode fixar a versão do comitê (Opções do livro); trocar a versão refaz só as decisões, e os glifos revisados não mudam.

## 12. Medida (KM)

### 12.1 KM-0. A régua existe (P1)

A R-1 da página perfeita (`ferramentas/medir_motores.py`, CA-R1.1 a 1.7) é **construída aqui**, no começo do plano (é o item 2 do PP2, adormecido). Sem ela não há silencioso @ `m`, e nenhum portão se mede.

- [ ] **CA-KM0.1.** `medir_motores.py` reproduz, nas páginas do gabarito, os números de token que a página perfeita registrou (395 tokens de Lance em quatro livros), dentro do arredondamento.

### 12.2 KM-1. A régua no comitê

**Unidade:** o token da verdade (régua §1). **Token sinalizado:** marca forte (do comitê ou de qualquer motivo de hoje) em pelo menos um glifo do token lido alinhado a ele; marca fraca não sinaliza. **Escore do token:** o maior dos seus glifos. **`m`:** tokens com marca forte, **contando as fora do orçamento**, ÷ tokens lidos, cortado por página como na F-1. Toda comparação é no mesmo `m` total.

**Linhas de base.**

- **`B0`:** a fila de hoje, ordenada por `1 − confiança` do pior glifo do token, com □, sem leitura e ilegal fora do orçamento, cortada em `m`; mais o ponto real da fila de hoje (limiar 0,90) no `m` dela.
- **`B1`:** um escore da F-1 **sem** as variáveis do comitê, ajustado com as mesmas regras.

**`C` contra `B0`** é o objetivo do pedido; **`C` contra `B1`** separa o ganho do comitê do ganho de ter um escore. G2 exige os dois.

**No nível do glifo**, como apoio: acerto top-1, macro-F1, ECE, revocação por classe.

### 12.3 KM-2. Intervalos

Com menos de 8 livros no teste, os livros são **estratos fixos**: bootstrap de páginas dentro de cada livro (2.000 reamostras, semente registrada), e a afirmação é só "**nestes livros**", sempre com a tabela livro a livro. Afirmar "livro novo" exige ≥ 8 livros (12 recomendado) e bootstrap em dois níveis. Diferença pareada entre `C` e `B0`/`B1` nos mesmos tokens. Zero evento: Clopper-Pearson, nunca bootstrap. Intervalos de portão: **unilaterais de 95 %**. **O poder é calculado uma vez, no piloto da Seleção, antes de rotular o teste** (CA-KD6.1), nunca de novo sobre o teste.

### 12.4 KM-3. Diversidade e ablação (P1)

Na Seleção, fora da dobra: para cada par de candidatos, a **falha dupla** (glifos em que os dois erram), o kappa dos erros e o **oráculo** (algum acerta); para cada conjunto de cinco, o silencioso @ `m`; e a ablação, tirando um de cada vez.

**Regra provisória (até KC7 existir).** O silencioso @ `m` de um conjunto ordena os glifos pela margem do voto suave (média dos log-probabilidades calibrados: 1.ª classe menos 2.ª) e marca os `m` piores. O agregador completo só existe em KC7, e G2 refaz a conta com ele.

**Regra de entrada:** um votante fica se tirá-lo piora o silencioso @ `m`. Entre seis, sai o que menos piora.

- [ ] **CA-KM3.1.** `ferramentas/comite/diversidade.py` grava a falha dupla, o kappa, o oráculo e a ablação em `docs/medidas/AAAA-MM-DD-comite-diversidade.json`.
- [ ] **CA-KM3.2.** **Derruba o comitê de glifo:** se o melhor conjunto de cinco não baixar o silencioso @ `m` em ≥ 25 % relativo contra o V1 sozinho (pela regra provisória), na Seleção, o plano para em KC6 e volta ao usuário com três saídas: mais diversidade (outra família, outro dado), menos votantes, ou só o V1 retreinado e os leitores de linha.

### 12.5 KM-4. Linha de base honesta (P1)

Antes de qualquer votante novo: o **modelo de hoje** (`custom_model.pth`, sem retreino) na Seleção e no teste, por classe e por livro. No teste, só os **totais por classe**, sem lista de erros. É a CA-L8.1 da página perfeita, feita aqui. A comparação V1 contra o modelo de hoje é feita na Seleção.

- [ ] **CA-KM4.1.** O relatório traz recall por classe e as classes sem amostra, e o "99,76 %" ao lado do número honesto.

### 12.6 KM-5. Os portões (P1)

| Portão | Quando | Passa se |
|---|---|---|
| **G0** | Fim de KC2 | Régua existe (KM-0); partição sem vazamento (CA-KD2.1 a 2.5); pureza do agrupamento ou procedência suficiente; Seleção com o mínimo de KD-2; teste com o tamanho de CA-KD6.1; linha de base (KM-4) registrada; pré-registro versionado |
| **G1** | Fim de KC6 | Cinco votantes pela ablação; CA-KM3.2 |
| **G2** | Fim de KC9 (glifo e linha, fora do app) | No teste, `m` = 10 % total, limite superior unilateral de 95 %. **Prosa:** razão `C/B0` ≤ 0,70 no ponto e ≤ 0,80 no limite. **Lance:** razão ≤ 0,70 no ponto e, no limite, diferença `C − B0` ≤ +0,5 ponto (CA-F1.1 b). **Contra `B1`:** razão abaixo de 1 no limite, senão o ganho é do escore e não do comitê. **Sinal, Número, Estrutura:** diferença ≤ +1 ponto no limite, ou "sem poder" com o N. **Nenhum livro** piora em Lance mais de 1 ponto. Marcas ≤ 15 % dos tokens. A meta de metade é reportada, não é corte |
| **G3** | Fim de KC10 | CA-KI1.x a KI3.x; com o comitê ligado e desligado numa fatia lida, `char`, `source` e `confidence` iguais em todos os glifos; a catraca (`ferramentas/catraca.py`, `verdade/xv`) sem violação |
| **G4** | Fim de KC11 | CA-KF2.1 a 2.3, em uso real |
| **G5** | Cada rodada de KA | CA-KA2.1 |
| **G6** | Fim de KC12 | CA-KF3.2 |

**Não decidido** (poder abaixo do pré-registrado, Seleção abaixo do mínimo, gabarito limitante) **conta como reprovado**: para e volta ao usuário. A saída padrão é aumentar o teste, **nunca reajustar olhando-o**. Usos do teste: G0 (só totais), G2 e uma rodada de G5; no 4.º, livros novos.

**Pontos de parada:** G0, G1 e G2 voltam ao usuário com os números. Sem resposta: passou, segue pelo padrão das decisões; reprovou ou não decidiu, para e espera.

## 13. Decisões do usuário

| # | Quando | Pergunta | Opções e custo | Sem resposta | Recomendo |
|---|---|---|---|---|---|
| **Dec-K0** | **Agora**, antes de KC0 | O repositório público já tem texto de livro (`training_data_linhas/`, 1.301 linhas) e ~51 mil recortes de diagrama, do commit `48fa5c25`, contra a sua Dec-1. O que fazer? | **a)** Tirar do git (e do histórico, como na Dec-1 b), mover para `%LOCALAPPDATA%\AbbyChessCraft\` e estender o `pre-push` a `training_data*/`: 1 sessão, reescreve o histórico. **b)** Tornar o repositório privado. **c)** Deixar | Só o `pre-push` estendido (nada mais entra); o que já está lá fica, e o plano segue | a |
| **Dec-K1** | Em G2 | O app pode ganhar `onnxruntime` (CPU) e o processo `servidor_do_comite`? | **a)** Sim. **b)** Não: o comitê fica só nas ferramentas de medida | b até G2 passar; depois a | a, depois de G2 |
| **Dec-K2** | Em G2, com as curvas na mão | Qual a regra do voto? | **a)** Revisão só sem maioria: poucas marcas, mais silenciosos. **b)** O pedido ao pé da letra: toda discordância vai à revisão; mais marcas, e o relatório de G2 diz quantas. **c)** Meio-termo medido: sem maioria, 3 de 5 e fora do padrão sempre fortes; 4 de 5 fraca, que sobe pelo escore. Nenhuma discordância fica sem marca | c | c, a menos que b caiba em 15 % |
| **Dec-K3** | Depois de G2 | O comitê pode trocar o caractere lido? | **a)** Não: marca e sugere. **b)** Só "verde diferente da leitura", com fonte própria e prévia por página; e o k-NN global sai da cascata. **c)** b, mais o lote por padrão (KF-3) | a | b, se CA-KF3.2 passar |
| **Dec-K4** | Antes de KC5 | Pesos pré-treinados (ImageNet, por `timm`, download de 10 a 50 MB por modelo) como ponto de partida de V3 e V4? | **a)** Não: tudo do zero, aqui. **b)** Sim, como variante medida | a | b, só se algum ficar abaixo de CA-KV1.2 |
| **Dec-K5** | Em KC2 | Seu tempo para a Seleção e o teste | **a)** Páginas novas até o tamanho de CA-KD6.1: **~30 a 60 páginas, ~12 a 25 h** em blocos de 90 min (≈ 1 a 1,5 s por glifo; KC2 mede as 2 primeiras e refaz a conta). **b)** Só o gabarito que já existe: 0 h, mas G0 não passa (é livro visto e pequeno); o plano para em M1. **c)** Metade: G2 sai provavelmente "não decidido" em Lance | b, e o plano para em M1 com o inventário e a linha de base marcada "provisória" | a |
| **Dec-K6** | Em KC4 | As ligaduras com menos de 20 recortes viram as letras que as compõem? | **a)** Sim. **b)** Não: ficam raras, com sintético | a | a |
| **Dec-K7** | Depois de KC8 | Ajuste fino local do Tesseract (`tesstrain`)? | **a)** Não. **b)** Sim: 1 a 2 sessões e uma noite de CPU | a | decidir com CA-KL1.3 |
| **Dec-K8** | Em KC4 | Seu tempo para a grade de rótulos | **a)** 300 suspeitos e 200 sem suspeita (~1,5 h) e decidir pelo derruba. **b)** Todos os suspeitos acima do corte. **c)** Nenhum: só duplicatas | a | a |

## 14. O que não fazer agora

- **Treino fora da máquina** (Kaggle, Colab, servidores): fora, por pedido do usuário; volta numa spec própria, com a regra de que recorte de livro não sai da máquina sem decisão.
- **Modelo de página inteira** (detecção e reconhecimento de ponta a ponta): troca a segmentação do core (L-7).
- **VLM no voto** (Gemma ou outro): sem caixa nem confiança por caractere.
- **Retreino automático:** só por rodada à mão (KA-2).
- **Trocar o leitor principal pelo comitê** antes de G2 e da Dec-K3.
- **DirectML no app:** o `onnxruntime-directml` não convive com o `onnxruntime` (instalam o mesmo módulo), está em manutenção, pede execução sequencial e divide a GPU com o Gemma, o LM Studio e o treino. Só numa decisão própria, se o CPU não couber depois de threads, lote e largura.
- **Votante com proporção na primeira rodada:** os recortes esticados não a têm (KV-4).
- **Aumento no teste (TTA):** várias passadas por glifo não cabem no orçamento de KI-3, e os votantes já diferem na entrada (R1, nota).
- **Prior por livro em tempo de uso** (EM de Saerens sobre os glifos lidos): adiado para depois de G2. Entra como variante medida na Seleção se a notação do livro (letras contra figurinas) aparecer como causa de erro no relatório de KC9.

## 15. Riscos

| Risco | Efeito | O que o segura |
|---|---|---|
| **Rótulos do modelo antigo** ensinados aos cinco | Unânime e errado: o silencioso que o comitê não vê | KD-3 (duas passadas e amostra sem suspeita), KL (o contexto), KA-1 (auditoria de 1 % dos verdes) |
| Erros correlacionados | idem | Diversidade exigida (§3.2), KM-3, KG-2, V5 com abstenção |
| Vazamento (recortes sem livro) | Número bonito e falso | KD-1, KD-2, CA-KD2.3 com controles, teste com livros novos, votos lacrados |
| Teste pequeno | "Não decidido" | Tamanho em erros (CA-KD6.1), piloto e simulação antes de rotular |
| Classes raras | Comitê concorda no que não aprendeu | KD-4 (teste de classe desconhecida), KD-7, KG-1, bagging estratificado |
| Meta impossível em `m` = 10 % | Portão que ninguém passa | Viabilidade (§1), corte de 30 % e meta de 50 % reportada |
| RAM de 16 GB, órfãos, commit | Máquina trava | Dados na VRAM (KD-5), trava de carga e vigia (KT-2), processo próprio do comitê (KI-1), `PICO_DO_MOTOR` |
| Threads disputadas | Comitê 6× mais lento | Processo próprio em `IDLE`, threads fixas, `KMP_BLOCKTIME=0` (KI-1) |
| GPU Blackwell com torch errado | Treino não roda, ou falha no primeiro kernel | KT-1 (`sm_120` na lista de arquiteturas) |
| Disco com 38 GB livres | Treino para no meio | Vigia exige 15 GB; `rodada.py` apaga pacotes arquivados |
| Texto de livro no repositório público | Viola a Dec-1 | Dec-K0, `pre-push` estendido (CA-KD5.3) |

## 16. Glossário

- **Votante:** um modelo treinado que dá o seu palpite por glifo.
- **Leitor de linha:** um modelo que lê a linha inteira e usa a palavra para decidir.
- **Erro silencioso @ `m`:** token errado que passa sem marca forte, quando se marcam `m` % dos tokens. Menor é melhor; só se comparam dois números com o mesmo `m`.
- **Orçamento `m`:** quantas marcas você aceita revisar.
- **Escore:** a nota de suspeita que decide quais marcas fracas sobem.
- **Seleção:** páginas à parte, com o texto certo, para ajustar limiares e escolher votantes. **Teste congelado:** páginas de livros que nenhum modelo viu, olhadas só nos portões.
- **Calibração:** fazer a confiança do modelo dizer a verdade (90 % de confiança = acerta 9 em 10). **ECE:** quanto ela mente (0 = honesta).
- **Falha dupla, kappa:** quanto dois votantes erram juntos. **Oráculo:** algum votante acertou.
- **ArcFace:** um treino que agrupa os glifos parecidos e deixa o modelo dizer "não sei".
- **Bagging:** cada votante treina numa parte diferente dos dados.
- **IC95:** a faixa onde o número verdadeiro está com 95 % de chance. **Poder:** a chance de a medida ver a diferença, se ela existir.
- **Pré-registro:** escrever as regras da prova antes de olhar o resultado.
- **MMACs:** milhões de multiplica-soma por glifo; mede o custo do modelo no CPU.
