"""KV-1 (SPEC-ocr-comite): as arquiteturas dos votantes de glifo, em torch (só no treino).

Entrada de todas: `float32` (N, 1, 32, 32) em [0, 1] (`abbychess.comite.entrada.lote`). Saída:
os logits, sem softmax (a temperatura e o softmax ficam fora do ONNX, KT-4).

- `simple_cnn`: a `SimpleCNN` do core (`core/neural_model.py`), camada por camada, com os mesmos
  nomes de parâmetro: o V1 é ela retreinada só com a partição nova, e a diferença para o modelo
  de hoje mede o vazamento (KT-2). O ambiente de treino não tem o core; a cópia é conferida
  contra ele no teste, onde os dois existem.

Os outros votantes (V2 a V6) entram na KC5, pelo mesmo registro.
"""

from __future__ import annotations

from typing import Callable, Dict

import torch
from torch import nn
from torch.nn import functional as F


class SimpleCNN(nn.Module):
    def __init__(self, num_classes: int):
        super().__init__()
        self.conv1 = nn.Conv2d(1, 32, kernel_size=3, padding=1)
        self.pool1 = nn.MaxPool2d(2, 2)
        self.conv2 = nn.Conv2d(32, 64, kernel_size=3, padding=1)
        self.pool2 = nn.MaxPool2d(2, 2)
        self.conv3 = nn.Conv2d(64, 128, kernel_size=3, padding=1)
        self.pool3 = nn.MaxPool2d(2, 2)
        self.fc1 = nn.Linear(128 * 4 * 4, 256)
        self.dropout = nn.Dropout(0.5)
        self.fc2 = nn.Linear(256, num_classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.pool1(F.relu(self.conv1(x)))
        x = self.pool2(F.relu(self.conv2(x)))
        x = self.pool3(F.relu(self.conv3(x)))
        x = torch.flatten(x, 1)
        x = F.relu(self.fc1(x))
        return self.fc2(self.dropout(x))


ARQUITETURAS: Dict[str, Callable[[int], nn.Module]] = {"simple_cnn": SimpleCNN}


def criar(nome: str, num_classes: int) -> nn.Module:
    try:
        return ARQUITETURAS[nome](num_classes)
    except KeyError:
        raise ValueError(f"arquitetura desconhecida: {nome!r} (há {sorted(ARQUITETURAS)})") from None


def mmacs_por_glifo(modelo: nn.Module) -> float:
    """Multiplica-somas por glifo (milhões), contadas nas convoluções e lineares numa passada."""
    total = [0]

    def conv(m, _e, s):
        total[0] += s.numel() // s.shape[0] * (m.in_channels // m.groups) * m.kernel_size[0] * m.kernel_size[1]

    def linear(m, _e, s):
        total[0] += s.numel() // s.shape[0] * m.in_features

    ganchos = [m.register_forward_hook(conv if isinstance(m, nn.Conv2d) else linear)
               for m in modelo.modules() if isinstance(m, (nn.Conv2d, nn.Linear))]
    estava = modelo.training
    modelo.eval()
    with torch.no_grad():
        modelo(torch.zeros(1, 1, 32, 32))
    modelo.train(estava)
    for gancho in ganchos:
        gancho.remove()
    return total[0] / 1e6
