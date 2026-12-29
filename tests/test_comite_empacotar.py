"""KD-5 (SPEC-ocr-comite): o empacotamento dos recortes, numa pasta-fixture.

CA-KD5.2: as receitas do pacote dão os bytes da receita do app, e a `r32e` dá os mesmos bytes
que o `CharDataset` do core lê da mesma pasta. CA-KD5.3: o pacote não fica sob o repositório.
A quarentena vale só no treino, e a cópia exata não entra.
"""

from __future__ import annotations

import hashlib
import sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "ferramentas" / "comite"))

import empacotar as emp  # noqa: E402
import partes as pt  # noqa: E402
from abbychess.comite import entrada  # noqa: E402


def _png(pasta: Path, caminho: str, semente: int, forma=(37, 23)) -> bytes:
    gerador = np.random.default_rng(semente)
    imagem = gerador.integers(0, 256, forma).astype(np.uint8)
    ok, dados = cv2.imencode(".png", imagem)
    destino = pasta / caminho
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(dados.tobytes())
    return imagem.tobytes()


def _base(pasta: Path):
    """Três classes em 20 grupos, uma cópia exata e um recorte já em 32×32."""
    registros = []
    for g in range(20):
        for classe in ("lower_a", "lower_b", "digit_1"):
            caminho = f"{classe}/g{g}.png"
            pixels = _png(pasta, caminho, semente=g * 7 + len(classe))
            registros.append({"caminho": caminho, "classe": classe, "grupo": g,
                              "sha1_pixels": hashlib.sha1(pixels).hexdigest(), "copia_de": None,
                              "duplicata_de": None, "esticado": False})
    pixels = _png(pasta, "lower_a/esticado.png", semente=999, forma=(32, 32))
    registros.append({"caminho": "lower_a/esticado.png", "classe": "lower_a", "grupo": 0,
                      "sha1_pixels": hashlib.sha1(pixels).hexdigest(), "copia_de": None,
                      "duplicata_de": None, "esticado": True})
    copia = dict(registros[0], caminho="lower_a/copia.png", copia_de=registros[0]["caminho"])
    (pasta / copia["caminho"]).write_bytes((pasta / registros[0]["caminho"]).read_bytes())
    registros.append(copia)
    return registros


@pytest.fixture
def base(tmp_path):
    origem = tmp_path / "training_data"
    return origem, _base(origem)


def _empacotar(base, tmp_path, **kw):
    origem, registros = base
    saida = tmp_path / "pacote"
    pacote = emp.empacotar(registros, "sha-do-manifesto", origem, saida, processos=1,
                           caractere=lambda pasta: pasta[-1], **kw)
    return pacote, emp.carregar(saida), saida


def test_ca_kd5_2_o_pacote_tem_os_bytes_da_receita_do_app(base, tmp_path):
    origem, _registros = base
    _pacote, carregado, saida = _empacotar(base, tmp_path)
    caminhos = (saida / "caminhos.txt").read_text(encoding="utf-8").splitlines()
    for i, caminho in enumerate(caminhos):
        cinza = entrada.cinza_do_png((origem / caminho).read_bytes())
        for receita in emp.RECEITAS:
            assert carregado[receita][i].tobytes() == entrada.aplicar(receita, cinza).tobytes()


def test_ca_kd5_2_a_r32e_e_a_do_core(base, tmp_path):
    """O `CharDataset` do core, lendo a mesma pasta, dá as mesmas imagens em cada classe."""
    neural_trainer = pytest.importorskip("core.neural_trainer")
    origem, _registros = base
    (origem / "lower_a" / "copia.png").unlink()
    _pacote, carregado, _saida = _empacotar(base, tmp_path)
    core = neural_trainer.CharDataset(str(origem), augment=False)
    for pasta, indice in core.label_map.items():
        do_core = Counter(core.data[i].tobytes() for i, r in enumerate(core.labels) if r == indice)
        nosso = carregado["pastas"].index(pasta)
        daqui = Counter(carregado["r32e"][i].tobytes()
                        for i in np.flatnonzero(carregado["rotulos"] == nosso))
        assert do_core == daqui, pasta


def test_a_copia_exata_fica_fora_e_as_classes_seguem_o_core(base, tmp_path):
    pacote, carregado, saida = _empacotar(base, tmp_path)
    caminhos = (saida / "caminhos.txt").read_text(encoding="utf-8").splitlines()
    assert "lower_a/copia.png" not in caminhos and len(caminhos) == 61 == pacote["recortes"]
    assert pacote["pastas"] == ["digit_1", "lower_a", "lower_b"]
    assert pacote["idx_to_char"] == {"0": "1", "1": "a", "2": "b"}
    assert carregado["r32e"].shape == (61, 32, 32) and carregado["rotulos"].dtype == np.int16
    assert set(np.unique(carregado["parte"])) == {0, 1}
    assert carregado["esticado"].sum() == 1


def test_a_parte_segue_a_divisao_por_grupo(base, tmp_path):
    origem, registros = base
    pacote, carregado, _saida = _empacotar(base, tmp_path)
    validacao = set(pacote["grupos_da_validacao"])
    assert validacao == set(pt.dividir(registros)["grupos_da_validacao"])
    assert all((g in validacao) == bool(p) for g, p in zip(carregado["grupo"], carregado["parte"]))
    assert pacote["divisao"]["vazamentos"] == {"pixels_em_duas_partes": 0,
                                               "duplicatas_em_duas_partes": 0}


def test_a_quarentena_vale_so_no_treino(base, tmp_path):
    origem, registros = base
    validacao = set(pt.dividir(registros)["grupos_da_validacao"])
    g_val = min(validacao)
    g_tre = min(g for g in range(20) if g not in validacao)
    quarentena = {f"lower_b/g{g_tre}.png": {"caminho": f"lower_b/g{g_tre}.png", "decisao": "descartar"},
                  f"lower_a/g{g_tre}.png": {"caminho": f"lower_a/g{g_tre}.png", "decisao": "trocar",
                                            "classe": "lower_b"},
                  f"lower_b/g{g_val}.png": {"caminho": f"lower_b/g{g_val}.png", "decisao": "descartar"}}
    pacote, carregado, saida = _empacotar(base, tmp_path, quarentena=quarentena)
    caminhos = (saida / "caminhos.txt").read_text(encoding="utf-8").splitlines()
    assert f"lower_b/g{g_tre}.png" not in caminhos
    assert f"lower_b/g{g_val}.png" in caminhos
    trocado = caminhos.index(f"lower_a/g{g_tre}.png")
    assert pacote["pastas"][carregado["rotulos"][trocado]] == "lower_b"
    assert pacote["quarentena"] == {"descartar": 2, "trocar": 1}


def test_ca_kd5_3_o_pacote_nao_fica_sob_o_repositorio(base):
    origem, registros = base
    with pytest.raises(ValueError, match="CA-KD5.3"):
        emp.empacotar(registros, "x", origem, RAIZ / "dados-do-comite", processos=1,
                      caractere=str)
    assert not (RAIZ / "dados-do-comite").exists()


def test_a_quarentena_recusa_decisao_desconhecida(tmp_path):
    arquivo = tmp_path / "quarentena.jsonl"
    arquivo.write_text('{"caminho": "a/1.png", "decisao": "apagar"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="apagar"):
        emp.ler_quarentena(arquivo)


def test_dec_k6_a_ligadura_rara_sai_do_pacote(base, tmp_path):
    """Dec-K6 a: a ligadura com menos de 20 recortes some como classe; a de 20 fica."""
    origem, registros = base
    for n, classe in ((19, "ligature_ff"), (20, "ligature_fi")):
        for g in range(n):
            caminho = f"{classe}/g{g}.png"
            pixels = _png(origem, caminho, semente=5000 + g + len(classe) * 100)
            registros.append({"caminho": caminho, "classe": classe, "grupo": g % 20,
                              "sha1_pixels": hashlib.sha1(pixels).hexdigest(), "copia_de": None,
                              "duplicata_de": None, "esticado": False})
    pacote, carregado, saida = _empacotar(base, tmp_path)
    assert pacote["ligaduras_desfeitas"] == {"ligature_ff": 19}
    assert "ligature_ff" not in pacote["pastas"] and "ligature_fi" in pacote["pastas"]
    caminhos = (saida / "caminhos.txt").read_text(encoding="utf-8").splitlines()
    assert not any(c.startswith("ligature_ff/") for c in caminhos)
    assert len(caminhos) == 61 + 20 == len(carregado["rotulos"])
    mantido, _c, _s = _empacotar(base, tmp_path, desfazer_ligaduras=False)
    assert mantido["ligaduras_desfeitas"] == {} and "ligature_ff" in mantido["pastas"]


def test_dec_k6_conta_depois_da_quarentena():
    escolhidos = [(k, "ligature_ab", "treino") for k in range(20)] + [(99, "lower_a", "treino")]
    ficam, desfeitas = emp.desfazer_ligaduras_raras(escolhidos)
    assert desfeitas == {} and len(ficam) == 21
    ficam, desfeitas = emp.desfazer_ligaduras_raras(escolhidos[1:])
    assert desfeitas == {"ligature_ab": 19} and ficam == [(99, "lower_a", "treino")]
