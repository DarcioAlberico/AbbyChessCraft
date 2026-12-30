"""O glifo sem leitura completado pela palavra (`letra_pela_palavra.completar_os_nao_lidos`).

No vol. 7 do Yusupov, "wr□ng" (o "o" itálico abaixo do limiar da rede) e "Dia□am" (o "gr"
colado num box só). Vale o palpite da rede que faz uma palavra do dicionário que a página já
leu inteira; só o dicionário daria "wur" no lugar de "Your"."""
from __future__ import annotations

from core.box_model import BoxEntry

from abbychess import letra_pela_palavra as lp

LARGURA, ALTURA = 10, 20


def _linha(texto: str, y: int) -> list:
    """Boxes de uma linha; "□" é o glifo sem leitura, "▯" o largo (duas letras coladas)."""
    boxes, x = [], 10
    for c in texto:
        if c == " ":
            x += 12
            continue
        largura = 2 * LARGURA + 1 if c == "▯" else LARGURA
        boxes.append(BoxEntry("" if c in "□▯" else c, x, y, x + largura, y + ALTURA, 0.99, "neural"))
        x += largura + 1
    return boxes


#: Texto inglês bastante para o idioma da página, com as palavras que a página já leu.
_CONTEXTO = ["the exercises which you got wrong are on the next page",
             "read the chapter again and repeat the exercises",
             "Diagram 2 shows the position after the move"]


def _pagina(alvo: str, contexto=_CONTEXTO) -> list:
    boxes = _linha(alvo, 10)
    for k, linha in enumerate(contexto, start=1):
        boxes += _linha(linha, 10 + 40 * k)
    return boxes


def _ver(palpites):
    """O que a rede "vê": uma lista de dicionários por parte, na ordem das partes pedidas."""
    def ver(partes):
        return [palpites[len(partes)][k] for k in range(len(partes))]
    return ver


def _cortar(entry):
    meio = (entry.x1 + entry.x2) // 2
    return [BoxEntry("", entry.x1, entry.y1, meio, entry.y2), BoxEntry("", meio + 1, entry.y1, entry.x2, entry.y2)]


def _sem_corte(entry):
    return [entry]


def _texto(boxes) -> str:
    return "".join(b.char for b in boxes[:5])


def test_o_o_itálico_de_wrong_é_completado():
    boxes = _pagina("wr□ng")
    vazio = boxes[2]
    feitos = lp.completar_os_nao_lidos(boxes, (), _ver({1: [{"o": 0.5, "a": 0.04, "u": 0.03}]}),
                                       _sem_corte)
    assert feitos == 1
    assert _texto(boxes) == "wrong"
    assert boxes[2].confidence == 0.5 and boxes[2].source == "neural"
    assert vazio.char == ""                         # a leitura vai numa cópia do box


def test_só_o_dicionário_não_basta_a_página_precisa_ter_lido_a_palavra():
    boxes = _pagina("wr□ng", contexto=[c.replace("wrong", "fine") for c in _CONTEXTO])
    assert lp.completar_os_nao_lidos(boxes, (), _ver({1: [{"o": 0.5}]}), _sem_corte) == 0
    assert boxes[2].char == ""


def test_o_par_colado_vira_dois_boxes_e_as_paralelas_acompanham():
    boxes = _pagina("Dia▯am")
    negritos = [None] * len(boxes)
    italicos = [False] * len(boxes)
    italicos[3] = True
    ver = _ver({1: [{"q": 0.6}], 2: [{"g": 0.97, "q": 0.02}, {"r": 0.98}]})
    assert lp.completar_os_nao_lidos(boxes, (negritos, italicos), ver, _cortar) == 1
    assert "".join(b.char for b in boxes[:7]) == "Diagram"
    assert len(negritos) == len(italicos) == len(boxes)
    assert italicos[3:5] == [True, True]


def test_duas_palavras_quase_iguais_ficam_para_a_revisão():
    contexto = _CONTEXTO + ["the rang and the ring"]
    boxes = _pagina("r□ng", contexto=contexto)
    assert lp.completar_os_nao_lidos(boxes, (), _ver({1: [{"a": 0.4, "i": 0.3}]}), _sem_corte) == 0


def test_o_palpite_fraco_fica_para_a_revisão():
    boxes = _pagina("wr□ng")
    assert lp.completar_os_nao_lidos(boxes, (), _ver({1: [{"o": 0.05}]}), _sem_corte) == 0


def test_o_mantido_à_mão_e_a_palavra_com_algarismo_ficam():
    boxes = _pagina("wr□ng")
    assert lp.completar_os_nao_lidos(boxes, (), _ver({1: [{"o": 0.9}]}), _sem_corte,
                                     fora={id(boxes[2])}) == 0
    boxes = _pagina("w2□ng")
    assert lp.completar_os_nao_lidos(boxes, (), _ver({1: [{"o": 0.9}]}), _sem_corte) == 0
