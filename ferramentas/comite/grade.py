r"""KD-3 (SPEC-ocr-comite): a grade de conferência dos rótulos, em Qt.

    python ferramentas\comite\grade.py [--amostra ARQUIVO] [--pacote PASTA] [--origem PASTA]

Mostra, um por vez, os recortes de `amostra.jsonl` (`suspeitos.py`): o recorte ampliado, o
caractere que a pasta diz e as três classes mais prováveis do V1 fora da dobra. **Às cegas:**
a grade não diz se o recorte é suspeito, nem mostra as probabilidades.

Teclas:

- **Enter** ou **espaço**: a pasta está certa (`confirmar`);
- **1**, **2**, **3**: é a 1.ª, 2.ª ou 3.ª mais provável (`trocar`; se for a própria pasta, `confirmar`);
- **T**: é outro caractere, digitado (`trocar`);
- **D**: não é glifo, está cortado ou não dá para dizer (`descartar`);
- **Backspace**: volta ao anterior e apaga a decisão dele;
- **Esc**: fecha. Cada decisão já foi gravada; abrir de novo continua do primeiro sem decisão.

As decisões vão a `decisoes.jsonl`, ao lado da amostra: caminho, decisão, a classe nova na troca,
a classe da pasta e os segundos que o recorte ficou na tela. Só ids e decisões, sem imagem.
"""

from __future__ import annotations

import argparse
import datetime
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

DECISOES = ("confirmar", "trocar", "descartar")
AMPLIACAO = 8


class Sessao:
    """A fila da grade sem Qt: os itens, as decisões e o arquivo."""

    def __init__(self, itens: List[dict], destino: Path, pasta_do_caractere: Dict[str, str],
                 relogio=time.monotonic):
        self.itens = itens
        self.destino = destino
        self.pasta_do_caractere = pasta_do_caractere
        self.relogio = relogio
        self.decisoes: Dict[str, dict] = {}
        if destino.is_file():
            for linha in destino.read_text(encoding="utf-8").splitlines():
                if linha.strip():
                    d = json.loads(linha)
                    self.decisoes[d["caminho"]] = d
        self.atual = self._primeiro_sem_decisao()
        self._desde = relogio()

    def _primeiro_sem_decisao(self) -> int:
        for i, item in enumerate(self.itens):
            if item["caminho"] not in self.decisoes:
                return i
        return len(self.itens)

    @property
    def terminou(self) -> bool:
        return self.atual >= len(self.itens)

    @property
    def item(self) -> Optional[dict]:
        return None if self.terminou else self.itens[self.atual]

    def decidir(self, decisao: str, classe: Optional[str] = None) -> None:
        if self.terminou:
            return
        if decisao not in DECISOES:
            raise ValueError(decisao)
        item = self.itens[self.atual]
        if decisao == "trocar" and classe == item["classe"]:
            decisao, classe = "confirmar", None
        if decisao == "trocar" and not classe:
            raise ValueError("a troca pede a classe nova")
        agora = self.relogio()
        self.decisoes[item["caminho"]] = {
            "caminho": item["caminho"], "decisao": decisao,
            **({"classe": classe} if decisao == "trocar" else {}),
            "classe_da_pasta": item["classe"], "segundos": round(agora - self._desde, 2),
            "quando": datetime.datetime.now().isoformat(timespec="seconds")}
        self._gravar()
        self.atual = self._primeiro_sem_decisao()
        self._desde = agora

    def escolher_do_topo(self, posicao: int) -> None:
        topo = self.item["topo"] if self.item else []
        if 0 <= posicao < len(topo):
            self.decidir("trocar", topo[posicao][0])

    def trocar_por_caractere(self, texto: str) -> bool:
        """Troca pelo caractere digitado (ou pelo nome da pasta); falso se não houver classe."""
        texto = texto.strip()
        pasta = self.pasta_do_caractere.get(texto)
        if pasta is None and texto in self.pasta_do_caractere.values():
            pasta = texto
        if pasta is None:
            return False
        self.decidir("trocar", pasta)
        return True

    def voltar(self) -> None:
        anterior = (self.atual if not self.terminou else len(self.itens)) - 1
        while anterior >= 0 and self.itens[anterior]["caminho"] not in self.decisoes:
            anterior -= 1
        if anterior < 0:
            return
        del self.decisoes[self.itens[anterior]["caminho"]]
        self._gravar()
        self.atual = anterior
        self._desde = self.relogio()

    def _gravar(self) -> None:
        ordem = {item["caminho"]: i for i, item in enumerate(self.itens)}
        linhas = sorted(self.decisoes.values(), key=lambda d: ordem.get(d["caminho"], len(ordem)))
        temporario = self.destino.with_suffix(".tmp")
        temporario.write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in linhas),
                              encoding="utf-8", newline="\n")
        os.replace(temporario, self.destino)


def ler_amostra(caminho: Path) -> List[dict]:
    return [json.loads(linha) for linha in caminho.read_text(encoding="utf-8").splitlines()
            if linha.strip()]


def criar_janela(sessao: Sessao, origem: Path):
    """A janela Qt sobre a sessão."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFont, QImage, QPixmap
    from PySide6.QtWidgets import QInputDialog, QLabel, QVBoxLayout, QWidget

    class Grade(QWidget):
        def __init__(self):
            super().__init__()
            self.setWindowTitle("Grade de rótulos (KD-3)")
            self.progresso = QLabel()
            self.imagem = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
            self.imagem.setMinimumSize(64 * AMPLIACAO // 2, 64 * AMPLIACAO // 2)
            self.pasta = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
            self.pasta.setFont(QFont("Segoe UI", 28))
            self.opcoes = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
            self.opcoes.setFont(QFont("Segoe UI", 16))
            ajuda = QLabel("Enter: certo · 1/2/3: é essa · T: digitar · D: descartar · "
                           "Backspace: voltar · Esc: fechar")
            camada = QVBoxLayout(self)
            for w in (self.progresso, self.imagem, self.pasta, self.opcoes, ajuda):
                camada.addWidget(w)
            self.mostrar()

        def mostrar(self):
            feitos = len(sessao.decisoes)
            self.progresso.setText(f"{feitos} de {len(sessao.itens)} decididos")
            item = sessao.item
            if item is None:
                self.imagem.clear()
                self.pasta.setText("Fim da amostra. Pode fechar (Esc).")
                self.opcoes.setText("")
                return
            imagem = QImage(str(origem / item["caminho"]))
            if not imagem.isNull():
                escala = max(1, min(AMPLIACAO, 320 // max(1, imagem.width(), imagem.height())))
                self.imagem.setPixmap(QPixmap.fromImage(imagem).scaled(
                    imagem.width() * escala, imagem.height() * escala,
                    Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation))
            else:
                self.imagem.setText(f"(sem imagem: {item['caminho']})")
            self.pasta.setText(f"A pasta diz:  {item['caractere']}")
            self.opcoes.setText("   ".join(f"{k + 1}: {t[1]}" for k, t in enumerate(item["topo"])))

        def keyPressEvent(self, evento):
            tecla = evento.key()
            if tecla == Qt.Key.Key_Escape:
                self.close()
                return
            if tecla in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
                sessao.decidir("confirmar")
            elif tecla in (Qt.Key.Key_1, Qt.Key.Key_2, Qt.Key.Key_3):
                sessao.escolher_do_topo(tecla - Qt.Key.Key_1)
            elif tecla == Qt.Key.Key_D:
                sessao.decidir("descartar")
            elif tecla == Qt.Key.Key_Backspace:
                sessao.voltar()
            elif tecla == Qt.Key.Key_T and sessao.item is not None:
                texto, ok = QInputDialog.getText(self, "Outro caractere", "Qual é o caractere?")
                if ok and not sessao.trocar_por_caractere(texto):
                    self.opcoes.setText(f"Não há classe para {texto!r}.")
                    return
            else:
                super().keyPressEvent(evento)
                return
            self.mostrar()

    return Grade()


def main(argv=None) -> int:
    import empacotar as emp

    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--amostra", type=Path, default=None)
    analisador.add_argument("--pacote", type=Path, default=None)
    analisador.add_argument("--origem", type=Path, default=None)
    args = analisador.parse_args(argv)
    pacotes = sorted((emp.pasta_base() / "dados").glob("*/pacote.json"),
                     key=lambda p: p.stat().st_mtime)
    pasta_do_pacote = args.pacote or pacotes[-1].parent
    pacote = json.loads((pasta_do_pacote / "pacote.json").read_text(encoding="utf-8"))
    amostra = args.amostra or emp.pasta_base() / "kc4" / pacote["sha256_da_particao"] / "amostra.jsonl"
    pasta_do_caractere = {pacote["idx_to_char"][str(i)]: p for i, p in enumerate(pacote["pastas"])}
    sessao = Sessao(ler_amostra(amostra), amostra.with_name("decisoes.jsonl"), pasta_do_caractere)

    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv[:1])
    janela = criar_janela(sessao, args.origem or emp.pasta_de_origem())
    janela.resize(640, 560)
    janela.show()
    app.exec()
    print(f"{len(sessao.decisoes)} de {len(sessao.itens)} decididos; {sessao.destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
