"""Identidade persistente de projetos e identificador local para formatos antigos."""
import hashlib
import os
from pathlib import Path
import uuid

def identificar(projeto):
    # Versões anteriores preservam campos desconhecidos dentro de extras.
    valor = projeto.dados.projeto_id or projeto.dados.extras.get("projeto_id")
    if valor:
        if not isinstance(valor, str):
            raise ValueError("Identificador persistente do projeto inválido")
        try:
            identificador = uuid.UUID(valor)
        except (ValueError, AttributeError) as erro:
            raise ValueError("Identificador persistente do projeto inválido") from erro
        if str(identificador) != valor:
            raise ValueError("Identificador persistente do projeto deve ser UUID canônico")
        return {"projeto_id": "urn:uuid:" + valor, "tipo": "persistente"}
    caminho = os.path.normcase(str(Path(projeto.pasta).resolve())).encode("utf-8")
    return {"projeto_id": "local:sha256:" + hashlib.sha256(caminho).hexdigest(),
            "tipo": "local", "aviso": "Identificador local muda se o projeto for movido"}


def fixar(projeto):
    """Persiste um UUID somente sob trava e autorização explícita de gravação."""
    from abbychess.gravacao import ConflitoDeTrava, ha_diario_cli_pendente

    if ha_diario_cli_pendente(projeto.pasta):
        raise ConflitoDeTrava("Há operação pendente; use historico recuperar")
    atual = identificar(projeto)
    if atual["tipo"] == "persistente":
        return atual
    identificador_antes = projeto.dados.projeto_id
    projeto.dados.projeto_id = str(uuid.uuid4())
    try:
        projeto.salvar()
    except BaseException:
        projeto.dados.projeto_id = identificador_antes
        raise
    return identificar(projeto)
