"""A marca automática do espaço: o espaço que a cauda do itálico esconde ("thatyou", Yusupov
p. 1738), medido pela tinta na leitura, guardado na página e aplicado no Documento.

A página sintética: uma linha de letras de tinta cheia, e um "y" cuja cauda desce para a
esquerda por baixo da letra anterior. De box a box a lacuna é a de dentro da palavra; na faixa
da letra baixa, a do espaço."""
from __future__ import annotations

import numpy as np
from core.box_model import BoxEntry
from PIL import Image

from abbychess import arrumacao, efeitos, texto
from abbychess import servidor_de_leitura as sl
from abbychess.modelo import Box, Decisoes, Pagina, gid_de
from abbychess.pagina_em_json import pagina_de_json, pagina_para_json

BASE, ALTURA_DO_X, LARGURA, DENTRO, ESPACO = 100, 20, 14, 3, 14


def _linha(com_o_rabo: bool = True):
    """"see the thatyou ago": os boxes e a imagem. O "y" de "you" tem o box colado no "t"
    (lacuna `DENTRO`) e a tinta, na faixa baixa, só depois do espaço."""
    imagem = np.full((160, 600), 255, np.uint8)
    boxes, x = [], 20
    for palavra in ("see", "the", "thatyou", "ago"):
        for char in palavra:
            if char == "y" and com_o_rabo:
                box = BoxEntry("y", x, BASE - ALTURA_DO_X, x + LARGURA + ESPACO, BASE + 12,
                               source="net", confidence=0.95)
                imagem[BASE - ALTURA_DO_X:BASE, x + ESPACO:x + ESPACO + LARGURA] = 0   # o corpo
                imagem[BASE:BASE + 12, x:x + ESPACO] = 0                              # a cauda
            else:
                topo = BASE - (32 if char in "th" else ALTURA_DO_X)
                box = BoxEntry(char, x, topo, x + LARGURA, BASE, source="net", confidence=0.95)
                imagem[topo:BASE, x:x + LARGURA] = 0
            boxes.append(box)
            x = box.x2 + DENTRO
        x += ESPACO - DENTRO
    return Image.fromarray(imagem), boxes


def _indice_do_y(boxes):
    return next(i for i, b in enumerate(boxes) if b.char == "y")


def test_a_cauda_do_y_italico_nao_esconde_o_espaco():
    imagem, boxes = _linha()
    assert efeitos.espacos_do_italico(imagem, boxes, [True] * len(boxes)) == [_indice_do_y(boxes)]


def test_no_romano_nada_muda():
    imagem, boxes = _linha()
    assert efeitos.espacos_do_italico(imagem, boxes, [False] * len(boxes)) == []
    assert efeitos.espacos_do_italico(imagem, boxes, [None] * len(boxes)) == []


def test_sem_espaco_na_tinta_nao_marca():
    imagem, boxes = _linha(com_o_rabo=False)
    assert efeitos.espacos_do_italico(imagem, boxes, [True] * len(boxes)) == []


def test_a_letra_perdida_no_meio_nao_e_espaco():
    imagem, boxes = _linha()
    t, y = boxes[_indice_do_y(boxes) - 1], boxes[_indice_do_y(boxes)]
    perdida = BoxEntry("", t.x2 - 2, BASE - ALTURA_DO_X, y.x1 + 6, BASE, source="", confidence=0.0)
    assert efeitos.espacos_do_italico(imagem, boxes + [perdida],
                                      [True] * len(boxes) + [None]) == []


def _pagina(boxes) -> Pagina:
    pagina = Pagina(pid=3, indice=3)
    pagina.boxes = [Box(gid_de(3, k), b) for k, b in enumerate(boxes)]
    pagina.proximo_n = len(boxes)
    return pagina


def _palavras(pagina) -> str:
    documento = texto.montar(pagina)
    return " ".join("".join(documento.chars.get(g, "") for g in p.gids)
                    for bloco in documento.blocos for linha in bloco.linhas for p in linha.palavras)


def test_o_documento_parte_na_marca_e_a_juncao_do_usuario_vale_mais():
    _imagem, boxes = _linha()
    pagina = _pagina(boxes)
    assert _palavras(pagina) == "see the thatyou ago"
    gid_do_y = pagina.boxes[_indice_do_y(boxes)].gid
    pagina.espacos = frozenset({gid_do_y})
    assert _palavras(pagina) == "see the that you ago"
    gid_do_t = pagina.boxes[_indice_do_y(boxes) - 1].gid
    pagina.decisoes = Decisoes(juncoes=frozenset({(gid_do_t, gid_do_y)}))
    assert _palavras(pagina) == "see the thatyou ago"


def test_a_marca_vai_ao_json_so_quando_ha_e_so_dos_glifos_guardados():
    _imagem, boxes = _linha()
    pagina = _pagina(boxes)
    assert "espacos" not in pagina_para_json(pagina)
    gid_do_y = pagina.boxes[_indice_do_y(boxes)].gid
    pagina.espacos = frozenset({gid_do_y, gid_de(3, 999)})     # o segundo não existe mais
    bruto = pagina_para_json(pagina)
    assert bruto["espacos"] == [gid_do_y]
    assert pagina_de_json(bruto).espacos == frozenset({gid_do_y})


def test_a_leitura_marca_pelo_lugar_e_a_releitura_refaz():
    _imagem, boxes = _linha()
    pagina = _pagina([])
    y = _indice_do_y(boxes)
    lida = sl.PaginaLida(list(boxes), [None] * len(boxes), [], None, espacos=[y])
    arrumacao.aplicar_lida(pagina, lida, "en")
    marcado = next(b.gid for b in pagina.boxes if b.entry.char == "y")
    assert pagina.espacos == frozenset({marcado})
    relida = sl.PaginaLida([BoxEntry(b.char, b.x1, b.y1, b.x2, b.y2, source="net", confidence=0.95)
                            for b in boxes], [None] * len(boxes), [], None)
    arrumacao.aplicar_lida(pagina, relida, "en")
    assert pagina.espacos == frozenset()


def test_juntar_as_palavras_tira_a_marca():
    from abbychess import sessao

    _imagem, boxes = _linha()
    pagina = _pagina(boxes)
    k = _indice_do_y(boxes)
    gid_do_t, gid_do_y = pagina.boxes[k - 1].gid, pagina.boxes[k].gid
    pagina.espacos = frozenset({gid_do_y})
    sessao._juntar_as_palavras(pagina, [(gid_do_t, gid_do_y)])
    assert pagina.espacos == frozenset()
    assert _palavras(pagina) == "see the thatyou ago"


def test_o_desfazer_guarda_a_marca():
    from abbychess import historico

    assert "espacos" in historico.CAMPOS
    assert historico._vazio("espacos") == frozenset()
