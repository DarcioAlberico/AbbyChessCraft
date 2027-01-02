# A rotina de melhoria da leitura

Uma volta mede, conserta **um** defeito, passa por um crítico que não escreveu o conserto e
entrega um PR pequeno. Serve para uma sessão do Claude Code sozinha ou para uma pessoa.

## Uma volta

1. **Preparar.** `git fetch`; worktree e ramo novos a partir de `origin/main` (nunca na pasta
   principal: o usuário e outras sessões a usam). Confira a RAM livre (4 GB ou mais) e se não há
   outra suíte rodando; se houver, espere. Uma carga pesada por vez.
2. **Medir a base.** `ferramentas/gabarito_de_efeitos.py medir --erros --gravar <base.json>` leva
   segundos. Para leitura de texto, compare as correções que o usuário fez (fonte `manual`) com o
   que o programa lê hoje numa **cópia** do projeto.
3. **Escolher um defeito:** o que mais aparece nos erros, com a causa vista na imagem. Não
   ajuste limiar sem saber a causa.
4. **Consertar**, com um teste que falha antes. Ajuste só com as páginas de `ajuste`.
5. **Medir contra a base** (`--contra <base.json>`). Uma piora precisa de causa vista na imagem e
   de uma linha no PR; sem isso, a mudança volta.
6. **O crítico** (abaixo). Conserte o que ele provar e meça de novo.
7. **Entregar:** commit, push (o gancho roda a suíte), PR com a tabela de antes e depois, merge
   quando o push e o CI passarem. Atualize o diário no fim deste arquivo no mesmo PR.

## O crítico

Um agente que não viu a conversa recebe o diff, a base e a pasta do gabarito, e tenta reprovar:

- roda a medida ele mesmo, no código velho e no novo, e não aceita número do autor;
- procura o conjunto, o perfil ou o tipo de palavra que piorou, e o ajuste feito na validação;
- desenha as marcas sobre 3 páginas de validação e olha;
- quebra os testes: desfaz cada ramo do conserto e confere que algum teste cai;
- responde **APROVADO** ou **REPROVADO**, com a prova de cada queixa.

Três reprovações seguidas: o defeito vai ao diário como "não resolvido", e a volta acaba.

## Um livro novo no gabarito

`folhas` gera as imagens numeradas **sem as marcas do programa**; quem rotula não conhece a regra
e não abre a pasta do projeto; `rotulos` guarda. Separe metade das páginas para `--validacao`
antes de ver qualquer resultado. O texto dos livros nunca entra no git.

## Limites

- Não abra para escrita o projeto do usuário: copie a pasta.
- Não mude o que o usuário decidiu (`plans/`, SPEC, decisões Dec-*); o que depende dele vai ao
  diário como pergunta.
- Não pule o gancho (`--no-verify`) nem afrouxe teste ou teto para passar.

## Diário

| Data | Defeito | Causa | Antes → depois (validação do Suba, às cegas) |
|---|---|---|---|
| 2027-01-01 | lances em negrito saíam sem negrito | a figurina, igual nos dois pesos, diluía a mediana da palavra; a palavra de um glifo não era medida | negrito 77,3 → 96,7%, falsos 4 → 3 |
| 2027-01-01 | "(138)" e o número da página sem itálico | número ficava fora da prosa | itálico 71,1 → 97,8%, 0 falsos |
| 2027-01-01 | "camot", "rwo", "Toumament", "writh" | o par colado só era aceito com a palavra já lida em outro lugar; o "rn" não tem vão para o corte | 31 palavras em 11 páginas relidas; 131 mudanças em 4 perfis, nenhuma palavra certa estragada |
| 2027-01-02 | "♔f7" lido "♕f", "♗b7" lido "♗x7" (Panchenko) | a peça encosta na letra, e a rede só tem seis classes de peça com outro glifo | 86 de 88 coladas separadas em 14 páginas sorteadas pelo crítico, 0 erradas |
| 2027-01-02 | "king.s", "freeze//" (Panchenko) | a rede lê o apóstrofo como ponto; a aspa sai em dois boxes | ajuste e validação: 22 possessivos e 14 aspas acertados em 29 páginas |
| 2027-01-02 | "□.", "□6": número e casa sem leitura (Panchenko) | dois glifos colados num box, e a rede não tem classe para o par | 20 pares lidos em 15 páginas de validação, 0 errados |
| 2027-01-02 | "♗c8l", "♖f7I" (Panchenko) | o ponto do "!" gruda na haste, e a vírgula do negrito parece um "I" | 11 sinais acertados em 43 páginas do Panchenko, nenhum errado; nos 7 livros do gabarito de efeitos a regra não dispara |
| 2027-01-02 | "foIlows", "BIack", "DoImatov" (Panchenko) | o `I` e o `l` têm o mesmo desenho, e nenhuma regra trocava o `I` por `l` | 18 palavras acertadas em 29 páginas, nenhuma palavra certa estragada |
| 2027-01-02 | "BIack.s" (Panchenko, p. 86), "centraIizaçã0" | a palavra recebia só a primeira das duas correções | 3 palavras a mais nas leituras guardadas, nenhuma errada |

**Em aberto:** título de capítulo em corpo grande perde o negrito (Suba, p. 39 e 121); "(3)" a "(7)"
medem 0,92 a 1,04 do normal (Suba, p. 17; conferir o `PISO_DO_ITALICO`); o itálico do cabeçalho e
do corpo do *Meu Sistema* em preto e branco sai em negrito (falsos 38 → 59 na volta de
2027-01-01, 18 dos 24 novos em itálico e 3 da legenda em Arial); trecho mais carregado do escâner dentro da página (Suba, p. 31); duas palavras coladas
("MiddleAges", "betterplay"); dois defeitos na mesma palavra ("awky□ard"); o "o" inicial sem leitura
que sai maiúsculo ("Old"). No Panchenko: o título em versaletes sem espaços ("ROOKANDPAWN"); o "d" do
fim da palavra lido "4" ou "8" ("followe4"); `("` lido "C" (p. 34); três algarismos num box; "♔c4" com
o "c" lido "o".
