# KC0. Preparação do OCR por comitê

2026-12-16, na máquina DESKTOP-E025G20 (Ryzen 5 3600, 16 GB, Windows 10, **GTX 750 de 4 GB**). Ramo `comite-kc0`, sobre o `cli-ia-fase-7`: a `main` reprova 6 portões que só a fase 6 da CLI conserta, e o `pre-push` não deixaria a fase sair verde partindo dela.

## Dec-K0: os dados de livro saíram do repositório público

Resposta do usuário: **a)**, pelo caminho de 07/11.

- **O que era:** o commit `48fa5c25` (14/12, "Adiciona dados de treino e metadados do modelo") tinha 51.435 arquivos de livro:
  - `training_data_linhas/`: 1.306, com o texto das linhas em `rec_gt.txt`;
  - `training_data_linhas_sintetico/`: 335;
  - `training_data_diagrama/`: 2.271;
  - `training_data_diagrama_corpus/`: 42.447;
  - `training_data_ocupacao/`: 5.076.

  O único outro arquivo do commit, `models/model_meta.json`, ficou.
- **Backup:** o espelho do GitHub, com os 69 ramos e as refs dos PRs #1 a #57, está em `C:\Python-Chess2\backup-AbbyChessCraft-2026-12-16.git`. Todas as refs locais estão em `C:\Python-Chess2\backup-AbbyChessCraft-local-2026-12-16.bundle` (verificado).
- **Os dados:** foram extraídos do commit para `%LOCALAPPDATA%\AbbyChessCraft\comite\training_data\`, com as cinco pastas e os 51.435 arquivos (contados). As cópias das worktrees foram apagadas depois de conferida a contagem.
- **A reescrita:** `git filter-repo --invert-paths` nas cinco pastas, numa cópia do espelho, `C:\Python-Chess2\filtrar-2026-12-16.git`.
  - Nenhum commit da história nova toca `training_data_*`.
  - Mudaram 210 dos 1.055 commits: os 41 que descendem do `48fa5c25` e os merges do GitHub com seus descendentes. O `git fast-export` tira a assinatura dos merges, e o hash muda mesmo sem mudança de código.
  - O mapa velho→novo está em `backup-AbbyChessCraft-2026-12-16.git\commit-map-antigo-para-novo.txt`.
- **O GitHub:**
  - o repositório de antes virou `DarcioAlberico/AbbyChessCraft-arquivo-2`, privado. Ele guarda os PRs #1 a #57, cujas refs ainda trazem os dados;
  - um `DarcioAlberico/AbbyChessCraft` novo e público recebeu os 69 ramos reescritos;
  - os PRs abertos foram reabertos: #55 → #1 (CLI fase 6), #56 → #2 (fase 7, sobre o #1), #57 → #3 (figura no Documento).
- **Os ramos locais:** os 35 ramos que apontavam para commits reescritos foram levados ao histórico novo pelo mapa (`git update-ref`). Nenhum ramo só local estava sobre commit reescrito. As worktrees de `cli-ia-fase-7` e de `figura-no-documento` tiveram o índice refeito. As worktrees em HEAD destacado ficaram no histórico antigo.
- **O que impede de novo:** o `pre-push` estendido (CA-KD5.3, abaixo) e o `.gitignore` com `training_data_*/`.

## O que foi feito

- **`pre-push` estendido (CA-KD5.3).**
  - O gancho recusa só os arquivos que o remoto ainda não tem:
    - `training_data*/`;
    - `*.png`, `*.npy` e `*.npz`;
    - `votos_*` e `correcoes.jsonl`;
    - em `models/comite/`, o que não for `.onnx` ou `.json`;
    - `tests/verdade/` e `tests/dados/fatia/`, que já eram recusados.
  - Ele lista o que achou. Para separar arquivo de pasta, o gancho usa `git cat-file --batch-check`.
  - Testes em `tests/test_gancho_pre_push.py`: oito caminhos recusados; modelo, cartão e medida passam; o que o remoto já tem não trava. Há também um **push de fumaça**: um `git push` de verdade, com o gancho instalado, para um remoto nu. O recorte não sai, e o remoto fica como estava.
  - **Depois do merge, reinstale:** `.venv\Scripts\python.exe ferramentas\instalar_ganchos.py`. O `.git/hooks` é dividido pelas worktrees.
- **`.gitignore`:** recebeu `training_data_*/` e `.venv-treino/`.
- **`ferramentas/comite/conferir_gpu.py` (CA-KT1.1).**
  - O script exige os kernels `sm_120` na lista do torch, roda um `conv2d` de verdade e um treino curto em precisão mista. Ele diz a GPU, a VRAM livre e o disco livre de `%LOCALAPPDATA%`. Sem GPU que sirva, recusa com o motivo; `--cpu` só confere.
  - Nesta máquina o torch do app é CPU. O script recusa (código 1) e diz o que instalar; com `--cpu` roda 28 passos em 2 s.
- **CA-KT1.2:** `tests/test_comite_ambiente.py` confere que nada do pacote `abbychess` olha o `.venv-treino` nem as ferramentas do comitê. A suíte rápida roda aqui, onde o `.venv-treino` não existe.

## O que ficou aberto, e por quê

**A máquina desta sessão não é a da spec.** A spec (§2) e a revisão R4 descrevem uma RTX 5060 de 8 GB com Windows 11. Aqui o `nvidia-smi` diz **GeForce GTX 750, 4096 MiB, driver 572.83**, e o sistema é o Windows 10 19045. O `docs/medidas/maquina.json` já cadastra esta máquina, sem GPU. Os itens da GPU ficam para a máquina da RTX 5060:

- **Criar o `.venv-treino`** (`torch==2.14.0` cu128 ou cu130, `--no-cache-dir`, ~5 GB) e prendê-lo em `requirements-treino.lock`. Nesta GTX 750 (`sm_50`), as linhas cu128 e cu130 não têm kernels para a placa: o treino seria na CPU.
- **Rodar `conferir_gpu.py` até passar:** é o "pronto quando" do KC0.
- **Recadastrar a máquina** em `docs/medidas/maquina.json` e refazer a linha de base de `tests/desempenho`. Isso fica para a máquina onde o treino vai rodar, ou para quando você decidir qual é a máquina das metas.
- **A GTX 750 do `gemma.py:18`:** nesta máquina ela é verdadeira. A correção só vale se a máquina de uso passar a ser a da RTX.

Outros itens abertos:

- **Processos órfãos:** aqui não há. Os `python.exe` são do VS Code, da GUI aberta e do worker dela. Os 54 da spec são da outra máquina.
- **Gabaritos:** `%LOCALAPPDATA%\AbbyChessCraft\verdade\` existe aqui, com `xv/`, `darcy/` e `yusupov/`; o `corpus_v2/` não está. A catraca não rodou nesta sessão (uma carga pesada por vez). Isso só é exigido antes do KC1.

## Tempo real

- **Sessão:** cerca de 30 min de agente para o KC0, de 18:20 às 18:50, contando a Dec-K0 e a reescrita.
- **Tempo do usuário:** duas decisões.
- **Estimativa do roadmap:** 1 sessão.

## A parte da RTX 5060 (2026-12-17, máquina de casa)

Máquina `DarcioAlberico`: Ryzen 5 8400F (Zen 4, AVX-512 com VNNI), 31,6 GB, **RTX 5060 de 8 GB** (driver 610.88), Windows 11 Pro 10.0.26300. Ramo `comite-kc0-casa`, sobre a `main` nova (`6ea9732`). Os quatro commits de código vêm da sessão de 16/12 nesta máquina, que trabalhava no histórico antigo (guardado no ramo local `casa-ocr-comite-kc0`); a parte dela que registrava a **Dec-K0 = c** ficou de fora, porque a resposta aplicada é a **a**.

- **Recadastro:** `docs/medidas/maquina.json` passa a esta máquina, com `gpu` e `vram_gb`; a anterior (DESKTOP-E025G20) fica citada na nota. `gemma.py` deixa de citar a GTX 750. Teste: `tests/test_cadastro_da_maquina.py` (o cadastro traz a placa e a memória dela; o código só cita a placa cadastrada). **Consequência:** as metas de tempo de `tests/desempenho` passam a reprovar aqui, e na máquina do trabalho só reportam.
- **`.venv-treino`** em `C:\Python-Chess2\AbbyChessCraft-treino\.venv-treino`, fora da pasta do repositório: `torch 2.14.0+cu130` (a cu128 só chega à 2.11), `onnx 1.23.2`, `onnxruntime 1.32.0`, `numpy 2.2.6` (o do app). Preso em `requirements-treino.lock`, com o modo de instalar no cabeçalho. Teste: `tests/test_comite_venv_treino.py` (torch da mesma versão do app, na linha cu128/cu130; o mesmo `numpy`; `onnx` e `onnxruntime` presos; `.venv-treino/` ignorado).
- **`conferir_gpu.py` passa** (o "pronto quando" do KC0), com o script da `main`: `sm_120` na lista, treino em precisão mista de 1.524 passos em 10 s, 6,74 de 7,96 GB de VRAM livres, 25,0 GB livres em `%LOCALAPPDATA%`.
- **Os dados de fora do git chegaram** pelo pacote de 16/12 (gabaritos, a T0 da KC2, a fatia, os 51 mil recortes, os PDFs e as fontes). O inventário (1,1 GB) não veio: refaz-se com `ferramentas/comite/inventario.py`.

**Disco:** 25 GB livres no C:. O empacotamento pede ~3,5 GB por manifesto (KD-5) e o inventário 1,1 GB: cabe, mas a folga é pouca para várias versões; o `rodada.py` precisa apagar as arquivadas.

**A linha de base de `tests/desempenho`, com a máquina recadastrada** (`docs/medidas/2026-12-17-linha-de-base-falhou.json`, commit `a6f6d13`, árvore limpa, 16 min 44 s): nenhuma meta ausente (os PDFs e a fatia chegaram), **24 passam e 2 reprovam**:

| Meta | p95 aqui | Corte (alvo × 1,2) | Na máquina antiga |
|---|---|---|---|
| `abrir_ao_painel_de_paginas` (CA-8.3) | **416 ms** | 360 ms | 39 a 57 ms em outubro e novembro (`2026-11-05-medida.json`: 39,3 ms) |
| `releitura_com_o_lote` | 255 ms | 180 ms | de 64 a 268 ms entre outubro e dezembro: a meta oscila também lá |

A segunda é ruído conhecido. **A primeira parece regressão:** quase 10 vezes o que media em novembro, numa máquina mais rápida. Não foi investigada nesta sessão (fica fora do comitê). As outras medidas ficam dentro da meta, com folga: índice da busca em 962 ms (alvo 2 s), troca de página no cache em 70 ms (150), Enter que ensina em 89 ms (100), releitura de um glifo em 89 ms (150), pintura dos boxes em 12 ms (33).

Durante a medida rodavam o Ollama e o LM Studio sem modelo carregado e 31 processos do Claude parados; nenhuma outra carga pesada.
