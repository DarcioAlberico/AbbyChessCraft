r"""KT-2 (SPEC-ocr-comite): o treinador único dos votantes de glifo.

Roda no ambiente de treino (`.venv-treino`, torch com CUDA):

    <venv-treino>\Scripts\python.exe ferramentas\comite\treinar.py --config ferramentas\comite\configs\v1.yaml
        [--pacote PASTA] [--saida PASTA] [--retomar] [--reproduzir] [--epocas N] [--cpu]
        [--forcar] [--sem-trava]

**O que a configuração diz** (`configs/<votante>.yaml`): arquitetura (`redes.py`), receita,
aumento, perda, otimizador, agenda, lote, épocas, paciência, amostragem, saco e semente.

**Como treina.**
- **Os dados na VRAM:** a receita inteira (`uint8`, 0,2 GB para 200 mil recortes) e os rótulos
  vão de uma vez para o dispositivo; o sorteio e o aumento rodam lá, em lote, sem `DataLoader`
  nem processos filhos (o `spawn` do Windows reimporta o torch CUDA em cada um, KD-5).
- **O sorteio por época** é o do core no modo `sqrt` (`pesos_de_amostragem`: peso 1/√n por
  classe e teto de 50 repetições, uma época = tantos sorteios quanto recortes de treino), ou,
  no modo `teto_piso`, até `teto` recortes por classe e pelo menos `piso` (KD-4).
- **O aumento `core`** repete `apply_random_augmentation` do core no GPU, com as mesmas
  probabilidades e faixas (1/9 dos sorteios intactos; rotação de ±15°, deslocamento de ±3 px,
  ruído σ = 15, escala de 0,8 a 1,2, erosão ou dilatação 2×2, brilho de ±30). Difere em duas
  coisas, declaradas no cartão: a rotação, o deslocamento e a escala viram uma transformação só
  (o core reamostra a cada passo), e tudo é `float`, sem arredondar a `uint8` entre os passos.
- **O aumento declarado por votante** (KV-1): `aumento` é um nome (`core`, `nenhum`) ou um
  dicionário com `base` e o que muda nela (`rotacao`, `deslocamento`, `escala`, `ruido`,
  `brilho`, `morfologia`, `borrao`, `desbotar` e as probabilidades `p_*`). Com `protegidos`,
  as classes `. , ' · ° - — _` não mudam de escala nem de altura (CA-KV1.3). Com `sauvola_k`
  (o V3), o treino parte do `r32e`, aumenta no cinza e binariza por Sauvola com o `k` sorteado
  por recorte; a validação usa a receita da configuração, como o app.
- **A perda:** `entropia` (com `suavizacao`), `focal` (`gama`) ou `arcface` (`margem`;
  classes com menos de `minimo` recortes de treino ficam sem cabeça própria: o k-NN as cobre).
- **O saco** (bagging estratificado, KV-1): `saco: {fracao, minimo_de_recortes,
  minimo_de_grupos}` treina em `fracao` dos grupos de estilo do treino, sorteados pela semente;
  classes com menos de `minimo_de_recortes` recortes ou de `minimo_de_grupos` grupos entram
  inteiras. O que o saco deixa de fora não conta como classe vista.
- **Precisão mista** no GPU; **parada antecipada** pela macro-F1 da validação interna (paciência
  da configuração); o modelo gravado é o da melhor época.
- **Retomada:** o ponto (pesos, otimizador, agenda, histórico e os estados dos geradores) é
  gravado a cada época; `--retomar` continua de onde parou (CA-KT2.2).
- **`--reproduzir`:** `cudnn.deterministic`, algoritmos determinísticos e o espaço do cuBLAS
  fixo (CA-KT2.1).
- **A trava de carga e o vigia** (`trava.py`): sem a trava, ou com outra carga, não começa; se a
  RAM, o commit ou a VRAM caem, sai com o motivo (código 3). O ponto é o da última época
  completa: `--retomar` refaz a época interrompida.

Sai em `--saida` (padrão `%LOCALAPPDATA%\AbbyChessCraft\comite\treinos\<votante>`):
`melhor.pt`, `ponto.pt`, `treino.json` (configuração, pacote, tempos, histórico, métricas).
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import random
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import numpy as np
import torch
import yaml
from torch.nn import functional as F

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import redes  # noqa: E402
import trava  # noqa: E402

TETO_DE_REPETICAO = 50.0
FRACAO_SEM_AUMENTO = 1.0 / 9.0
RARA = 20
SAIDA_DO_VIGIA = 3


def pasta_base() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "AbbyChessCraft" / "comite"


def ler_config(caminho: Path) -> dict:
    config = yaml.safe_load(Path(caminho).read_text(encoding="utf-8"))
    faltam = [c for c in ("votante", "arquitetura", "receita", "lote", "epocas", "semente")
              if c not in config]
    if faltam:
        raise ValueError(f"configuração sem {', '.join(faltam)}: {caminho}")
    config.setdefault("perda", {"nome": "entropia"})
    config.setdefault("otimizador", {"nome": "adam", "lr": 1e-3})
    config.setdefault("agenda", {"nome": "step", "passo": 7, "gama": 0.5})
    config.setdefault("amostragem", {"modo": "sqrt", "teto_de_repeticao": TETO_DE_REPETICAO})
    config.setdefault("aumento", "core")
    config.setdefault("paciencia", 5)
    return config


# ----------------------------------------------------------------------
# O sorteio por época
# ----------------------------------------------------------------------

def pesos_de_amostragem(contagens, rotulos, teto: float = TETO_DE_REPETICAO) -> np.ndarray:
    """`core.neural_trainer.pesos_de_amostragem` no modo `sqrt`: 1/√n por classe e o teto de
    repetições esperadas por amostra, iterado até estabilizar."""
    n = np.maximum(np.asarray(contagens, dtype=np.float64), 1.0)
    pesos = (1.0 / np.sqrt(n))[np.asarray(rotulos, dtype=np.int64)]
    if teto and teto > 0 and len(pesos):
        for _ in range(50):
            excesso = (pesos / pesos.sum() * len(pesos)) / teto
            if excesso.max() <= 1.0 + 1e-9:
                break
            pesos = np.where(excesso > 1.0, pesos / excesso, pesos)
    return pesos


def sorteio_teto_piso(rotulos: np.ndarray, teto: int, piso: int,
                      gerador: np.random.Generator) -> np.ndarray:
    """KD-4: por classe, até `teto` recortes sem repetição; abaixo de `piso`, repete até ele."""
    escolhidos = []
    for classe in np.unique(rotulos):
        indices = np.flatnonzero(rotulos == classe)
        if len(indices) >= teto:
            escolhidos.append(gerador.choice(indices, teto, replace=False))
        elif len(indices) >= piso:
            escolhidos.append(indices)
        else:
            escolhidos.append(np.concatenate([indices, gerador.choice(indices, piso - len(indices))]))
    saida = np.concatenate(escolhidos) if escolhidos else np.zeros(0, dtype=np.int64)
    gerador.shuffle(saida)
    return saida


def sortear_epoca(rotulos: np.ndarray, amostragem: dict, gerador: np.random.Generator) -> np.ndarray:
    """Os índices (no treino) de uma época, na ordem dos lotes."""
    modo = amostragem.get("modo", "sqrt")
    if modo == "sqrt":
        contagens = np.bincount(rotulos)
        pesos = pesos_de_amostragem(contagens, rotulos,
                                    amostragem.get("teto_de_repeticao", TETO_DE_REPETICAO))
        return gerador.choice(len(rotulos), size=len(rotulos), replace=True, p=pesos / pesos.sum())
    if modo == "teto_piso":
        return sorteio_teto_piso(rotulos, int(amostragem.get("teto", 4000)),
                                 int(amostragem.get("piso", 300)), gerador)
    if modo == "nenhum":
        return gerador.permutation(len(rotulos))
    raise ValueError(f"modo de amostragem desconhecido: {modo!r}")


# ----------------------------------------------------------------------
# O aumento no dispositivo
# ----------------------------------------------------------------------

BASE_CORE = {"sem_aumento": FRACAO_SEM_AUMENTO, "rotacao": 15.0, "p_rotacao": 0.7,
             "deslocamento": 3, "p_deslocamento": 0.6, "escala": (0.8, 1.2), "p_escala": 0.5,
             "ruido": 15.0, "p_ruido": 0.5, "morfologia": 0.4, "brilho": 30, "p_brilho": 0.5,
             "borrao": 0.0, "desbotar": 0.0}
# Documento: giro pequeno, borrão, tinta desbotada e ruído, para o V4.
BASE_DOCUMENTO = {**BASE_CORE, "rotacao": 5.0, "p_rotacao": 0.5, "deslocamento": 2,
                  "escala": (0.85, 1.15), "ruido": 20.0, "borrao": 0.3, "desbotar": 0.3}
BASES_DE_AUMENTO = {"core": BASE_CORE, "documento": BASE_DOCUMENTO}
PROTEGIDOS = frozenset(".,'·°-—_")


def parametros_do_aumento(aumento) -> Optional[dict]:
    """O nome ou o dicionário da configuração vira os parâmetros (None: sem aumento)."""
    if aumento == "nenhum":
        return None
    if isinstance(aumento, str):
        if aumento not in BASES_DE_AUMENTO:
            raise ValueError(f"aumento desconhecido: {aumento!r}")
        return dict(BASES_DE_AUMENTO[aumento])
    base = aumento.get("base", "core")
    if base not in BASES_DE_AUMENTO:
        raise ValueError(f"aumento desconhecido: {base!r}")
    desconhecidos = set(aumento) - set(BASE_CORE) - {"base", "protegidos", "sauvola_k"}
    if desconhecidos:
        raise ValueError(f"aumento com chaves desconhecidas: {sorted(desconhecidos)}")
    return {**BASES_DE_AUMENTO[base], **{k: v for k, v in aumento.items() if k != "base"}}


def aumentar(x: torch.Tensor, gerador: torch.Generator, p: dict,
             fixos: Optional[torch.Tensor] = None) -> torch.Tensor:
    """O aumento em lote. `x`: (N, 1, 32, 32) em [0, 1], fundo 1. `fixos`: os recortes que não
    mudam de escala nem de altura (a pontuação, CA-KV1.3)."""
    n, dispositivo = x.shape[0], x.device

    def sorte(p_de_aplicar: float) -> torch.Tensor:
        return torch.rand(n, generator=gerador, device=dispositivo) < p_de_aplicar

    def uniforme(a: float, b: float) -> torch.Tensor:
        return a + (b - a) * torch.rand(n, generator=gerador, device=dispositivo)

    zeros = torch.zeros(n, device=dispositivo)
    mexe = ~(torch.rand(n, generator=gerador, device=dispositivo) < p["sem_aumento"])
    angulo = torch.where(sorte(p["p_rotacao"]) & mexe, uniforme(-p["rotacao"], p["rotacao"]), zeros)
    desloca = sorte(p["p_deslocamento"]) & mexe
    d = int(p["deslocamento"])
    dx = torch.where(desloca, torch.randint(-d, d + 1, (n,), generator=gerador, device=dispositivo).float(), 0.0)
    dy = torch.where(desloca, torch.randint(-d, d + 1, (n,), generator=gerador, device=dispositivo).float(), 0.0)
    escala = torch.where(sorte(p["p_escala"]) & mexe, uniforme(*p["escala"]), torch.ones(n, device=dispositivo))
    if fixos is not None:
        escala = torch.where(fixos, torch.ones_like(escala), escala)
        dy = torch.where(fixos, torch.zeros_like(dy), dy)
    # A ida no espaço centrado: rotação, depois deslocamento, depois escala pelo centro (a ordem
    # do core). O grid_sample quer a volta (saída -> entrada), em coordenadas normalizadas.
    rad = angulo * math.pi / 180.0
    cos, sen = torch.cos(rad), torch.sin(rad)
    lado = x.shape[-1]
    ida = torch.zeros(n, 3, 3, device=dispositivo)
    ida[:, 0, 0], ida[:, 0, 1] = escala * cos, escala * sen
    ida[:, 1, 0], ida[:, 1, 1] = -escala * sen, escala * cos
    ida[:, 0, 2], ida[:, 1, 2] = escala * dx * 2 / lado, escala * dy * 2 / lado
    ida[:, 2, 2] = 1.0
    volta = torch.linalg.inv(ida)[:, :2, :]
    grade = F.affine_grid(volta, list(x.shape), align_corners=False)
    movido = 1.0 - F.grid_sample(1.0 - x, grade, mode="bilinear", padding_mode="zeros",
                                 align_corners=False)
    geometria = ((angulo != 0) | desloca | (escala != 1)).view(n, 1, 1, 1)
    y = torch.where(geometria, movido, x)
    if p["borrao"]:
        borrado = F.avg_pool2d(F.pad(y, (1, 1, 1, 1), mode="replicate"), 3, 1)
        y = torch.where((sorte(p["borrao"]) & mexe).view(n, 1, 1, 1), borrado, y)
    if p["desbotar"]:
        fator = torch.where(sorte(p["desbotar"]) & mexe, uniforme(0.5, 0.9), torch.ones(n, device=dispositivo))
        y = 1.0 - (1.0 - y) * fator.view(n, 1, 1, 1)
    ruido = (sorte(p["p_ruido"]) & mexe).view(n, 1, 1, 1)
    y = torch.where(ruido, y + torch.randn(y.shape, generator=gerador, device=dispositivo) * (p["ruido"] / 255), y)
    y = y.clamp(0.0, 1.0)
    morfologia = (sorte(p["morfologia"]) & mexe).view(n, 1, 1, 1)
    erode = (torch.rand(n, generator=gerador, device=dispositivo) > 0.5).view(n, 1, 1, 1)
    acolchoado = F.pad(y, (1, 0, 1, 0), mode="replicate")
    minimo = -F.max_pool2d(-acolchoado, 2, 1)
    maximo = F.max_pool2d(acolchoado, 2, 1)
    y = torch.where(morfologia, torch.where(erode, minimo, maximo), y)
    b = int(p["brilho"])
    brilho = torch.where(sorte(p["p_brilho"]) & mexe,
                         torch.randint(-b, b + 1, (n,), generator=gerador, device=dispositivo).float() / 255,
                         0.0).view(n, 1, 1, 1)
    return (y + brilho).clamp(0.0, 1.0)


def aumentar_core(x: torch.Tensor, gerador: torch.Generator) -> torch.Tensor:
    """`apply_random_augmentation` do core em lote (o aumento do V1)."""
    return aumentar(x, gerador, BASE_CORE)


def sauvola_em_lote(x: torch.Tensor, k: torch.Tensor, janela: int = 15, r: float = 128.0) -> torch.Tensor:
    """A Sauvola de `entrada.sauvola` em lote, com um `k` por recorte (`x` em [0, 1]; a borda
    espelhada sem repetir a beira, que difere do OpenCV só na moldura de 7 pixels)."""
    f = x * 255.0
    meio = janela // 2
    acolchoado = F.pad(f, (meio, meio, meio, meio), mode="reflect")
    media = F.avg_pool2d(acolchoado, janela, 1)
    quadrado = F.avg_pool2d(acolchoado * acolchoado, janela, 1)
    desvio = torch.sqrt(torch.clamp(quadrado - media * media, min=0.0))
    limiar = media * (1.0 + k.view(-1, 1, 1, 1) * (desvio / r - 1.0))
    return (f > limiar).float()




# ----------------------------------------------------------------------
# As métricas
# ----------------------------------------------------------------------

def metricas(verdade: np.ndarray, previsto: np.ndarray, num_classes: int,
             raras: Sequence[int] = ()) -> dict:
    """Acerto, macro-F1 e revocação por classe (só as classes presentes na verdade), a macro das
    raras e as 30 confusões principais."""
    if len(verdade) == 0:
        return {"n": 0, "acerto": None, "macro_f1": None, "macro_revocacao": None,
                "macro_revocacao_raras": None, "revocacao": {}, "confusoes": []}
    vp = np.bincount(verdade[verdade == previsto], minlength=num_classes).astype(np.float64)
    reais = np.bincount(verdade, minlength=num_classes).astype(np.float64)
    ditas = np.bincount(previsto, minlength=num_classes).astype(np.float64)
    presentes = np.flatnonzero(reais > 0)
    revocacao = vp[presentes] / reais[presentes]
    precisao = np.divide(vp[presentes], ditas[presentes], out=np.zeros(len(presentes)),
                         where=ditas[presentes] > 0)
    f1 = np.divide(2 * precisao * revocacao, precisao + revocacao, out=np.zeros(len(presentes)),
                   where=(precisao + revocacao) > 0)
    raras_presentes = [i for i, c in enumerate(presentes) if c in set(raras)]
    erros = Counter(zip(verdade[verdade != previsto].tolist(), previsto[verdade != previsto].tolist()))
    return {"n": int(len(verdade)), "acerto": round(float((verdade == previsto).mean()), 6),
            "macro_f1": round(float(f1.mean()), 6),
            "macro_revocacao": round(float(revocacao.mean()), 6),
            "macro_revocacao_raras": (round(float(revocacao[raras_presentes].mean()), 6)
                                      if raras_presentes else None),
            "revocacao": {int(c): round(float(r), 4) for c, r in zip(presentes, revocacao)},
            "confusoes": [[int(a), int(b), n] for (a, b), n in erros.most_common(30)]}


def prever(modelo: torch.nn.Module, x: torch.Tensor, lote: int = 4096) -> np.ndarray:
    modelo.eval()
    saidas = []
    with torch.no_grad():
        for i in range(0, len(x), lote):
            entrada = x[i:i + lote].float().div_(255.0).unsqueeze(1)
            saidas.append(modelo(entrada).argmax(1).cpu())
    return torch.cat(saidas).numpy() if saidas else np.zeros(0, dtype=np.int64)


# ----------------------------------------------------------------------
# O ponto de retomada
# ----------------------------------------------------------------------

def estado_dos_geradores(gerador_np: np.random.Generator, gerador_t: torch.Generator) -> dict:
    return {"python": random.getstate(), "numpy_global": np.random.get_state(),
            "numpy": gerador_np.bit_generator.state, "torch": torch.get_rng_state(),
            "torch_cuda": torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None,
            "lote": gerador_t.get_state()}


def restaurar_geradores(estado: dict, gerador_np: np.random.Generator,
                        gerador_t: torch.Generator) -> None:
    random.setstate(estado["python"])
    np.random.set_state(estado["numpy_global"])
    gerador_np.bit_generator.state = estado["numpy"]
    torch.set_rng_state(estado["torch"])
    if estado.get("torch_cuda") is not None and torch.cuda.is_available():
        torch.cuda.set_rng_state_all(estado["torch_cuda"])
    gerador_t.set_state(estado["lote"])


def gravar_atomico(objeto, destino: Path) -> None:
    temporario = destino.with_suffix(destino.suffix + ".tmp")
    torch.save(objeto, temporario)
    os.replace(temporario, destino)


# ----------------------------------------------------------------------
# O treino
# ----------------------------------------------------------------------

def preparar_reproducao(reproduzir: bool) -> None:
    if reproduzir:
        os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False
        torch.use_deterministic_algorithms(True)
    else:
        torch.backends.cudnn.benchmark = True


def _otimizador(config: dict, parametros):
    o = config["otimizador"]
    if o["nome"] == "adam":
        return torch.optim.Adam(parametros, lr=o.get("lr", 1e-3), weight_decay=o.get("decaimento", 0.0))
    if o["nome"] == "adamw":
        return torch.optim.AdamW(parametros, lr=o.get("lr", 1e-3), weight_decay=o.get("decaimento", 0.01))
    raise ValueError(f"otimizador desconhecido: {o['nome']!r}")


def _agenda(config: dict, otimizador):
    a = config["agenda"]
    if a["nome"] == "step":
        return torch.optim.lr_scheduler.StepLR(otimizador, step_size=a.get("passo", 7),
                                               gamma=a.get("gama", 0.5))
    if a["nome"] == "cosseno":
        return torch.optim.lr_scheduler.CosineAnnealingLR(otimizador, T_max=config["epocas"])
    raise ValueError(f"agenda desconhecida: {a['nome']!r}")


def perda_focal(logits: torch.Tensor, alvo: torch.Tensor, gama: float) -> torch.Tensor:
    log_p = F.log_softmax(logits.float(), dim=1).gather(1, alvo[:, None]).squeeze(1)
    return (-((1.0 - log_p.exp()) ** gama) * log_p).mean()


def perda_arcface(logits: torch.Tensor, alvo: torch.Tensor, margem: float, escala: float,
                  sem_cabeca: torch.Tensor) -> torch.Tensor:
    """ArcFace sobre `escala·cos(θ)`: o alvo ganha a margem no ângulo, `cos(θ + m)` (com a volta
    linear depois de π − m). Os recortes das classes `sem_cabeca` não entram na perda."""
    cos = (logits.float() / escala).clamp(-1 + 1e-7, 1 - 1e-7)
    alvo_cos = cos.gather(1, alvo[:, None])
    seno = torch.sqrt(1.0 - alvo_cos * alvo_cos)
    com_margem = alvo_cos * math.cos(margem) - seno * math.sin(margem)
    com_margem = torch.where(alvo_cos > math.cos(math.pi - margem), com_margem,
                             alvo_cos - math.sin(math.pi - margem) * margem)
    ajustado = cos.scatter(1, alvo[:, None], com_margem) * escala
    alvo = torch.where(sem_cabeca[alvo], torch.full_like(alvo, -100), alvo)
    if bool((alvo == -100).all()):
        return ajustado.sum() * 0.0
    return F.cross_entropy(ajustado, alvo, ignore_index=-100)


def _perda(config: dict, contagem_treino: Optional[np.ndarray] = None, dispositivo: str = "cpu"):
    p = config["perda"]
    if p["nome"] == "entropia":
        return torch.nn.CrossEntropyLoss(label_smoothing=p.get("suavizacao", 0.0))
    if p["nome"] == "focal":
        gama = float(p.get("gama", 2.0))
        return lambda logits, alvo: perda_focal(logits, alvo, gama)
    if p["nome"] == "arcface":
        contagem = np.zeros(1) if contagem_treino is None else np.asarray(contagem_treino)
        sem_cabeca = torch.from_numpy(contagem < int(p.get("minimo", 10))).to(dispositivo)
        margem, escala = float(p.get("margem", 0.3)), float(p.get("escala", 30.0))
        return lambda logits, alvo: perda_arcface(logits, alvo, margem, escala, sem_cabeca)
    raise ValueError(f"perda desconhecida: {p['nome']!r}")


def escolher_saco(i_treino: np.ndarray, rotulos: np.ndarray, grupo: np.ndarray, saco: dict,
                  semente: int) -> np.ndarray:
    """KV-1: os índices do treino no saco do votante (ver o cabeçalho)."""
    r, g = rotulos[i_treino], grupo[i_treino]
    grupos = np.unique(g)
    gerador = np.random.default_rng([semente, 7919])
    escolhidos = gerador.choice(grupos, int(round(float(saco.get("fracao", 0.8)) * len(grupos))),
                                replace=False)
    dentro = np.isin(g, escolhidos)
    n = np.bincount(r)
    pares = np.unique(np.stack([r, g], 1), axis=0)
    grupos_por_classe = np.bincount(pares[:, 0], minlength=len(n))
    inteiras = (n < int(saco.get("minimo_de_recortes", 50))) | \
               (grupos_por_classe < int(saco.get("minimo_de_grupos", 5)))
    return i_treino[dentro | inteiras[r]]


def classes_protegidas(pacote: dict, num_classes: int) -> np.ndarray:
    idx = pacote.get("idx_to_char") or {}
    return np.array([idx.get(str(i), idx.get(i)) in PROTEGIDOS for i in range(num_classes)])


def treinar(config: dict, pacote: dict, saida: Path, dispositivo: str = "cuda",
            retomar: bool = False, reproduzir: bool = False, epocas: Optional[int] = None,
            parar=None, aviso=print) -> dict:
    """Treina pelo pacote já carregado (`empacotar.carregar`). `parar`: um `threading.Event` (o
    do vigia) consultado a cada lote; aceso, grava o ponto e devolve com `interrompido`."""
    inicio = time.perf_counter()
    preparar_reproducao(reproduzir)
    saida.mkdir(parents=True, exist_ok=True)
    epocas = int(epocas or config["epocas"])
    semente = int(config["semente"])
    random.seed(semente)
    np.random.seed(semente)
    torch.manual_seed(semente)
    gerador_np = np.random.default_rng(semente)
    gerador_t = torch.Generator(device=dispositivo).manual_seed(semente)

    num_classes = int(pacote["num_classes"])
    rotulos = np.asarray(pacote["rotulos"], dtype=np.int64)
    parte = np.asarray(pacote["parte"])
    i_treino, i_validacao = np.flatnonzero(parte == 0), np.flatnonzero(parte == 1)
    saco = None
    if config.get("saco"):
        todos = len(i_treino)
        i_treino = escolher_saco(i_treino, rotulos, np.asarray(pacote["grupo"]), config["saco"], semente)
        saco = {**config["saco"], "recortes": int(len(i_treino)), "de": int(todos)}
    p_aumento = parametros_do_aumento(config["aumento"])
    sauvola_k = p_aumento.get("sauvola_k") if p_aumento else None
    fonte = "r32e" if sauvola_k else config["receita"]

    def no_dispositivo(nome: str, indices: np.ndarray) -> torch.Tensor:
        return torch.from_numpy(np.ascontiguousarray(np.asarray(pacote[nome])[indices])).to(dispositivo)

    x_treino = no_dispositivo(fonte, i_treino)
    x_val = no_dispositivo(config["receita"], i_validacao)
    y_treino = torch.from_numpy(rotulos[i_treino]).to(dispositivo)
    protegidas = None
    if p_aumento and p_aumento.get("protegidos"):
        protegidas = torch.from_numpy(classes_protegidas(pacote, num_classes)).to(dispositivo)
    rotulos_treino = rotulos[i_treino]
    contagem_treino = np.bincount(rotulos_treino, minlength=num_classes)
    raras = [int(c) for c in np.flatnonzero((contagem_treino > 0) & (contagem_treino < RARA))]

    modelo = redes.criar(config["arquitetura"], num_classes).to(dispositivo)
    otimizador = _otimizador(config, modelo.parameters())
    agenda = _agenda(config, otimizador)
    criterio = _perda(config, contagem_treino, dispositivo)

    def aumento(entrada: torch.Tensor, alvo: torch.Tensor) -> torch.Tensor:
        if p_aumento is None:
            return entrada
        fixos = protegidas[alvo] if protegidas is not None else None
        saida = aumentar(entrada, gerador_t, p_aumento, fixos)
        if sauvola_k:
            k = sauvola_k[0] + (sauvola_k[1] - sauvola_k[0]) * torch.rand(
                len(saida), generator=gerador_t, device=saida.device)
            saida = sauvola_em_lote(saida, k)
        return saida
    mista = dispositivo.startswith("cuda")
    escalador = torch.amp.GradScaler("cuda", enabled=mista)

    historico: List[dict] = []
    melhor = {"epoca": -1, "macro_f1": -1.0}
    sem_melhora, primeira = 0, 0
    ponto = saida / "ponto.pt"
    if retomar and ponto.is_file():
        estado = torch.load(ponto, map_location="cpu", weights_only=False)
        modelo.load_state_dict(estado["modelo"])
        otimizador.load_state_dict(estado["otimizador"])
        agenda.load_state_dict(estado["agenda"])
        escalador.load_state_dict(estado["escalador"])
        historico, melhor, sem_melhora = estado["historico"], estado["melhor"], estado["sem_melhora"]
        primeira = estado["epoca"] + 1
        restaurar_geradores(estado["geradores"], gerador_np, gerador_t)
        aviso(f"retomando da época {primeira + 1}")

    lote = int(config["lote"])
    interrompido = None
    for epoca in range(primeira, epocas):
        if sem_melhora >= int(config["paciencia"]):
            break
        t0 = time.perf_counter()
        ordem = torch.from_numpy(sortear_epoca(rotulos_treino, config["amostragem"], gerador_np)).to(dispositivo)
        modelo.train()
        soma, passos = torch.zeros((), device=dispositivo), 0
        for i in range(0, len(ordem), lote):
            if parar is not None and parar.is_set():
                interrompido = "vigia"
                break
            indices = ordem[i:i + lote]
            entrada = aumento(x_treino[indices].float().div_(255.0).unsqueeze(1), y_treino[indices])
            with torch.autocast(device_type="cuda", dtype=torch.float16, enabled=mista):
                perda = criterio(modelo(entrada), y_treino[indices])
            otimizador.zero_grad(set_to_none=True)
            escalador.scale(perda).backward()
            escalador.step(otimizador)
            escalador.update()
            soma += perda.detach()
            passos += 1
        if interrompido:
            break
        agenda.step()
        previsto = prever(modelo, x_val)
        m = metricas(rotulos[i_validacao], previsto, num_classes, raras)
        registro = {"epoca": epoca + 1, "perda": round(float(soma) / max(1, passos), 5),
                    "acerto": m["acerto"], "macro_f1": m["macro_f1"],
                    "macro_revocacao_raras": m["macro_revocacao_raras"],
                    "segundos": round(time.perf_counter() - t0, 2)}
        historico.append(registro)
        aviso(json.dumps(registro, ensure_ascii=False))
        if m["macro_f1"] is not None and m["macro_f1"] > melhor["macro_f1"]:
            melhor = {"epoca": epoca + 1, "macro_f1": m["macro_f1"], "metricas": m}
            sem_melhora = 0
            gravar_atomico({"modelo": modelo.state_dict(), "config": config,
                            "num_classes": num_classes, "epoca": epoca + 1}, saida / "melhor.pt")
        else:
            sem_melhora += 1
        gravar_atomico({"modelo": modelo.state_dict(), "otimizador": otimizador.state_dict(),
                        "agenda": agenda.state_dict(), "escalador": escalador.state_dict(),
                        "historico": historico, "melhor": melhor, "sem_melhora": sem_melhora,
                        "epoca": epoca, "geradores": estado_dos_geradores(gerador_np, gerador_t)},
                       ponto)

    resumo = {"votante": config["votante"], "config": config,
              "pacote": {c: pacote.get(c) for c in ("sha256_do_manifesto", "sha256_da_particao",
                                                    "classes_sha256", "num_classes", "recortes")},
              "treino": int(len(i_treino)), "validacao": int(len(i_validacao)), "saco": saco,
              "contagem_treino": contagem_treino.tolist(), "raras": raras,
              "dispositivo": dispositivo,
              "gpu": torch.cuda.get_device_name(0) if dispositivo.startswith("cuda") else None,
              "reproduzir": reproduzir, "torch": torch.__version__,
              "historico": historico, "melhor": melhor, "interrompido": interrompido,
              "segundos": round(time.perf_counter() - inicio, 1),
              "terminado_em": datetime.datetime.now().isoformat(timespec="seconds")}
    (saida / "treino.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=1) + "\n",
                                       encoding="utf-8", newline="\n")
    return resumo


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--config", type=Path, required=True)
    analisador.add_argument("--pacote", type=Path, default=None,
                            help="a pasta do pacote (padrão: o mais novo em comite\\dados)")
    analisador.add_argument("--saida", type=Path, default=None)
    analisador.add_argument("--retomar", action="store_true")
    analisador.add_argument("--reproduzir", action="store_true")
    analisador.add_argument("--epocas", type=int, default=None)
    analisador.add_argument("--cpu", action="store_true")
    analisador.add_argument("--forcar", action="store_true",
                            help="começa mesmo com motivo para não começar (avisa os motivos; a "
                                 "trava e o vigia continuam)")
    analisador.add_argument("--sem-trava", action="store_true",
                            help="não toma a trava nem confere a máquina (testes)")
    args = analisador.parse_args(argv)
    config = ler_config(args.config)
    pasta_do_pacote = args.pacote or pacote_mais_novo()
    saida = args.saida or pasta_base() / "treinos" / config["votante"]
    dispositivo = "cpu" if args.cpu else "cuda"
    if dispositivo == "cuda" and not torch.cuda.is_available():
        print("sem CUDA neste torch: rode no .venv-treino (ou --cpu)", file=sys.stderr)
        return 1
    pacote = carregar_pacote(pasta_do_pacote)
    if args.sem_trava:
        resumo = treinar(config, pacote, saida, dispositivo, args.retomar, args.reproduzir, args.epocas)
        return 0 if not resumo["interrompido"] else SAIDA_DO_VIGIA
    motivos = trava.podem_comecar(pasta_base(), com_gpu=dispositivo == "cuda")
    if motivos and not args.forcar:
        print("não começo:\n  " + "\n  ".join(motivos), file=sys.stderr)
        return 1
    if motivos:
        print("começo pelo --forcar, apesar de:\n  " + "\n  ".join(motivos), file=sys.stderr)
    with trava.tomar("treino"):
        if dispositivo == "cuda":
            torch.cuda.set_per_process_memory_fraction(0.8)
        vigia = trava.Vigia(lambda: trava.medir(pasta_base()))
        vigia.start()
        try:
            resumo = treinar(config, pacote, saida, dispositivo, args.retomar, args.reproduzir,
                             args.epocas, parar=vigia.parar)
        finally:
            vigia.encerrar()
    if resumo["interrompido"]:
        print(f"parado pelo vigia: {vigia.motivo}; o ponto está em {saida / 'ponto.pt'} "
              f"(--retomar continua)", file=sys.stderr)
        return SAIDA_DO_VIGIA
    print(f"melhor época {resumo['melhor']['epoca']}: macro-F1 {resumo['melhor']['macro_f1']}; "
          f"{saida}")
    return 0


def carregar_pacote(pasta: Path) -> dict:
    """O pacote de `empacotar.py`, só com `numpy` (o ambiente de treino não tem o app)."""
    pacote = json.loads((pasta / "pacote.json").read_text(encoding="utf-8"))
    for nome in (*pacote["receitas"], "rotulos", "parte", "grupo", "esticado"):
        pacote[nome] = np.load(pasta / f"{nome}.npy")
    return pacote


def pacote_mais_novo() -> Path:
    pacotes = sorted((pasta_base() / "dados").glob("*/pacote.json"), key=lambda p: p.stat().st_mtime)
    if not pacotes:
        raise SystemExit("nenhum pacote em comite\\dados: rode ferramentas\\comite\\empacotar.py")
    return pacotes[-1].parent


if __name__ == "__main__":
    sys.exit(main())
