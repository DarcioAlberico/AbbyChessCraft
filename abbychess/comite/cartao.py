"""O cartão de cada votante (SPEC-ocr-comite, KT-3) e o carregador que o confere (CA-KT3.1).

Cada votante sai em `models/comite/<versao>/<votante>.onnx` com o cartão `<votante>.json` ao
lado. O carregador **recusa** e diz qual:

- o votante cujo ONNX não tem o `sha256` que o cartão diz (o par trocado: o mesmo defeito que o
  `modelo_sha256` do `model_meta.json` do core pega);
- o votante cujo `classes_sha256` difere dos outros da versão (o índice de um apontaria para a
  letra errada do outro, e o voto somaria classes diferentes);
- o cartão sem um campo obrigatório, ou cujo `idx_to_char` não dá o `classes_sha256` nem o
  `num_classes`.

Não abre o ONNX: só confere. A sessão do ONNX Runtime é de quem vota (KI-1, Dec-K1).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Mapping

VERSAO_DO_CARTAO = 1
OBRIGATORIOS = ("versao_do_cartao", "votante", "onnx_sha256", "classes_sha256", "idx_to_char",
                "num_classes", "classes_vistas", "receita")


class CartaoRecusado(ValueError):
    """O votante não entra: a mensagem diz qual e por quê."""


def sha256_do_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for pedaco in iter(lambda: f.read(1 << 20), b""):
            h.update(pedaco)
    return h.hexdigest()


def impressao_das_classes(idx_to_char: Mapping) -> str:
    """O SHA-256 do mapa índice→caractere, na forma do core (`impressao_das_classes`): uma linha
    `índice<TAB>caractere` por classe, em ordem de índice."""
    itens = sorted((int(k), v) for k, v in idx_to_char.items())
    return hashlib.sha256("\n".join(f"{i}\t{c}" for i, c in itens).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Votante:
    nome: str
    onnx: Path
    cartao: dict

    @property
    def idx_to_char(self) -> Dict[int, str]:
        return {int(k): v for k, v in self.cartao["idx_to_char"].items()}

    @property
    def receita(self) -> str:
        return self.cartao["receita"]


def ler_cartao(onnx: Path) -> Votante:
    """O votante de um ONNX, com o cartão ao lado conferido contra ele."""
    onnx = Path(onnx)
    caminho = onnx.with_suffix(".json")
    if not onnx.is_file():
        raise CartaoRecusado(f"{onnx.stem}: o ONNX não existe ({onnx})")
    if not caminho.is_file():
        raise CartaoRecusado(f"{onnx.stem}: sem cartão ao lado do ONNX ({caminho.name})")
    cartao = json.loads(caminho.read_text(encoding="utf-8"))
    nome = cartao.get("votante") or onnx.stem
    _conferir_campos(nome, cartao)
    real = sha256_do_arquivo(onnx)
    if real != cartao["onnx_sha256"]:
        raise CartaoRecusado(f"{nome}: o ONNX não é o do cartão (sha256 {real[:12]}…, o cartão "
                             f"diz {cartao['onnx_sha256'][:12]}…)")
    return Votante(nome=nome, onnx=onnx, cartao=cartao)


def _conferir_campos(nome: str, cartao: dict) -> None:
    """O cartão traz os campos, na versão que o carregador lê, e as classes coerentes."""
    faltam = [campo for campo in OBRIGATORIOS if campo not in cartao]
    if faltam:
        raise CartaoRecusado(f"{nome}: o cartão não traz {', '.join(faltam)}")
    if cartao["versao_do_cartao"] != VERSAO_DO_CARTAO:
        raise CartaoRecusado(f"{nome}: cartão na versão {cartao['versao_do_cartao']}, "
                             f"o carregador lê a {VERSAO_DO_CARTAO}")
    if impressao_das_classes(cartao["idx_to_char"]) != cartao["classes_sha256"]:
        raise CartaoRecusado(f"{nome}: o idx_to_char do cartão não dá o classes_sha256 dele")
    if len(cartao["idx_to_char"]) != cartao["num_classes"]:
        raise CartaoRecusado(f"{nome}: num_classes = {cartao['num_classes']}, mas o "
                             f"idx_to_char tem {len(cartao['idx_to_char'])}")


def carregar_versao(pasta: Path) -> List[Votante]:
    """Os votantes de `models/comite/<versao>/`, todos conferidos e com as mesmas classes."""
    votantes = [ler_cartao(onnx) for onnx in sorted(Path(pasta).glob("*.onnx"))]
    if not votantes:
        raise CartaoRecusado(f"nenhum votante em {pasta}")
    referencia = votantes[0]
    for votante in votantes[1:]:
        if votante.cartao["classes_sha256"] != referencia.cartao["classes_sha256"]:
            raise CartaoRecusado(
                f"{votante.nome}: classes_sha256 {votante.cartao['classes_sha256'][:12]}… difere "
                f"do de {referencia.nome} ({referencia.cartao['classes_sha256'][:12]}…)")
    return votantes
