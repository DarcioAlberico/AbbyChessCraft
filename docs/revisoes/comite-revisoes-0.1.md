# Revisões da spec e do roadmap do OCR por comitê, versão 0.1

2026-12-16. Cinco revisões independentes, em paralelo, da `docs/SPEC-ocr-comite.md` 0.1 e do `plans/roadmap-ocr-comite.md` 0.1. Cada revisor leu as duas peças e o código do app e do core, sem ver as outras revisões. Cada um entregou 15 achados verificados, com severidade e correção proposta. Este registro diz para onde cada achado foi na versão 0.2.

- **R1. ML e comitê:** se o desenho do voto, da calibração e dos dados mede o que promete.
- **R2. Fidelidade ao código:** se o que a spec dá como existente existe, e se a integração cabe no app como ele é.
- **R3. Medida e estatística:** se os portões têm definição, tamanho e poder.
- **R4. Máquina local e desempenho:** Ryzen 5 3600, 16 GB, RTX 5060 de 8 GB, Windows 11. R4 rodou medidas (scripts `bench*.py` no rascunho da sessão).
- **R5. Execução e fidelidade ao pedido:** se o roadmap se executa na ordem, se cada caixa se marca, e se o plano faz o que o usuário pediu.

**Destino:** **Aceito** (entrou como o revisor propôs), **Ajustado** (entrou com mudança, dita na linha), **Adiado** ou **Não adotado** (com o motivo). Nenhum achado ficou sem destino.

**Totais:** 75 achados: 30 de severidade alta, 37 média e 8 baixa. 70 aceitos e 5 ajustados. Fora da conta, as duas notas sem número da R1: uma adiada, uma não adotada.

## R1. ML e comitê

| Id | Sev. | Achado | Destino na 0.2 |
|---|---|---|---|
| R1-1 | alta | Parte dos recortes foi rotulada pelo próprio modelo (`learning_service.py:413-428`): os votantes aprendem os erros dele, e os erros ficam correlacionados | Aceito. KD-3 "Origem dos rótulos"; manifesto com `origem_do_rotulo` (KD-1); risco em §15 |
| R1-2 | alta | Calibração em recortes soltos não serve para a página (T = 1,825 na página contra ~1 em recortes) | Aceito, junto com R3-2. KD-2: a Seleção é de páginas com verdade por token |
| R1-3 | alta | Agrupar por pHash ≤ 4 liga glifos de livros diferentes e não pega o mesmo livro com deslocamento | Aceito, junto com R4-12. KD-1: pHash dentro da classe, componente gigante quebrado e listado; o grupo é livro ou rodada de coleta |
| R1-4 | alta | Buracos no KG-1: 4 iguais e 1 abstenção não cabem em desfecho nenhum; abstenção do V5 tratada como voto ausente | Aceito. KG-1 com regras para 4 votantes e desfecho "fora do padrão" quando o V5 se abstém |
| R1-5 | alta | Bagging de 80 % zera classes raras em alguns votantes | Aceito. KV-1: bagging estratificado, raras inteiras em todos os sacos; bagging não conta como eixo de diversidade |
| R1-6 | alta | Recortes já esticados anulam as receitas com proporção | Aceito, junto com R2-2. KD-5 e KV-1; votante com proporção vai para KV-4 |
| R1-7 | alta | Quarentena aplicada a todas as partes contamina a medida | Aceito. KD-3: quarentena só no Treino; as partes de medida não se filtram pelo modelo |
| R1-8 | média | Falta ajuste de prior entre a amostra de treino e o uso | Aceito. KV-2: ajuste de logit por prior e temperatura, os dois na Seleção |
| R1-9 | alta | O risco real é a rara lida como comum por unanimidade; KD-7 sem derruba com recortes reais | Aceito. KD-4 e KD-7; teste de classe retida em KV-2 |
| R1-10 | média | Aceitar a sugestão com Enter vira auto-rotulagem no pool | Aceito. KA-1: origem de cada correção; Enter com peso reduzido ou fora |
| R1-11 | média | G1 e G2 sem poder declarado; G2 sem saída para "não decidido" | Ajustado, junto com R3-9. G2 com corte de 30 % provado e meta de 50 %; "não decidido" conta como reprovado (KM-5) |
| R1-12 | média | Alinhar a CTC 1:1 falha no `rn`/`m`, o caso que o leitor de linha devia resolver | Aceito. KL-1: a CRNN pontua as combinações candidatas, sem alinhar picos |
| R1-13 | média | Livro novo derruba a similaridade do V5, e a abstenção sobe | Aceito. KV-2: OOD de três tipos, limiar da Seleção, meta verificada no teste |
| R1-14 | média | Somar log-probs superconfia; `τ_u` global ruim para grupos confundíveis | Aceito. KG-1: média dos log-probs calibrados; `τ_u` por grupo de KG-2 |
| R1-15 | baixa | Aumento do V1 (±15°) diferente do declarado (±3°) | Aceito. KV-1: tabela de aumento por votante; V1 fica como linha de base |
| R1, nota | — | Prior por livro em tempo de uso (EM de Saerens) | Adiado para depois de G2 (§14), como variante medida se a notação do livro aparecer como causa |
| R1, nota | — | TTA (várias passadas por glifo) | Não adotado: não cabe no orçamento de KI-3, e os votantes já diferem na entrada (§14) |

## R2. Fidelidade ao código

| Id | Sev. | Achado | Destino na 0.2 |
|---|---|---|---|
| R2-1 | alta | O repositório público já tem texto de livro e recortes (commit `48fa5c25`), contra a Dec-1 | Aceito. §2, Dec-K0 (decidir antes de KC0), `pre-push` estendido (CA-KD5.3), caixa em KC0 |
| R2-2 | alta | ~608 mil recortes já estão esticados em 32×32 (`core/learner.py:474`) | Aceito. §2, KD-5, CA-KD5.4 (o app estica igual ao treino) |
| R2-3 | alta | R-1, F-1 e a régua de token não existem; sem eles G0 a G2 não se medem | Aceito. KM-0 e a régua em KC1 |
| R2-4 | alta | O servidor de leitura tem só duas prioridades e um escritor; o comitê não cabe nele | Ajustado, junto com R4-2. KI-1: processo próprio `servidor_do_comite`, sem torch, em prioridade IDLE; a UI segue escritora única |
| R2-5 | alta | Os motivos de evidência são só de glifo; não há entrada para evidência assíncrona; não existe fila "Dúvidas" | Aceito. §2, KF-1, caixa do escore no app em KC10 |
| R2-6 | média | `opinioes/`, `PICO_DO_MOTOR`, `FONTE_OPINIAO` e o escore de F-1 só especificados | Aceito. §2 lista o que não está implementado; KI-2 e KF-1 constroem |
| R2-7 | média | A §11 da página perfeita põe "trocar a rede de glifos" em "não fazer" | Aceito. §0.2 diz o que esta spec reabre, a pedido do usuário |
| R2-8 | média | 42 % dos nomes têm página e confiança; a data agrupa rodadas de coleta. Ressalva tardia: 2026-02-16 tem 242 mil arquivos UUID num dia, que é cópia | Aceito. §2 e KD-1, fontes de procedência; dias com mais de 20 mil arquivos ficam sem procedência por data |
| R2-9 | média | O gabarito de 7 páginas não existe; a catraca lê `verdade/xv` | Aceito. G3 pela catraca real; KC0 restaura o backup dos gabaritos |
| R2-10 | média | Teclas propostas já usadas no app | Aceito. KF-2: Ctrl+1 a 5 e Ctrl+Shift+V |
| R2-11 | média | A grade de rótulos pode sair do alinhamento 1:1 de `core/ocr14.py` | Aceito. KD-6 e grade em KC4 |
| R2-12 | média | `maquina.json` é de outra máquina; nenhuma meta de tempo reprova hoje | Aceito. Caixa em KC0 para recadastrar a máquina e refazer a linha de base |
| R2-13 | média | X-1 marcado 0 de 107; a legalidade do KG-3 depende dele | Aceito. KG-3, P2, com a dependência dita |
| R2-14 | baixa | Ferramentas do core reaproveitáveis citadas pelo nome errado | Aceito. Citações corrigidas em KD-3, KG-2, KA-2 e KM-4 |
| R2-15 | baixa | Citações e detalhes (`padroes.py:191`, `FONTES_CONFIRMADAS` em quatro lugares) | Aceito. KV-3 e KF-3 |

## R3. Medida e estatística

| Id | Sev. | Achado | Destino na 0.2 |
|---|---|---|---|
| R3-1 | alta | "Silencioso @ m" não tem definição no comitê | Aceito. KM-1.1 em tokens, com as bases B0 (a fila de hoje cortada em m) e B1 (o escore F-1 sem o comitê) |
| R3-2 | alta | A calibração não tem verdade por token | Aceito. KD-2: Seleção de páginas, leave-one-book-out aninhado, mínimo da Seleção |
| R3-3 | alta | A meta de 50 % em m = 10 % pode ser impossível | Aceito. §1, viabilidade `e ≤ (2p₁ − p₀)m`, medida antes de G0 |
| R3-4 | alta | O teste congelado é pequeno demais | Aceito. CA-KD6.1 em erros: ≥ 160 silenciosos de B0 por classe |
| R3-5 | alta | Com 3 livros, o bootstrap em dois níveis degenera | Aceito. KM-2: bootstrap de páginas dentro de cada livro, abaixo de 8 livros; afirmação "nestes livros" |
| R3-6 | alta | O padrão da Dec-K5 (só gabarito) reprova o G0 por construção | Aceito. Dec-K5 com padrão a; com b, o plano para em M1 |
| R3-7 | alta | "Olhar o teste uma vez" não está imposto | Aceito. Votos do teste lacrados, só `portao.py` os lê, no máximo 3 usos (KD-2) |
| R3-8 | média | A mesma parte ajusta e escolhe: números otimistas | Aceito. Quatro partes (Treino, Validação interna, Seleção, Teste congelado) |
| R3-9 | média | Portões incoerentes entre si e com CA-F1.1 | Ajustado. Tabela de KM-5 refeita com a régua da casa; uma só regra para "não decidido" |
| R3-10 | média | 5 % de glifos sem maioria viram ~20 % de tokens marcados | Aceito. CA-KF1.2 conta em tokens |
| R3-11 | média | A verificação de contaminação não tem controle | Aceito. CA-KD2.3 com controle negativo e positivo |
| R3-12 | média | A verdade do teste herda o viés do programa | Aceito. Teste lido uma vez em T0, com instantâneo no pré-registro; verdade por linha |
| R3-13 | média | As 10 páginas do core só servem à Seleção com condições | Aceito. KD-6, com as duas condições |
| R3-14 | média | CA sem medida possível e CA circulares | Aceito. CA reescritas com IC ou validação cruzada por grupo |
| R3-15 | média | Falta pré-registro, multiplicidade e estratificação | Aceito. Princípio 8 (§3) e caixa em KC2 |

## R4. Máquina local e desempenho

| Id | Sev. | Achado | Destino na 0.2 |
|---|---|---|---|
| R4-1 | alta | O orçamento não fecha por 2 a 4 vezes (medido: SimpleCNN 9,7 MMACs, 0,64 a 0,95 s por página; ViT-Tiny 22 s) | Aceito. KI-3 em tempo de parede (≤ 3 s, ≤ 1,8 s típico); KV-1 com teto de 10 MMACs; ViT fora |
| R4-2 | alta | Pools de threads brigam; "abaixo do lote" não se faz no mesmo processo | Ajustado, junto com R2-4. Processo próprio em IDLE; intra-op = núcleos físicos − 2; `KMP_BLOCKTIME=0` |
| R4-3 | alta | Banco do kNN sem limite pode travar a máquina | Aceito. V5 com protótipos (≤ 64 por classe, fp16), kNN em numpy por blocos |
| R4-4 | alta | memmap e DataLoader quebram no Windows | Aceito. Dados do treino na VRAM, aumento no GPU, `num_workers=0` |
| R4-5 | alta | Detectar carga pelo nome do processo não funciona | Aceito. Vigia pela linha de comando, com limites de RAM, commit e VRAM (KT-2) |
| R4-6 | alta | As arenas do ORT estouram 600 MB | Aceito. Lote 256, sem arena (KI-3, KT-3) |
| R4-7 | média | "≤ 10 % no lote" não é medido sob concorrência | Aceito. CA-KI3.1 medida com o lote rodando |
| R4-8 | média | 60 MB em JSON é impossível | Aceito. KI-2: `.npz` por página |
| R4-9 | média | Roda CUDA e espaço em disco | Aceito. KT-1: `.venv-treino` à parte, torch 2.14.0 cu128 ou cu130 (sm_120) |
| R4-10 | média | Armadilhas de exportação ONNX | Aceito. KT-4: `dynamo=True`, opset 18; o que não é rede fica em numpy |
| R4-11 | média | DirectML como reserva automática | Aceito. §14: fora |
| R4-12 | média | pHash ≤ 4 entre 647 mil glifos | Aceito, junto com R1-3. KD-1 |
| R4-13 | baixa | INT8 no Zen 2 | Aceito. KT-4 e CA-KT4.2; INT8 é o último degrau, citado em KC10 |
| R4-14 | baixa | "3 a 6 noites de GPU" é demais; o gargalo é outro | Aceito. Roadmap: 2 a 3 noites de GPU em M1 a M4 |
| R4-15 | baixa | `onnxruntime` num lock `--no-deps` | Aceito. Dec-K1 e caixa em KC10 |

## R5. Execução e fidelidade ao pedido

| Id | Sev. | Achado | Destino na 0.2 |
|---|---|---|---|
| R5-1 | alta | G1 usa um voto e um escore que só KC7 constrói | Aceito. Regra provisória em KM-3; ponto de parada G1 em KC6 com tabela em palavras |
| R5-2 | alta | O plano troca a regra do usuário sem dizer; KG-1 contradiz KF-1 | Ajustado. §0.2 diz onde se afasta do pedido; Dec-K2 com as três regras e o padrão c ao lado da leitura literal b |
| R5-3 | alta | G0 dificilmente passa no padrão, e não há saída se falhar | Aceito. KM-5: G0 reprovado ou não decidido para e volta ao usuário |
| R5-4 | alta | As marcas fracas e o escore nunca chegam ao app | Aceito. Caixa "Escore KF-1 no app" em KC10 |
| R5-5 | média | KC4 se contradiz e o custo do treino não está no orçamento | Aceito. KC4 com validação cruzada em 5 dobras, uma noite de GPU |
| R5-6 | média | A defesa contra "os cinco errados juntos" só vinha numa fase opcional | Aceito. §15 aponta para KD-3, bagging, receitas, KM-3 e KG-2 |
| R5-7 | média | Três CA sem fase que as rode | Aceito. Caixas em KC10 (CA-KV3.1, 3.2); conferência literal das 77 CA contra o roadmap |
| R5-8 | média | Referências de seção erradas e uma afirmação falsa no início da spec | Aceito. §0 e §2 corrigidos |
| R5-9 | média | O teste congelado usado fora dos portões | Aceito, junto com R3-7 |
| R5-10 | média | Material de livro pode vazar para o repositório público | Aceito, junto com R2-1. O banco do V5 guarda só imersões, fora do repositório |
| R5-11 | média | Sem seção de desfazer, sem resumo dos pontos de parada, sem como retomar | Aceito. Roadmap §6 |
| R5-12 | média | Sem glossário | Aceito. Spec §16 |
| R5-13 | média | Markdown cru no HTML gerado | Aceito. Sem citações em bloco nem itálico; parágrafo "Critérios." entre listas; HTML gerado de novo e conferido |
| R5-14 | baixa | Duas famílias de caixas sem regra; caixas impossíveis de marcar | Aceito. §0 "Caixas": a spec marca a prova, o roadmap marca o passo |
| R5-15 | baixa | Estimativas e tempo do usuário um pouco fora | Aceito. Dec-K5 e marcos refeitos; KC1 mede e refaz a conta |

## Achados fora do escopo do plano, levados ao usuário

- **Repositório público com texto de livro** (R2-1): é a Dec-K0, e precisa de resposta antes de KC0.
- **54 processos `python.exe` órfãos de testes**, 4 deles a 100 % de CPU (R4): não foram encerrados. Esperam o OK do usuário.
