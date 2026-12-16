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
