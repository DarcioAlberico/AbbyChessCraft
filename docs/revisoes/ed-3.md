# Passo ED-3: caminho único de exportação

Data: 2026-12-13.

Foi adicionada a comparação estrutural dos dois caminhos de exportação:
importação em memória quando não existe arquivo editorial e leitura da árvore
quando o arquivo está salvo. A comparação cobre texto, tipo, título, nível,
papel, tabelas e FEN, ignorando bytes de imagens para manter o golden estável.
