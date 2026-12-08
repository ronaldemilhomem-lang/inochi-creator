"""P11: roda um rastreador facial sobre as cenas de teste, quadro a quadro, num processo e num
ambiente Python só dele (o mesmo isolamento que ele teria no programa).

    python rodar_rastreador.py osf <pasta do OpenSeeFace> <modelo> <cenas> <saida.json>
    python rodar_rastreador.py mediapipe <face_landmarker.task> - <cenas> <saida.json>

<cenas> é a pasta de tools/p11_rastreamento.py cenas: meta.json e um quadros_LxA.npy por
resolução (quadros RGB distintos); cada sequência lista os índices dos seus quadros. Para cada sequência cria um rastreador novo (sem memória da anterior) e grava,
por quadro: se achou rosto, a matriz de rotação da cabeça na câmera (3×3), o pixel da ponta do
nariz, o tempo de relógio e o tempo de CPU do processo (todas as threads), e as saídas de
expressão que o rastreador tiver. Grava também o tempo de criar o rastreador e o pico de memória.

Só biblioteca padrão, numpy e o rastreador.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import json
import os
import platform
import sys
import time
from pathlib import Path

import numpy as np


def memoria(pico: bool = True) -> int:
    """Pico (ou atual) da memória do processo em bytes."""
    if platform.system() != "Windows" and not pico:
        with open("/proc/self/statm") as f:
            return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    if platform.system() == "Windows":
        import ctypes
        from ctypes import wintypes

        class PMC(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                        ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                        ("PeakPagefileUsage", ctypes.c_size_t)]
        c = PMC()
        c.cb = ctypes.sizeof(c)
        k = ctypes.WinDLL("kernel32")
        # tipos explícitos: sem eles o pseudo-handle -1 vira 32 bits e a chamada falha em silêncio
        k.GetCurrentProcess.restype = wintypes.HANDLE
        f = k.K32GetProcessMemoryInfo
        f.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
        f.restype = wintypes.BOOL
        if not f(k.GetCurrentProcess(), ctypes.byref(c), c.cb):
            return -1
        return int(c.PeakWorkingSetSize if pico else c.WorkingSetSize)
    import resource
    return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024


class OSF:
    """OpenSeeFace: tracker.Tracker, como o facetracker.py usa (uma thread, sem retinaface)."""

    def __init__(self, pasta: str, modelo: int, w: int, h: int):
        sys.path.insert(0, pasta)
        from tracker import Tracker  # noqa: E402
        import cv2  # noqa: E402
        self.cv2 = cv2
        self.t = Tracker(w, h, model_type=modelo, max_threads=1, silent=True, model_dir=os.path.join(pasta, "models"))

    def quadro(self, rgb):
        bgr = np.ascontiguousarray(rgb[:, :, ::-1])
        faces = self.t.predict(bgr)
        f = next((x for x in faces if x is not None and getattr(x, "success", False)), None)
        if f is None or f.rotation is None:
            return None
        R, _ = self.cv2.Rodrigues(np.asarray(f.rotation, dtype="float64").reshape(3))
        # lms: (y, x, confiança); 30 é a ponta do nariz no esquema de 66 pontos
        nariz = [float(f.lms[30][1]), float(f.lms[30][0])]
        feats = f.current_features or {}
        extra = {"conf": float(f.conf), "olho_e": float(feats.get("eye_l", np.nan)), "olho_d": float(feats.get("eye_r", np.nan)),
                 "boca_abre": float(feats.get("mouth_open", np.nan))}
        return R, nariz, extra


class MP:
    """MediaPipe Face Landmarker no modo de vídeo, com matriz de transformação e blendshapes."""

    def __init__(self, modelo: str, w: int, h: int):
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions
        from mediapipe.tasks.python import vision
        self.mp = mp
        opts = vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path=modelo),
                                            running_mode=vision.RunningMode.VIDEO, num_faces=1,
                                            output_face_blendshapes=True, output_facial_transformation_matrixes=True)
        self.t = vision.FaceLandmarker.create_from_options(opts)
        self.w, self.h = w, h
        self.ts = 0

    def quadro(self, rgb):
        img = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        self.ts += 33
        r = self.t.detect_for_video(img, self.ts)
        if not r.face_landmarks or not r.facial_transformation_matrixes:
            return None
        M = np.asarray(r.facial_transformation_matrixes[0], dtype="float64")
        R = M[:3, :3]
        # tira a escala, se houver, e volta para a rotação mais próxima
        u, _, vt = np.linalg.svd(R)
        R = u @ vt
        lm = r.face_landmarks[0][1]   # 1 é a ponta do nariz na malha de 478 pontos
        nariz = [float(lm.x * self.w), float(lm.y * self.h)]
        bs = {c.category_name: float(c.score) for c in (r.face_blendshapes[0] if r.face_blendshapes else [])}
        extra = {"olho_e": bs.get("eyeBlinkLeft", np.nan), "olho_d": bs.get("eyeBlinkRight", np.nan), "boca_abre": bs.get("jawOpen", np.nan)}
        return R, nariz, extra

    def fechar(self):
        self.t.close()


def main() -> int:
    tipo, fonte, modelo, cenas, saida = sys.argv[1:6]
    cenas = Path(cenas)
    meta = json.loads((cenas / "meta.json").read_text(encoding="utf-8"))
    out = {"rastreador": tipo, "modelo": modelo, "python": sys.version.split()[0], "sistema": platform.platform(),
           "sequencias": []}
    criar = []
    arquivos = {}
    mem = {}
    for seq in meta["sequencias"]:
        if seq["arquivo"] not in arquivos:
            arquivos[seq["arquivo"]] = np.load(cenas / seq["arquivo"], mmap_mode="r")
        todos = arquivos[seq["arquivo"]]
        quadros = [np.asarray(todos[i]) for i in seq["indices"]]
        h, w = seq["H"], seq["W"]
        if not mem:
            mem["antes"] = memoria(pico=False)
        t0 = time.perf_counter()
        r = OSF(fonte, int(modelo), w, h) if tipo == "osf" else MP(fonte, w, h)
        criar.append((time.perf_counter() - t0) * 1000)
        linhas = []
        cpu_seq, ms_seq = time.process_time(), time.perf_counter()
        for q in quadros:
            c0, p0 = time.process_time(), time.perf_counter()
            res = r.quadro(q)
            ms, cpu = (time.perf_counter() - p0) * 1000, (time.process_time() - c0) * 1000
            if res is None:
                linhas.append([0, None, None, round(ms, 3), round(cpu, 3), None])
            else:
                R, nariz, extra = res
                linhas.append([1, [round(float(v), 6) for v in R.reshape(9)], [round(v, 2) for v in nariz], round(ms, 3),
                               round(cpu, 3), {k: (None if v != v else round(v, 4)) for k, v in extra.items()}])
        cpu_seq, ms_seq = time.process_time() - cpu_seq, time.perf_counter() - ms_seq
        if "com_rastreador" not in mem:
            mem["com_rastreador"] = memoria(pico=False)   # um rastreador vivo, depois de uma sequência
        if hasattr(r, "fechar"):
            r.fechar()
        del r
        # o relógio de CPU do Windows anda em passos de 15,6 ms: por quadro não serve, a soma serve
        out["sequencias"].append({"nome": seq["nome"], "quadros": linhas, "cpu_ms": round(cpu_seq * 1000, 3),
                                  "ms": round(ms_seq * 1000, 3)})
    out["ms_criar"] = criar
    out["memoria"] = {**mem, "fim": memoria(pico=False), "pico": memoria()}
    Path(saida).write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
