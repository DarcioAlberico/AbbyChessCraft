r"""KL-1 (SPEC-ocr-comite): a grade de conferência do texto das linhas reais, em Qt.

    .venv\Scripts\python.exe ferramentas\comite\grade_de_linhas.py [--origem PASTA]

Mostra, uma por vez, as linhas que o `linhas.py` escolhe (treino e validação), com o gabarito do
manifesto original (não o do pacote, que já traz as correções): a imagem original,
o gabarito num campo que se edita e a leitura de uma CRNN **que não viu a linha**
(`ler_fora_da_dobra.py`), com as diferenças entre os dois marcadas em vermelho (um espaço que
muda aparece como `␣`; o que falta, como `‸`). **Primeiro vêm as linhas em que a leitura e o
gabarito discordam**, por página; depois as outras, que também podem ter erro (os dois sem a
mesma vírgula, por exemplo).

Teclas:

- **Enter**: grava o texto do campo. Igual ao gabarito, `certa`; diferente, `corrigida`;
- **Ctrl+L**: põe a leitura no campo (para aceitar com Enter ou editar antes);
- **Ctrl+G**: volta o gabarito ao campo;
- **Ctrl+D**: descarta a linha (cortada, ilegível, duas linhas numa);
- **Page Up**: volta à anterior e apaga a decisão dela;
- **Alt+K, Q, R, B, N, P**: põem ♔ ♕ ♖ ♗ ♘ ♙ no cursor (há também os botões, com † e ✝);
- **Esc**: fecha. Cada decisão já foi gravada; abrir de novo continua da primeira sem decisão.

As decisões vão a `linhas/grade/decisoes.jsonl`, em `%LOCALAPPDATA%` e **fora do git**: o texto
corrigido é texto de livro. O `linhas.py` as aplica ao refazer o pacote.
"""

from __future__ import annotations

import argparse
import datetime
import difflib
import html
import json
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(RAIZ))

import linhas as ln  # noqa: E402

DECISOES = ("certa", "corrigida", "descartar")
FIGURINAS_DAS_TECLAS = {"K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘", "P": "♙"}
BOTOES = "♔♕♖♗♘♙†✝"


def juntar_espacos(texto: str) -> str:
    return " ".join(texto.split())


def montar_fila(registros: List[dict], leituras: Dict[str, dict]) -> List[dict]:
    """Os itens da grade: as linhas em que a leitura discorda do gabarito primeiro, por página."""
    itens = []
    for r in registros:
        verdade = juntar_espacos(r["texto"])
        lida = leituras.get(r["nome"], {})
        leitura = lida.get("leitura")
        itens.append({"nome": r["nome"], "pagina": r["pagina"], "parte": r.get("parte"), "verdade": verdade,
                      "leitura": leitura, "confianca_minima": lida.get("confianca_minima"),
                      "discorda": leitura is not None and leitura != verdade})
    return sorted(itens, key=lambda i: (not i["discorda"], i["pagina"], i["nome"]))


def marcar_diferencas(base: str, outro: str) -> str:
    """`outro` em HTML, com o que difere de `base` em vermelho (`␣` no espaço, `‸` no que falta)."""
    partes = []
    for operacao, a0, a1, b0, b1 in difflib.SequenceMatcher(None, base, outro, autojunk=False).get_opcodes():
        if operacao == "equal":
            partes.append(html.escape(outro[b0:b1]))
            continue
        trecho = outro[b0:b1].replace(" ", "␣") if b1 > b0 else "‸"
        partes.append(f'<span style="color:#c00000;background:#ffe4e4">{html.escape(trecho)}</span>')
    return "".join(partes)


class SessaoDeLinhas:
    """A fila da grade sem Qt: os itens, as decisões e o arquivo."""

    def __init__(self, itens: List[dict], destino: Path, relogio=time.monotonic):
        self.itens = itens
        self.destino = destino
        self.relogio = relogio
        self.decisoes: Dict[str, dict] = {}
        if destino.is_file():
            for linha in destino.read_text(encoding="utf-8").splitlines():
                if linha.strip():
                    d = json.loads(linha)
                    self.decisoes[d["nome"]] = d
        self.atual = self._primeira_sem_decisao()
        self._desde = relogio()

    def _primeira_sem_decisao(self) -> int:
        return next((i for i, item in enumerate(self.itens) if item["nome"] not in self.decisoes), len(self.itens))

    @property
    def terminou(self) -> bool:
        return self.atual >= len(self.itens)

    @property
    def item(self) -> Optional[dict]:
        return None if self.terminou else self.itens[self.atual]

    @property
    def discordantes(self) -> int:
        return sum(i["discorda"] for i in self.itens)

    def gravar_texto(self, texto: str, fonte: str = "campo") -> None:
        """Enter: `certa` se o texto é o do gabarito, `corrigida` se não."""
        if self.terminou:
            return
        texto = juntar_espacos(texto)
        if not texto:
            raise ValueError("texto vazio: para tirar a linha, descarte")
        item = self.item
        if texto == item["verdade"]:
            self._decidir("certa")
        else:
            self._decidir("corrigida", texto=texto, igual_a_leitura=texto == item["leitura"], fonte=fonte)

    def descartar(self) -> None:
        if not self.terminou:
            self._decidir("descartar")

    def _decidir(self, decisao: str, **extra) -> None:
        item = self.item
        agora = self.relogio()
        self.decisoes[item["nome"]] = {"nome": item["nome"], "decisao": decisao, **extra,
                                       "gabarito": item["verdade"], "leitura_discordava": item["discorda"],
                                       "segundos": round(agora - self._desde, 2),
                                       "quando": datetime.datetime.now().isoformat(timespec="seconds")}
        self._gravar()
        self.atual = self._primeira_sem_decisao()
        self._desde = agora

    def voltar(self) -> None:
        anterior = (self.atual if not self.terminou else len(self.itens)) - 1
        while anterior >= 0 and self.itens[anterior]["nome"] not in self.decisoes:
            anterior -= 1
        if anterior < 0:
            return
        del self.decisoes[self.itens[anterior]["nome"]]
        self._gravar()
        self.atual = anterior
        self._desde = self.relogio()

    def _gravar(self) -> None:
        ordem = {item["nome"]: i for i, item in enumerate(self.itens)}
        linhas = sorted(self.decisoes.values(), key=lambda d: ordem.get(d["nome"], len(ordem)))
        self.destino.parent.mkdir(parents=True, exist_ok=True)
        temporario = self.destino.with_suffix(".tmp")
        temporario.write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in linhas),
                              encoding="utf-8", newline="\n")
        os.replace(temporario, self.destino)


def criar_janela(sessao: SessaoDeLinhas, origem: Path):  # noqa: C901 (a janela Qt, fora do app)
    """A janela Qt sobre a sessão."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFont, QImage, QKeySequence, QPixmap, QShortcut
    from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

    fonte_do_texto = QFont("Segoe UI", 17)
    fonte_do_texto.setFamilies(["Segoe UI", "Segoe UI Symbol"])

    class Grade(QWidget):
        def __init__(self):
            super().__init__()
            self.setWindowTitle("Grade das linhas (KL-1)")
            self.progresso = QLabel()
            self.imagem = QLabel(alignment=Qt.AlignmentFlag.AlignLeft)
            self.imagem.setMinimumHeight(90)
            self.gabarito = QLabel(textFormat=Qt.TextFormat.RichText)
            self.leitura = QLabel(textFormat=Qt.TextFormat.RichText)
            for rotulo in (self.gabarito, self.leitura):
                rotulo.setFont(fonte_do_texto)
                rotulo.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.campo = QLineEdit()
            self.campo.setFont(fonte_do_texto)
            self.campo.returnPressed.connect(self.enter)
            self.aviso = QLabel()
            botoes = QHBoxLayout()
            for simbolo in BOTOES:
                botao = QPushButton(simbolo)
                botao.setFont(fonte_do_texto)
                botao.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                botao.clicked.connect(lambda _c=False, s=simbolo: self.inserir(s))
                botoes.addWidget(botao)
            botoes.addStretch(1)
            ajuda = QLabel("Enter: grava o campo · Ctrl+L: a leitura no campo · Ctrl+G: o gabarito no campo · "
                           "Ctrl+D: descartar · Page Up: voltar · Alt+K/Q/R/B/N/P: figurinas · Esc: fechar")
            camada = QVBoxLayout(self)
            for w in (self.progresso, self.imagem, self.gabarito, self.leitura):
                camada.addWidget(w)
            camada.addWidget(self.campo)
            camada.addLayout(botoes)
            camada.addWidget(self.aviso)
            camada.addWidget(ajuda)
            atalhos = {"Ctrl+L": self.por_leitura, "Ctrl+G": self.por_gabarito, "Ctrl+D": self.descartar,
                       "PgUp": self.voltar, "Esc": self.close}
            atalhos.update({f"Alt+{t}": (lambda s=s: self.inserir(s)) for t, s in FIGURINAS_DAS_TECLAS.items()})
            for tecla, acao in atalhos.items():
                QShortcut(QKeySequence(tecla), self, activated=acao)
            self.mostrar()

        def inserir(self, simbolo: str):
            self.campo.insert(simbolo)
            self.campo.setFocus()

        def mostrar(self):
            n = len(sessao.itens)
            self.progresso.setText(f"{len(sessao.decisoes)} de {n} decididas · as {sessao.discordantes} "
                                   "primeiras são as em que a leitura discorda do gabarito")
            item = sessao.item
            self.aviso.setText("")
            if item is None:
                self.imagem.clear()
                self.gabarito.setText("Fim das linhas. Pode fechar (Esc).")
                self.leitura.setText("")
                self.campo.clear()
                return
            imagem = QImage(str(origem / item["nome"]))
            if imagem.isNull():
                self.imagem.setText(f"(sem imagem: {item['nome']})")
            else:
                largura = min(1500, max(imagem.width(), 1), imagem.width() * 120 // max(1, imagem.height()))
                self.imagem.setPixmap(QPixmap.fromImage(imagem).scaledToWidth(
                    largura, Qt.TransformationMode.SmoothTransformation))
            leitura = item["leitura"]
            self.gabarito.setText("Gabarito: " + (marcar_diferencas(leitura, item["verdade"]) if leitura is not None
                                                  else html.escape(item["verdade"])))
            self.leitura.setText("Leitura:  " + (marcar_diferencas(item["verdade"], leitura) if leitura is not None
                                                 else "(sem leitura)"))
            self.campo.setText(item["verdade"])
            self.campo.setFocus()
            self.setWindowTitle(f"Grade das linhas (KL-1) · página {item['pagina']} · {item['parte']}")

        def enter(self):
            try:
                sessao.gravar_texto(self.campo.text())
            except ValueError as erro:
                self.aviso.setText(str(erro))
                return
            self.mostrar()

        def por_leitura(self):
            if sessao.item is not None and sessao.item["leitura"] is not None:
                self.campo.setText(sessao.item["leitura"])

        def por_gabarito(self):
            if sessao.item is not None:
                self.campo.setText(sessao.item["verdade"])

        def descartar(self):
            sessao.descartar()
            self.mostrar()

        def voltar(self):
            sessao.voltar()
            self.mostrar()

    return Grade()


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    base = ln.pasta_base()
    analisador.add_argument("--origem", type=Path, default=base / "training_data" / "training_data_linhas")
    analisador.add_argument("--leituras", type=Path, default=base / "linhas" / "grade" / "leituras.json")
    analisador.add_argument("--decisoes", type=Path, default=base / "linhas" / "grade" / "decisoes.jsonl")
    args = analisador.parse_args(argv)
    registros = ln.escolher(ln.ler_manifesto(args.origem))
    leituras = json.loads(args.leituras.read_text(encoding="utf-8")) if args.leituras.is_file() else {}
    sessao = SessaoDeLinhas(montar_fila(registros, leituras), args.decisoes)

    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv[:1])
    janela = criar_janela(sessao, args.origem)
    janela.resize(1560, 420)
    janela.show()
    app.exec()
    print(f"{len(sessao.decisoes)} de {len(sessao.itens)} decididas; {sessao.destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
