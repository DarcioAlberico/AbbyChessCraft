"""Gravação atômica dos arquivos do projeto (SPEC §4.3).

Todo arquivo do projeto é gravado do mesmo jeito: o conteúdo vai para
`<nome>.tmp` ao lado, passa por `fsync` e troca de lugar com o antigo por
`os.replace`. Quem lê depois acha o antigo inteiro ou o novo inteiro, nunca um
JSON pela metade.

No Windows, um antivírus ou o indexador que abriu o arquivo um instante faz o
`os.replace` falhar com `PermissionError`. A gravação tenta de novo
`TENTATIVAS` vezes, com `ESPERA` segundos entre elas; se não der, apaga o
temporário e deixa o erro subir, com o arquivo antigo intacto. Qualquer outra
falha (disco cheio, interrupção) também apaga o temporário e sobe na hora. Os
temporários que sobrarem de uma queda do processo são apagados ao abrir o
projeto (`limpar_temporarios`).

Um projeto de versão mais nova que a do programa abre só para leitura: a pasta
dele fica `protegida`, e qualquer gravação ou remoção dentro dela recusa com
`SomenteLeitura`. A trava fica aqui, e não em cada chamador, para que nenhum
caminho de gravação escape dela. Ela conta referências: duas aberturas da mesma
pasta só para leitura precisam de dois `liberar` para soltá-la.

As chamadas ao sistema (`_abrir_fd`, `_write`, `_fsync`, `_replace`) são nomes
deste módulo para os testes injetarem falha nelas sem trocar as etapas.
"""

from __future__ import annotations

import json
import hashlib
import os
import tempfile
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Callable, List, Optional, Union

TENTATIVAS = 5
ESPERA = 0.05
SUFIXO_TEMPORARIO = ".tmp"
#: Os temporários que `limpar_temporarios` apaga: só os que esta gravação cria.
EXTENSOES_GRAVADAS = (".json", ".bak", ".txt", ".png", ".jpg", ".jpeg", ".gif", ".webp")

Caminho = Union[str, Path]

_abrir_fd = os.open
_write = os.write
_fsync = os.fsync
_replace = os.replace

_protegidas: Counter = Counter()
_trava = threading.Lock()


class SomenteLeitura(PermissionError):
    """Gravar num projeto aberto só para leitura."""


def protegida(caminho: Caminho) -> bool:
    """Se o caminho está dentro de uma pasta aberta só para leitura."""
    alvo = Path(caminho).resolve()
    with _trava:
        return any(alvo == p or p in alvo.parents for p, n in _protegidas.items() if n > 0)


def proteger(pasta: Caminho) -> None:
    with _trava:
        _protegidas[Path(pasta).resolve()] += 1


def liberar(pasta: Caminho) -> None:
    chave = Path(pasta).resolve()
    with _trava:
        if _protegidas[chave] > 1:
            _protegidas[chave] -= 1
        else:
            _protegidas.pop(chave, None)


#: O arquivo da trava entre processos de um projeto (SPEC-qualidade Q-P5): um byte travado
#: pelo sistema (msvcrt no Windows, flock fora dele), solto quando o processo fecha o
#: projeto ou morre.
ARQUIVO_DA_TRAVA = "projeto.lock"
#: O byte que o Windows trava, longe do conteúdo (o arquivo fica vazio): ler ou copiar a
#: `projeto.lock` (um backup, o Explorer) não esbarra na trava.
BYTE_DA_TRAVA = 1 << 30
#: pasta -> [descritor da trava, quantos projetos abertos a usam] deste processo.
_donas: dict = {}
_consultas: set = set()


class ConflitoDeTrava(OSError):
    """O projeto está em uso por outro processo ou sessão."""


def ha_diario_cli_pendente(pasta: Caminho) -> bool:
    """Impede abertura para gravação enquanto uma operação CLI precisa de recuperação."""
    raiz = Path(pasta) / ".cli-historico"
    pendente = raiz / "pendente.json"
    return raiz.is_symlink() or pendente.exists() or pendente.is_symlink()


def diario_cli_multipagina(pasta: Caminho) -> bool:
    """Um diário multipágina (ou ilegível) não permite leitura parcial pela GUI."""
    raiz = Path(pasta) / ".cli-historico"
    pendente = raiz / "pendente.json"
    if raiz.is_symlink() or pendente.is_symlink():
        return True
    try:
        ponteiro = json.loads(pendente.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False
    except (OSError, ValueError, UnicodeError):
        return True
    return not isinstance(ponteiro, dict) or ponteiro.get("versao") != 1


def _tomar_coordenacao(pasta: Path) -> int:
    """Trava externa persistente; nunca remover o arquivo, para não dividir a trava."""
    raiz = Path(tempfile.gettempdir()) / "abbychesscraft-travas-v1"
    raiz.mkdir(parents=True, exist_ok=True)
    chave = os.path.normcase(str(pasta.resolve())).encode("utf-8")
    nome = hashlib.sha256(chave).hexdigest() + ".lock"
    fd = os.open(raiz / nome, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        _travar(fd)
    except BaseException:
        os.close(fd)
        raise
    return fd


def tomar_para_consulta(pasta: Caminho) -> tuple:
    """Reserva exclusiva sem criar ou alterar arquivo dentro do projeto."""
    chave = Path(pasta).resolve()
    with _trava:
        if chave in _donas or chave in _consultas:
            raise ConflitoDeTrava("O projeto está aberto; feche-o antes da consulta.")
        try:
            externa = _tomar_coordenacao(chave)
        except OSError as erro:
            raise ConflitoDeTrava("O projeto está em uso ou não foi possível obter a trava; "
                                  "feche o projeto na interface e tente novamente.") from erro
        legado = None
        try:
            try:
                legado = os.open(chave / ARQUIVO_DA_TRAVA, os.O_RDWR)
            except FileNotFoundError:
                pass
            if legado is not None:
                _travar(legado)
        except BaseException as erro:
            if legado is not None:
                os.close(legado)
            os.close(externa)
            if isinstance(erro, OSError):
                raise ConflitoDeTrava("O projeto está aberto; feche-o antes da consulta.") from erro
            raise
        _consultas.add(chave)
        return chave, externa, legado


def soltar_consulta(reserva: tuple) -> None:
    chave, externa, legado = reserva
    with _trava:
        if legado is not None:
            os.close(legado)
        os.close(externa)
        _consultas.remove(chave)


def _travar(fd: int) -> None:
    if os.name == "nt":
        import msvcrt

        os.lseek(fd, BYTE_DA_TRAVA, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def tomar_a_pasta(pasta: Caminho) -> bool:
    """A pasta do projeto para gravar, contra outro processo: falso se outro já a tem. No
    mesmo processo, cada abertura conta (como `proteger`), e cada `soltar_a_pasta` desconta.
    Se não puder obter ambas as travas, recusa a abertura para gravação."""
    chave = Path(pasta).resolve()
    with _trava:
        dona = _donas.get(chave)
        if dona is not None:
            dona[1] += 1
            return True
        if chave in _consultas:
            return False
        try:
            externa = _tomar_coordenacao(chave)
        except OSError:
            return False
        try:
            fd = os.open(chave / ARQUIVO_DA_TRAVA, os.O_RDWR | os.O_CREAT, 0o644)
        except BaseException as erro:
            os.close(externa)
            if isinstance(erro, OSError):
                return False
            raise
        try:
            _travar(fd)
        except BaseException as erro:
            os.close(fd)
            os.close(externa)
            if isinstance(erro, OSError):
                return False
            raise
        _donas[chave] = [fd, 1, externa]
        return True


def soltar_a_pasta(pasta: Caminho) -> None:
    chave = Path(pasta).resolve()
    with _trava:
        dona = _donas.get(chave)
        if dona is None:
            return
        dona[1] -= 1
        if dona[1] <= 0:
            del _donas[chave]
            os.close(dona[0])                   # fechar o descritor solta a trava
            os.close(dona[2])


def _recusar_se_protegida(caminho: Path) -> None:
    if protegida(caminho):
        raise SomenteLeitura(
            f"O projeto está aberto só para leitura; {caminho.name} não foi gravado.")


def temporario_de(caminho: Caminho) -> Path:
    caminho = Path(caminho)
    return caminho.with_name(caminho.name + SUFIXO_TEMPORARIO)


def _escrever(temporario: Path, dados: bytes) -> int:
    fd = _abrir_fd(temporario, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0))
    try:
        vista = memoryview(dados)
        while vista:
            vista = vista[_write(fd, vista):]
    except BaseException:
        os.close(fd)
        raise
    return fd


def _sincronizar(fd: int) -> None:
    try:
        _fsync(fd)
    finally:
        os.close(fd)


def _trocar(temporario: Path, caminho: Path) -> None:
    _replace(temporario, caminho)


def gravar_bytes(caminho: Caminho, dados: bytes) -> None:
    """Grava `dados` em `caminho` de forma atômica, com novas tentativas."""
    caminho = Path(caminho)
    _recusar_se_protegida(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = temporario_de(caminho)
    gravado = False
    try:
        for tentativa in range(TENTATIVAS):
            try:
                _sincronizar(_escrever(temporario, dados))
                _trocar(temporario, caminho)
                gravado = True
                return
            except PermissionError:
                if tentativa == TENTATIVAS - 1:
                    raise
                time.sleep(ESPERA)
    finally:
        if not gravado:
            temporario.unlink(missing_ok=True)


def gravar_por(caminho: Caminho, escrever: Callable[[Path], None],
               conferir: Optional[Callable[[Path], None]] = None) -> None:
    """O arquivo que outro escreve (o que se exporta: o zip do EPUB e do DOCX, o PDF do
    PyMuPDF, o texto), por um caminho só (SPEC-qualidade Q-E4): `escrever(temporario)` grava
    num temporário de nome único ao lado (duas exportações seguidas não se pisam);
    `conferir(temporario)`, se vier, levanta para recusá-lo (Q-E3); só então ele troca com o
    arquivo, com as novas tentativas de `gravar_bytes` (o Word ou o leitor com o anterior
    aberto). O temporário nunca fica, e uma falha deixa o anterior como estava."""
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    fd, nome = tempfile.mkstemp(prefix=f".{caminho.stem}-", suffix=SUFIXO_TEMPORARIO,
                                dir=caminho.parent)
    os.close(fd)
    temporario = Path(nome)
    try:
        escrever(temporario)
        if conferir is not None:
            conferir(temporario)
        os.chmod(temporario, 0o644)             # o mkstemp nasce 0600
        for tentativa in range(TENTATIVAS):
            try:
                _trocar(temporario, caminho)
                return
            except PermissionError:
                if tentativa == TENTATIVAS - 1:
                    raise
                time.sleep(ESPERA)
    finally:
        temporario.unlink(missing_ok=True)


def gravar_texto(caminho: Caminho, texto: str) -> None:
    """Texto em UTF-8 sem BOM e com LF."""
    gravar_bytes(caminho, texto.encode("utf-8"))


def gravar_json(caminho: Caminho, dados) -> None:
    gravar_texto(caminho, json.dumps(dados, ensure_ascii=False, indent=1))


def apagar(caminho: Caminho) -> None:
    """Remove um arquivo do projeto, se existir, com as novas tentativas da gravação (o
    antivírus que o segura um instante); recusa em projeto só para leitura."""
    caminho = Path(caminho)
    _recusar_se_protegida(caminho)
    for tentativa in range(TENTATIVAS):
        try:
            caminho.unlink(missing_ok=True)
            return
        except PermissionError:
            if tentativa == TENTATIVAS - 1:
                raise
            time.sleep(ESPERA)


def limpar_temporarios(pasta: Caminho) -> List[Path]:
    """Apaga os temporários (`*.json.tmp`, `*.txt.tmp`, `*.png.tmp`) que uma gravação
    interrompida deixou na pasta. Devolve quais.

    Um segundo processo com o mesmo projeto aberto perderia um temporário em andamento:
    o programa não foi feito para isso (§4.3, escritor único).
    """
    pasta = Path(pasta)
    if protegida(pasta):
        return []
    apagados = []
    for extensao in EXTENSOES_GRAVADAS:
        for sobra in pasta.rglob(f"*{extensao}{SUFIXO_TEMPORARIO}"):
            if not sobra.is_file():
                continue
            try:
                sobra.unlink()
                apagados.append(sobra)
            except OSError:
                pass                # outro processo ainda está com ele; fica para a próxima
    return apagados
