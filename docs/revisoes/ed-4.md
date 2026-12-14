# Passo ED-4: espaço editorial

Data: 2026-12-13.

O workspace mantém navegação, zoom e retorno ao OCR na mesma página. Foi
adicionado `carga_editorial.py`: a abertura é medida com meta explícita; dentro
da meta o documento inteiro é carregado, e acima dela ele é dividido em seções
sem compartilhar elementos mutáveis nem perder IDs, estilos ou ordem.
