"""O vocabulário do livro para o glifo sem leitura (CA-6.14): cada página guarda no resumo do
`livro.json` as palavras que leu inteiras (`palavras`), e a leitura completa "wr□ng" também
quando só outra página leu "wrong" (`ResumoDoLivro.vocabulario_do_livro`)."""
from __future__ import annotations

from core.box_model import BoxEntry

from abbychess import letra_pela_palavra as lp
from abbychess import palavras_lidas as pl
from abbychess.projeto import ProjetoDeLivro

LARGURA, ALTURA = 10, 20


def _linha(texto: str, y: int) -> list:
    """Boxes de uma linha; "□" é o glifo sem leitura."""
    boxes, x = [], 10
    for c in texto:
        if c == " ":
            x += 12
            continue
        boxes.append(BoxEntry("" if c == "□" else c, x, y, x + LARGURA, y + ALTURA, 0.99, "neural"))
        x += LARGURA + 1
    return boxes


def _pagina(*linhas: str) -> list:
    return [b for k, linha in enumerate(linhas) for b in _linha(linha, 10 + 40 * k)]


_INGLES = ("read the chapter again and repeat the exercises",
           "the diagram shows the position after the move")


def _ver(palpite):
    def ver(partes):
        return [palpite for _ in partes]
    return ver


def _sem_corte(entry):
    return [entry]


def test_as_palavras_lidas_são_as_de_letras_inteiras():
    char = {1: "w", 2: "r", 3: "o", 4: "n", 5: "g", 6: ",", 7: "o", 8: "f", 9: "x", 10: ""}
    linhas = [[[1, 2, 3, 4, 5, 6], [7, 8], [9, 10]]]
    assert pl.da_pagina(linhas, char) == ["wrong"]


def test_a_palavra_lida_em_outra_página_completa_o_glifo():
    boxes = _pagina("you got wr□ng", *_INGLES)
    assert lp.completar_os_nao_lidos(boxes, (), _ver({"o": 0.5}), _sem_corte) == 0
    feitos = lp.completar_os_nao_lidos(boxes, (), _ver({"o": 0.5}), _sem_corte,
                                       vocabulario=frozenset({"wrong"}))
    assert feitos == 1
    assert "".join(b.char for b in boxes[6:11]) == "wrong"


def test_a_letra_maiúscula_no_meio_da_palavra_não_vale():
    """"Bui□" com o par "Ll" não é "Build"."""
    boxes = _pagina("Bui□ your chess", *_INGLES)
    vocabulario = frozenset({"BuiLl", "Build"})
    assert lp.completar_os_nao_lidos(boxes, (), _ver({"L": 0.9, "d": 0.01}), _sem_corte,
                                     vocabulario=vocabulario) == 0


def _gravar(projeto) -> None:
    projeto.salvar_pagina(0, _pagina("the exercises which you got wrong", *_INGLES))
    projeto.salvar_pagina(1, _pagina("Contents of this chapter", *_INGLES))
    projeto.salvar_pagina(2, _pagina("you got wr□ng", *_INGLES))
    projeto.paginas_em_memoria.descarregar(30)


def test_o_vocabulário_do_livro_vem_das_outras_páginas(projeto):
    _gravar(projeto)
    reaberto = ProjetoDeLivro.abrir(projeto.pasta)
    resumos = reaberto.resumo.do_livro()
    assert "wrong" in resumos[0]["palavras"]
    assert "wrong" not in resumos[2]["palavras"]           # o "wr□ng" não está inteiro
    pid_0 = reaberto.ordem.pid_em(0)
    pid_1 = reaberto.ordem.pid_em(1)
    assert "wrong" in reaberto.resumo.vocabulario_do_livro(sem_o_pid=pid_1)
    assert "wrong" not in reaberto.resumo.vocabulario_do_livro(sem_o_pid=pid_0)
    assert "chapter" in reaberto.resumo.vocabulario_do_livro(sem_o_pid=pid_0)


def test_a_gravação_leve_guarda_as_palavras_da_anterior(projeto):
    _gravar(projeto)
    reaberto = ProjetoDeLivro.abrir(projeto.pasta)
    pagina = reaberto.carregar_modelo(0)
    assert "wrong" in reaberto.resumo.do_modelo(pagina, leve=True)["palavras"]
