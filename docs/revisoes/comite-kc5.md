# KC5. Os votantes de glifo (17/12, começada)

Ramo `comite-kc4` (a KC5 começou enquanto a grade da KC4 espera o usuário). Spec KV-1, KD-4, KT-2 a KT-4. Dec-K4 sem resposta: padrão a, tudo do zero.

**Tudo aqui é prévio.** Os rótulos ainda não passaram pela quarentena da KC4 (a grade está em 112 de 500), e a Seleção não existe (KC2). Os treinos servem para escolher e acertar as arquiteturas; os definitivos vêm depois da quarentena, pela mesma configuração.

## O que foi feito

| Peça | O que faz |
|---|---|
| `redes.py` | Os cinco candidatos novos, no mesmo registro do V1: `resnet_pequena` (V2), `mobilenet_binaria` (V3), `vit_pequeno` (V4), `imersao_arcface` (V5), `hog_linear` (V6). `para_onnx` dá o que vai ao ONNX (a imersão, no V5). `mmacs_por_glifo` passou a contar a convolução em profundidade em dobro (SPEC KV-1), os `matmul` da atenção e a cabeça de cossenos |
| `treinar.py` | Aumento declarado por votante (`base` e o que muda nela; `protegidos` para `. , ' · ° - — _`, sem escala nem deslocamento vertical; `borrao` e `desbotar` na base `documento`; `sauvola_k`, que treina do `r32e` e binariza no GPU com o `k` sorteado). Perdas `focal` e `arcface` (classes com menos de 10 recortes de treino sem cabeça própria). O **saco** (bagging estratificado por grupo de estilo, KV-1). O aumento do V1 continua o mesmo, sorteio por sorteio (teste) |
| `exportar.py` | Exporta `para_onnx` (a saída se chama `imersao` no V5), declara o aumento do dicionário no cartão e mede a página também em lotes de 256, como o app (KI-3) |
| `configs/` | `v1_rot3` (o V1 com ±3°, a variante medida) e `v2` a `v6`. V2 a V6: teto 4.000 e piso 300 por classe (KD-4), saco de 80 % dos grupos, sementes 2 a 6, AdamW ou Adam com agenda de cosseno |
| `tests/test_comite_votantes.py` | 30 testes: custo de cada arquitetura, a contagem em dobro, a imersão unitária, o HOG fixo, as configurações (sem espelho nem 90°), a pontuação protegida, o aumento do V1 igual ao de antes, a Sauvola em lote contra a do app, as perdas, o saco e um treino curto de cada votante |

**Onde se afasta da spec.**

- **V4 com d = 48 e 3 cabeças**, não d = 64 e 4. Com d = 64, a página de 2.500 glifos leva 0,70 s no ONNX Runtime (4 threads, lote 256); o teto é 0,6 s. Com d = 48, leva 0,51 s.
- **V6: o HOG é feito em torch,** com pesos fixos e a geometria do `cv2.HOGDescriptor` de 32×32 (324 números), não pelo OpenCV. Assim o votante inteiro vira um ONNX só e passa pela paridade. O voto de orientação usa um núcleo de cosseno, e não a interpolação linear: o opset 18 não tem `atan2`. Também não há janela gaussiana.
- **V5: a validação interna do treino usa a cabeça de cossenos.** O k-NN nos protótipos é medido à parte (seção "O banco do V5"), com acerto quase igual.

## Os números (validação interna, 30.382 recortes)

Os treinos rodaram na RTX 5060, um depois do outro, em cerca de 55 min de GPU. Todos exportaram com paridade: logit a no máximo 6e-5 do torch e nenhuma top-1 trocada.

| Votante | Rede | Receita | Acerto | Δ V1 (pontos) | Macro-F1 | Macro das raras | MMACs | Página, 4 threads | Página, 1 thread |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| V1 | SimpleCNN, receita do core | r32e | 0,9935 | — | 0,888 | 0,76 | 10,3 | 0,18 s | 0,44 s |
| V1 ±3° | idem, rotação ±3° | r32e | 0,9950 | +0,14 | 0,892 | 0,78 | 10,3 | 0,21 s | 0,41 s |
| V2 | ResNet-8 ×1,5 | r32e | 0,9939 | +0,04 | 0,887 | 0,80 | 6,9 | 0,14 s | 0,30 s |
| V3 | MobileNetV3 encolhida, focal | r32b | 0,9941 | +0,06 | 0,885 | 0,82 | 8,7 | 0,35 s | 0,73 s |
| V4 | ViT d = 48 | r32e | 0,9940 | +0,05 | 0,879 | 0,69 | 6,4 | 0,51 s | 0,95 s |
| V5 | ArcFace (cabeça de cossenos) | r32e | 0,9915 | −0,20 | 0,857 | 0,61 | 8,3 | 0,15 s | 0,34 s |
| V6 | HOG + linear | r32b | 0,9834 | −1,02 | 0,817 | 0,72 | 0,08 | 0,08 s | 0,11 s |

"Página" é a página de 2.500 glifos no ONNX Runtime CPU, em lotes de 256. Os detalhes estão em `docs/medidas/2026-12-17-comite-kc5-previa.json`.

**CA-KV1.2, a parte que não depende da Seleção:** nenhum candidato fica mais de 2 pontos abaixo do V1 em acerto, nenhum passa de 10 MMACs (o V1 é a SimpleCNN do core, com 10,3) e nenhum passa de 0,6 s com 4 threads. Os cinco com 4 threads somam 1,4 s por página, dentro dos 3 s da KI-3. Falta a parte de Lance na Seleção.

**A macro-F1 diz pouco aqui.** Várias classes têm de 1 a 10 recortes na validação interna, e a macro oscila 1 ponto de uma época para a outra. O mesmo vale para o grupo protegido da CA-KV1.3: na validação há 6 vírgulas, 13 hifens, 79 pontos e 2 travessões, pouco para medir uma queda de 1 ponto. Mesmo assim, uma coisa aparece: **o V6 erra a pontuação** (ponto 0,66; hífen 0,31). O HOG normaliza o bloco e perde o tamanho da mancha, que é o que separa `.`, `,` e `-`.

**O que deu errado e foi corrigido.**

- **O V6 deu NaN na primeira rodada.** O gradiente na escala 0–255, elevado ao quadrado, estoura o float16 da precisão mista. Agora o HOG trabalha em [0, 1].
- **V2, V3 e V5 pararam cedo na primeira rodada** (melhor época 3 a 11, com paciência 5). A agenda de cosseno ainda não tinha baixado a taxa de aprendizado. Com 30 épocas e paciência 10, o V3 foi de 0,9855 para 0,9941 e o V2 de 0,9909 para 0,9939. A primeira rodada está em `treinos\kc5-previa\primeira`.

**Os sacos têm tamanhos diferentes** (de 120 mil a 147 mil recortes de treino, contra 175 mil sem saco), porque os grupos de estilo têm tamanhos muito desiguais: 80 % dos grupos não são 80 % dos recortes.

**O teto e o piso não encurtam a época neste pacote.** Com o teto de 4.000 e o piso de 300, a época tem 181 mil sorteios, e o treino tem 175 mil recortes. A CA-KD4.2 (época com o teto abaixo de 1/5 da época sem ele) foi escrita para os 647 mil recortes de antes da deduplicação, e não se aplica do jeito que está.

**Os bytes privados por sessão** que o `custo` grava (de 0,6 a 2,1 GB) medem o crescimento do processo de exportação inteiro, com o torch carregado, e não só a sessão ONNX. Isso não serve para a CA-KI3.2, que mede o `servidor_do_comite`.

## O banco do V5

| Peça | O que faz |
|---|---|
| `abbychess/comite/prototipos.py` | O lado do app, só `numpy`: o banco (`float16`, só imersões), os k = 10 vizinhos em blocos de 256 com `argpartition` e poda pelo máximo de cada grupo de 64 protótipos (mesmo resultado da busca inteira, testado), o escore da classe (o maior cosseno entre os vizinhos dela, softmax com escala 30) e a abstenção pelo limiar |
| `ferramentas/comite/banco.py` | Imersões pelo ONNX do V5 (o mesmo do app); k-means esférico por classe, até 64 protótipos, no saco de treino do votante; o limiar provisório e a medida da CA-KV2.2. Grava em `%LOCALAPPDATA%\AbbyChessCraft\comite\banco\<sha256 da partição>\v5.npz` e `.json` (com o `sha256` do ONNX e das classes) |
| `tests/test_comite_prototipos.py` | 14 testes: os vizinhos em blocos e podados contra a conta inteira, o voto, o disco, o k-means, as classes retidas, as manchas e os livros proibidos fora das casas de diagrama |

**O banco:** 9.890 protótipos de 128 números (2,5 MB), feitos de 125.660 recortes do saco do V5 em 19 s.

**Na validação interna** (30.382 recortes): o k-NN acerta 99,05 %, e a cabeça de cossenos do treino acerta 99,15 %. **Limiar provisório:** cosseno de 0,894 com o vizinho mais próximo, o 1º percentil dos acertos. Com ele, o V5 se abstém em 1,3 % dos glifos: **1,0 % dos que acerta e 31,7 % dos que erra.** Entre os que ficam, acerta 99,34 %. O limiar definitivo vem da Seleção.

**CA-KV2.2, provisória** (alvo: abstenção ≥ 80 % em cada tipo):

| Fora da distribuição | n | Abstenção |
|---|---:|---:|
| Manchas e ruído (sintéticos: ruído, borrões, tinta cheia, quase branco, listras) | 2.000 | 83,8 % |
| Casas vazias de diagrama | 769 | 98,4 % |
| Casas ocupadas de diagrama | 629 | 100 % |
| Casas do corpus de diagramas | 2.000 | 98,9 % |
| 20 classes retidas (o banco sem elas; os glifos delas da validação) | 8.812 | 97,4 % |

As casas vêm das pastas de diagrama do core, **sem os livros do teste e da Seleção** (pelo nome do arquivo). Faltam pedaços de tabela, que não temos recortados. **As classes retidas são a cota otimista:** a rede viu essas classes no treino e aprendeu a separá-las. A medida honesta pede um V5 treinado sem elas. Das manchas, o que passa é sobretudo o quase branco e as listras finas. A parte da CA-KV2.2 sobre livro novo (abstenção por livro, até 3 %) é do teste.

**O tempo do k-NN** por página de 2.500 glifos: 0,16 s no ambiente do app e 0,27 s no de treino, com 9.890 protótipos. A busca inteira, sem a poda, levava 0,49 s. Com a imersão (0,17 s), o V5 fica em 0,33 a 0,44 s por página, dentro do teto de 0,6 s. A estimativa da spec era 0,13 s para o k-NN. O que sobra está no `matmul` (0,04 s) e no `argpartition` dos candidatos. A medida está em `docs/medidas/2026-12-17-comite-v5-banco.json`.

## O que fica aberto

- **Os treinos definitivos,** depois da quarentena da KC4 (a grade está em 112 de 500).
- **O banco do V5 no app:** o `votantes.py` (KI-1) ainda não existe; as amostras do livro aberto (teto 5.000, KV-3) entram com ele. O limiar definitivo e a CA-KV2.2 completa (pedaços de tabela; o V5 treinado sem as classes retidas; a abstenção por livro no teste).
- **CA-KV1.1:** os cartões existem, mas a CA pede o cartão completo, com prior, temperatura e Seleção. A paridade já passa nos sete.
- **CA-KV1.3:** a revocação do grupo protegido, com e sem aumento, numa amostra que dê para medir.
- **CA-KD4.1** (macro das raras em validação cruzada dentro do treino), **CA-KD4.3** (teste de classe desconhecida) e **KD-7** (sintéticos).
- **Prior, temperatura e votos gravados:** esperam a Seleção (KC2).
- **A segunda passada da KD-3,** com os seis fora da dobra.
