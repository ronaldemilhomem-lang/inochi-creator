"""P16, correção proposta pelo Claude: fechar a boca em m e b na trilha de energia/formantes.

O método de energia do piloto do Codex (tools/p16/lipsync.py, commit b9288f73) não tem forma
fechada para som com voz: fecha no p (silêncio), mas quase nunca no m (6 de 34) nem no b. Este
passo roda depois da trilha e troca por A (lábios fechados) os trechos com som de nasal ou de
oclusão sonora:
- som presente, mas fraco (entre 10% e 40% do RMS p95 do clipe);
- energia concentrada abaixo de 400 Hz (≥ 75%) e pouca entre 400 Hz e 2 kHz (≤ 30%);
- um vale: pelo menos 30% mais fraco que o ponto mais forte nos 50 ms de cada lado;
- pelo menos 20 ms seguidos.

Limites, que valem para qualquer detector só pelo som:
- **m e n soam quase iguais**, então n e nh também fecham. É o mesmo que muitos animadores fazem à
  mão, e fica medido como "fechou em n".
- Os limiares foram escolhidos nas vozes sintéticas do eSpeak. Com voz real, quem decide são os
  três avaliadores do protocolo do Codex.

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import numpy as np

RATE = 16_000
HOP = 160      # 10 ms, como o piloto
WINDOW = 480   # 30 ms, como o piloto
RMS_MIN, RMS_MAX = 0.10, 0.40
GRAVE_MIN = 0.75        # fração da energia abaixo de 400 Hz
MEDIO_MAX = 0.30        # fração entre 400 Hz e 2 kHz
VALE = 0.70             # o quadro tem de ser ≤ 70% do mais forte em ±50 ms
VIZINHANCA = 5          # quadros (50 ms)
MIN_QUADROS = 2         # 20 ms


def caracteristicas(samples: np.ndarray) -> dict:
    padded = np.pad(samples, (WINDOW // 2, WINDOW // 2))
    n = int(np.ceil(len(samples) / HOP))
    quadros = np.array([padded[i * HOP:i * HOP + WINDOW] for i in range(n)])
    if len(quadros) == 0:
        z = np.zeros(0)
        return {"rms": z, "rms_rel": z, "grave": z, "medio": z}
    rms = np.sqrt(np.mean(quadros ** 2, axis=1))
    p95 = float(np.percentile(rms, 95)) or 1e-12
    espectro = np.abs(np.fft.rfft(quadros * np.hanning(WINDOW), axis=1)) ** 2
    f = np.fft.rfftfreq(WINDOW, 1 / RATE)
    total = espectro.sum(axis=1) + 1e-12
    return {"rms": rms, "rms_rel": rms / p95, "grave": espectro[:, f < 400].sum(axis=1) / total,
            "medio": espectro[:, (f >= 400) & (f < 2000)].sum(axis=1) / total}


def quadros_fechados(samples: np.ndarray) -> np.ndarray:
    c = caracteristicas(samples)
    r = c["rms"]
    cand = ((c["rms_rel"] >= RMS_MIN) & (c["rms_rel"] <= RMS_MAX) & (c["grave"] >= GRAVE_MIN)
            & (c["medio"] <= MEDIO_MAX))
    vale = np.zeros_like(cand)
    for i in range(len(r)):
        a, b = max(0, i - VIZINHANCA), min(len(r), i + VIZINHANCA + 1)
        vale[i] = r[i] <= VALE * r[a:b].max()
    marca = cand & vale
    # tira corridas curtas
    out = np.zeros_like(marca)
    i = 0
    while i < len(marca):
        if marca[i]:
            j = i
            while j < len(marca) and marca[j]:
                j += 1
            if j - i >= MIN_QUADROS:
                out[i:j] = True
            i = j
        else:
            i += 1
    return out


def fechar_bilabiais(samples: np.ndarray, trilha: dict, make_track) -> dict:
    """Nova trilha: os quadros detectados viram A, a não ser onde a trilha já está em repouso (X)."""
    fechados = quadros_fechados(samples)
    dur = trilha["duration"]
    cues = []

    def por(ini, fim, v):
        if fim - ini <= 1e-9:
            return
        if cues and cues[-1]["value"] == v and abs(cues[-1]["end"] - ini) < 1e-9:
            cues[-1]["end"] = fim
        else:
            cues.append({"start": ini, "end": fim, "value": v})

    for c in trilha["mouthCues"]:
        if c["value"] in "XA":
            por(c["start"], c["end"], c["value"])
            continue
        t = c["start"]
        while t < c["end"] - 1e-9:
            i = int(round(t * RATE / HOP))
            fim_q = min(c["end"], (i + 1) * HOP / RATE) if (i + 1) * HOP / RATE > t + 1e-9 else c["end"]
            v = "A" if 0 <= i < len(fechados) and fechados[i] else c["value"]
            por(t, fim_q, v)
            t = fim_q
    return make_track(trilha["method"] + "+bilabial", dur, cues)
