"""P11: coletor de campo do rastreamento facial — para a webcam do PC do dono (P19).

    python campo.py osf <pasta do OpenSeeFace> <modelo> <fonte> <segundos> <saida.json>
    python campo.py mediapipe <face_landmarker.task> - <fonte> <segundos> <saida.json>

<fonte> é o número da câmera (0, 1…) ou um arquivo de vídeo (no CI, o mesmo movimento das cenas).
Mede o que a pessoa sente: quadros por segundo, tempo da captura até o resultado (p50/p95), CPU
do processo, quantos quadros acharam o rosto e o tremor nos primeiros segundos (pedir para ficar
parado). **Nenhuma imagem é gravada nem enviada**: só números. Também não grava nome da máquina,
usuário, número de série nem nome da câmera.

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import json
import math
import platform
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rodar_rastreador as rr  # noqa: E402


def pct(v, p):
    v = sorted(v)
    if not v:
        return None
    k = (len(v) - 1) * p
    i = int(k)
    return v[i] if i + 1 >= len(v) else v[i] + (v[i + 1] - v[i]) * (k - i)


def main() -> int:
    tipo, fonte, modelo, entrada, segundos, saida = sys.argv[1:7]
    import cv2
    cam = cv2.VideoCapture(int(entrada) if entrada.isdigit() else entrada)
    if not cam.isOpened():
        print("não abriu a câmera ou o vídeo", file=sys.stderr)
        return 1
    if entrada.isdigit():
        cam.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        print("Olhe para a câmera e fique parado nos primeiros 10 segundos; depois mexa a cabeça devagar.", flush=True)
    ok, q = cam.read()
    if not ok:
        return 1
    h, w = q.shape[:2]
    t0 = time.perf_counter()
    r = rr.OSF(fonte, int(modelo), w, h) if tipo == "osf" else rr.MP(fonte, w, h)
    ms_criar = (time.perf_counter() - t0) * 1000
    lat, det, parado, n = [], 0, [], 0
    inicio, cpu0 = time.perf_counter(), time.process_time()
    while time.perf_counter() - inicio < float(segundos):
        ok, q = cam.read()
        if not ok:
            break
        capturado = time.perf_counter()
        res = r.quadro(cv2.cvtColor(q, cv2.COLOR_BGR2RGB))
        lat.append((time.perf_counter() - capturado) * 1000)
        n += 1
        if res is not None:
            det += 1
            if capturado - inicio < 10:
                parado.append(res[1])
    dur = time.perf_counter() - inicio
    cpu = time.process_time() - cpu0
    cam.release()

    def desvio(v):
        m = sum(v) / len(v)
        return math.sqrt(sum((x - m) ** 2 for x in v) / len(v))
    out = {"schema_version": 1, "rastreador": tipo, "modelo": modelo, "fonte": "camera" if entrada.isdigit() else "video",
           "sistema": platform.system(), "resolucao": [w, h], "segundos": round(dur, 2), "quadros": n,
           "qps": round(n / dur, 2) if dur else None, "ms_criar": round(ms_criar, 1),
           "ms_captura_ate_resultado_p50": pct(lat, 0.5), "ms_captura_ate_resultado_p95": pct(lat, 0.95),
           "cpu_porcento": round(100 * cpu / dur, 1) if dur else None, "detectados": det,
           "tremor_nariz_px_parado": [desvio([p[i] for p in parado]) for i in range(2)] if len(parado) > 2 else None,
           "memoria_mb": round(rr.memoria(pico=False) / 2 ** 20, 1)}
    Path(saida).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
