r"""KL-1 (SPEC-ocr-comite): treina o leitor de linha (CRNN-CTC) no ambiente de treino.

    <venv-treino>\Scripts\python.exe ferramentas\comite\treinar_linhas.py
        [--reais PASTA] [--sinteticas PASTA ...] [--saida PASTA] [--epocas 12] [--retomar]
        [--larguras 64,128,256] [--forcar] [--sem-trava] [--cpu]

**A rede** é a do core (`core/linha_trainer.py`) com BatchNorm depois de cada convolução: três
convoluções (64, 128, 256) com dois `MaxPool` 2×2, a média na altura, um BiLSTM de 2 camadas × 128 e a camada linear para o alfabeto
mais o branco (índice 0). Entrada: cinza em [0, 1] com a **tinta alta** (`1 − pixel/255`), altura
48, largura livre; um passo de tempo a cada 4 colunas. `--larguras` muda os canais (a variante
leve, se o tempo por linha pedir). Sem o BatchNorm (`--sem-bn`, a do core como está), a perda
para em 3,4 e o CER de validação fica em 99 % nas 12 épocas; com ele e lote 16, um subconjunto
de 8 mil sintéticas já chega a 0,9 %.

**Os dados:** as linhas reais de treino (`linhas.py`), repetidas `--repetir-reais` vezes por
época, e as sintéticas (`sintetico_de_linhas.py`), todas, em lotes de largura parecida. A linha
curta demais para o CTC (menos de 4 colunas por caractere) é esticada até caber. Aumento no
GPU: contraste, brilho, ruído e estica horizontal de ±10 %.

**O marcador** (spec §8.1): cada glifo de xadrez com caixa (as do sintético e as de
`caixas_de_xadrez.py` nas reais) vira o marcador de `abbychess.comite.marcador` com chance
`--chance-do-marcador` (0,7), na imagem e no texto, a cada vez que a linha entra no lote. O
alfabeto ganha o caractere do marcador.

**A parada:** CER guloso nas linhas reais de validação (páginas inteiras, `linhas.py`), a cada
época, sem o marcador e com todos os glifos de xadrez marcados; grava o melhor pela média dos dois. Precisão mista (o CTC em `float32`), retomada por época e a trava de carga
com o vigia, como o `treinar.py`; a VRAM fica em metade da placa, com os segmentos expansíveis
do alocador (as larguras variáveis o fragmentam).

Sai em `--saida` (padrão `%LOCALAPPDATA%\AbbyChessCraft\comite\treinos\linha_crnn`):
`melhor.pt`, `ponto.pt` e `treino.json`.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import random
import sys
import time
from pathlib import Path
from typing import List, Optional, Sequence

import numpy as np

# As larguras variáveis fragmentam o alocador do CUDA: com segmentos expansíveis, a memória
# reservada fica perto da usada (a primeira rodada passou de 6 GB e o vigia a parou).
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

import torch  # noqa: E402
from torch import nn
from torch.nn import functional as F

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(RAIZ))

import linhas as ln  # noqa: E402
import trava  # noqa: E402
from abbychess.comite import ctc  # noqa: E402
from abbychess.comite import marcador as mc  # noqa: E402

PASSO = 4
FRACAO_DA_VRAM = 0.5
#: A chance de cada glifo de xadrez com caixa virar o marcador no treino. No app, os que os
#: votantes leem com verde viram; os outros chegam ao leitor como estão, e ele tem de lê-los.
CHANCE_DO_MARCADOR = 0.7
SAIDA_DO_VIGIA = 3


class Crnn(nn.Module):
    """A CRNN do core, com os canais das convoluções como parâmetro."""

    def __init__(self, classes: int, larguras: Sequence[int] = (64, 128, 256), oculta: int = 128,
                 normalizada: bool = True):
        super().__init__()
        a, b, c = larguras

        def conv(entrada: int, saida: int) -> list:
            camadas = [nn.Conv2d(entrada, saida, 3, padding=1, bias=not normalizada)]
            return camadas + ([nn.BatchNorm2d(saida)] if normalizada else []) + [nn.ReLU()]

        self.extrator = nn.Sequential(*conv(1, a), nn.MaxPool2d(2, 2), *conv(a, b), nn.MaxPool2d(2, 2),
                                      *conv(b, c))
        self.rnn = nn.LSTM(c, oculta, num_layers=2, bidirectional=True, dropout=0.2, batch_first=True)
        self.classificador = nn.Linear(2 * oculta, classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """`x`: (N, 1, 48, L) com a tinta alta. Saída: log-probabilidades (N, L/4, classes)."""
        x = self.extrator(x).mean(dim=2).transpose(1, 2)
        x, _ = self.rnn(x)
        return self.classificador(x).log_softmax(2)


# ----------------------------------------------------------------------
# Os dados
# ----------------------------------------------------------------------

class Linhas:
    """As linhas de um ou mais conjuntos, como (conjunto, índice), com o texto em ids.

    `chance`: a de cada glifo de xadrez com caixa (`xadrez` na linha) virar o marcador em
    `exemplo`; 1,0 marca todos, 0 nenhum."""

    def __init__(self, conjuntos: Sequence[dict], alfabeto: str, parte: str, chance: float = 0.0,
                 semente: int = 0):
        self.conjuntos = list(conjuntos)
        self.chance = chance
        self.sorteio = random.Random(semente)
        self.para_id = {c: i + 1 for i, c in enumerate(alfabeto)}
        self.itens = [(k, i) for k, conj in enumerate(self.conjuntos)
                      for i, r in enumerate(conj["linhas"]) if r.get("parte", "treino") == parte
                      and all(ch in self.para_id for ch in r["texto"])]

    def texto(self, item) -> str:
        k, i = item
        return self.conjuntos[k]["linhas"][i]["texto"]

    def largura(self, item) -> int:
        k, i = item
        return int(self.conjuntos[k]["largura"][i])

    def imagem(self, item) -> np.ndarray:
        k, i = item
        return ln.imagem_do_conjunto(self.conjuntos[k], i)

    def exemplo(self, item) -> tuple:
        """(imagem, texto), com os glifos de xadrez sorteados trocados pelo marcador."""
        k, i = item
        texto, imagem = self.texto(item), self.imagem(item)
        caixas = self.conjuntos[k]["linhas"][i].get("xadrez") or ()
        escolhidas = [c for c in caixas if self.chance >= 1.0 or self.sorteio.random() < self.chance]
        if escolhidas:
            imagem = mc.marcar(imagem, [tuple(c[1:]) for c in escolhidas])
            texto = mc.marcar_texto(texto, [c[0] for c in escolhidas])
        return imagem, texto


def lotes_por_largura(itens: Sequence, larguras: Sequence[int], lote: int, gerador: random.Random) -> List[list]:
    """Embaralha, ordena por largura em blocos de 50 lotes e corta: pouco acolchoamento."""
    ordem = list(range(len(itens)))
    gerador.shuffle(ordem)
    saida = []
    bloco = lote * 50
    for i in range(0, len(ordem), bloco):
        pedaco = sorted(ordem[i:i + bloco], key=lambda j: larguras[j])
        saida.extend([itens[j] for j in pedaco[k:k + lote]] for k in range(0, len(pedaco), lote))
    gerador.shuffle(saida)
    return saida


def montar_lote(dados: Linhas, itens: Sequence) -> tuple:
    """(imagens (N, 1, 48, L) com a tinta alta, alvos, comprimentos de entrada e de alvo, e os
    textos, com o marcador onde `dados.exemplo` o pôs)."""
    import cv2  # noqa: PLC0415

    imagens, alvos, de_alvo, textos = [], [], [], []
    for item in itens:
        imagem, texto = dados.exemplo(item)
        textos.append(texto)
        minimo = PASSO * (len(texto) + 2)
        if imagem.shape[1] < minimo:
            imagem = cv2.resize(imagem, (minimo, ln.ALTURA), interpolation=cv2.INTER_LINEAR)
        imagens.append(imagem)
        alvos.extend(dados.para_id[c] for c in texto)
        de_alvo.append(len(texto))
    largura = max(img.shape[1] for img in imagens)
    largura += (-largura) % PASSO
    lote = np.zeros((len(imagens), 1, ln.ALTURA, largura), dtype=np.float32)
    for i, img in enumerate(imagens):
        lote[i, 0, :, :img.shape[1]] = 1.0 - img.astype(np.float32) / 255.0
    de_entrada = [img.shape[1] // PASSO for img in imagens]
    return (torch.from_numpy(lote), torch.tensor(alvos, dtype=torch.long),
            torch.tensor(de_entrada, dtype=torch.long), torch.tensor(de_alvo, dtype=torch.long), textos)


def aumentar(x: torch.Tensor, de_entrada: torch.Tensor, gerador: torch.Generator) -> tuple:
    n = x.shape[0]
    d = x.device
    contraste = 0.8 + 0.4 * torch.rand(n, 1, 1, 1, generator=gerador, device=d)
    brilho = 0.06 * (torch.rand(n, 1, 1, 1, generator=gerador, device=d) - 0.5)
    x = (x * contraste + brilho + 0.03 * torch.randn(x.shape, generator=gerador, device=d)).clamp(0, 1)
    fator = float(0.9 + 0.2 * torch.rand(1, generator=gerador, device=d))
    largura = int(round(x.shape[-1] * fator / PASSO)) * PASSO
    if largura != x.shape[-1] and largura >= PASSO:
        x = F.interpolate(x, size=(x.shape[2], largura), mode="bilinear", align_corners=False)
        de_entrada = torch.clamp((de_entrada.float() * fator).floor().long(), min=1)
    return x, de_entrada


# ----------------------------------------------------------------------
# A medida
# ----------------------------------------------------------------------

def distancia(a: str, b: str) -> int:
    linha = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        nova = [i]
        for j, cb in enumerate(b, 1):
            nova.append(min(nova[-1] + 1, linha[j] + 1, linha[j - 1] + (ca != cb)))
        linha = nova
    return linha[-1]


def cer(lidos: Sequence[str], verdade: Sequence[str]) -> float:
    erros = sum(distancia(a, b) for a, b in zip(lidos, verdade))
    return erros / max(1, sum(len(b) for b in verdade))


def ler(modelo: nn.Module, dados: Linhas, itens: Sequence, alfabeto: str, dispositivo: str,
        lote: int = 32) -> tuple:
    """(o que a rede leu, a verdade de cada linha como `dados.exemplo` a deu)."""
    modelo.eval()
    lidos, verdade = [], []
    with torch.no_grad():
        for i in range(0, len(itens), lote):
            x, _a, de_entrada, _t, textos = montar_lote(dados, itens[i:i + lote])
            logp = modelo(x.to(dispositivo)).float().cpu().numpy()
            verdade.extend(textos)
            for j, n in enumerate(de_entrada.tolist()):
                lidos.append(ctc.gulosa(logp[j, :n], alfabeto)[0])
    return lidos, verdade


# ----------------------------------------------------------------------
# O treino
# ----------------------------------------------------------------------

def treinar(reais: dict, sinteticas: Sequence[dict], saida: Path, dispositivo: str = "cuda",
            epocas: int = 12, lote: int = 16, repetir_reais: int = 10, larguras=(64, 128, 256),
            retomar: bool = False, semente: int = 0, parar=None, aviso=print,
            normalizada: bool = True, lr: float = 1e-3, chance_do_marcador: float = CHANCE_DO_MARCADOR) -> dict:
    inicio = time.perf_counter()
    saida.mkdir(parents=True, exist_ok=True)
    alfabeto = reais["alfabeto"] if mc.MARCADOR in reais["alfabeto"] else reais["alfabeto"] + mc.MARCADOR
    random.seed(semente)
    torch.manual_seed(semente)
    gerador = random.Random(semente)
    gerador_t = torch.Generator(device=dispositivo).manual_seed(semente)
    treino = Linhas([reais, *sinteticas], alfabeto, "treino", chance=chance_do_marcador, semente=semente)
    validacao = Linhas([reais], alfabeto, "validacao")
    marcada = Linhas([reais], alfabeto, "validacao", chance=1.0)
    so_reais = [it for it in treino.itens if it[0] == 0]
    modelo = Crnn(len(alfabeto) + 1, larguras, normalizada=normalizada).to(dispositivo)
    otimizador = torch.optim.Adam(modelo.parameters(), lr=lr)
    agenda = torch.optim.lr_scheduler.CosineAnnealingLR(otimizador, T_max=epocas)
    criterio = nn.CTCLoss(blank=0, zero_infinity=True)
    mista = dispositivo.startswith("cuda")
    escalador = torch.amp.GradScaler("cuda", enabled=mista)
    historico, melhor, primeira = [], {"epoca": -1, "cer": 9.9}, 0
    ponto = saida / "ponto.pt"
    if retomar and ponto.is_file():
        estado = torch.load(ponto, map_location="cpu", weights_only=False)
        modelo.load_state_dict(estado["modelo"])
        otimizador.load_state_dict(estado["otimizador"])
        agenda.load_state_dict(estado["agenda"])
        historico, melhor, primeira = estado["historico"], estado["melhor"], estado["epoca"] + 1
        gerador.setstate(estado["gerador"])
        aviso(f"retomando da época {primeira + 1}")
    interrompido = None
    for epoca in range(primeira, epocas):
        t0 = time.perf_counter()
        itens = [it for it in treino.itens if it[0] != 0] + so_reais * repetir_reais
        larguras_dos_itens = [treino.largura(it) for it in itens]
        modelo.train()
        soma, passos = 0.0, 0
        for lote_de_itens in lotes_por_largura(itens, larguras_dos_itens, lote, gerador):
            if parar is not None and parar.is_set():
                interrompido = "vigia"
                break
            x, alvos, de_entrada, de_alvo, _textos = montar_lote(treino, lote_de_itens)
            x, de_entrada = aumentar(x.to(dispositivo), de_entrada, gerador_t)
            with torch.autocast(device_type="cuda", dtype=torch.float16, enabled=mista):
                logp = modelo(x)
            perda = criterio(logp.float().transpose(0, 1), alvos, de_entrada, de_alvo)
            otimizador.zero_grad(set_to_none=True)
            escalador.scale(perda).backward()
            escalador.unscale_(otimizador)
            nn.utils.clip_grad_norm_(modelo.parameters(), 5.0)
            escalador.step(otimizador)
            escalador.update()
            soma += float(perda.detach())
            passos += 1
        if interrompido:
            break
        agenda.step()
        lidos, verdade = ler(modelo, validacao, validacao.itens, alfabeto, dispositivo)
        lidos_m, verdade_m = ler(modelo, marcada, marcada.itens, alfabeto, dispositivo)
        registro = {"epoca": epoca + 1, "perda": round(soma / max(1, passos), 4),
                    "cer_validacao": round(cer(lidos, verdade), 5),
                    "cer_validacao_marcada": round(cer(lidos_m, verdade_m), 5),
                    "linha_exata": round(float(np.mean([a == b for a, b in zip(lidos, verdade)])), 4),
                    "segundos": round(time.perf_counter() - t0, 1)}
        historico.append(registro)
        aviso(json.dumps(registro, ensure_ascii=False))
        escolha = (registro["cer_validacao"] + registro["cer_validacao_marcada"]) / 2
        if escolha < melhor["cer"]:
            melhor = {"epoca": epoca + 1, "cer": round(escolha, 5), "cer_sem_marcador": registro["cer_validacao"],
                      "cer_marcada": registro["cer_validacao_marcada"],
                      "exemplos": [[a, b] for a, b in zip(lidos, verdade) if a != b][:30]}
            torch.save({"modelo": modelo.state_dict(), "alfabeto": alfabeto, "larguras": list(larguras),
                        "normalizada": normalizada, "epoca": epoca + 1, "marcador": mc.MARCADOR},
                       saida / "melhor.pt")
        torch.save({"modelo": modelo.state_dict(), "otimizador": otimizador.state_dict(),
                    "agenda": agenda.state_dict(), "historico": historico, "melhor": melhor,
                    "epoca": epoca, "gerador": gerador.getstate()}, ponto)
    resumo = {"alfabeto": alfabeto, "marcador": mc.MARCADOR, "chance_do_marcador": chance_do_marcador,
              "glifos_com_caixa": sum(len(treino.conjuntos[k]["linhas"][i].get("xadrez") or ()) for k, i in treino.itens),
              "larguras": list(larguras), "normalizada": normalizada, "lr": lr, "lote": lote, "classes_sha256": reais.get("classes_sha256"),
              "reais_de_treino": len(so_reais), "repetir_reais": repetir_reais,
              "sinteticas": len(treino.itens) - len(so_reais), "validacao": len(validacao.itens),
              "historico": historico, "melhor": melhor, "interrompido": interrompido,
              "gpu": torch.cuda.get_device_name(0) if mista else None, "torch": torch.__version__,
              "segundos": round(time.perf_counter() - inicio, 1),
              "terminado_em": datetime.datetime.now().isoformat(timespec="seconds")}
    (saida / "treino.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=1) + "\n",
                                       encoding="utf-8", newline="\n")
    return resumo


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    base = ln.pasta_base()
    analisador.add_argument("--reais", type=Path, default=base / "linhas" / "reais")
    analisador.add_argument("--sinteticas", type=Path, nargs="*", default=None)
    analisador.add_argument("--saida", type=Path, default=base / "treinos" / "linha_crnn")
    analisador.add_argument("--epocas", type=int, default=12)
    analisador.add_argument("--lote", type=int, default=16)
    analisador.add_argument("--lr", type=float, default=1e-3)
    analisador.add_argument("--sem-bn", action="store_true", help="a CRNN do core, sem BatchNorm")
    analisador.add_argument("--repetir-reais", type=int, default=10)
    analisador.add_argument("--chance-do-marcador", type=float, default=CHANCE_DO_MARCADOR,
                            help="0 treina sem o marcador")
    analisador.add_argument("--larguras", default="64,128,256")
    analisador.add_argument("--retomar", action="store_true")
    analisador.add_argument("--cpu", action="store_true")
    analisador.add_argument("--forcar", action="store_true")
    analisador.add_argument("--sem-trava", action="store_true")
    args = analisador.parse_args(argv)
    reais = ln.ler_conjunto(args.reais)
    pastas = args.sinteticas if args.sinteticas is not None else sorted((base / "linhas" / "sinteticas").glob("*"))
    sinteticas = [ln.ler_conjunto(p) for p in pastas]
    dispositivo = "cpu" if args.cpu else "cuda"
    larguras = tuple(int(v) for v in args.larguras.split(","))
    kwargs = dict(dispositivo=dispositivo, epocas=args.epocas, lote=args.lote,
                  repetir_reais=args.repetir_reais, larguras=larguras, retomar=args.retomar,
                  normalizada=not args.sem_bn, lr=args.lr, chance_do_marcador=args.chance_do_marcador)
    if args.sem_trava:
        resumo = treinar(reais, sinteticas, args.saida, **kwargs)
        return 0 if not resumo["interrompido"] else SAIDA_DO_VIGIA
    motivos = trava.podem_comecar(base, com_gpu=dispositivo == "cuda")
    if motivos and not args.forcar:
        print("não começo:\n  " + "\n  ".join(motivos), file=sys.stderr)
        return 1
    with trava.tomar("treino"):
        if dispositivo == "cuda":
            torch.cuda.set_per_process_memory_fraction(FRACAO_DA_VRAM)
        vigia = trava.Vigia(lambda: trava.medir(base))
        vigia.start()
        try:
            resumo = treinar(reais, sinteticas, args.saida, parar=vigia.parar, **kwargs)
        finally:
            vigia.encerrar()
    if resumo["interrompido"]:
        print(f"parado pelo vigia: {vigia.motivo}; --retomar continua", file=sys.stderr)
        return SAIDA_DO_VIGIA
    print(f"melhor época {resumo['melhor']['epoca']}: CER {resumo['melhor']['cer']}; {args.saida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
