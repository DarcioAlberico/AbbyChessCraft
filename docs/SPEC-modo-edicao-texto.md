# AbbyChessCraft — Spec do Modo de Edição de Texto

Versão 0.2, de 2026-12-13. Complementa `docs/SPEC.md`. O plano está em `plans/roadmap-modo-edicao-texto.md`.

## 1. Escopo

O Modo de Edição de Texto é um workspace editorial posterior à revisão OCR. Ele não substitui o Documento atual e não grava diretamente boxes, decisões OCR, padrões ou estado de revisão.

## 2. Estados do projeto

Uma página pode ter simultaneamente:

- estado OCR: texto reconhecido, corrigido e vinculado a glifos;
- estado editorial: composição, estilo, ordem e conteúdo preparado para publicação.

O estado editorial pode estar ausente. Nesse caso, o programa continua usando o fluxo atual.

## 3. Workspace

Ao escolher “Modo de Edição de Texto”, a janela entra no workspace editorial:

- visor PDF/imagem à esquerda;
- editor rico à direita;
- barra de estilos e inserção acima do editor;
- painel opcional da estrutura do livro à esquerda: os títulos, na árvore do sumário exportado; o clique leva ao título, e o menu muda o nível dos escolhidos ou tira o que não é título;
- barra de estado com salvamento, origem e alterações.

O visor é somente referência editorial. Ferramentas de OCR continuam no modo OCR.

## 4. Modelo editorial

O modelo é uma árvore ordenada:

```text
Livro
 ├── Seção
 │    ├── Parágrafo
 │    │    └── Runs de texto
 │    ├── Diagrama
 │    ├── Tabela
 │    └── Imagem
 └── Quebra de página
```

Cada elemento tem `id` estável, `tipo`, propriedades, estilo, origem opcional e metadados.

Tipos mínimos: `section`, `paragraph`, `heading`, `note`, `caption`, `text_run`, `diagram`, `image`, `table` e `page_break`.

## 5. Origem

Uma origem pode apontar para projeto, `pid` da página, `gid` inicial e final, linha ou palavra, caixa original e tipo de origem. A `PaginaExtraida` dá a origem por linha (`Paragrafo.inicios` e `registros`); a origem por glifo vem dos gids da montagem. `source_revision` é um hash do texto corrigido **por página**, para uma correção numa página não invalidar o livro inteiro.

Depois de uma edição, a origem não deve ser inventada. O sistema deve registrar se o trecho é `original`, `ocr_corrigido`, `formatado`, `movido`, `editado` ou `manual`. Uma operação que mistura texto original e inserido deve produzir segmentos separados ou uma origem composta.

## 6. Persistência

O arquivo principal será `edicao/documento-editorial.json`. Recursos binários ficarão em `edicao/recursos/`.

Campos obrigatórios:

```json
{
  "schema_version": 1,
  "project_id": "...",
  "source_revision": "...",
  "modified_at": "...",
  "styles": {},
  "elements": []
}
```

Regras: gravação atômica, backup da versão anterior, validação antes de abrir, migração explícita, caminhos relativos e nenhum binário grande embutido em base64.

## 7. Importação

Quando não houver documento editorial, “Criar edição a partir do OCR” gera uma versão inicial determinística. Capítulos viram seções ou títulos; títulos viram headings; texto vira parágrafo; notas, legendas, tabelas e diagramas preservam sua função. O texto corrigido é copiado exatamente e a origem é preservada por faixa de glifos.

As linhas entram de um de dois jeitos, gravado no documento (`lines`): **corridas** (o padrão da edição nova: as linhas do parágrafo juntas, sem o hífen de quebra, e o estilo "Corpo" justificado com recuo de primeira linha) ou **impressas** (uma quebra em cada linha do livro; é o que vale no documento sem o campo). O menu Arquivo recria o livro em qualquer dos dois, e a última escolha vale para a próxima edição nova. Recriar uma página e o aviso de página mudada seguem o jeito do documento. O parágrafo que a página partiu fica nas duas páginas.

## 8. Edição

Operações mínimas: inserir, apagar, copiar, colar como texto, desfazer, refazer, aplicar estilos, dividir, juntar, mover, inserir quebras, inserir/editar/mover diagramas e formatar tabelas.

O editor deve usar comandos editoriais transacionais. O desfazer não deve depender do mecanismo de desfazer do OCR.

## 9. Estilos

Estilos iniciais: Corpo, Título 1, Título 2, Nota, Legenda, Cabeçalho, Rodapé e Tabela. Cada estilo pode definir fonte, tamanho, peso, itálico, sublinhado, cor, alinhamento, recuos, espaçamento e regras de página. Formatação direta deve ficar separada do estilo.

Nas exportações, o estilo usado sai como estilo de parágrafo do Word no DOCX e como classe do CSS no EPUB, no HTML e no PDF, com o corpo em relação ao do "Corpo"; a prévia os mostra. Só com uma edição gravada: o livro sem edição sai como a leitura o deu. No texto corrido, a quebra de linha posta no editor (Shift+Enter) sai em todos os formatos; com as linhas impressas, só os PDFs as mostram, e as outras saídas as juntam, sem o hífen que partia a palavra, salvo com "Manter as quebras de linha". O "Corpo", os títulos e a tabela seguem o desenho de cada formato, com o que o usuário mudou neles por cima.

A linha em branco posta no editor, os espaços seguidos e a tabulação também saem no DOCX, no EPUB, no HTML e nos PDFs; o TXT separa os parágrafos do jeito dele. O parágrafo do OCR cujo texto foi apagado não vira linha em branco, e os blocos vazios que o Qt exige em volta da tabela não entram no documento. O parágrafo aberto junto de uma tabela ou de um diagrama nasce com o estilo Corpo.

**Formatar → Estilos do livro…** muda fonte, tamanho, peso, itálico, cor, alinhamento, recuo da primeira linha e espaços de cada estilo, no livro todo e num passo do desfazer, e cria e apaga estilos do usuário (os iniciais e os em uso não se apagam). Recriar o livro do OCR mantém essas mudanças. O sublinhado e as regras de página no estilo ainda não existem.

## 10. Diagramas e imagens

Um diagrama pode guardar FEN, lado a jogar, imagem, legenda, texto alternativo, alinhamento, largura, âncora e origem OCR. Deve ser atômico para seleção e desfazer.

## 11. Sincronização com o PDF

O cursor editorial seleciona a origem no visor e navega para a página correta. Um clique no visor identifica a página e a região e seleciona o elemento correspondente quando houver. Texto inserido manualmente indica “sem origem”.

## 12. Layout

Existem os submodos **Fluxo**, para editar, e **Página**, para visualizar papel, margens, cabeçalho, rodapé, diagramas e paginação. O layout e os exportadores consomem a mesma árvore editorial e os mesmos estilos. A paginação não altera o texto.

## 13. Exportação

Os exportadores recebem um intermediário editorial comum. Parte dele já existe: `exportar.paginas_do_projeto` monta a lista de `core.pagina.PaginaExtraida`, que o DOCX, o EPUB e a prévia HTML já leem. A árvore editorial nasce dela, e os escritores de hoje a servem por um adaptador antes de lerem a árvore direto. Sem arquivo editorial, a exportação importa a árvore em memória: um caminho de texto só (Dec-ED6).

- DOCX: estilos, títulos, runs, tabelas, imagens, diagramas e texto alternativo;
- HTML: elementos semânticos e CSS, com o sumário dos títulos em links no começo;
- EPUB: XHTML, CSS, navegação e recursos;
- PDF: composição paginada e recursos incorporados, com os títulos nos marcadores.

O relatório indica elementos sem origem, recursos ausentes, fontes substituídas, páginas geradas e diagramas desenhados ou recortados.

## 14. Compatibilidade com o modo OCR

Salvar o editorial nunca deve alterar `pagina.boxes`, decisões OCR, revisão, padrões ou texto corrigido. Se a origem mudar, `source_revision` detecta a alteração por página e oferece manter a edição ou recriar aquela página. Comparar lado a lado fica fora do primeiro corte.

## 15. Critérios de aceitação

- CA-ED1: o modo OCR funciona sem arquivo editorial.
- CA-ED2: criar um editorial preserva texto corrigido e origens.
- CA-ED3: abrir, salvar e reabrir preserva texto, estilos, objetos e ordem.
- CA-ED4: editar não altera boxes nem decisões OCR.
- CA-ED5: cursor editorial aponta para a origem correta quando ela existe.
- CA-ED6: texto manual é identificado como sem origem.
- CA-ED7: diagramas permanecem atômicos e exportáveis.
- CA-ED8: desfazer/refazer cobre operações editoriais compostas.
- CA-ED9: Fluxo e Página representam a mesma árvore editorial.
- CA-ED10: DOCX, HTML, EPUB e PDF seguem a mesma ordem e estrutura.
- CA-ED11: arquivos inválidos ou recursos ausentes produzem aviso compreensível.
- CA-ED12: migração de schema preserva dados ou falha sem sobrescrever o original.

## 16. Testes

Testar schema, migração, importação determinística, origens, comandos, estilos, âncoras, serialização, interface, sincronização, salvamento interrompido e exportação. Para DOCX e EPUB, validar com o que o projeto já tem (`escritor_docx.conferir`, `validacao_do_epub`); o `wordcraft-cli` (`info`, `inspect`, `render`, `validate`) só se estiver instalado (Dec-ED10).

## 17. Decisões ainda necessárias

1. O editorial será criado por página, capítulo ou livro inteiro?
2. O texto editorial poderá alterar palavras desde o primeiro corte?
3. O modo Página terá páginas fixas ou rolagem contínua?
4. O usuário poderá criar elementos sem origem OCR?
5. O arquivo editorial ficará dentro do projeto ou poderá ser externo?

Padrão recomendado: documento editorial por livro, edição livre, fluxo contínuo primeiro, elementos sem origem permitidos e arquivo dentro do projeto.

A análise de 2026-12-13 acrescentou cinco, com o padrão de cada uma no roadmap (seção 1, Dec-ED6 a Dec-ED10):

6. Um caminho de texto só para a exportação, ou o editorial ao lado do caminho de hoje?
7. Onde se corrige um erro de leitura achado no editorial: no OCR, ou no editorial?
8. Página ainda não revisada entra no editorial?
9. Com que motor sai o PDF paginado: o `QTextDocument` do Qt ou o `fitz.Story` do PyMuPDF?
10. Com que ferramenta se valida o DOCX, se o `wordcraft-cli` não estiver instalado?

As cinco primeiras são, no roadmap, Dec-ED1 a Dec-ED5, na mesma ordem. **As dez foram aceitas pelo usuário em 2026-12-13, todas pelo padrão.**
