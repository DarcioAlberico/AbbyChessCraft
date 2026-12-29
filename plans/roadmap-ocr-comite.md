# Roadmap: OCR por comitê

Plano de execução da `docs/SPEC-ocr-comite.md` (0.2). Base: `6a5ca72c` (`main`, 2026-12-16). Tudo local: nenhum treino, recorte ou modelo sai da máquina. As cinco revisões da versão 0.1 estão em `docs/revisoes/comite-revisoes-0.1.md`.

**Como marcar.** Cada caixa `- [ ]` é um passo a fazer ou a decidir, marcado `- [x]` ao fechar. O `.md` é a fonte: marque aqui e gere o `.html` com `python plans/gerar_roadmap_html.py plans/roadmap-ocr-comite.md`. No `.html`, clicar numa caixa guarda a marca só naquele navegador, até o `.md` ser atualizado; o botão "Só o que falta" esconde o feito. As caixas dos CA ficam na spec e são marcadas quando a prova está na `main`.

## Estado em 2026-12-16

**KC8 começada em 18/12 (ramo `comite-kc8`, registro `comite-kc8.md`):** CRNN de linha treinada e exportada, e medida contra o Tesseract na validação interna. A verdade das 1.301 linhas mistura livros da Seleção e do teste e tem erros de digitação que a rede aprende. **KC4 em andamento (17/12, ramo `comite-kc4`, registro `comite-kc4.md`):** Dec-K6 aplicada (237 classes), validação cruzada feita, 935 suspeitos e a grade pronta; falta a sua conferência de 500 recortes (Dec-K8, ~1,5 h; 112 feitos). **KC5 começada no mesmo ramo (registro `comite-kc5.md`):** os seis candidatos e a variante do V1 construídos e treinados antes da quarentena, todos com paridade ONNX, dentro de 10 MMACs e de 0,6 s por página, e a no máximo 1 ponto do V1 na validação interna; os definitivos esperam a quarentena. **KC3 feita em 2026-12-17, adiantada** (ramo `comite-kc3`, registro `comite-kc3.md`): empacotamento, treinador, trava, cartão e exportação, e a fumaça do V1 na RTX 5060 (15 s por época, paridade ONNX). Adiantada porque a KC2 espera o seu tempo e nada nela abre o teste. **KC0 fechada em 2026-12-17 na máquina da RTX 5060** (ramo `comite-kc0-casa`): recadastro, `.venv-treino` e `conferir_gpu.py` passando. **KC2 começada no trabalho** (`comite-kc2`): partição sorteada e as 40 páginas do teste lidas em T0; falta a conferência das páginas (Dec-K5). **KC1 feita e KC0 em parte (2026-12-16), nos ramos `comite-kc1` e `comite-kc0`; registros em `docs/revisoes/comite-kc0.md` e `comite-kc1.md`.** A KC1 achou que **441 mil dos 649 mil recortes são cópias exatas** (sobram ~207,5 mil únicos), que nenhum nome traz o livro e que o pHash ≤ 2 não serve para quase duplicata de glifo; com a confirmação nos pixels sobram **166,6 mil recortes**. A FCA entrou na régua e mostrou que a prosa do Aagaard erra igual sem a ordem. A Dec-K0 está aplicada: os 51.435 arquivos de livro saíram do git e do histórico, o repositório de antes é `AbbyChessCraft-arquivo-2` (privado) e o público é novo, com os hashes trocados (mapa no backup de 16/12); os hashes `48fa5c25` e `6a5ca72c` citados aqui são da história antiga. Falta o que pede a máquina da RTX 5060 (o `.venv-treino`, o `conferir_gpu.py` passando, o recadastro): a sessão rodou numa GTX 750. Spec 0.2 e roadmap 0.2, depois de cinco revisões. As conversas com o Google AI Mode foram lidas (spec §0.1): a mais importante é a última, em que o usuário diz que os glifos estão bons e que o problema é o texto normal. Por isso os leitores de linha estão no caminho principal (KC8), não no fim.

**A Dec-K0 foi respondida (a) e aplicada em 2026-12-16.** O commit `48fa5c25` tinha posto no repositório público texto de livro (`training_data_linhas/`) e recortes de diagrama, contra a Dec-1; os dados moram agora em `%LOCALAPPDATA%\AbbyChessCraft\comite\training_data\`.

**O que a leitura do código e do disco mostrou** (spec §2): 646.984 recortes, 42 % com página no nome e o resto sem livro; ~608 mil gravados já esticados em 32×32; parte rotulada pelo próprio modelo antigo; 118 classes com menos de 20; uma CNN só, numa cascata sem voto; nenhum ONNX; a régua R-1 e a F-1 só no papel; a pasta de gabaritos ausente; RTX 5060 de 8 GB, mas o venv do app é só CPU; 38 GB livres no disco; 54 processos órfãos de testes.

## 1. Marcos, do ponto de vista de quem revisa

| Marco | O que você passa a ter | Fases | Sessões | Seu tempo | Estado |
|---|---|---|---|---|---|
| **M1. Sei quanto o modelo de hoje vale** | A régua de token funcionando; o inventário dos 647 mil recortes (livro, duplicatas, esticados, rótulos do modelo); um número honesto da CNN atual em páginas que ela nunca viu | KC0, KC1, KC2 | 5 a 7 | Dec-K0; restaurar o backup dos gabaritos; **Dec-K5: 12 a 25 h** de conferência de páginas | KC0 e KC1 feitas; KC2 esperando a conferência das páginas |
| **M2. Cinco leitores de glifo treinados aqui** | Cinco modelos ONNX diferentes, com cartão e número cada um, e a prova de que erram em lugares diferentes | KC3, KC4, KC5, KC6 | 7 a 11, mais 1 a 2 noites de GPU | Dec-K4, Dec-K6, Dec-K8: ~1,5 h; ponto de parada G1 | KC3 feita (adiantada, antes do G0); KC4 esperando a grade; KC5 com os treinos prévios |
| **M3. O comitê e o leitor de linha acham os erros que a fila de hoje deixa passar** | O voto, o escore e os leitores de linha, medidos fora do app: quanto erro silencioso some com o mesmo número de marcas, em Prosa e em Lance | KC7, KC8, KC9 | 6 a 8, mais 1 noite de GPU | Dec-K1, Dec-K2, Dec-K3; ponto de parada G2 | Não começado |
| **M4. Os votos na tela** | As marcas do comitê na janela, em verde, amarelo e vermelho; o modo **Comitê**; os votos na Linha; Ctrl+1 a 5 | KC10, KC11 | 5 a 6 | 200 glifos em uso real; 10 min de teclado | Não começado |
| **M5. Opcional, um por vez, se você pedir** | Aceitar em lote pelo padrão da discordância; retreino com as suas correções; o votante com proporção | KC12, KC13 | 3 a 5 | Dec-K3 c | Não começado |

**Sessão:** 1 a 2 h de agente, cerca de 4 CA, 300 a 800 linhas. **M1 a M4: 23 a 32 sessões e 2 a 3 noites de GPU.** **A estimativa não está calibrada:** medir as duas primeiras sessões (KC0, KC1) e refazer a conta antes de prometer calendário; um marco que passar 50 % da estimativa volta ao usuário. **O que manda no calendário é o seu tempo na Dec-K5** (as páginas do teste), não o do agente.

**Regra.** Depois de cada marco, o programa está numa versão que você usa num livro real. **M1 a M3 não mudam nada na janela:** são ferramentas e medidas. M4 só marca e sugere; **nenhum caractere é trocado pelo comitê** até a Dec-K3.

**Ordem:** KC0 → KC1 → KC2 (G0) → KC3 → KC4 → KC5 → KC6 (G1) → KC7 → KC8 → KC9 (G2) → KC10 (G3) → KC11 (G4). Depois, só se pedidos: KC12 (G6), KC13 (G5).

**Por que essa ordem.**

- **A régua antes do modelo.** Sem a R-1 não existe "erro silencioso"; sem livro de origem, qualquer acerto mede memória. KC1 e KC2 vêm antes de treinar o segundo modelo, e o primeiro número é o da CNN de hoje.
- **A infraestrutura uma vez só.** Um treinador, um cartão e uma exportação para todos (KC3): cinco scripts diferentes seriam cinco fontes de diferença que não é diversidade.
- **Rótulos antes dos votantes.** Rótulo do modelo antigo ensinado aos cinco é o erro que o comitê nunca vê. KC4 vem antes de KC5.
- **O voto se mede fora do app.** O agregador é função pura e roda sobre votos gravados (KC7); só entra no app o que passou em G2.
- **A linha antes do app.** O problema que você descreveu é a prosa; o leitor de linha entra em G2 (KC8), para o portão medir o que importa.

**Pontos de parada.** G0, G1 e G2 voltam ao usuário com os números. **Sem resposta:** passou, segue pelo padrão das decisões; **reprovou ou "não decidido", para e espera.** A saída padrão de "não decidido" é aumentar o teste, nunca reajustar olhando-o.

## 2. Contrato de cada fase

- **Parte da `main`,** num ramo próprio (`comite-kcN`), e volta por PR com a suíte rápida verde (o `pre-push`).
- **Mede antes.** Toda fase que muda um número grava o antes e o depois no mesmo JSON em `docs/medidas/`.
- **Nada de livro no git.** Recortes, pacotes, banco, gabaritos e pools ficam em `%LOCALAPPDATA%\AbbyChessCraft\`; o `pre-push` estendido recusa (CA-KD5.3). Os ONNX e os cartões vão para `models/comite/<versao>/`.
- **Uma carga pesada por vez,** pela trava `carga.lock` (spec KT-2), a partir do KC3; antes dela, à mão.
- **Registro.** Cada fase fecha com `docs/revisoes/comite-kcN.md` (o que foi feito, os números, o que ficou aberto) e atualiza a seção "Estado" e a coluna "Estado" dos marcos.
- **Pronto quando** inclui o que depende de tela ou de uso real: captura e registro de eventos entram no passo, não depois.

## 3. As fases

### KC0. Preparação (1 sessão)

Contexto: spec §2, Dec-K0, KT-1.

- [x] **Dec-K0 respondida** (o texto de livro no repositório público). Resposta a), aplicada em 2026-12-16 (registro `comite-kc0.md`). Aplicar a resposta, ou o padrão: estender o `pre-push` a `training_data*/` e aos arquivos do comitê (CA-KD5.3), com teste de push de fumaça.
- [x] **Encerrar os processos órfãos** dos testes (54 `python.exe` em 2026-12-16, 4 a 100 % de CPU), com o ok do usuário, e registrar de onde vieram (`test_ca_e1_o_pacote_construido`, o mutante). Encerrados em 16/12 com o sim do usuário (52 na máquina de casa; a origem está em `comite-kc0.md`); em 17/12, nenhum.
- [x] **Recadastrar a máquina** em `docs/medidas/maquina.json` (nome, Windows 11, RTX 5060) e refazer a linha de base de `tests/desempenho`; sem isso, nenhuma meta de tempo reprova (`tests/desempenho/conftest.py:95`). Corrigir a GTX 750 do `gemma.py:18`. Feito em 17/12 (`comite-kc0-casa`); a linha de base de `tests/desempenho` está no registro.
- [x] **Criar o `.venv-treino`** (`torch==2.14.0` cu128 ou cu130, `--no-cache-dir`), pôr `.venv-treino/` no `.gitignore` e prender em `requirements-treino.lock`. O `.gitignore` já tem a linha; Feito: `C:\Python-Chess2\AbbyChessCraft-treino\.venv-treino` (cu130), preso em `requirements-treino.lock`.
- [x] **`ferramentas/comite/conferir_gpu.py`** (CA-KT1.1) e a suíte rápida sem o `.venv-treino` (CA-KT1.2). Passa na RTX 5060 em 17/12: 1.524 passos em 10 s, 6,7 GB de VRAM livres.
- [ ] **Restaurar `%LOCALAPPDATA%\AbbyChessCraft\verdade\`** do backup (`xv/`, `corpus_v2/`) e rodar `ferramentas/catraca.py` uma vez. Exigido só antes do KC1; não trava o resto do KC0.

Pronto quando: `conferir_gpu.py` passa; a Dec-K0 está aplicada; registro `comite-kc0.md` com o tempo real da sessão.

### KC1. A régua e o inventário (2 a 3 sessões)

Contexto: spec KM-0, KD-1.

- [x] **`ferramentas/medir_motores.py`** (a R-1 da página perfeita, item 2 do PP2) e CA-KM0.1. Os 395 de 05/11 reproduzidos pela regra de então; 422 por `classificar_token`, com a diferença explicada. A FCA (§1) é o padrão desde o ramo `comite-kc1-fca`; o sequencial fica para comparar.
- [x] **`ferramentas/comite/inventario.py`**: leitura única dos PNG em 4 processos, cache de pixels, manifesto com `esticado`, `origem_do_rotulo`, livro, rodada ou grupo.
- [x] **Procedência** pelas quatro fontes de KD-1 (nome `pNNNN_c`, rodadas de coleta por `mtime`, `proveniencia_recusada.json`, grupo por estilo) e a **pureza do agrupamento** contra o que tem procedência.
- [x] **Duplicatas** por índice multi-bloco dentro da classe. As exatas são 441 mil; a quase passou a ser pHash ≤ 2 **confirmado nos pixels** (diferença média até 2): sobram 166,6 mil recortes, com `copia_de` e `duplicata_de` no manifesto.
- [x] **Relatório** (CA-KD1.2) em `docs/medidas/AAAA-MM-DD-comite-inventario.json`; **CA-KD1.1** e **CA-KD1.3** em teste.

Pronto quando: a régua reproduz os números da página perfeita, e o relatório do inventário está no registro. **Medir aqui o tempo de KC0 e KC1 e refazer a estimativa dos marcos.**

### KC2. Seleção, teste congelado e linha de base (2 a 3 sessões, mais o seu tempo) — portão G0, ponto de parada

Contexto: spec KD-2, KD-6, KM-1, KM-4, princípio 8.

- [ ] **Dec-K5 respondida** (o seu tempo para as páginas). Com o padrão b, o plano para aqui no fim, com o inventário e uma linha de base "provisória".
- [x] **Escolher os livros** da Seleção e do teste (cobertura: figurinas, algébrica com letras, um scan ruim) e **sortear as páginas** dentro de cada livro, estratificadas pela contagem de lances. Lista e semente em `particao.json` **antes** de qualquer treino. Feito em 16/12 (`docs/medidas/comite-particao.json`): teste no Razuvaev e no Yusupov Complete sem o CE1, Attacking Manual como livro visto, 20 páginas por livro.
- [x] **Ler as páginas uma vez em T0** e guardar o instantâneo. Feito em 16/12; os instantâneos em `verdade\comite\t0` e as cópias para conferir em `verdade\comite\conferencia`.
- [ ] **Verdade por linha** numa cópia do projeto, com realce e marcas desligados; dupla leitura contra uma leitura independente; o tempo das 2 primeiras páginas medido e a conta da Dec-K5 refeita (se passarem de 1 h cada, parar e propor menos).
- [ ] **Piloto na Seleção:** `e` e a precisão de `B0` por classe (viabilidade, spec §1), e `ferramentas/comite/amostra.py` simulando G2 (CA-KD6.1). Faltou poder: mais páginas, antes de abrir o teste.
- [ ] **`ferramentas/comite/particao.py`:** as quatro partes, grupos inteiros numa parte, recortes que batem com Seleção e teste fora do treino (CA-KD2.1 a 2.4); CA-KD2.3 com os controles positivo e negativo.
- [ ] **`ferramentas/comite/portao.py`** e o lacre dos votos do teste (CA-KD2.5).
- [ ] **Linha de base** (CA-KM4.1): o modelo de hoje na Seleção, por classe e por livro; no teste, só os totais.
- [ ] **Pré-registro** `docs/medidas/comite-preregistro.json` versionado (princípio 8).
- [ ] **CA-KD6.2** e **CA-KD6.3.**
- [ ] **Ponto de parada G0:** os números em palavras para o usuário.

Pronto quando: G0 passa (spec KM-5). Reprovou ou "não decidido": para e volta ao usuário.

### KC3. A infraestrutura de treino (2 a 3 sessões)

Contexto: spec KT-1 a KT-4, KD-4, KD-5.

- [x] **`empacotar.py`**: receitas `r32e`, `r32b` (e `r32p`/`r40p` só para os não esticados), fora do git, quarentena aplicada só ao treino (CA-KD5.2 a 5.4). Feito (17/12): `r32e` e `r32b`; os recortes únicos divididos por grupo de estilo em `partes.py`; `r32p`/`r40p` ficam para o KV-4.
- [x] **`abbychess/comite/entrada.py`** com as receitas em `numpy` + `cv2`, sem torch, e a paridade com o empacotamento e com o core.
- [x] **`treinar.py`** com os dados na VRAM, aumento no GPU, teto e piso por classe, precisão mista, retomada, parada pela validação interna (CA-KT2.1, 2.2, CA-KD4.2, CA-KD5.1). CA-KT2.1 e 2.2 provadas na GPU; 15 s por época; a CA-KD4.2 (o teto contra tudo) espera a medida comparada.
- [x] **Trava de carga e vigia** (CA-KT2.3), também usada pela suíte, pelo `portao.py`, pelo `medir.py`, pela `catraca.py` e pelo lote. O treino toma a trava; as outras cargas são vistas pela linha de comando e ainda não a tomam.
- [x] **Cartão do modelo** e o carregador que o confere (CA-KT3.1).
- [x] **`exportar.py`** com `dynamo=True`, opset 18, e a paridade (CA-KT4.1).
- [x] **Fumaça:** o V1 em 2 épocas, até o ONNX e o cartão; medir o tempo por época e refazer a conta das noites de GPU. 15 s por época; paridade com 3,8e-5; a KC4 e a KC5 cabem em horas de GPU, não noites (`comite-kc3.md`).

Pronto quando: um ONNX de fumaça passa pelo carregador e pela paridade; o tempo por época está no registro.

### KC4. Rótulos errados, primeira passada (1 a 2 sessões, 1 noite de GPU)

Contexto: spec KD-3. Dec-K6 e Dec-K8.

- [x] **Validação cruzada em 5 dobras por grupo:** cinco treinos completos do V1 (receita do core, `treinar.py`), gravando as probabilidades fora da dobra. Partir de `scripts/erros_confiantes.py`. Feito (17/12, `dobras.py`): acerto fora da dobra de 98,6 %, ~20 min de GPU; 935 suspeitos (`comite-kc4.md`).
- [x] **`suspeitos.jsonl`**, a amostra de 200 sem suspeita, e a grade (`ferramentas/comite/grade.py`, Qt). Feito (17/12): `suspeitos.py` pela aprendizagem confiante; a amostra sai às cegas, 300 + 200 misturados; `quarentena.py` mede, aplica o derruba e grava a quarentena.
- [ ] **Você confere** 300 suspeitos e 200 sem suspeita (Dec-K8 a, ~1,5 h).
- [ ] **Aplicar o derruba** (spec KD-3) e registrar a fração confirmada por origem do rótulo (CA-KD3.1).
- [x] **Dec-K6** aplicada no empacotamento. Padrão a (17/12): 86 ligaduras com menos de 20 recortes saem do pacote, 323 classes viram 237.
- [ ] **CA-KD3.2** e **CA-KD3.3.** A CA-KD3.3 feita (`dobras.conferir_entrada`, 0 recortes proibidos); a CA-KD3.2 espera a Seleção.

Pronto quando: `quarentena.jsonl` versionado (só ids e decisões) e o empacotamento refeito com ele.

### KC5. Os votantes de glifo (3 a 5 sessões, 1 noite de GPU)

Contexto: spec KV-1 a KV-3, KD-4, KD-7. **Dec-K4** antes (padrão a: tudo do zero).

- [ ] **V1**, a `SimpleCNN` com a receita do core na partição nova; comparar com a linha de base **na Seleção**: a diferença mede o vazamento do número antigo. E a variante do V1 com rotação de ±3°.
- [ ] **V2** (ResNet pequena), **V3** (MobileNetV3-Small binarizado), **V4** (ViT d=64 ou ConvNeXt-Atto ÷ 2), **V5** (imersão ArcFace + protótipos), **V6** (HOG + linear): cada um dentro de 10 MMACs e 0,6 s por 2.500 glifos (CA-KV1.2). Construídos e treinados antes da quarentena (17/12, `comite-kc5.md`): todos dentro do custo e a no máximo 1 ponto do V1 na validação interna; o V4 ficou com d = 48 pelo tempo. Falta Lance na Seleção.
- [ ] **Bagging estratificado** e aumento declarado por votante (CA-KV1.3). Feitos no `treinar.py` (o saco por grupo de estilo; `protegidos` para a pontuação); falta medir a revocação do grupo protegido com e sem aumento.
- [ ] **Banco de protótipos do V5** fora do git, só imersões, e os três conjuntos fora da distribuição (CA-KV2.2). Feito sobre o V5 prévio (17/12, `banco.py` e `abbychess/comite/prototipos.py`): 9.890 protótipos, k-NN com 99,05 %, abstenção de 84 % a 100 % nos conjuntos fora da distribuição, 0,16 s por página. Faltam os pedaços de tabela, o V5 sem as classes retidas e o limiar da Seleção.
- [ ] **Prior e temperatura na Seleção** (CA-KV2.1).
- [ ] **CA-KV1.1, CA-KD4.1, CA-KD4.3.**
- [ ] **KD-7 (sintético)** como variante de um votante só, com o derruba (CA-KD7.1).
- [ ] **Segunda passada de KD-3**, com os seis, fora da dobra; o que ela achar vai à grade e à quarentena da rodada seguinte.
- [ ] **Votos gravados** dos seis na Seleção (`votos_<versao>.npz`, fora do git). **No teste, nada:** só os cinco escolhidos votam lá, e só no G2.

Pronto quando: seis cartões, seis ONNX, os votos da Seleção gravados.

### KC6. Diversidade e escolha dos cinco (1 sessão) — portão G1, ponto de parada

Contexto: spec KM-3.

- [ ] **`diversidade.py`**: falha dupla, kappa, oráculo e ablação, na Seleção, pela regra provisória (CA-KM3.1).
- [ ] **Escolher os cinco** pela ablação; o sexto fica arquivado com o motivo.
- [ ] **CA-KM3.2.** Se o melhor conjunto não baixar 25 %, o plano para aqui e volta com três saídas: mais diversidade, menos votantes, ou só o V1 retreinado e os leitores de linha (KC8 segue de todo jeito).
- [ ] **Ponto de parada G1:** em palavras, quanto cada um acerta, onde erram juntos, quanto o comitê ganharia.

Pronto quando: G1 passa, com a resposta ou o padrão no registro.

### KC7. O voto e o escore, fora do app (2 a 3 sessões)

Contexto: spec KG-1 a KG-5, KF-1, KM-1. Tudo sobre os votos gravados da Seleção.

- [ ] **`abbychess/comite/agregador.py`**: `decidir`, a tabela de cores e os casos (CA-KG1.1 a 1.3).
- [ ] **A média de probabilidades** como linha de base do voto (CA-KG1.4).
- [ ] **Grupos confundíveis** das matrizes da Seleção, com `τ_u` por grupo (CA-KG2.1).
- [ ] **Desempate por legalidade** com `python-chess` (CA-KG3.1, 3.2) e a fração com posição conhecida (CA-KG3.3).
- [ ] **`ajustar.py`**: limiares por subconjunto de votantes, aninhado, deixando um livro de fora (CA-KG5.1).
- [ ] **Escore da F-1** com e sem as variáveis do comitê (`B1`), `escore.json` (CA-KF1.1, 1.2).
- [ ] **As curvas das três opções da Dec-K2** na Seleção, para o G2.

Pronto quando: o agregador passa nos casos, e as curvas estão no registro.

### KC8. Os leitores de linha (3 a 4 sessões, 1 noite de GPU)

Contexto: spec KL-1 a KL-3, KG-3 (passo 1). É a resposta ao que você disse: o problema é o texto normal.

- [x] **Treinar a CRNN do core** (`core/linha_trainer.py`) no `.venv-treino`, com as 1.301 linhas (do lugar decidido na Dec-K0) e o sintético feito **só de glifos do treino**. *Prévia em 18/12 (`comite-kc8.md`).* Das 1.301 linhas, só 994 são de um livro permitido; as demais são da Seleção, do teste ou de livro desconhecido. A rede do core sem BatchNorm não aprende; com BatchNorm, o CER de validação interna é 0,6 % (0,2 % contra a verdade corrigida). O sintético desenha com fontes, e a prosa vem de PDFs que não são do teste nem da Seleção; em 19/12, 70 % das linhas passaram a levar figurinas e sinais recortados do treino (9 estilos; as letras continuam nas fontes). Com estilo guardado, a nova erra 1 figurina em 1.882, e a anterior, 18; o CER do resto da linha cai de 0,17 % para 0,08 %, em prova sintética. **A verdade das linhas tem erros** (24 das 166 de validação), e a rede os aprende.
- [x] **Marcador no lugar do glifo de xadrez** antes da linha ir ao leitor. *Em 18/12 (`abbychess/comite/marcador.py`): o glifo vira `\ue000` no texto e dois blocos na diagonal na imagem. As caixas vêm do desenho no sintético e do alinhamento do CTC nas 194 linhas reais com figurina (640 glifos). A CRNN leve foi retreinada com o marcador em 70 % dos glifos. Neste livro não ajuda: a anterior já lia o resto dessas linhas sem erro, e a nova erra o espaço em 4 de 22 (CER de validação 0,70 % contra 0,59 %, um treino de cada lado). Quem mede o ganho é a Seleção. No app, liga-se ao voto verde na KC9.*
- [x] **Exportar** em ONNX com largura dinâmica (ou convoluções 1D, se o LSTM não exportar ou passar de 5 ms por linha); feixe em `numpy`. *Paridade nas 166 linhas. A variante leve (convoluções 24-48-96, BiLSTM 2×128) lê uma linha em 5,3 ms com 1 thread e em 3,6 ms com 4. O feixe soma os caminhos (`abbychess/comite/ctc.py`); o do core usa `max`.*
- [ ] **Tesseract como L2,** localizado como a L-2 manda (CA-KL2.1). *Medido fora do app (`medir_linhas.py`): na validação interna, com a verdade corrigida, erra 3,0 % dos tokens de Prosa, contra 0,8 % da CRNN leve. Em 18/12, `abbychess/comite/tesseract.py` passou a localizá-lo pela L-2, a ler a linha com as alternativas por caractere (`lstm_choice_mode=2`) e a pontuar as combinações. Na disputa simulada, acerta 1.002 de 1.006 tokens (a CRNN, 1.006), a 139 ms por linha. Sem o motor, avisa uma vez, e `ler` devolve None (a CA-KL2.1, nos testes). Falta ligar ao comitê do app (KC9).*
- [ ] **Pontuar as combinações** do comitê nos dois leitores (KG-3, passo 1) e a variável do leitor de linha no escore. *A CRNN já pontua (`abbychess/comite/combinacoes.py`, 18/12): `log P(linha | combinação)` pelo CTC inteiro, e as 64 combinações de um token com 6 glifos disputados levam 0,9 ms na mediana e 1,75 ms no p95 (CA-KG3.2). Na disputa simulada da validação interna, o leitor acerta os 1.006 tokens, e o glifo sozinho acerta 310. O Tesseract também pontua (veja o item do L2). Falta a variável no escore.*
- [ ] **CA-KL1.1, CA-KL1.2, CA-KL1.3** (o derruba, na Prosa).
- [ ] **Dec-K7** (ajuste fino do Tesseract) com a CA-KL1.3 na mão.

Pronto quando: os leitores de linha estão no voto da Seleção, ou registrados como derrubados.

### KC9. A prova (1 sessão) — portão G2, ponto de parada

Contexto: spec KM-2, KM-5, princípio 8.

- [ ] **Conferir o pré-registro** contra o que vai ser medido (os `sha256` dos ONNX, do agregador e do escore).
- [ ] **Os cinco escolhidos votam no teste** (lacrado), e `portao.py` mede G2 uma vez: `C` contra `B0` e contra `B1`, por classe e por livro, com os intervalos pré-registrados.
- [ ] **CA-KD6.3** (o gabarito não limita) e o uso registrado em `uso-da-avaliacao.json`.
- [ ] **Ponto de parada G2:** os números em palavras, as curvas das três opções da Dec-K2, e as perguntas Dec-K1, Dec-K2 e Dec-K3.

Pronto quando: G2 passa e as decisões estão respondidas, ou os padrões se aplicam. **Reprovou:** o registro diz por quanto, e o comitê fica como ferramenta de medida. **Não decidido:** para; a saída padrão é aumentar o teste.

### KC10. O comitê no app (3 a 4 sessões) — portão G3

Contexto: spec KI-1 a KI-3, KG-4. Só com G2 passado e a Dec-K1 a.

- [ ] **`onnxruntime`** no `requirements.lock`, com as dependências que o import pede, e `tests/test_entrega.py` criando uma sessão de um ONNX mínimo no venv limpo.
- [ ] **`servidor_do_comite`** em processo próprio, `IDLE`, threads fixas, lote 256, sem arena; `versao.py`, `votantes.py`, `banco_do_livro.py`, `servidor.py` (CA-KV3.1, CA-KV3.2).
- [ ] **`votar_recortes`** em `PESADAS`, recortes por memória compartilhada; a interface recebe os votos e grava `comite/p<pid>.npz` (CA-KI2.1, 2.2).
- [ ] **No servidor de leitura:** `torch.set_num_threads(físicos − 1)` e `KMP_BLOCKTIME=0`, medidos antes e depois.
- [ ] **`evidencia.da_pagina`** com o argumento `comite`, e a chave de `EvidenciaNaPagina` com a geração do comitê; sem tocar em `contexto.pendentes` nem em `BoxEntry`.
- [ ] **O escore no app** (`escore.json`) e CA-KF1.3 (as mesmas marcas da medida offline).
- [ ] **CA-KI1.1 a 1.4, CA-KG4.1, CA-KG4.2.**
- [ ] **Tempo e memória** (CA-KI3.1 a 3.3) e `PICO_DO_MOTOR` com a chave `comite`. Fora do orçamento: largura menor, depois INT8 (CA-KT4.2).
- [ ] **Fatia com o comitê ligado e desligado:** `char`, `source` e `confidence` iguais; catraca sem violação.

Pronto quando: G3 passa.

### KC11. Os votos na tela (2 sessões) — portão G4

Contexto: spec KF-2.

- [ ] **Modo Comitê** em `ControladorDaFila.MODOS`.
- [ ] **Votos na Linha** com as cores, Ctrl+1 a 5, Ctrl+Shift+V, no `atalhos.yaml`, sem conflito.
- [ ] **Etiqueta** `sem comitê` / `comitê vN` / `comitê desfalcado`.
- [ ] **Capturas** a 1366 px (CA-KF2.2).
- [ ] **Uso real:** 200 glifos marcados num livro real, com o registro de eventos; `tempo_da_fatia.py --por-glifo --motivo comite` (CA-KF2.1).
- [ ] **Teclado à mão**, 10 min do usuário (CA-KF2.3).

Pronto quando: G4 passa. **Fim de M4.**

### KC12. Aceitar em lote pelo padrão (1 a 2 sessões, opcional) — portão G6

Contexto: spec KF-3, Dec-K3 c.

- [ ] **Dec-K3** respondida com c.
- [ ] **Gaveta por padrão de votos**, prévia, `Aplicar N`, `FONTE_COMITE` em todos os lugares da spec.
- [ ] **CA-KF3.1** e **CA-KF3.2.**

### KC13. Aprender com as correções (2 a 3 sessões, opcional) — portão G5

Contexto: spec KA-1, KA-2, KV-4.

- [ ] **`comite/correcoes.jsonl`** com o recorte original e a origem da decisão; `colher.py` (CA-KA1.1).
- [ ] **Auditoria de 1 % dos verdes** na grade.
- [ ] **`rodada.py`**: a rodada inteira à mão, versão nova ao lado da antiga, catraca com `core/portao_por_classe.py` (CA-KA2.1, 2.2).
- [ ] **KV-4:** conferir se já há recortes não esticados para o votante com proporção (CA-KV4.1).

## 4. Decisões, quando chegam

| # | Fase | Sem resposta | Recomendo |
|---|---|---|---|
| Dec-K0 (texto de livro no repositório público) | Antes do KC0 | Só o `pre-push` estendido | a: tirar do git e do histórico |
| Dec-K5 (seu tempo para as páginas) | KC2 | b: o plano para em M1 | a |
| Dec-K8 (grade de rótulos) | KC4 | a: 300 + 200 | a |
| Dec-K6 (ligaduras raras) | KC4 | a | a |
| Dec-K4 (pesos pré-treinados) | Antes do KC5 | a: do zero | b só se algum ficar abaixo de CA-KV1.2 |
| Dec-K7 (Tesseract ajustado) | KC8 | a | decidir com CA-KL1.3 |
| Dec-K1 (`onnxruntime` no app) | KC9 | b até G2, depois a | a |
| Dec-K2 (regra do voto) | KC9 | c: meio-termo medido | c, a menos que b caiba em 15 % |
| Dec-K3 (trocar caractere) | KC9 | a: só marca | b, se CA-KF3.2 passar |

O detalhe de cada uma, com opções e custos, está na spec §13.

## 5. Riscos que podem mudar o plano

- **A procedência não basta** (KC1): o teste passa a depender só de livros novos (Dec-K5 a). Sem eles, G0 sai "não decidido", e o plano para em M1 com o inventário, a quarentena e a régua como ganho.
- **Os rótulos do modelo antigo pesam** (KC4): a grade cresce (Dec-K8 b) antes de treinar os cinco.
- **Os cinco erram juntos** (KC6): CA-KM3.2 reprova. O leitor de linha (KC8) segue de todo jeito, porque ataca a prosa por outro caminho.
- **A meta de metade é impossível em `m` = 10 %** (KC2, viabilidade): a meta da classe passa a 20 % e a curva diz em que `m` a metade cabe.
- **O comitê não cabe no tempo** (KC10): o segundo plano já esconde a espera; se nem assim, quatro votantes e os limiares do subconjunto.
- **A RTX 5060 não roda o torch preso** (KC0): treino na CPU só para V1 e V6; os outros esperam um torch que rode.

## 6. Como reverter, parar e retomar

| Marco | Se parar aqui, você fica com | Para reverter |
|---|---|---|
| M1 | A régua de token, o inventário, a quarentena e o número honesto da CNN | Nada: só ferramentas e `docs/medidas/` |
| M2 | Seis ONNX com cartão, fora do app | Apagar `models/comite/<versao>/` |
| M3 | A medida do comitê e dos leitores de linha; nada na janela | Nada |
| M4 | As marcas e o modo Comitê | Reverter os PRs de KC10 e KC11; sem `models/comite/`, o app volta ao de hoje (princípio 5); `comite/` nos projetos é descartável |
| M5 | O lote e as rodadas | Fixar a versão anterior do comitê no projeto; Ctrl+Z desfaz um lote |

**Retomar.** Ler a seção "Estado" e o último `docs/revisoes/comite-kcN.md`; o treino retoma com `--retomar`.

**Onde fica cada coisa.** Recortes: `C:\Python-Chess2\PyBoxEditor_Tkinter\training_data\`. Pacotes, banco de protótipos, pool e trava: `%LOCALAPPDATA%\AbbyChessCraft\comite\`. Seleção e teste: `%LOCALAPPDATA%\AbbyChessCraft\verdade\comite\`. Modelos e cartões: `models/comite/<versao>/`. Medidas e pré-registro: `docs/medidas/`. Registros: `docs/revisoes/comite-kcN.md`.
