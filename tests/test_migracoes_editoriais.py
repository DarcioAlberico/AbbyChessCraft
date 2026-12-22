import json
import pytest
from abbychess.migracoes_editoriais import migrar, migrar_arquivo, validar_recursos
from abbychess.modelo_editorial import ElementoEditorial, novo_documento, salvar

def test_migracao_zero_para_um_e_explicita():
    dados = migrar({"schema_version": 0, "project_id": "p"})
    assert dados["schema_version"] == 1
    assert dados["elements"] == []

def test_migracao_rejeita_versao_desconhecida_sem_mudar_origem(tmp_path):
    origem = tmp_path / "origem.json"
    origem.write_text(json.dumps({"schema_version": 99}), encoding="utf-8")
    with pytest.raises(ValueError, match="migração"):
        migrar_arquivo(origem, tmp_path / "destino.json")
    assert not (tmp_path / "destino.json").exists()

def test_recursos_ausentes_e_caminhos_inseguros_sao_reportados(tmp_path):
    doc = novo_documento("p")
    doc.inserir(ElementoEditorial("image", propriedades={"resource": "foto.png"}))
    doc.inserir(ElementoEditorial("image", propriedades={"resource": "../fora.png"}))
    assert validar_recursos(doc, tmp_path) == ["recurso ausente: foto.png",
                                                "recurso fora de edicao/recursos: ../fora.png"]
