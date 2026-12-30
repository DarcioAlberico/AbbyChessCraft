"""O tabuleiro alterado e ainda não conferido, como registro que vai ao disco e volta (D-2).

Grava-se o que a mão mudou (as casas, o lado, o roque), e não o tabuleiro: ele é refeito sobre
a leitura do diagrama, e o editor só o refaz se ela ainda é a mesma."""

from __future__ import annotations

from core.tabuleiro_edicao import TabuleiroEdicao

from abbychess.diagramas import LADO_DO_USUARIO, afirmar_lado


def registro(tabuleiro: TabuleiroEdicao) -> dict:
    saida: dict = {"casas": {str(8 * c.linha + c.coluna): c.simbolo or ""
                             for c in tabuleiro.casas if c.corrigida}}
    if tabuleiro.lado_origem == LADO_DO_USUARIO:
        saida["lado"] = tabuleiro.lado
    if tabuleiro.roque_informado:
        saida["roque"] = tabuleiro.roque
    return saida


def refazer(tabuleiro: TabuleiroEdicao, gravado: dict) -> TabuleiroEdicao:
    """As alterações gravadas, sobre o tabuleiro como foi lido. Cada uma é um passo do desfazer."""
    for casa, simbolo in gravado["casas"].items():
        tabuleiro.colocar(*divmod(int(casa), 8), simbolo or None)
    if "lado" in gravado:
        afirmar_lado(tabuleiro, gravado["lado"])
    if "roque" in gravado:                      # depois das casas: a posição tem de comportá-lo
        tabuleiro.definir_roque(gravado["roque"])
    return tabuleiro
