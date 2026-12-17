r"""KT-2 (SPEC-ocr-comite): a trava de carga pesada e o vigia de memória.

**Uma carga pesada por vez.** A trava é um arquivo, `%LOCALAPPDATA%\AbbyChessCraft\carga.lock`,
com o pid, o tipo e o início de quem a tomou. Pid morto libera (o treino que caiu não prende a
máquina). Quem a toma: o treino; depois, a suíte do `pre-push`, o `portao.py`, as medidas, a
catraca e o lote (cada um pela mesma função `tomar`).

**Antes de começar** (`podem_comecar`), recusa dizendo o motivo:

1. outra carga pela **linha de comando** (`pytest`, `ferramentas\medir|catraca|portao`): tudo é
   `python.exe`, então o nome do processo não diz nada. O Ollama, o `llama-server` e o LM Studio
   só contam com um modelo carregado (o processo com 1 GB ou mais de memória): abertos na
   bandeja, não pesam;
2. um `python.exe` do projeto acima de 50 % de CPU na janela de medida (o órfão de teste);
3. menos de 6 GB de RAM disponível, 4 GB de commit livre, 4 GB de VRAM livre, CPU total acima de
   25 % ou menos de 15 GB de disco livre.

**Durante** (`Vigia`, uma thread a cada 5 s): RAM abaixo de 1,5 GB, commit abaixo de 1 GB ou VRAM
abaixo de 0,5 GB acende `parar`, com o motivo; o treino salva o ponto e sai.
"""

from __future__ import annotations

import contextlib
import ctypes
import datetime
import json
import os
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional

import psutil

GB = 2**30
RAIZ = Path(__file__).resolve().parents[2]
#: Sempre carga: a suíte e as medidas.
PADROES = re.compile(r"pytest|ferramentas[\\/](?:medir|catraca|portao)", re.IGNORECASE)
#: Carga só com modelo carregado: o Ollama e o LM Studio ficam abertos na bandeja sem pesar.
SERVIDORES_DE_MODELO = re.compile(r"ollama|llama-server|lm[ -]?studio", re.IGNORECASE)
MODELO_CARREGADO = 1 * GB


@dataclass(frozen=True)
class Limites:
    ram_para_comecar: float = 6 * GB
    commit_para_comecar: float = 4 * GB
    vram_para_comecar: float = 4 * GB
    cpu_para_comecar: float = 25.0
    disco_para_comecar: float = 15 * GB
    ram_para_parar: float = 1.5 * GB
    commit_para_parar: float = 1 * GB
    vram_para_parar: float = 0.5 * GB
    cpu_do_orfao: float = 50.0


class TravaTomada(RuntimeError):
    """Outra carga pesada tem a trava ou roda sem ela; a mensagem diz qual."""


def arquivo_padrao() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "AbbyChessCraft" / "carga.lock"


def pid_vivo(pid: int) -> bool:
    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except (psutil.NoSuchProcess, psutil.AccessDenied, ValueError):
        return False


def ler_trava(arquivo: Path) -> Optional[dict]:
    try:
        return json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


@contextlib.contextmanager
def tomar(tipo: str, arquivo: Optional[Path] = None) -> Iterator[dict]:
    """Toma a trava pelo bloco. Recusa se outro pid vivo a tem; a de pid morto é tomada."""
    arquivo = arquivo or arquivo_padrao()
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    dono = {"pid": os.getpid(), "tipo": tipo,
            "inicio": datetime.datetime.now().isoformat(timespec="seconds")}
    for _tentativa in range(2):
        try:
            with open(arquivo, "x", encoding="utf-8") as f:
                json.dump(dono, f)
            break
        except FileExistsError:
            atual = ler_trava(arquivo)
            if atual and atual.get("pid") != os.getpid() and pid_vivo(int(atual.get("pid", -1))):
                raise TravaTomada(f"a trava de carga é de {atual.get('tipo')} (pid {atual['pid']}, "
                                  f"desde {atual.get('inicio')}): {arquivo}") from None
            arquivo.unlink(missing_ok=True)
    else:
        raise TravaTomada(f"não consegui tomar a trava de carga: {arquivo}")
    try:
        yield dono
    finally:
        atual = ler_trava(arquivo)
        if atual and atual.get("pid") == os.getpid():
            arquivo.unlink(missing_ok=True)


# ----------------------------------------------------------------------
# As medidas da máquina
# ----------------------------------------------------------------------

class _MemoriaWindows(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def commit_livre() -> float:
    """Bytes de commit livres (limite de commit menos o comprometido). Fora do Windows, a RAM
    disponível mais a troca livre."""
    if os.name == "nt":
        estado = _MemoriaWindows()
        estado.dwLength = ctypes.sizeof(_MemoriaWindows)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(estado)):
            return float(estado.ullAvailPageFile)
    return float(psutil.virtual_memory().available + psutil.swap_memory().free)


def vram_livre() -> Optional[float]:
    """Bytes livres da primeira GPU pelo `nvidia-smi`, ou None sem ela."""
    try:
        saida = subprocess.run(["nvidia-smi", "--query-gpu=memory.free",
                                "--format=csv,noheader,nounits"], capture_output=True,
                               text=True, timeout=10, check=True).stdout
        return float(saida.split()[0]) * 2**20
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def medir(caminho_do_disco: Path) -> Dict[str, Optional[float]]:
    return {"ram": float(psutil.virtual_memory().available), "commit": commit_livre(),
            "vram": vram_livre(), "disco": float(shutil.disk_usage(caminho_do_disco).free)}


def cargas_concorrentes(janela: float = 10.0, limites: Limites = Limites(),
                        processos: Callable = psutil.process_iter) -> List[str]:
    """As outras cargas pesadas: pela linha de comando, ou o `python.exe` do projeto que passa de
    `cpu_do_orfao` na janela."""
    proprio = {os.getpid(), *(p.pid for p in psutil.Process().parents())}
    achados, candidatos = [], []
    for processo in processos(["pid", "name", "cmdline", "memory_info"]):
        info = processo.info
        if info["pid"] in proprio:
            continue
        linha = " ".join(info.get("cmdline") or [])
        nome = info.get("name") or ""
        memoria = getattr(info.get("memory_info"), "rss", 0) or 0
        if PADROES.search(linha):
            achados.append(f"pid {info['pid']}: {linha[:120] or nome}")
        elif (SERVIDORES_DE_MODELO.search(linha) or SERVIDORES_DE_MODELO.search(nome)) \
                and memoria >= MODELO_CARREGADO:
            achados.append(f"pid {info['pid']}: {nome} com modelo carregado "
                           f"({memoria / GB:.1f} GB)")
        elif "python" in (info.get("name") or "").lower() and str(RAIZ).lower() in linha.lower():
            candidatos.append(processo)
    for processo in candidatos:
        with contextlib.suppress(psutil.Error):
            processo.cpu_percent(None)
    if candidatos and janela > 0:
        time.sleep(janela)
    for processo in candidatos:
        with contextlib.suppress(psutil.Error):
            uso = processo.cpu_percent(None)
            if uso > limites.cpu_do_orfao:
                achados.append(f"pid {processo.pid}: python.exe do projeto a {uso:.0f} % de CPU")
    return achados


def motivos_para_nao_comecar(medidas: Dict[str, Optional[float]], cpu_total: float,
                             concorrentes: List[str], limites: Limites = Limites(),
                             com_gpu: bool = True) -> List[str]:
    motivos = [f"outra carga pesada rodando: {c}" for c in concorrentes]
    for nome, chave, minimo in (("RAM disponível", "ram", limites.ram_para_comecar),
                                ("commit livre", "commit", limites.commit_para_comecar),
                                ("disco livre", "disco", limites.disco_para_comecar)):
        if medidas[chave] is not None and medidas[chave] < minimo:
            motivos.append(f"{nome} {medidas[chave] / GB:.1f} GB, abaixo de {minimo / GB:.1f} GB")
    if com_gpu:
        if medidas["vram"] is None:
            motivos.append("sem GPU (nvidia-smi não respondeu)")
        elif medidas["vram"] < limites.vram_para_comecar:
            motivos.append(f"VRAM livre {medidas['vram'] / GB:.1f} GB, abaixo de "
                           f"{limites.vram_para_comecar / GB:.1f} GB")
    if cpu_total > limites.cpu_para_comecar:
        motivos.append(f"CPU total a {cpu_total:.0f} %, acima de {limites.cpu_para_comecar:.0f} %")
    return motivos


def podem_comecar(caminho_do_disco: Path, janela: float = 10.0, limites: Limites = Limites(),
                  com_gpu: bool = True) -> List[str]:
    """Os motivos para não começar agora (vazio: pode)."""
    concorrentes = cargas_concorrentes(janela, limites)
    cpu_total = psutil.cpu_percent(interval=min(janela, 10.0) if janela > 0 else None)
    return motivos_para_nao_comecar(medir(caminho_do_disco), cpu_total, concorrentes, limites,
                                    com_gpu)


def motivo_para_parar(medidas: Dict[str, Optional[float]],
                      limites: Limites = Limites()) -> Optional[str]:
    for nome, chave, minimo in (("RAM disponível", "ram", limites.ram_para_parar),
                                ("commit livre", "commit", limites.commit_para_parar),
                                ("VRAM livre", "vram", limites.vram_para_parar)):
        if medidas.get(chave) is not None and medidas[chave] < minimo:
            return f"{nome} caiu a {medidas[chave] / GB:.2f} GB (limite {minimo / GB:.1f} GB)"
    return None


class Vigia(threading.Thread):
    """Mede a cada `intervalo` segundos; abaixo do limite, acende `parar` e guarda o motivo."""

    def __init__(self, medir_agora: Callable[[], Dict[str, Optional[float]]],
                 intervalo: float = 5.0, limites: Limites = Limites()):
        super().__init__(name="vigia-da-carga", daemon=True)
        self.medir_agora, self.intervalo, self.limites = medir_agora, intervalo, limites
        self.parar = threading.Event()
        self._fim = threading.Event()
        self.motivo: Optional[str] = None

    def run(self) -> None:
        while not self._fim.is_set():
            motivo = motivo_para_parar(self.medir_agora(), self.limites)
            if motivo:
                self.motivo = motivo
                self.parar.set()
                return
            self._fim.wait(self.intervalo)

    def encerrar(self) -> None:
        self._fim.set()
