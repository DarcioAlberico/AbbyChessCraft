"""CA-G5.5 [desempenho]: com a opinião do Gemma carregada, mover o cursor do Documento de palavra
em palavra (a Linha com "o Gemma lê: X") fica p95 ≤ 50 ms, como a CA-6.1.

A página tem 40 linhas de 10 palavras (~2.000 glifos, o tamanho de uma página do livro), e o
Gemma lê outra palavra em uma de cada quatro: a contagem do F7 traz ~100 sugestões."""

from __future__ import annotations

import pytest

from tests.desempenho.conftest import cronometrar, portao

pytestmark = [pytest.mark.desempenho, pytest.mark.timeout(300)]

PALAVRAS = ("king", "queen", "rook", "pawn", "bishop", "knight", "board", "check", "mate", "file")
LINHAS = 40


def test_mover_o_cursor_com_a_opiniao_do_gemma(tmp_path, medidas):
    from core import lexico
    from PySide6.QtWidgets import QApplication

    from abbychess import camada
    from abbychess import pagina as pg
    from abbychess.app.janela import JanelaPrincipal
    from abbychess.leitor import LeitorDoLivro
    from abbychess.projeto import ProjetoDeLivro
    from tests.ajudantes import _escrever, _pagina_sintetica

    app = QApplication.instance() or QApplication([])
    linhas = []
    for k in range(LINHAS):
        palavras = [PALAVRAS[(k + n) % len(PALAVRAS)] for n in range(10)]
        for n in range(0, 10, 4):               # uma em quatro, lida errada pelo OCR
            palavras[n] = palavras[n][::-1]
        linhas.append(" ".join(palavras))
    fonte = _pagina_sintetica(tmp_path / "pagina.png", tuple("x" for _ in range(LINHAS)))
    projeto = ProjetoDeLivro.criar(tmp_path / "livros", "Teste", fonte)
    janela = JanelaPrincipal()
    janela.resize(1366, 768)
    janela.show()
    try:
        janela.usar(projeto, pg.FonteDePaginas(projeto.fonte),
                    LeitorDoLivro(projeto.pasta_de_padroes, limiares=projeto.dados.limiares))
        app.processEvents()
        _escrever(janela, *linhas)
        p, v = janela.pagina, janela.verificador
        v.lexico = lexico.Lexico(palavras=set(PALAVRAS))
        # O Gemma lê a palavra certa no lugar de cada uma lida ao contrário.
        boxes, gids, palavras_do_gemma, alvos = p.boxes, p.gids, [], []
        i = 0
        for linha in linhas:
            for palavra in linha.split(" "):
                indices = list(range(i, i + len(palavra)))
                i += len(palavra)
                if palavra not in PALAVRAS:
                    caixa = (min(boxes[j].x1 for j in indices), min(boxes[j].y1 for j in indices),
                             max(boxes[j].x2 for j in indices), max(boxes[j].y2 for j in indices))
                    palavras_do_gemma.append(camada.PalavraDaCamada(caixa, palavra[::-1]))
                alvos.append(gids[indices[1]])
        v.o_gemma.do_gemma[p.indice] = palavras_do_gemma
        janela.verificar_texto()
        janela.pintar_texto()
        sugeridas = sum(1 for d in v.desconhecidas if d.sugestao)
        assert sugeridas >= 100, "a contagem não trouxe as sugestões: a medida não vale"
        texto = janela.texto
        com_sugestao = []

        def mover(n):
            gid = alvos[n % len(alvos)]
            cursor = texto.textCursor()
            cursor.setPosition(texto.posicao_do_gid(gid))
            texto.setTextCursor(cursor)
            app.processEvents()
            if janela.linha.sugestao:
                com_sugestao.append(n)

        resultado = cronometrar(mover)
        assert com_sugestao, "a Linha não mostrou nenhuma sugestão: a medida não vale"
        medidas["cursor_com_a_opiniao_do_gemma"] = {
            **resultado, "alvo_ms": 50, "glifos": len(gids), "sugestoes": sugeridas,
            "como": "o cursor do Documento posto em cada palavra de uma página de 40 linhas "
                    "de 10 palavras, com o F7 contado e as palavras do Gemma carregadas; o "
                    "tratamento do cursor (a Imagem, a Linha com a sugestão) na thread da "
                    "interface"}
        portao(resultado["p95_ms"], 50)
    finally:
        janela.close()
