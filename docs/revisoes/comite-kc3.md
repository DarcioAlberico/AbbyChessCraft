# KC3. A infraestrutura de treino

2026-12-17, na máquina de casa (`DarcioAlberico`: Ryzen 5 8400F, 31,6 GB, RTX 5060 de 8 GB, Windows 11). Ramo `comite-kc3`, sobre o `comite-kc0-casa`.

**Por que antes do G0.** A ordem do roadmap põe a KC3 depois do portão G0, que fecha a KC2. A KC2 espera a conferência das 40 páginas do teste (Dec-K5, o seu tempo), e nada da KC3 abre o teste nem a Seleção: ela só usa os recortes da base. O que a KC3 faz agora não muda se o G0 reprovar; se o plano parar em M1, a KC3 fica sem uso, e é esse o risco que se aceita.

## O que foi feito

| Peça | Onde | Prova |
|---|---|---|
| **Receitas de entrada** `r32e` e `r32b`, em `numpy` + `cv2`, sem torch | `abbychess/comite/entrada.py` | `tests/test_comite_entrada.py`: a `r32e` é o `cv2.resize` do core, o cinza é o do core (PNG por `imdecode`, página por `cvtColor`), a `r32b` é binária e repete os bytes |
| **Partição dos recortes** em treino e validação interna, por grupo de estilo (CA-KD2.1, CA-KD2.2) | `ferramentas/comite/partes.py` | `tests/test_comite_partes.py`: grupos inteiros; cópia exata, quase duplicata e pixel em conflito vão para a parte do primeiro; vazamentos contados; classe sem validação listada |
| **Empacotamento** (CA-KD5.2, CA-KD5.3, a quarentena só no treino) | `ferramentas/comite/empacotar.py` | `tests/test_comite_empacotar.py`: os bytes do pacote são os da receita do app; **a `r32e` dá os mesmos bytes que o `CharDataset` do core lendo a mesma pasta**; o pacote sob o repositório é recusado |
| **Trava de carga e vigia** (CA-KT2.3) | `ferramentas/comite/trava.py` | `tests/test_comite_trava.py`: a trava de pid vivo recusa e diz de quem, a de pid morto é tomada; a carga pela linha de comando, o servidor de modelo com modelo carregado e o órfão a 100 %; cada motivo para não começar; o vigia para com o motivo |
| **O V1** (a `SimpleCNN` do core, com os mesmos nomes de parâmetro) | `ferramentas/comite/redes.py` | o teste carrega os pesos da do core na nossa e as saídas são iguais |
| **O treinador único** (CA-KT2.1, CA-KT2.2) | `ferramentas/comite/treinar.py`, `configs/v1.yaml` | `tests/test_comite_treinar.py` na CPU: mesma semente dá o mesmo treino; parar e retomar termina igual; o sorteio `sqrt` é o do core; teto e piso; o aumento não espelha nem gira 90° (CA-KV1.3) |
| **Cartão e carregador** (CA-KT3.1) | `abbychess/comite/cartao.py` | `tests/test_comite_cartao.py`: ONNX trocado e classes diferentes recusam dizendo qual |
| **Exportação e paridade** (CA-KT4.1) | `ferramentas/comite/exportar.py` | `tests/test_comite_exportar.py`: o cartão montado passa no carregador; exportar, a paridade e o ONNX de outro modelo recusado rodam no venv de treino (no do app, pulam) |

**Dependências.** O `requirements-treino.lock` ganhou o `onnxscript` (e o `onnx-ir`), que o exportador `dynamo=True` pede. O `requirements.lock` ganhou o `scikit-learn` e o `scipy` (no ramo do KC0), que o inventário da KC1 já importava sem estarem presos.

## Os números

**Inventário refeito aqui** (146 s): **646.984 recortes em 323 classes**, 55 % esticados. O disco de casa tem 2.028 recortes a menos que o do trabalho (649.012 em 326 classes).

**O pacote** (`%LOCALAPPDATA%\AbbyChessCraft\comite\dados\f8e51b2b…\`, 25 s em 4 processos, 0,42 GB):

| | Valor |
|---|---|
| Recortes únicos (sem as cópias exatas) | 205.837 |
| Treino / validação interna | 175.420 / 30.417 (14,8 %: 4 grupos de estilo inteiros) |
| `sha1` de pixels ou grupo de duplicatas em duas partes | **0 / 0** (CA-KD2.1) |
| Classes só no treino | 126 |
| Classes com ≥ 20 recortes e < 3 na validação ("sem validação", CA-KD2.2) | 42, quase todas ligaduras |

A validação passou do alvo de 10 % porque os grupos de estilo são grandes (k = 45, o maior com 70 mil arquivos): o quarto grupo sorteado a levou a 14,8 %, abaixo do teto de 15 %.

**A fumaça** (V1, receita do core, 2 épocas, pela trava e pelo vigia):

| Medida | Valor |
|---|---|
| Tempo por época | **15,0 s** (a primeira, 24 s, com o aquecimento do cuDNN); 18 a 19 s com `--reproduzir`. A CA-KD5.1 pede ≤ 60 s |
| Validação interna, época 2 | acerto **99,2 %**, macro-F1 0,849, macro da revocação 0,860, macro das raras 0,714 (128 raras) |
| Confusões principais | `1`→`l` (26), `1`→`7` (23), `O`→`o` (11), `0`→`o` (10), `v`→`V` (8) |
| CA-KT2.1 na GPU, `--reproduzir` | duas execuções de 2 épocas: **perda e métricas iguais em todas as casas** |
| CA-KT2.2 na GPU | 3 épocas inteiras contra 1 época, parar e `--retomar` até 3: **épocas 2 e 3 iguais** (perda 0,37396 e 0,27904; macro-F1 0,843996 e 0,838896) |
| Paridade FP32, 10.000 recortes da validação | diferença máxima de logit **3,8e-5**; nenhuma top-1 trocada; nenhum empate |
| Custo no ONNX Runtime CPU | **10,3 MMACs** por glifo; lote de 256 em 43 ms (1 thread) e 16 ms (4); página de 2.500 em **0,41 s** (1) e 0,17 s (4) |
| Memória da página num lote só | **~700 MB** de bytes privados: a saída da primeira convolução sozinha tem 327 MB para 2.500 glifos |
| O ONNX e o cartão | 2,8 MB e 27 KB, em `%LOCALAPPDATA%\AbbyChessCraft\comite\modelos\fumaca\` (a fumaça não vai ao repositório); o carregador do app aceita o par |

**A conta das noites de GPU, refeita.** A spec estimou de 10 a 30 s por época e "1 a 2 noites" para a KC4 e a KC5. Com 15 s por época do V1 e a parada pela paciência (perto de 15 a 20 épocas), um treino completo do V1 leva cerca de 5 min: as cinco dobras da KC4 ficam em **menos de 1 h**. Os candidatos da KC5 são de 1 a 3 vezes o V1 em MMACs; com as variantes, **algumas horas, não noites**. A KC4 e a KC5 cabem numa tarde de GPU cada.

## O que a medida mudou

1. **O app vota em blocos, não na página inteira.** A página de 2.500 glifos num lote só pede ~700 MB a mais; em blocos de 256, a saída da primeira convolução cai a 34 MB, e a latência por glifo quase não muda (43 ms por 256 contra 410 ms por 2.500, com 1 thread). Entra na KI-3 (CA-KI3.x).
2. **O V1 tem 10,3 MMACs, não 9,7.** A conta da spec deixou de fora as duas camadas densas (0,6 MMAC). Ele passa de 10 MMACs, o teto dos candidatos (CA-KV1.2); como linha de base, fica. Os candidatos novos se medem pela mesma função (`redes.mmacs_por_glifo`).
3. **A trava conta o servidor de modelo só com modelo carregado.** O Ollama e o LM Studio ficam abertos na bandeja; pela linha de comando, a primeira versão os acusava sem estarem pesando. Agora contam com 1 GB ou mais de memória.
4. **O commit livre desta máquina fica perto do limite de começar** (3,9 a 5,3 GB de 48 GB, com 31 processos do Claude somando 6,3 GB e ~15 GB que nenhum processo mostra). Os treinos desta sessão rodaram com `--forcar`, que avisa o motivo e mantém a trava e o vigia (este para abaixo de 1 GB de commit). Para não depender do `--forcar`: fechar programas antes de treinar, ou aumentar o arquivo de paginação.

## O que ficou aberto

- **A trava nas outras cargas.** A spec pede que a suíte do `pre-push`, o `portao.py`, o `medir.py`, a catraca e o lote também a tomem. Hoje só o treino a toma; as outras a veem pela linha de comando.
- **CA-KD4.2** (o teto e o piso contra todos os recortes, em tempo e na macro) e a ocupação do GPU da CA-KD5.1: o modo `teto_piso` existe e tem teste, falta a medida comparada.
- **CA-KD5.4** (no app, o votante recebe a receita do cartão): o cartão traz a receita, e o app ainda não vota (KC10).
- **CA-KD2.3** (contaminação com controles) e **CA-KD2.4** (contador de `open` do teste): pedem a segmentação do app nas páginas da Seleção e do teste.
- **As ligaduras com menos de 20 recortes** (Dec-K6) entram como estão; a troca pelas letras é da KC4.
- **A fumaça não tem cartão de Seleção:** temperatura, ajuste de prior e ECE ficam vazios até a Seleção existir (KV-2).

## Tempo real

Cerca de 2 h de agente para a KC3 inteira, das quais ~3 min de GPU (fumaça, reprodução, retomada) e ~3 min de CPU (inventário e pacote). A estimativa era de 2 a 3 sessões.
