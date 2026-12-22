"""P19: rastreamento ao vivo como numa live, para medir no PC do dono: webcam -> MediaPipe
(rosto, corpo lite e mãos, os escolhidos na P11 e na P12) -> filtro One Euro (P13).

    python rastreio.py --modelos <pasta com face_landmarker.task, pose_lite.task, hand.task>
                       --fonte 0|<vídeo>|sintetica --segundos S --saida rastreio.json
                       [--aquecimento S] [--sem-corpo] [--sem-maos]

Mede, depois do aquecimento: quadros por segundo, tempo da captura até o resultado filtrado
(p50/p95/max), tempo de cada modelo, quantos quadros acharam rosto, corpo e mãos, CPU do
processo e memória. **Nenhuma imagem é gravada nem enviada**, e não grava nome da câmera, da
máquina ou do usuário.

O tempo começa quando a câmera entrega o quadro: o atraso do sensor e do USB não entra (não dá
para medir sem equipamento). O programa final chama o MediaPipe pela API C (P11); aqui é o
pacote Python, que roda o mesmo grafo e os mesmos modelos.

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import json
import math
import os
import platform
import sys
import time
from pathlib import Path


def pct(v: list[float], p: float):
    """Nearest-rank, como manda docs/qualidade/metas.json."""
    if not v:
        return None
    s = sorted(v)
    return round(s[max(0, math.ceil(p * len(s)) - 1)], 3)


def resumo(v: list[float]) -> dict:
    return {"n": len(v), "p50": pct(v, 0.5), "p95": pct(v, 0.95), "max": round(max(v), 3) if v else None}


def memoria_mb() -> tuple[float, float]:
    """(atual, pico) do processo, em MB."""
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
        k.GetCurrentProcess.restype = wintypes.HANDLE
        f = k.K32GetProcessMemoryInfo
        f.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
        f.restype = wintypes.BOOL
        if not f(k.GetCurrentProcess(), ctypes.byref(c), c.cb):
            return -1.0, -1.0
        return round(c.WorkingSetSize / 2 ** 20, 1), round(c.PeakWorkingSetSize / 2 ** 20, 1)
    import resource
    with open("/proc/self/statm") as fh:
        atual = int(fh.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    return round(atual / 2 ** 20, 1), round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


class OneEuro:
    """Filtro One Euro (Casiez et al. 2012), com os valores da P13: cabeça 0,5 Hz / beta 0,1."""

    def __init__(self, fmin: float = 0.5, beta: float = 0.1, dfc: float = 1.0):
        self.fmin, self.beta, self.dfc = fmin, beta, dfc
        self.x = self.dx = None
        self.t = None

    @staticmethod
    def _a(fc: float, dt: float) -> float:
        r = 2 * math.pi * fc * dt
        return r / (r + 1)

    def __call__(self, x: float, t: float) -> float:
        if self.t is None or t <= self.t:
            self.x, self.dx, self.t = x, 0.0, t
            return x
        dt = t - self.t
        self.t = t
        dx = (x - self.x) / dt
        self.dx += self._a(self.dfc, dt) * (dx - self.dx)
        fc = self.fmin + self.beta * abs(self.dx)
        self.x += self._a(fc, dt) * (x - self.x)
        return self.x


class Fonte:
    """Webcam (número), vídeo (arquivo, em laço) ou quadros sintéticos (CI sem câmera)."""

    def __init__(self, fonte: str, w: int = 640, h: int = 480):
        import numpy as np
        self.np = np
        self.sintetica = fonte == "sintetica"
        self.camera = fonte.isdigit()
        self.n = 0
        if self.sintetica:
            self.w, self.h, self.fps = w, h, 30.0
            self.proximo = time.perf_counter()
            self.cap = None
            return
        import cv2
        self.cv2 = cv2
        if self.camera and platform.system() == "Windows":
            self.cap = cv2.VideoCapture(int(fonte), cv2.CAP_DSHOW)
            if not self.cap.isOpened():
                self.cap.release()
                self.cap = cv2.VideoCapture(int(fonte))
        else:
            self.cap = cv2.VideoCapture(int(fonte) if self.camera else fonte)
        if not self.cap.isOpened():
            raise RuntimeError("não abriu a câmera ou o vídeo")
        if self.camera:
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
            self.cap.set(cv2.CAP_PROP_FPS, 30)
        self.w = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.h = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.fps = float(self.cap.get(cv2.CAP_PROP_FPS) or 30)
        self.proximo = time.perf_counter()

    def ler(self):
        """Quadro RGB, no ritmo da fonte (a câmera dita o ritmo; vídeo e sintético a 30 FPS)."""
        np = self.np
        if not self.camera:
            # vídeo e sintético: respeita 30 FPS, como uma webcam
            espera = self.proximo - time.perf_counter()
            if espera > 0:
                time.sleep(espera)
            self.proximo = max(self.proximo + 1 / 30, time.perf_counter() - 0.1)
        if self.sintetica:
            self.n += 1
            q = np.full((self.h, self.w, 3), 90, np.uint8)
            x = int(self.w / 2 + self.w / 6 * math.sin(self.n / 20))
            q[self.h // 4:3 * self.h // 4, max(0, x - 60):x + 60] = (200, 160, 140)
            return q
        ok, q = self.cap.read()
        if not ok and not self.camera:
            self.cap.set(self.cv2.CAP_PROP_POS_FRAMES, 0)
            ok, q = self.cap.read()
        if not ok:
            return None
        self.n += 1
        return self.cv2.cvtColor(q, self.cv2.COLOR_BGR2RGB)

    def fechar(self):
        if self.cap is not None:
            self.cap.release()


def criar(modelos: Path, corpo: bool, maos: bool):
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions
    from mediapipe.tasks.python import vision
    vm = vision.RunningMode.VIDEO
    out = {"rosto": vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(modelos / "face_landmarker.task")), running_mode=vm, num_faces=1,
        output_face_blendshapes=True, output_facial_transformation_matrixes=True))}
    if corpo:
        out["corpo"] = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(modelos / "pose_lite.task")), running_mode=vm, num_poses=1))
    if maos:
        out["maos"] = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(modelos / "hand.task")), running_mode=vm, num_hands=2))
    return mp, out


def angulos(M) -> tuple[float, float, float]:
    """Guinada, arfagem e rolagem (graus) da matriz de transformação do rosto."""
    r = M[:3, :3]
    s = math.sqrt(r[0, 0] ** 2 + r[1, 0] ** 2)
    return (math.degrees(math.atan2(-r[2, 0], s)), math.degrees(math.atan2(r[2, 1], r[2, 2])),
            math.degrees(math.atan2(r[1, 0], r[0, 0])))


def gravar_json(p: Path, dados: dict):
    # Replace atomically so the parent never reads half a JSON.
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    for tentativa in range(10):
        try:
            tmp.replace(p)
            break
        except PermissionError:
            if tentativa == 9:
                raise
            time.sleep(0.05)


def rodar(a) -> dict:
    import numpy as np
    saida_path = Path(a.saida)
    gravar_json(saida_path, {"parcial": True, "fase": "inicializando", "quadros": 0,
                            "pid_real": os.getpid()})
    t0 = time.perf_counter()
    mp, det = criar(Path(a.modelos), not a.sem_corpo, not a.sem_maos)
    ms_criar = (time.perf_counter() - t0) * 1000
    fonte = Fonte(a.fonte)
    filtros: dict[str, OneEuro] = {}

    def filtrar(chave: str, v: float, t: float, fmin: float = 0.5, beta: float = 0.1) -> float:
        f = filtros.get(chave)
        if f is None:
            f = filtros[chave] = OneEuro(fmin, beta)
        return f(v, t)

    lat, intervalos, ms = [], [], {k: [] for k in det}
    achou = {k: 0 for k in det}
    quadros = falhas_leitura = 0
    ultimo = None
    ts_ms = 0
    inicio = time.perf_counter()
    fim_aquec = inicio + a.aquecimento
    cpu0 = None
    mem_serie = []
    ultimo_checkpoint = 0.0

    def checkpoint(fase):
        agora = time.perf_counter()
        dur = agora - t_cpu0 if cpu0 is not None else 0
        gravar_json(saida_path, {"parcial": True, "fase": fase, "quadros": quadros,
                                "pid_real": os.getpid(), "segundos_medidos": round(dur, 1),
                                "fps": round(quadros / dur, 2) if dur and quadros else None,
                                "ms_captura_ate_resultado": resumo(lat),
                                "falhas_leitura": falhas_leitura})
        return agora
    ultimo_checkpoint = checkpoint("aquecimento")
    while time.perf_counter() - inicio < a.aquecimento + a.segundos:
        if time.perf_counter() - ultimo_checkpoint >= 5:
            ultimo_checkpoint = checkpoint("medindo" if cpu0 is not None else "aquecimento")
        q = fonte.ler()
        if q is None:
            falhas_leitura += 1
            if falhas_leitura > 30:
                break
            continue
        capturado = time.perf_counter()
        medir = capturado >= fim_aquec
        if medir and cpu0 is None:
            cpu0, t_cpu0 = time.process_time(), capturado
        ts_ms = max(ts_ms + 1, int((capturado - inicio) * 1000))
        img = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(q))
        saida = {}
        ta = time.perf_counter()
        r = det["rosto"].detect_for_video(img, ts_ms)
        tb = time.perf_counter()
        if r.facial_transformation_matrixes:
            g, p_, ro = angulos(np.asarray(r.facial_transformation_matrixes[0]))
            saida["cabeca"] = [filtrar("g", g, capturado), filtrar("p", p_, capturado), filtrar("r", ro, capturado)]
            for c in (r.face_blendshapes[0] if r.face_blendshapes else []):
                saida[c.category_name] = filtrar(c.category_name, c.score, capturado, 0.5, 1.0)
            if medir:
                achou["rosto"] += 1
        tempos = {"rosto": tb - ta}
        if "corpo" in det:
            ta = time.perf_counter()
            rc = det["corpo"].detect_for_video(img, ts_ms)
            tempos["corpo"] = time.perf_counter() - ta
            if rc.pose_landmarks:
                for i, lm in enumerate(rc.pose_landmarks[0][11:17]):  # ombros, cotovelos, pulsos
                    saida[f"c{i}"] = (filtrar(f"cx{i}", lm.x, capturado), filtrar(f"cy{i}", lm.y, capturado))
                if medir:
                    achou["corpo"] += 1
        if "maos" in det:
            ta = time.perf_counter()
            rm = det["maos"].detect_for_video(img, ts_ms)
            tempos["maos"] = time.perf_counter() - ta
            if rm.hand_landmarks:
                for j, mao in enumerate(rm.hand_landmarks):
                    for i in (4, 8, 12, 16, 20):  # pontas dos dedos
                        saida[f"m{j}_{i}"] = filtrar(f"m{j}_{i}", mao[i].y, capturado)
                if medir:
                    achou["maos"] += 1
        pronto = time.perf_counter()
        if not medir:
            ultimo = capturado
            continue
        quadros += 1
        lat.append((pronto - capturado) * 1000)
        for k, v in tempos.items():
            ms[k].append(v * 1000)
        if ultimo is not None:
            intervalos.append((capturado - ultimo) * 1000)
        ultimo = capturado
        if quadros % 30 == 1:
            mem_serie.append([round(capturado - fim_aquec, 1), memoria_mb()[0]])
    dur = time.perf_counter() - (t_cpu0 if cpu0 is not None else inicio)
    cpu = (time.process_time() - cpu0) if cpu0 is not None else 0.0
    checkpoint("encerrando")
    fonte.fechar()
    for d in det.values():
        d.close()
    atual, pico = memoria_mb()
    return {
        "schema_version": 2, "etapa": "P19", "parcial": False, "pid_real": os.getpid(), "fonte": "camera" if fonte.camera else ("sintetica" if fonte.sintetica else "video"),
        "resolucao": [fonte.w, fonte.h], "fps_pedido_a_fonte": fonte.fps, "modelos": sorted(det),
        "mediapipe": getattr(mp, "__version__", None), "python": sys.version.split()[0],
        "ms_criar": round(ms_criar, 1), "aquecimento_s": a.aquecimento, "segundos_medidos": round(dur, 1),
        "quadros": quadros, "fps": round(quadros / dur, 2) if dur > 0 else None,
        "ms_captura_ate_resultado": resumo(lat), "ms_entre_quadros": resumo(intervalos),
        "ms_por_modelo": {k: resumo(v) for k, v in ms.items()},
        "achou_pct": {k: round(100 * v / quadros, 1) if quadros else None for k, v in achou.items()},
        "cpu_processo_pct_de_um_nucleo": round(100 * cpu / dur, 1) if dur > 0 else None,
        "cpu_processo_pct_do_pc": round(100 * cpu / dur / (os.cpu_count() or 1), 1) if dur > 0 else None,
        "memoria_mb": {"atual": atual, "pico": pico}, "memoria_serie_mb": mem_serie,
        "falhas_leitura": falhas_leitura,
        **({"erro": "captura interrompida antes do fim"} if not quadros or falhas_leitura > 30 else {}),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--modelos", required=True)
    ap.add_argument("--fonte", default="0")
    ap.add_argument("--segundos", type=float, default=600)
    ap.add_argument("--aquecimento", type=float, default=60)
    ap.add_argument("--sem-corpo", action="store_true")
    ap.add_argument("--sem-maos", action="store_true")
    ap.add_argument("--saida", required=True)
    a = ap.parse_args(argv)
    try:
        rel = rodar(a)
    except Exception as exc:  # noqa: BLE001 - vira relatório, para o pacote seguir
        try:
            rel = json.loads(Path(a.saida).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            rel = {}
        rel.update({"schema_version": 2, "etapa": "P19", "parcial": True,
                    "erro": f"{exc.__class__.__name__}: {exc}"[:500]})
    gravar_json(Path(a.saida), rel)
    print(json.dumps({k: rel.get(k) for k in ("fps", "ms_captura_ate_resultado", "erro") if k in rel}, ensure_ascii=False))
    return 0 if "erro" not in rel else 1


if __name__ == "__main__":
    raise SystemExit(main())
