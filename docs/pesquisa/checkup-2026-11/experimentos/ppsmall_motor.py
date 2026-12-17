"""Um motor nos recortes das unidades. Grava leituras-<motor>.json (recorte -> texto).

    python ppsmall_motor.py <pasta> tesseract|small|medium [--max N]

small: o reconhecedor do Ruru Chess (PP-OCRv6_small_rec em ONNX), com o pré-processamento de
ppocr-worker.ts (readLine): altura 48, bilinear, (x/255-0.5)/0.5, largura mínima 320, máx. 3200,
preenchimento 0 à direita, CTC guloso com o dicionário ['', *character_dict, ' '].
"""
import json
import math
import os
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

PASTA = Path(sys.argv[1])
MOTOR = sys.argv[2]
MAXIMO = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else None
sys.stdout.reconfigure(encoding="utf-8")
PACOTE = Path(os.environ["LOCALAPPDATA"]) / "Ruru" / "ocr" / "ppocr"


def leitor_small():
    import cv2
    import onnxruntime as ort
    import yaml

    m = json.loads((PACOTE / "ppocr.json").read_text(encoding="utf-8"))
    cfg = yaml.safe_load((PACOTE / m["dict"]).read_text(encoding="utf-8"))
    dic = ["", *cfg["PostProcess"]["character_dict"], " "]
    op = ort.SessionOptions()
    op.intra_op_num_threads = max(1, min(4, (os.cpu_count() or 2) // 2))
    s = ort.InferenceSession(str(PACOTE / m["rec"]), op, providers=["CPUExecutionProvider"])
    entrada = s.get_inputs()[0].name

    def ler(img):
        g = np.asarray(img.convert("L"))
        h, w = g.shape
        H = 48
        rw = min(3200, max(1, math.ceil(H * w / h)))
        W = max(320, rw)
        r = g if (h == H and w == rw) else cv2.resize(g, (rw, H), interpolation=cv2.INTER_LINEAR)
        x = np.zeros((1, 3, H, W), dtype=np.float32)
        x[0, :, :, :rw] = (r.astype(np.float32) / 255 - 0.5) / 0.5
        o = s.run(None, {entrada: x})[0][0]
        if o.shape[1] != len(dic):
            raise RuntimeError(f"dicionário {len(dic)} != {o.shape[1]}")
        melhor = o.argmax(axis=1)
        saida, prev = [], 0
        for b in melhor:
            if b != 0 and b != prev:
                saida.append(dic[b])
            prev = b
        return "".join(saida)

    return ler


def leitor_medium():
    os.environ["PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK"] = "True"
    from paddleocr import TextRecognition
    modelo = TextRecognition(model_name="PP-OCRv6_medium_rec")

    def ler(img):
        s = modelo.predict(input=np.array(img.convert("RGB")), batch_size=1)
        return s[0]["rec_text"] if s else ""

    return ler


def leitor_tesseract():
    import pytesseract
    pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

    def ler(img, lang):
        return pytesseract.image_to_string(img, lang=lang, config="--psm 7").strip()

    return ler


def pico_mb():
    """PeakWorkingSetSize do processo (Windows), em MB."""
    import ctypes
    from ctypes import wintypes

    class PMC(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

    k32 = ctypes.WinDLL("kernel32")
    psapi = ctypes.WinDLL("psapi")
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
    c = PMC()
    c.cb = ctypes.sizeof(PMC)
    psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb)
    return c.PeakWorkingSetSize // 2**20


def main():
    unidades = json.loads((PASTA / "unidades.json").read_text(encoding="utf-8"))
    pares = [(c, u["lang"]) for u in unidades for c in u["crops"]]
    if MAXIMO:
        pares = pares[:MAXIMO]
    ler = {"small": leitor_small, "medium": leitor_medium, "tesseract": leitor_tesseract}[MOTOR]()
    leituras = {}
    t0 = time.time()
    for c, lang in pares:
        img = Image.open(PASTA / "crops" / c)
        img.load()
        leituras[c] = ler(img, lang) if MOTOR == "tesseract" else ler(img)
    seg = time.time() - t0
    # o Tesseract roda em outro processo: o pico daqui não o inclui
    info = {"motor": MOTOR, "linhas": len(pares), "s_por_linha": round(seg / max(len(pares), 1), 3),
            "pico_mb_deste_processo": pico_mb()}
    print(json.dumps(info), flush=True)
    sufixo = f"-amostra{MAXIMO}" if MAXIMO else ""
    (PASTA / f"leituras-{MOTOR}{sufixo}.json").write_text(
        json.dumps({"info": info, "leituras": leituras}, ensure_ascii=False), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
