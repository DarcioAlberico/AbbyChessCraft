# Passo ED-1: modelo editorial e persistência

Data: 2026-12-13.

O modelo sem Qt foi criado em `abbychess/modelo_editorial.py`. Ele grava elementos
tipados com IDs estáveis, revisões por página e schema explícito. A gravação valida
o payload, preserva um `.bak` e usa arquivo temporário com `os.replace`; JSON
incompleto ou inválido falha antes de produzir um documento aberto.

Testes: 30 aprovados, incluindo os goldens existentes de exportação.

O histórico editorial foi ampliado com snapshots transacionais, desfazer/refazer,
movimentação e formatação sem usar o mecanismo de desfazer do OCR.

Também foram adicionadas migrações explícitas de schema e validação de recursos
externos. O arquivo original não é alterado durante uma migração malsucedida.
