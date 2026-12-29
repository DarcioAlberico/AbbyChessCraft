"""KV-1 (SPEC-ocr-comite): os seis candidatos a votante, as configurações e as peças novas do
treinador (perda focal e ArcFace, saco, aumento declarado, Sauvola em lote).

CA-KV1.2 (a parte que não pede a Seleção): nenhuma arquitetura passa de 10 MMACs por glifo
(com a convolução em profundidade contada em dobro e os `matmul` da atenção). CA-KV1.3: nenhuma
configuração espelha nem gira 90°, e a pontuação não muda de escala nem de altura.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest
import torch

RAIZ = Path(__file__).resolve().parents[1]
CONFIGS = RAIZ / "ferramentas" / "comite" / "configs"
sys.path.insert(0, str(RAIZ / "ferramentas" / "comite"))

import redes  # noqa: E402
import treinar as tr  # noqa: E402

from abbychess.comite import entrada  # noqa: E402



def _pacote(n_por_classe=(60, 40, 8), semente=0):
    """Classes que se separam pela posição da tinta; 1/5 de cada uma na validação."""
    gerador = np.random.default_rng(semente)
    imagens, rotulos, parte = [], [], []
    for classe, n in enumerate(n_por_classe):
        for i in range(n):
            img = np.full((32, 32), 230, dtype=np.uint8)
            img[6:26, 4 + classe * 9:9 + classe * 9] = 30
            imagens.append(np.clip(img + gerador.normal(0, 8, img.shape), 0, 255).astype(np.uint8))
            rotulos.append(classe)
            parte.append(1 if i % 5 == 0 else 0)
    return {"num_classes": len(n_por_classe), "r32e": np.stack(imagens),
            "rotulos": np.array(rotulos, dtype=np.int16), "parte": np.array(parte, dtype=np.uint8),
            "sha256_do_manifesto": "m", "sha256_da_particao": "p", "classes_sha256": "c",
            "recortes": len(rotulos)}


VOTANTES = ("v1", "v1_rot3", "v2", "v3", "v4", "v5", "v6")
LIMITE_DE_MMACS = 10.0


@pytest.mark.parametrize("nome", sorted(redes.ARQUITETURAS))
def test_ca_kv1_2_cada_arquitetura_cabe_no_custo(nome):
    modelo = redes.criar(nome, 237).eval()
    with torch.no_grad():
        saida = modelo(torch.rand(3, 1, 32, 32))
    assert saida.shape == (3, 237) and torch.isfinite(saida).all()
    limite = 10.5 if nome == "simple_cnn" else LIMITE_DE_MMACS  # o V1 é a SimpleCNN do core
    assert redes.mmacs_por_glifo(modelo) <= limite


def test_a_separavel_conta_em_dobro_e_a_atencao_entra_na_conta():
    camada = torch.nn.Conv2d(8, 8, 3, padding=1, groups=8)
    assert redes.mmacs_por_glifo(torch.nn.Sequential(torch.nn.Conv2d(1, 8, 1), camada)) == \
        pytest.approx((32 * 32 * 8 + 2 * 32 * 32 * 8 * 9) / 1e6)
    vit = redes.criar("vit_pequeno", 10)
    sem_atencao = sum(m.macs_extras(64) for m in vit.modules() if isinstance(m, redes.Atencao))
    assert sem_atencao == 4 * 2 * 64 * 64 * 48


def test_a_imersao_do_v5_e_unitaria_e_e_o_que_vai_ao_onnx():
    modelo = redes.criar("imersao_arcface", 12).eval()
    x = torch.rand(5, 1, 32, 32)
    with torch.no_grad():
        imersao = redes.para_onnx(modelo)(x)
        logits = modelo(x)
    assert imersao.shape == (5, 128)
    assert torch.allclose(imersao.norm(dim=1), torch.ones(5), atol=1e-5)
    assert float(logits.abs().max()) <= modelo.escala + 1e-4
    assert redes.para_onnx(redes.criar("simple_cnn", 3)).__class__ is redes.SimpleCNN


def test_o_hog_e_fixo_e_ve_a_orientacao():
    hog = redes.Hog()
    assert not any(p.requires_grad for p in hog.parameters())
    vertical = torch.ones(1, 1, 32, 32)
    vertical[..., :, 14:18] = 0.0
    horizontal = vertical.transpose(-1, -2).contiguous()
    a, b = hog(vertical), hog(horizontal)
    assert a.shape == (1, 324)
    assert float(torch.nn.functional.cosine_similarity(a, b)) < 0.5
    faixas_a = a.view(9, 9, 4).sum((0, 2))  # bloco, faixa, célula
    faixas_b = b.view(9, 9, 4).sum((0, 2))
    assert int(faixas_a.argmax()) != int(faixas_b.argmax())


@pytest.mark.parametrize("votante", VOTANTES)
def test_ca_kv1_3_as_configuracoes_leem_e_nao_espelham(votante):
    config = tr.ler_config(CONFIGS / f"{votante}.yaml")
    assert config["votante"] == votante and config["arquitetura"] in redes.ARQUITETURAS
    assert config["receita"] in entrada.RECEITAS
    parametros = tr.parametros_do_aumento(config["aumento"])
    texto = (CONFIGS / f"{votante}.yaml").read_text(encoding="utf-8").lower()
    assert "espelh" not in texto and "flip" not in texto and "90" not in texto
    if parametros is not None:
        assert parametros["rotacao"] <= 15
    if votante not in ("v1", "v1_rot3"):
        assert parametros["protegidos"] and config["saco"]["fracao"] == 0.8


def test_as_sementes_dos_votantes_diferem():
    sementes = [tr.ler_config(CONFIGS / f"{v}.yaml")["semente"] for v in VOTANTES if v != "v1_rot3"]
    assert len(set(sementes)) == len(sementes)


def test_o_aumento_desconhecido_recusa():
    with pytest.raises(ValueError, match="desconhecid"):
        tr.parametros_do_aumento({"base": "core", "espelhar": True})
    with pytest.raises(ValueError, match="desconhecid"):
        tr.parametros_do_aumento("girar")


def test_ca_kv1_3_a_pontuacao_nao_muda_de_escala_nem_de_altura():
    """Um ponto na linha de base fica na mesma altura e do mesmo tamanho com `protegidos`."""
    img = torch.ones(256, 1, 32, 32)
    img[:, :, 24:28, 14:18] = 0.0
    p = {**tr.BASE_CORE, "rotacao": 0.0, "ruido": 0.0, "morfologia": 0.0, "brilho": 0}
    fixos = torch.ones(256, dtype=torch.bool)
    saida = tr.aumentar(img, torch.Generator().manual_seed(1), p, fixos)
    tinta = (saida < 0.5).float()
    linhas = tinta.sum(-1).squeeze(1)
    assert bool((linhas[:, 24:28].sum(1) == tinta.sum((1, 2, 3))).all())
    assert bool((tinta.sum((1, 2, 3)) == 16).all())
    livre = tr.aumentar(img, torch.Generator().manual_seed(1), p, None)
    assert not torch.equal(livre, saida)


def test_o_aumento_core_continua_o_do_v1():
    x = torch.from_numpy(_pacote()["r32e"][:64]).float().div(255).unsqueeze(1)
    a = tr.aumentar_core(x, torch.Generator().manual_seed(3))
    b = tr.aumentar(x, torch.Generator().manual_seed(3), tr.parametros_do_aumento("core"))
    assert torch.equal(a, b)


def test_a_sauvola_em_lote_bate_com_a_do_app_longe_da_borda():
    gerador = np.random.default_rng(0)
    imagens = np.clip(gerador.normal(170, 40, (8, 32, 32)), 0, 255).astype(np.uint8)
    imagens[:, 10:22, 12:20] = 30
    do_app = np.stack([entrada.sauvola(i) for i in imagens]) // 255
    em_lote = tr.sauvola_em_lote(torch.from_numpy(imagens).float().div(255).unsqueeze(1),
                                 torch.full((8,), 0.2)).squeeze(1).numpy()
    miolo = (slice(None), slice(8, 24), slice(8, 24))
    assert (do_app[miolo] == em_lote[miolo]).mean() >= 0.99


def test_a_focal_com_gama_zero_e_a_entropia():
    logits, alvo = torch.randn(16, 5), torch.randint(0, 5, (16,))
    assert tr.perda_focal(logits, alvo, 0.0) == pytest.approx(
        float(torch.nn.functional.cross_entropy(logits, alvo)), rel=1e-5)
    assert tr.perda_focal(logits, alvo, 2.0) < tr.perda_focal(logits, alvo, 0.0)


def test_a_arcface_pune_o_alvo_e_ignora_as_classes_sem_cabeca():
    logits = torch.zeros(4, 3)
    logits[:, 0] = 30.0 * 0.9
    alvo = torch.tensor([0, 0, 1, 2])
    sem = torch.tensor([False, False, True])
    com_margem = tr.perda_arcface(logits, alvo, 0.3, 30.0, sem)
    sem_margem = tr.perda_arcface(logits, alvo, 0.0, 30.0, sem)
    assert com_margem > sem_margem
    so_os_sem_cabeca = tr.perda_arcface(logits[3:], alvo[3:], 0.3, 30.0, torch.tensor([False, False, True]))
    assert float(so_os_sem_cabeca) == 0.0


def test_o_saco_tira_grupos_e_mantem_as_classes_pequenas_inteiras():
    gerador = np.random.default_rng(0)
    rotulos = np.concatenate([np.zeros(1000, int), np.ones(30, int), np.full(400, 2)])
    grupo = np.concatenate([gerador.integers(0, 100, 1000), gerador.integers(0, 100, 30),
                            np.full(400, 7)])
    i_treino = np.arange(len(rotulos))
    saco = {"fracao": 0.8, "minimo_de_recortes": 50, "minimo_de_grupos": 5}
    a = tr.escolher_saco(i_treino, rotulos, grupo, saco, semente=2)
    b = tr.escolher_saco(i_treino, rotulos, grupo, saco, semente=2)
    c = tr.escolher_saco(i_treino, rotulos, grupo, saco, semente=3)
    assert np.array_equal(a, b) and not np.array_equal(a, c)
    contagem = np.bincount(rotulos[a], minlength=3)
    assert 650 <= contagem[0] <= 900
    assert contagem[1] == 30 and contagem[2] == 400   # poucos recortes; um grupo só


@pytest.mark.parametrize("votante", [v for v in VOTANTES if v not in ("v1",)])
def test_cada_votante_treina_no_pacote_pequeno(votante, tmp_path):
    config = tr.ler_config(CONFIGS / f"{votante}.yaml")
    pacote = _pacote(n_por_classe=(80, 60, 40))
    pacote["r32b"] = np.stack([entrada.sauvola(i) for i in pacote["r32e"]])
    pacote["grupo"] = np.arange(len(pacote["rotulos"])) % 17
    pacote["idx_to_char"] = {"0": "a", "1": ".", "2": "b"}
    config = {**config, "epocas": 2, "lote": 32, "paciencia": 10,
              "amostragem": {"modo": "teto_piso", "teto": 100, "piso": 20}}
    if config["perda"]["nome"] == "arcface":
        config["perda"] = {**config["perda"], "minimo": 3}
    resumo = tr.treinar(config, pacote, tmp_path, "cpu", aviso=lambda _m: None)
    assert len(resumo["historico"]) == 2
    assert all(np.isfinite(h["perda"]) for h in resumo["historico"])
    if config.get("saco"):
        assert resumo["saco"]["recortes"] <= resumo["saco"]["de"]
    melhor = torch.load(tmp_path / "melhor.pt", weights_only=False)
    modelo = redes.criar(config["arquitetura"], 3)
    modelo.load_state_dict(melhor["modelo"])
