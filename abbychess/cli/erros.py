"""Erros e códigos de saída do contrato público da CLI."""
from abbychess.gravacao import ConflitoDeTrava
from abbychess.ia import Indisponivel


class ArgumentosInvalidos(Exception):
    pass


#: A primeira classe que casa decide o código; a ordem importa (ConflitoDeTrava é OSError).
CODIGOS = ((ArgumentosInvalidos, 2), (FileNotFoundError, 3), (ConflitoDeTrava, 4),
           (ValueError, 5), (Indisponivel, 6), (ImportError, 6), (OSError, 7))
FALHA_INTERNA = 9


def codigo_do_erro(erro):
    return next((codigo for tipo, codigo in CODIGOS if isinstance(erro, tipo)), FALHA_INTERNA)
