"""KD-1 (SPEC-ocr-comite): o inventário dos recortes (`ferramentas/comite/inventario.py`), numa
pasta-fixture: cobertura e repetição (CA-KD1.1), relatório (CA-KD1.2) e só leitura (CA-KD1.3)."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, PngImagePlugin

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "ferramentas" / "comite"))

import inventario as inv  # noqa: E402

HORA = 3600 * 10**9
BASE = 1_780_000_000 * 10**9  # um instante qualquer, em ns


def _glifo(semente: int, lado=(32, 32)) -> Image.Image:
    rng = np.random.default_rng(semente)
    pixels = np.full(lado[::-1], 235, dtype=np.uint8)
    y0, x0 = rng.integers(2, 8, size=2)
    pixels[y0:y0 + lado[1] // 2, x0:x0 + 4] = 30
    pixels[y0:y0 + 4, x0:x0 + lado[0] // 2] = 30
    return Image.fromarray(pixels)


def _gravar(pasta: Path, nome: str, imagem: Image.Image, mtime_ns: int, metadado=False) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    info = PngImagePlugin.PngInfo() if metadado else None
    if info:
        info.add_text("tamanho_original", "40x50")
    imagem.save(pasta / nome, pnginfo=info)
    os.utime(pasta / nome, ns=(mtime_ns, mtime_ns))


@pytest.fixture
def recortes(tmp_path):
    """Duas classes e duas rodadas (12 h de lacuna); uma duplicata exata, uma quase, um recorte
    com o mesmo pixel nas duas classes, um com metadado, nomes dos três padrões."""
    origem = tmp_path / "core" / "training_data"
    a, b = origem / "lower_a", origem / "sym_9814"
    _gravar(a, "00000001-aaaa-4aaa-8aaa-000000000001.png", _glifo(1), BASE)
    _gravar(a, "00000002-aaaa-4aaa-8aaa-000000000002.png", _glifo(1), BASE + 1)  # exata
    quase = np.asarray(_glifo(1)).copy()
    quase[0, 0] = 200
    _gravar(a, "00000003-aaaa-4aaa-8aaa-000000000003.png", Image.fromarray(quase), BASE + 2)
    _gravar(a, "c091_p0012_1a2b3c4d.png", _glifo(2, (40, 52)), BASE + 12 * HORA)
    _gravar(a, "p0013_c085_5e6f7a8b.png", _glifo(3, (38, 50)), BASE + 12 * HORA + 1)
    _gravar(b, "00000004-aaaa-4aaa-8aaa-000000000004.png", _glifo(1), BASE + 3)  # entre classes
    _gravar(b, "00000005-aaaa-4aaa-8aaa-000000000005.png", _glifo(4), BASE + 4, metadado=True)
    (origem.parent / "model_meta.json").write_text(json.dumps({"label_map": {"lower_a": 0}}),
                                                   encoding="utf-8")
    return origem


def _estado(origem: Path) -> dict:
    return {p.relative_to(origem).as_posix(): (hashlib.sha1(p.read_bytes()).hexdigest(),
                                               p.stat().st_mtime_ns)
            for p in origem.rglob("*") if p.is_file()}


def test_ca_kd1_1_cobre_tudo_e_repetir_da_o_mesmo_sha(recortes, tmp_path):
    saida = tmp_path / "inventario"
    primeiro = inv.inventariar(recortes, saida, processos=2, k=2)
    linhas = (saida / "manifesto.jsonl").read_text(encoding="utf-8").splitlines()
    assert primeiro["arquivos"] == len(linhas) == 7 and primeiro["lidos_agora"] == 7
    assert np.load(saida / "pixels32.npy").shape == (7, 32, 32)
    segundo = inv.inventariar(recortes, saida, processos=2, k=2)
    assert segundo["lidos_agora"] == 0
    assert segundo["sha256_do_manifesto"] == primeiro["sha256_do_manifesto"]
    alvo = recortes / "lower_a" / "c091_p0012_1a2b3c4d.png"
    _glifo(9, (40, 52)).save(alvo)
    terceiro = inv.inventariar(recortes, saida, processos=2, k=2)
    assert terceiro["lidos_agora"] == 1
    assert terceiro["sha256_do_manifesto"] != primeiro["sha256_do_manifesto"]


def test_ca_kd1_2_o_relatorio(recortes, tmp_path):
    r = inv.inventariar(recortes, tmp_path / "inventario", processos=2, k=2)
    assert r["por_classe"] == {"lower_a": 5, "sym_9814": 2}
    assert r["classes_raras"] == ["lower_a", "sym_9814"] and r["classes_novas"] == ["sym_9814"]
    assert r["esticado"] == round(4 / 7, 4)  # o com metadado e os dois com nome não são
    assert r["padroes_do_nome"] == {"uuid": 5, "c_p": 1, "p_c": 1}
    assert r["origem_do_rotulo"] == {"None": 5, "coleta": 2}
    assert r["procedencia"]["rodadas"] == 2 and r["procedencia"]["com_livro"] == 0
    assert r["procedencia"]["so_com_rodada"] == 7
    dups = r["duplicatas"]
    # Na classe, o 2.º UUID é cópia exata do 1.º; o do `sym_9814` tem os mesmos pixels noutra
    # classe (conflito de rótulo, não cópia). O 3.º difere num pixel: quase duplicata.
    assert dups["exatas_arquivos_a_mais"] == 1 and dups["unicos_exatos"] == 6
    assert dups["pixels_em_mais_de_uma_classe"] == 1
    assert dups["recortes_com_rotulo_em_conflito"] == 3
    assert dups["quase_arquivos_a_mais"] == 1 and dups["unicos_depois_da_quase"] == 5
    assert r["grupos"]["k"] <= 2 and r["grupos"]["pureza"]["n"] == 7
    for chave in ("dias_de_copia", "recusados"):
        assert chave in r["procedencia"]
    assert "lower_a/" not in json.dumps(r)  # nenhum caminho de arquivo no relatório


def test_ca_kd1_3_nao_move_nao_apaga_nao_reescreve(recortes, tmp_path):
    antes = _estado(recortes)
    inv.inventariar(recortes, tmp_path / "inventario", processos=2, k=2)
    assert _estado(recortes) == antes


def test_o_manifesto_por_arquivo(recortes, tmp_path):
    saida = tmp_path / "inventario"
    inv.inventariar(recortes, saida, processos=2, k=2)
    registros = {json.loads(ln)["caminho"]: json.loads(ln)
                 for ln in (saida / "manifesto.jsonl").read_text(encoding="utf-8").splitlines()}
    coleta = registros["lower_a/c091_p0012_1a2b3c4d.png"]
    assert (coleta["pagina"], coleta["confianca"], coleta["esticado"]) == (12, 0.91, False)
    assert (coleta["largura"], coleta["altura"]) == (40, 52) and coleta["rodada"] == "r001"
    uuid = registros["lower_a/00000001-aaaa-4aaa-8aaa-000000000001.png"]
    assert uuid["esticado"] and uuid["rodada"] == "r000" and len(uuid["phash"]) == 16
    assert not registros["sym_9814/00000005-aaaa-4aaa-8aaa-000000000005.png"]["esticado"]


def test_os_dias_de_copia_ficam_sem_rodada(monkeypatch):
    monkeypatch.setattr(inv, "DIA_DE_COPIA", 2)
    registros = [{"mtime_ns": BASE + n} for n in range(3)] + [{"mtime_ns": BASE + 48 * HORA}]
    copias = inv.dias_de_copia(registros)
    assert list(copias.values()) == [3]
    assert inv.rodadas(registros, copias) == [None, None, None, "r000"]


def test_a_lacuna_de_seis_horas_abre_rodada():
    registros = [{"mtime_ns": BASE}, {"mtime_ns": BASE + 5 * HORA}, {"mtime_ns": BASE + 12 * HORA}]
    assert inv.rodadas(registros, {}) == ["r000", "r000", "r001"]


def test_pares_quase_pelo_indice_multibloco():
    base = 0x0123_4567_89AB_CDEF
    hashes = np.array([base, base ^ 0b1, base ^ (1 << 20 | 1 << 40), base ^ 0b111,
                       base ^ (1 << 3 | 1 << 19 | 1 << 35 | 1 << 51)], dtype=np.uint64)
    assert inv.pares_quase(hashes) == [(0, 1), (0, 2), (1, 3)]


def test_o_nome_diz_pagina_confianca_e_origem():
    assert inv.do_nome("c091_p0012_1a2b3c4d.png") == {"padrao": "c_p", "pagina": 12,
                                                      "confianca": 0.91, "origem": None}
    assert inv.do_nome("c050_p0001_oabcdef0123456789_1a2b3c4d.png")["origem"] == "abcdef0123456789"
    assert inv.do_nome("p0013_c085_5e6f7a8b.png")["padrao"] == "p_c"
    assert inv.do_nome("00000001-aaaa-4aaa-8aaa-000000000001.png")["padrao"] == "uuid"


def test_a_pureza_contra_o_acaso():
    sim = inv.pureza([0, 0, 1, 1], ["r0", "r0", "r1", "r1"])
    nao = inv.pureza([0, 1, 0, 1], ["r0", "r0", "r1", "r1"])
    assert sim["acerto"] == 1.0 and sim["grupo_substitui_o_livro"]
    assert nao["acerto"] == 0.5 and not nao["grupo_substitui_o_livro"]


def test_a_deduplicacao_no_manifesto(recortes, tmp_path):
    saida = tmp_path / "inventario"
    inv.inventariar(recortes, saida, processos=2, k=2)
    r = {json.loads(ln)["caminho"]: json.loads(ln)
         for ln in (saida / "manifesto.jsonl").read_text(encoding="utf-8").splitlines()}
    primeiro = "lower_a/00000001-aaaa-4aaa-8aaa-000000000001.png"
    assert r[primeiro]["copia_de"] is None and r[primeiro]["duplicata_de"] is None
    copia = r["lower_a/00000002-aaaa-4aaa-8aaa-000000000002.png"]
    assert copia["copia_de"] == primeiro and copia["duplicata_de"] == primeiro
    quase = r["lower_a/00000003-aaaa-4aaa-8aaa-000000000003.png"]
    assert quase["copia_de"] is None and quase["duplicata_de"] == primeiro
    outro = r["sym_9814/00000004-aaaa-4aaa-8aaa-000000000004.png"]
    assert outro["copia_de"] is None and outro["rotulo_em_conflito"]
    assert r["lower_a/c091_p0012_1a2b3c4d.png"]["duplicata_de"] is None


def test_o_phash_sozinho_nao_basta_os_pixels_confirmam():
    """Dois recortes de mesmo pHash e pixels bem diferentes não são quase duplicata."""
    pixels = np.zeros((3, 32, 32), dtype=np.uint8)
    pixels[1] = 1          # diferença média 1: confirma
    pixels[2] = 90         # diferença média 90: não
    registros = [{"classe": "a", "sha1_pixels": str(k), "phash": "0" * 16,
                  "caminho": f"a/{k}.png"} for k in range(3)]
    contagem = inv.marcar_duplicatas(registros, pixels)
    assert contagem["candidatos"] == 3 and contagem["confirmados"] == 1
    assert [r["duplicata_de"] for r in registros] == [None, "a/0.png", None]
