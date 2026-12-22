import pytest
from abbychess.migracoes_editoriais import copiar_recurso

def test_recurso_e_copiado_sem_sobrescrever_conteudo_diferente(tmp_path):
    origem = tmp_path / "origem.png"
    origem.write_bytes(b"png")
    pasta = tmp_path / "recursos"
    assert copiar_recurso(origem, pasta) == "origem.png"
    assert (pasta / "origem.png").read_bytes() == b"png"
    origem.write_bytes(b"outro")
    with pytest.raises(FileExistsError):
        copiar_recurso(origem, pasta)

def test_recurso_nao_aceita_subpasta(tmp_path):
    origem = tmp_path / "x"
    origem.write_bytes(b"x")
    with pytest.raises(ValueError):
        copiar_recurso(origem, tmp_path / "r", nome="sub/x")
