# Passo ED-3b: exportação direta da árvore

Data: 2026-12-13.

`exportador_editorial` agora oferece `exportar_docx`, `exportar_epub` e
`exportar_html` recebendo diretamente um `DocumentoEditorial`. O adaptador monta
`PaginaExtraida` e os escritores existentes continuam responsáveis pela validação
dos formatos. PDF paginado e a comparação final contra todos os goldens ficam para
M8/M9 e o ponto de parada do M3.
