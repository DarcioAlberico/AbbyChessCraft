"""KV-1 (SPEC-ocr-comite): as arquiteturas dos votantes de glifo, em torch (só no treino).

Entrada de todas: `float32` (N, 1, 32, 32) em [0, 1] (`abbychess.comite.entrada.lote`). Saída:
os logits, sem softmax (a temperatura e o softmax ficam fora do ONNX, KT-4).

- `simple_cnn`: a `SimpleCNN` do core (`core/neural_model.py`), camada por camada, com os mesmos
  nomes de parâmetro: o V1 é ela retreinada só com a partição nova, e a diferença para o modelo
  de hoje mede o vazamento (KT-2). O ambiente de treino não tem o core; a cópia é conferida
  contra ele no teste, onde os dois existem.

- `resnet_pequena` (V2): ResNet-8 de largura 16, com o recorte ampliado ×1,5 dentro da rede.
- `mobilenet_binaria` (V3): MobileNetV3-Small encolhida, passo 2 na entrada, para o `r32b`.
- `vit_pequeno` (V4): ViT d = 48, 4 camadas, 3 cabeças de 16, retalho 4, com o contraste
  esticado dentro da rede; a atenção em `matmul` explícito (exporta limpo e entra na conta de
  custo). A spec pede d = 64 e 4 cabeças: no ONNX Runtime, com 4 threads e lote 256, ele leva
  0,70 s por página de 2.500 glifos (o teto é 0,6); com d = 48, 0,52 s (`comite-kc5.md`).
- `imersao_arcface` (V5): uma CNN com BatchNorm que dá a imersão de 128 (normalizada) e a cabeça
  de cossenos (só no treino; a perda ArcFace está em `treinar.py`). No app, a imersão vai ao
  k-NN dos protótipos, fora do ONNX (KT-4).
- `hog_linear` (V6): o HOG do `cv2.HOGDescriptor` de 32×32 (bloco 16, passo 8, célula 8, 9
  faixas: 324 números) feito em torch com pesos fixos, e um classificador linear. Difere do
  OpenCV em duas coisas, declaradas no cartão: o voto de orientação usa um núcleo de cosseno no
  lugar da interpolação linear (sem `atan2`, que o opset 18 não tem), e não há janela gaussiana
  nem interpolação entre células. Assim o votante inteiro é um ONNX só.

**O custo** (`mmacs_por_glifo`, CA-KV1.2: no máximo 10) conta as convoluções, as lineares e os
`matmul` da atenção; a convolução separável (em profundidade) conta em dobro, porque rende cerca
de 1/4 no CPU (SPEC KV-1).
"""

from __future__ import annotations

import math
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


class BlocoResidual(nn.Module):
    def __init__(self, entrada: int, saida: int, passo: int):
        super().__init__()
        self.conv1 = nn.Conv2d(entrada, saida, 3, passo, 1, bias=False)
        self.bn1 = nn.BatchNorm2d(saida)
        self.conv2 = nn.Conv2d(saida, saida, 3, 1, 1, bias=False)
        self.bn2 = nn.BatchNorm2d(saida)
        self.atalho = nn.Identity()
        if passo != 1 or entrada != saida:
            self.atalho = nn.Sequential(nn.Conv2d(entrada, saida, 1, passo, bias=False),
                                        nn.BatchNorm2d(saida))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        y = F.relu(self.bn1(self.conv1(x)))
        return F.relu(self.bn2(self.conv2(y)) + self.atalho(x))


class ResNetPequena(nn.Module):
    """V2: 48×48 (o 32×32 ampliado ×1,5), tronco de passo 2 e três blocos 16-32-64."""

    def __init__(self, num_classes: int, largura: int = 16):
        super().__init__()
        self.tronco = nn.Sequential(nn.Conv2d(1, largura, 3, 2, 1, bias=False),
                                    nn.BatchNorm2d(largura), nn.ReLU())
        self.blocos = nn.Sequential(BlocoResidual(largura, largura, 1),
                                    BlocoResidual(largura, 2 * largura, 2),
                                    BlocoResidual(2 * largura, 4 * largura, 2))
        self.fc = nn.Linear(4 * largura, num_classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = F.interpolate(x, size=(48, 48), mode="bilinear", align_corners=False)
        x = self.blocos(self.tronco(x))
        return self.fc(torch.flatten(F.adaptive_avg_pool2d(x, 1), 1))


class Excitacao(nn.Module):
    """O aperto-e-excitação da MobileNetV3."""

    def __init__(self, canais: int):
        super().__init__()
        meio = max(8, canais // 4)
        self.fc1 = nn.Conv2d(canais, meio, 1)
        self.fc2 = nn.Conv2d(meio, canais, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        s = F.adaptive_avg_pool2d(x, 1)
        return x * F.hardsigmoid(self.fc2(F.relu(self.fc1(s))))


class Invertido(nn.Module):
    """O bloco residual invertido: expande (1×1), em profundidade (k×k), projeta (1×1)."""

    def __init__(self, entrada: int, expansao: int, saida: int, k: int, passo: int,
                 excitacao: bool, hard: bool):
        super().__init__()
        ativacao = nn.Hardswish if hard else nn.ReLU
        camadas = []
        if expansao != entrada:
            camadas += [nn.Conv2d(entrada, expansao, 1, bias=False), nn.BatchNorm2d(expansao), ativacao()]
        camadas += [nn.Conv2d(expansao, expansao, k, passo, k // 2, groups=expansao, bias=False),
                    nn.BatchNorm2d(expansao), ativacao()]
        if excitacao:
            camadas.append(Excitacao(expansao))
        camadas += [nn.Conv2d(expansao, saida, 1, bias=False), nn.BatchNorm2d(saida)]
        self.corpo = nn.Sequential(*camadas)
        self.residual = passo == 1 and entrada == saida

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        y = self.corpo(x)
        return x + y if self.residual else y


# (entrada, expansão, saída, k, passo, excitação, hardswish)
MOBILENET = ((16, 16, 16, 3, 1, True, False),
             (16, 64, 24, 3, 1, False, False),
             (24, 72, 24, 3, 1, False, False),
             (24, 96, 40, 5, 2, True, True),
             (40, 160, 40, 5, 1, True, True),
             (40, 120, 48, 5, 1, True, True),
             (48, 192, 96, 5, 2, True, True),
             (96, 288, 96, 5, 1, True, True))


class MobileNetBinaria(nn.Module):
    """V3: a MobileNetV3-Small encolhida para 32×32 binarizado (16×16 depois da entrada)."""

    def __init__(self, num_classes: int):
        super().__init__()
        self.tronco = nn.Sequential(nn.Conv2d(1, 16, 3, 2, 1, bias=False), nn.BatchNorm2d(16),
                                    nn.Hardswish())
        self.blocos = nn.Sequential(*(Invertido(*b) for b in MOBILENET))
        self.final = nn.Sequential(nn.Conv2d(96, 288, 1, bias=False), nn.BatchNorm2d(288),
                                   nn.Hardswish())
        self.cabeca = nn.Sequential(nn.Linear(288, 256), nn.Hardswish(), nn.Dropout(0.2),
                                    nn.Linear(256, num_classes))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.final(self.blocos(self.tronco(x)))
        return self.cabeca(torch.flatten(F.adaptive_avg_pool2d(x, 1), 1))


class Atencao(nn.Module):
    """Atenção de várias cabeças em `matmul` explícito (sem SDPA: exporta limpo e é contada)."""

    def __init__(self, d: int, cabecas: int):
        super().__init__()
        self.cabecas, self.d = cabecas, d
        self.qkv = nn.Linear(d, 3 * d)
        self.proj = nn.Linear(d, d)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        n, t, d = x.shape
        h = self.cabecas
        q, k, v = self.qkv(x).reshape(n, t, 3, h, d // h).permute(2, 0, 3, 1, 4)
        pesos = torch.softmax(q @ k.transpose(-2, -1) * (d // h) ** -0.5, dim=-1)
        return self.proj((pesos @ v).transpose(1, 2).reshape(n, t, d))

    def macs_extras(self, tokens: int) -> int:
        """Os dois `matmul` (q·kᵀ e pesos·v), que não são camadas."""
        return 2 * tokens * tokens * self.d


class CamadaVit(nn.Module):
    def __init__(self, d: int, cabecas: int, mlp: int):
        super().__init__()
        self.norma1 = nn.LayerNorm(d)
        self.atencao = Atencao(d, cabecas)
        self.norma2 = nn.LayerNorm(d)
        self.mlp = nn.Sequential(nn.Linear(d, mlp), nn.GELU(), nn.Linear(mlp, d))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = x + self.atencao(self.norma1(x))
        return x + self.mlp(self.norma2(x))


def esticar_contraste(x: torch.Tensor) -> torch.Tensor:
    """O contraste equalizado do V4: cada recorte esticado de [mín, máx] para [0, 1]."""
    minimo = x.amin(dim=(1, 2, 3), keepdim=True)
    maximo = x.amax(dim=(1, 2, 3), keepdim=True)
    return (x - minimo) / (maximo - minimo + 1e-3)


class VitPequeno(nn.Module):
    """V4: ViT d = 48, 4 camadas, 3 cabeças, retalho 4 (64 fichas), MLP de 96, média das fichas."""

    def __init__(self, num_classes: int, d: int = 48, camadas: int = 4, cabecas: int = 3,
                 mlp: int = 96, retalho: int = 4):
        super().__init__()
        self.retalhos = nn.Conv2d(1, d, retalho, retalho)
        fichas = (32 // retalho) ** 2
        self.posicao = nn.Parameter(torch.randn(1, fichas, d) * 0.02)
        self.camadas = nn.Sequential(*(CamadaVit(d, cabecas, mlp) for _ in range(camadas)))
        self.norma = nn.LayerNorm(d)
        self.fc = nn.Linear(d, num_classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.retalhos(esticar_contraste(x)).flatten(2).transpose(1, 2) + self.posicao
        x = self.norma(self.camadas(x))
        return self.fc(x.mean(dim=1))


class ImersaoArcFace(nn.Module):
    """V5: a imersão métrica. `forward` dá `escala·cos(θ)` com a cabeça de protótipos aprendidos
    (o que o treino e a validação interna usam); `imersao` é o que vai ao ONNX e ao k-NN."""

    def __init__(self, num_classes: int, dimensao: int = 128, escala: float = 30.0):
        super().__init__()

        def bloco(a: int, b: int) -> list:
            return [nn.Conv2d(a, b, 3, 1, 1, bias=False), nn.BatchNorm2d(b), nn.ReLU()]

        self.tronco = nn.Sequential(*bloco(1, 32), nn.MaxPool2d(2), *bloco(32, 48), nn.MaxPool2d(2),
                                    *bloco(48, 96), nn.MaxPool2d(2), *bloco(96, 128))
        self.projecao = nn.Linear(128, dimensao)
        self.cabeca = nn.Parameter(torch.randn(num_classes, dimensao) * 0.01)
        self.escala = escala

    def imersao(self, x: torch.Tensor) -> torch.Tensor:
        x = torch.flatten(F.adaptive_avg_pool2d(self.tronco(x), 1), 1)
        return F.normalize(self.projecao(x), dim=1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.escala * (self.imersao(x) @ F.normalize(self.cabeca, dim=1).t())


class Imersao(nn.Module):
    """Só a imersão do V5, para o ONNX."""

    def __init__(self, modelo: ImersaoArcFace):
        super().__init__()
        self.modelo = modelo

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.modelo.imersao(x)


FAIXAS_HOG = 9
CELULA = 8


class Hog(nn.Module):
    """O HOG de 32×32 (bloco 2×2 células de 8, passo de uma célula, 9 faixas sem sinal, L2-Hys):
    324 números, com pesos fixos (nenhum parâmetro treina)."""

    def __init__(self):
        super().__init__()
        gradiente = torch.zeros(2, 1, 3, 3)
        gradiente[0, 0, 1, :] = torch.tensor([-1.0, 0.0, 1.0])
        gradiente[1, 0, :, 1] = torch.tensor([-1.0, 0.0, 1.0])
        self.register_buffer("gradiente", gradiente)
        angulos = torch.arange(FAIXAS_HOG) * (2 * math.pi / FAIXAS_HOG)  # o ângulo dobrado
        self.register_buffer("direcoes", torch.stack([angulos.cos(), angulos.sin()], 1).view(FAIXAS_HOG, 2, 1, 1))
        self.limite = math.cos(2 * math.pi / FAIXAS_HOG)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # Na escala [0, 1]: em 0-255, o quadrado do gradiente estoura o float16 da precisão mista.
        g = F.conv2d(F.pad(x, (1, 1, 1, 1), mode="replicate"), self.gradiente)
        gx, gy = g[:, :1], g[:, 1:]
        quadrado = gx * gx + gy * gy
        modulo = torch.sqrt(quadrado + 1e-4)
        dobrado = torch.cat([(gx * gx - gy * gy), 2 * gx * gy], 1) / (quadrado + 1e-4)
        cosseno = F.conv2d(dobrado, self.direcoes)
        voto = modulo * F.relu(cosseno - self.limite) / (1 - self.limite)
        celulas = F.avg_pool2d(voto, CELULA) * CELULA * CELULA          # (N, 9, 4, 4)
        blocos = torch.cat([celulas[:, :, i:i + 2, j:j + 2].flatten(1)
                            for i in range(3) for j in range(3)], 1).view(-1, 9, 4 * FAIXAS_HOG)
        blocos = F.normalize(blocos, dim=2, eps=1e-3).clamp(max=0.2)
        return F.normalize(blocos, dim=2, eps=1e-3).flatten(1)


class HogLinear(nn.Module):
    """V6: o HOG fixo e um classificador linear (`Gemm`)."""

    def __init__(self, num_classes: int):
        super().__init__()
        self.hog = Hog()
        self.fc = nn.Linear(9 * 4 * FAIXAS_HOG, num_classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.fc(self.hog(x))


ARQUITETURAS: Dict[str, Callable[[int], nn.Module]] = {
    "simple_cnn": SimpleCNN, "resnet_pequena": ResNetPequena,
    "mobilenet_binaria": MobileNetBinaria, "vit_pequeno": VitPequeno,
    "imersao_arcface": ImersaoArcFace, "hog_linear": HogLinear}


def criar(nome: str, num_classes: int) -> nn.Module:
    try:
        return ARQUITETURAS[nome](num_classes)
    except KeyError:
        raise ValueError(f"arquitetura desconhecida: {nome!r} (há {sorted(ARQUITETURAS)})") from None


def para_onnx(modelo: nn.Module) -> nn.Module:
    """O que vai ao ONNX: a imersão, no V5; o modelo inteiro (os logits), nos outros."""
    return Imersao(modelo) if isinstance(modelo, ImersaoArcFace) else modelo


def mmacs_por_glifo(modelo: nn.Module) -> float:
    """Multiplica-somas por glifo (milhões), numa passada: convoluções (a em profundidade conta
    em dobro), lineares, a cabeça de cossenos do V5 e os `matmul` da atenção."""
    total = [0]

    def conv(m, _e, s):
        macs = s.numel() // s.shape[0] * (m.in_channels // m.groups) * m.kernel_size[0] * m.kernel_size[1]
        total[0] += macs * (2 if m.groups > 1 else 1)

    def linear(m, _e, s):
        total[0] += s.numel() // s.shape[0] * m.in_features

    def atencao(m, e, _s):
        total[0] += m.macs_extras(e[0].shape[1])

    ganchos = []
    for m in modelo.modules():
        if isinstance(m, nn.Conv2d):
            ganchos.append(m.register_forward_hook(conv))
        elif isinstance(m, nn.Linear):
            ganchos.append(m.register_forward_hook(linear))
        elif isinstance(m, Atencao):
            ganchos.append(m.register_forward_hook(atencao))
    if isinstance(modelo, ImersaoArcFace):
        total[0] += modelo.cabeca.numel()
    estava = modelo.training
    modelo.eval()
    with torch.no_grad():
        modelo(torch.zeros(1, 1, 32, 32))
    modelo.train(estava)
    for gancho in ganchos:
        gancho.remove()
    return total[0] / 1e6
