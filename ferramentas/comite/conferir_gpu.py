"""CA-KT1.1 (SPEC-ocr-comite, KT-1): a máquina serve para treinar o comitê?

Roda no ambiente de treino, fora do venv do app:

    .venv-treino\\Scripts\\python.exe ferramentas\\comite\\conferir_gpu.py [--cpu] [--segundos 10]

Exige `sm_120` na lista de arquiteturas do torch: a RTX 5060 é Blackwell, e a capacidade (12, 0)
aparece mesmo num torch sem os kernels dela (a linha cu126), então a capacidade não basta. Depois
roda um `conv2d` de verdade e alguns segundos de treino em precisão mista, e diz a GPU, a memória
livre dela e o disco livre. Sem GPU que sirva, recusa e diz por quê; `--cpu` treina na CPU, só
para conferir o resto (o treino de verdade na CPU é lento demais).

Sai com 0 quando serve e 1 quando não serve.
"""

from __future__ import annotations

import argparse
import math
import os
import shutil
import sys
import time
from pathlib import Path

import torch

ARQUITETURA = "sm_120"
GB = 2**30


class MaquinaRecusada(RuntimeError):
    """A máquina não serve para o treino; a mensagem diz por quê e o que fazer."""


def pasta_dos_dados() -> Path:
    """Onde o comitê guarda os dados (spec KD-5): é o disco dela que precisa de espaço."""
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base)


def conferir_arquitetura(cuda) -> str:
    """O nome da GPU, se o torch a vê e tem os kernels `sm_120`; senão, `MaquinaRecusada`."""
    if not cuda.is_available():
        raise MaquinaRecusada(
            f"o torch {torch.__version__} não vê GPU CUDA. Instale no .venv-treino o torch da "
            "linha cu128 ou cu130 (SPEC-ocr-comite, KT-1), ou rode com --cpu só para conferir.")
    arquiteturas = cuda.get_arch_list()
    if ARQUITETURA not in arquiteturas:
        raise MaquinaRecusada(
            f"o torch {torch.__version__} não tem os kernels {ARQUITETURA} (tem: "
            f"{', '.join(arquiteturas) or 'nenhum'}). A linha cu126 não os tem; instale a cu128 "
            "ou a cu130 no .venv-treino.")
    return cuda.get_device_name(0)


def _rede():
    return torch.nn.Sequential(
        torch.nn.Conv2d(1, 16, 3, padding=1), torch.nn.ReLU(), torch.nn.MaxPool2d(2),
        torch.nn.Conv2d(16, 32, 3, padding=1), torch.nn.ReLU(), torch.nn.AdaptiveAvgPool2d(1),
        torch.nn.Flatten(), torch.nn.Linear(32, 10))


def rodar_conv2d(dispositivo: str) -> None:
    """Um `conv2d` de verdade: é aqui que um torch sem os kernels da GPU falha."""
    try:
        entrada = torch.randn(8, 1, 32, 32, device=dispositivo)
        peso = torch.randn(4, 1, 3, 3, device=dispositivo)
        saida = torch.nn.functional.conv2d(entrada, peso, padding=1)
        if dispositivo != "cpu":
            torch.cuda.synchronize()
    except RuntimeError as erro:
        raise MaquinaRecusada(f"o conv2d falhou em {dispositivo}: {erro}") from erro
    if tuple(saida.shape) != (8, 4, 32, 32):
        raise MaquinaRecusada(f"o conv2d devolveu {tuple(saida.shape)}")


def treinar(dispositivo: str, segundos: float) -> dict:
    """Treina uma rede pequena em dados aleatórios, em precisão mista, por `segundos`."""
    torch.manual_seed(0)
    rede = _rede().to(dispositivo)
    otimizador = torch.optim.Adam(rede.parameters(), lr=1e-3)
    na_gpu = dispositivo != "cpu"
    escala = torch.amp.GradScaler("cuda", enabled=na_gpu)
    tipo = torch.float16 if na_gpu else torch.bfloat16
    entrada = torch.randn(64, 1, 32, 32, device=dispositivo)
    alvo = torch.randint(0, 10, (64,), device=dispositivo)
    passos, perda, inicio = 0, math.nan, time.perf_counter()
    while passos == 0 or time.perf_counter() - inicio < segundos:
        otimizador.zero_grad(set_to_none=True)
        with torch.autocast(device_type="cuda" if na_gpu else "cpu", dtype=tipo):
            valor = torch.nn.functional.cross_entropy(rede(entrada), alvo)
        escala.scale(valor).backward()
        escala.step(otimizador)
        escala.update()
        passos, perda = passos + 1, float(valor.detach())
    if not math.isfinite(perda):
        raise MaquinaRecusada(f"o treino em precisão mista deu perda {perda}")
    return {"passos": passos, "segundos": round(time.perf_counter() - inicio, 2),
            "perda": round(perda, 4)}


def conferir(cpu: bool = False, segundos: float = 10.0) -> dict:
    """Confere a máquina e devolve o que achou; `MaquinaRecusada` quando ela não serve."""
    relatorio = {"torch": torch.__version__, "dispositivo": "cpu", "gpu": None}
    if not cpu:
        relatorio["gpu"] = conferir_arquitetura(torch.cuda)
        relatorio["dispositivo"] = "cuda"
    rodar_conv2d(relatorio["dispositivo"])
    relatorio["treino"] = treinar(relatorio["dispositivo"], segundos)
    if not cpu:
        livre, total = torch.cuda.mem_get_info()
        relatorio["vram_livre_gb"] = round(livre / GB, 2)
        relatorio["vram_total_gb"] = round(total / GB, 2)
    relatorio["disco_livre_gb"] = round(shutil.disk_usage(pasta_dos_dados()).free / GB, 1)
    return relatorio


def descrever(relatorio: dict) -> list[str]:
    treino = relatorio["treino"]
    linhas = [f"torch {relatorio['torch']}",
              f"GPU: {relatorio['gpu']}" if relatorio["gpu"] else "CPU (--cpu): só conferência",
              f"treino em precisão mista: {treino['passos']} passos em {treino['segundos']} s, "
              f"perda {treino['perda']}"]
    if "vram_livre_gb" in relatorio:
        linhas.append(f"VRAM livre: {relatorio['vram_livre_gb']} de {relatorio['vram_total_gb']} GB")
    linhas.append(f"disco livre em {pasta_dos_dados()}: {relatorio['disco_livre_gb']} GB")
    return linhas


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cpu", action="store_true", help="treinar na CPU, só para conferir")
    parser.add_argument("--segundos", type=float, default=10.0, help="duração do treino de prova")
    args = parser.parse_args(argv)
    try:
        relatorio = conferir(cpu=args.cpu, segundos=args.segundos)
    except MaquinaRecusada as erro:
        print(f"Recusada: {erro}", file=sys.stderr)
        return 1
    print("\n".join(descrever(relatorio)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
