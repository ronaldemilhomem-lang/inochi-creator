#!/usr/bin/env python3
"""P11: comparação de rastreamento facial — OpenSeeFace e MediaPipe Face Landmarker.

`cenas`    renderiza as cenas de teste com a pose conhecida (escaneamento de cabeça CC BY 3.0,
           rasterizador em D) e grava a pasta que os rastreadores leem.
`comparar` prepara um ambiente Python isolado para cada rastreador (versões fixadas em
           docs/p11/candidatos.json), roda cada um sobre as mesmas cenas e calcula precisão da
           pose, tremor, atraso no movimento, perda e volta do rosto, tempo, CPU e memória.
`campo`    coletor para a webcam do PC do dono: só números, nenhuma imagem é gravada.
`resumo`   resume um relatório de `comparar`.

Precisa de numpy e pillow no Python que roda este script (as cenas), de ldc2 no PATH e de git.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "p11"))
CATALOG = ROOT / "docs" / "p11" / "candidatos.json"
RUNNER = ROOT / "tools" / "p11" / "rodar_rastreador.py"
CAMPO = ROOT / "tools" / "p11" / "campo.py"
D_SRC = ROOT / "tools" / "p11" / "p11_cena.d"
D_MP = ROOT / "tools" / "p11" / "p11_mp_c.d"

# poses da grade (graus): ax vira (nariz para a direita da tela), ay acena (sobe), az inclina
GRADE_AX = (-60, -40, -20, 0, 20, 40, 60)
GRADE_AY = (-30, -15, 0, 15, 30)
GRADE_AZ = (-25, 0, 25)
SUB = [(ax, ay, 0) for ax in (-30, 0, 30) for ay in (-15, 0, 15)]
REPETE = 4          # quadros iguais por pose: o rastreador assenta; mede-se o último
DIST = 0.6          # metros da câmera ao pivô do pescoço
FPS = 30


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def catalog() -> dict:
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def git_fetch(repo: str, commit: str, paths: list[str] | None, dest: Path) -> None:
    def git(*args):
        subprocess.run(["git", *args], cwd=dest, check=True, capture_output=True, text=True, timeout=900)
    dest.mkdir(parents=True)
    git("init", "-q")
    git("config", "core.autocrlf", "false")   # o SHA-256 é dos bytes do repositório, também no Windows
    git("config", "core.eol", "lf")           # o three.js marca texto com text=auto
    git("remote", "add", "origin", repo)
    if paths:
        git("config", "core.sparseCheckout", "true")
        (dest / ".git" / "info" / "sparse-checkout").write_text("\n".join(paths) + "\n", encoding="utf-8")
    git("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", commit)
    git("checkout", "-q", "FETCH_HEAD")


def fetch(name: str, work: Path) -> tuple[Path, dict]:
    e = catalog()["fontes"][name]
    dest = work / name
    if "baixar" in e:
        dest.mkdir(parents=True)
        ok = {}
        for f, d in e["baixar"].items():
            subprocess.run(["curl", "-sSfL", "--retry", "3", "-o", str(dest / f), d["url"]], check=True, timeout=600)
            ok[f] = sha256(dest / f) == d["sha256"]
        return dest, {"versao": e.get("versao"), "sha256_ok": all(ok.values()), "arquivos": ok,
                      "sha256": {f: sha256(dest / f) for f in e["baixar"]}}
    git_fetch(e["repositorio"], e["commit"], e.get("sparse"), dest)
    ok = {f: (dest / f).is_file() and sha256(dest / f) == h for f, h in e["arquivos"].items()}
    return dest, {"repositorio": e["repositorio"], "commit": e["commit"], "sha256_ok": all(ok.values()), "arquivos": ok}


# --------------------------------------------------------------------------------------------
# cenas

def rot(ax, ay, az):
    a, b, c = math.radians(ax), -math.radians(ay), -math.radians(az)
    ry = [[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]]
    rx = [[1, 0, 0], [0, math.cos(b), -math.sin(b)], [0, math.sin(b), math.cos(b)]]
    rz = [[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]]
    mul = lambda P, Q: [[sum(P[i][k] * Q[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    return mul(rz, mul(rx, ry))


def sequencias() -> list[dict]:
    """Cada sequência: nome, tipo, resolução e quadros (pose, distância, deslocamento, degradação,
    semente, rosto). Determinística."""
    seqs = []

    def quadro(ang, dist=DIST, desloc=(0.0, 0.0), degr="limpo", semente=0, rosto=True):
        return {"angulos": list(ang), "dist": dist, "desloc": list(desloc), "degr": degr, "semente": semente, "rosto": rosto}

    for ax in GRADE_AX:
        for ay in GRADE_AY:
            for az in GRADE_AZ:
                seqs.append({"nome": f"grade_{ax}_{ay}_{az}", "tipo": "grade", "W": 640, "H": 480,
                             "quadros": [quadro((ax, ay, az))] * REPETE})
    variantes = {"escuro": {"degr": "escuro"}, "jpeg": {"degr": "jpeg"}, "longe": {"dist": 1.3},
                 "deslocado": {"desloc": (0.13, 0.07)}}
    for nome, kw in variantes.items():
        for i, ang in enumerate(SUB):
            seqs.append({"nome": f"{nome}_{ang[0]}_{ang[1]}", "tipo": nome, "W": 640, "H": 480,
                         "quadros": [quadro(ang, semente=1000 + i * 10 + k, **kw) for k in range(REPETE)]})
    for ang in SUB:
        seqs.append({"nome": f"hd_{ang[0]}_{ang[1]}", "tipo": "hd", "W": 1280, "H": 720, "quadros": [quadro(ang)] * REPETE})
    # parado com ruído de sensor diferente a cada quadro: tremor
    seqs.append({"nome": "parado", "tipo": "parado", "W": 640, "H": 480,
                 "quadros": [quadro((0, 0, 0), degr="ruido", semente=5000 + k) for k in range(120)]})
    # movimento contínuo: vira, acena e inclina juntos (5 s a 30 qps)
    mov = []
    for k in range(150):
        t = k / FPS
        mov.append(quadro((round(40 * math.sin(2 * math.pi * t / 3.0), 4), round(15 * math.sin(2 * math.pi * t / 4.5), 4),
                           round(10 * math.sin(2 * math.pi * t / 5.0), 4))))
    seqs.append({"nome": "movimento", "tipo": "movimento", "W": 640, "H": 480, "quadros": mov})
    # perda: rosto, 1 s sem rosto (a cabeça sai do quadro), rosto de novo
    perda = [quadro((round(8 * math.sin(k / 6), 4), 0, 0)) for k in range(40)]
    perda += [quadro((0, 0, 0), desloc=(5.0, 0.0), rosto=False) for _ in range(30)]
    perda += [quadro((round(8 * math.sin(k / 6), 4), 0, 0)) for k in range(60)]
    seqs.append({"nome": "perda", "tipo": "perda", "W": 640, "H": 480, "quadros": perda})
    return seqs


def construir_cenas(saida: Path, work: Path, previa: Path | None = None, seqs: list[dict] | None = None,
                    escolha_previa: list[tuple[str, int]] | None = None) -> dict:
    """Renderiza as sequências (as da P11 se `seqs` não vier) e grava a pasta das cenas."""
    import numpy as np
    import cena
    t0 = time.perf_counter()
    cabeca, info = fetch("cabeca", work)
    base = cabeca / "examples" / "models" / "gltf" / "LeePerrySmith"
    malha = work / "malha.bin"
    info_malha = cena.escrever_malha(base / "LeePerrySmith.glb", malha)
    tex = work / "tex.rgb"
    tw, th = cena.escrever_textura(base / "Map-COL.jpg", tex)
    exe = work / ("p11_cena.exe" if platform.system() == "Windows" else "p11_cena")
    b = subprocess.run([shutil.which("ldc2"), "-O", "-release", f"-of={exe}", str(D_SRC)], capture_output=True, text=True)
    if b.returncode:
        raise SystemExit("p11_cena não compilou: " + b.stderr[-1500:])
    seqs = seqs or sequencias()
    # renderiza cada quadro distinto uma vez só, agrupado por resolução
    chave = lambda s, q: (s["W"], s["H"], tuple(q["angulos"]), q["dist"], tuple(q["desloc"]))
    unicos: dict = {}
    for s in seqs:
        for q in s["quadros"]:
            unicos.setdefault(chave(s, q), None)
    renders = {}
    for (W, H) in sorted({(k[0], k[1]) for k in unicos}):
        ks = [k for k in unicos if (k[0], k[1]) == (W, H)]
        casos = work / f"casos_{W}.txt"
        casos.write_text("".join(f"{k[2][0]} {k[2][1]} {k[2][2]} {k[3]} {k[4][0]} {k[4][1]} {W} {H} {cena.FOV}\n" for k in ks))
        raw = work / f"render_{W}.raw"
        subprocess.run([str(exe), str(malha), str(tex), str(tw), str(th), str(casos), str(raw)], check=True, timeout=3600)
        arr = np.fromfile(raw, dtype="uint8").reshape(len(ks), H, W, 3)
        for i, k in enumerate(ks):
            renders[k] = arr[i]
        raw.unlink()
    saida.mkdir(parents=True, exist_ok=True)
    meta = {"schema_version": 1, "fov": cena.FOV, "malha": info_malha, "sequencias": []}
    nariz3d = info_malha["nariz"]
    # quadros finais distintos (render + degradação + semente), um arquivo por resolução; as
    # sequências apontam para eles (as poses da grade repetem o mesmo quadro)
    finais: dict = {}
    for s in seqs:
        for q in s["quadros"]:
            k = (chave(s, q), q["degr"], q["semente"] if q["degr"] in ("ruido", "escuro", "ruido_forte") else 0)
            finais.setdefault(k, None)
    arquivos = {}
    for (W, H) in sorted({(k[0][0], k[0][1]) for k in finais}):
        ks = [k for k in finais if (k[0][0], k[0][1]) == (W, H)]
        arr = np.lib.format.open_memmap(saida / f"quadros_{W}x{H}.npy", mode="w+", dtype="uint8", shape=(len(ks), H, W, 3))
        for i, k in enumerate(ks):
            arr[i] = cena.degradar(renders[k[0]], k[1], k[2])
            finais[k] = i
        arr.flush()
        del arr
        arquivos[(W, H)] = f"quadros_{W}x{H}.npy"
    for s in seqs:
        quadros, indices = [], []
        for q in s["quadros"]:
            k = (chave(s, q), q["degr"], q["semente"] if q["degr"] in ("ruido", "escuro", "ruido_forte") else 0)
            indices.append(finais[k])
            nx, ny = cena.projetar(nariz3d, q["angulos"], q["dist"], q["desloc"], s["W"], s["H"])
            quadros.append({**q, "nariz_px": [round(nx, 3), round(ny, 3)]})
        meta["sequencias"].append({"nome": s["nome"], "tipo": s["tipo"], "arquivo": arquivos[(s["W"], s["H"])], "indices": indices,
                                   "W": s["W"], "H": s["H"], "quadros": quadros})
    meta["quadros_distintos"] = len(finais)
    meta["quadros"] = sum(len(s["quadros"]) for s in seqs)
    meta["quadros_renderizados"] = len(renders)
    meta["s_cenas"] = round(time.perf_counter() - t0, 1)
    meta["cabeca"] = info
    (saida / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    if previa:
        from PIL import Image
        previa.mkdir(parents=True, exist_ok=True)
        escolha = escolha_previa or [("grade_0_0_0", 0), ("grade_40_15_25", 0), ("escuro_30_15", 0), ("longe_0_0", 0),
                                     ("movimento", 20), ("perda", 50)]
        imgs = []
        for nome, k in escolha:
            s = next(x for x in meta["sequencias"] if x["nome"] == nome)
            imgs.append(np.load(saida / s["arquivo"], mmap_mode="r")[s["indices"][k]])
        linha = lambda a: np.concatenate(a, axis=1)
        Image.fromarray(np.concatenate([linha(imgs[:3]), linha(imgs[3:])], axis=0)).resize((960, 480)).save(previa / "p11-cenas.png")
    return meta


# --------------------------------------------------------------------------------------------
# métricas

def mat(v):
    return [v[0:3], v[3:6], v[6:9]]


def mt(A):
    return [[A[j][i] for j in range(3)] for i in range(3)]


def mm(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def angulo(R) -> float:
    c = max(-1.0, min(1.0, (R[0][0] + R[1][1] + R[2][2] - 1) / 2))
    return math.degrees(math.acos(c))


def decompor(R):
    """Inverso de rot(): ângulos (ax, ay, az) da convenção da P10."""
    b = math.asin(max(-1.0, min(1.0, R[2][1])))
    a = math.atan2(-R[2][0], R[2][2])
    c = math.atan2(-R[0][1], R[1][1])
    return math.degrees(a), -math.degrees(b), -math.degrees(c)


def trocas_de_eixo():
    """As 24 rotações que levam eixos em eixos: a convenção de cada rastreador é uma delas."""
    import itertools
    out = []
    for perm in itertools.permutations(range(3)):
        for sinais in itertools.product((1, -1), repeat=3):
            C = [[0] * 3 for _ in range(3)]
            for i, j in enumerate(perm):
                C[i][j] = sinais[i]
            det = (C[0][0] * (C[1][1] * C[2][2] - C[1][2] * C[2][1]) - C[0][1] * (C[1][0] * C[2][2] - C[1][2] * C[2][0])
                   + C[0][2] * (C[1][0] * C[2][1] - C[1][1] * C[2][0]))
            if det == 1:
                out.append(C)
    return out


def pct(v, p):
    v = sorted(v)
    if not v:
        return None
    k = (len(v) - 1) * p
    i = int(k)
    return v[i] if i + 1 >= len(v) else v[i] + (v[i + 1] - v[i]) * (k - i)


def avaliar(meta: dict, res: dict) -> dict:
    seqs = {s["nome"]: s for s in meta["sequencias"]}
    rs = {s["nome"]: s["quadros"] for s in res["sequencias"]}
    neutro = rs["grade_0_0_0"][-1]
    if not neutro[0]:
        return {"erro": "sem rosto na pose neutra"}
    Rn = mat(neutro[1])

    def relativa(linha, C):
        R = mm(mat(linha[1]), mt(Rn))
        return mm(mt(C), mm(R, C))

    # convenção: a troca de eixos que mais acerta a grade (uma escolha entre 24, não um ajuste)
    ultimos = [(seqs[n], q[-1]) for n, q in rs.items() if n.startswith("grade_") and q[-1][0]]
    melhor = None
    for C in trocas_de_eixo():
        e = sorted(angulo(mm(mt(relativa(l, C)), rot(*s["quadros"][-1]["angulos"]))) for s, l in ultimos)
        med = e[len(e) // 2]
        if melhor is None or med < melhor[0]:
            melhor = (med, C)
    C = melhor[1]

    def erros(s, linha):
        Rr = relativa(linha, C)
        ang = s["angulos"]
        geo = angulo(mm(mt(Rr), rot(*ang)))
        est = decompor(Rr)
        return geo, [est[i] - ang[i] for i in range(3)], est

    out = {"convencao": C}
    # grade
    geo, eixos, det, n = [], [[], [], []], 0, 0
    por_faixa = {}
    for nome, q in rs.items():
        if not nome.startswith("grade_"):
            continue
        n += 1
        s = seqs[nome]["quadros"][-1]
        faixa = "ate_30" if max(abs(s["angulos"][0]), abs(s["angulos"][1])) <= 30 else "alem_de_30"
        por_faixa.setdefault(faixa, [0, 0, []])
        por_faixa[faixa][0] += 1
        if q[-1][0]:
            det += 1
            g, e, _ = erros(s, q[-1])
            geo.append(g)
            for i in range(3):
                eixos[i].append(abs(e[i]))
            por_faixa[faixa][1] += 1
            por_faixa[faixa][2].append(g)
    # ganho por eixo (estimado = k · real, pela origem) e o que sobra depois dele: um rastreador que
    # só "encolhe" o ângulo se corrige com um ganho na calibração; a sobra não se corrige
    ganho, sobra = [], []
    for i in range(3):
        pares = []
        for nome, q in rs.items():
            if nome.startswith("grade_") and q[-1][0]:
                s_ = seqs[nome]["quadros"][-1]
                if s_["angulos"][i] != 0:
                    pares.append((s_["angulos"][i], erros(s_, q[-1])[2][i]))
        sxx = sum(a * a for a, _ in pares)
        k = sum(a * b for a, b in pares) / sxx if sxx else None
        ganho.append(k)
        sobra.append(math.sqrt(sum((b - k * a) ** 2 for a, b in pares) / len(pares)) if pares else None)
    out["grade"] = {"poses": n, "detectadas": det, "erro_geo_p50": pct(geo, 0.5), "erro_geo_p95": pct(geo, 0.95),
                    "ganho_por_eixo": ganho, "sobra_rms_por_eixo": sobra,
                    "erro_geo_max": max(geo) if geo else None,
                    "erro_medio_por_eixo": [sum(x) / len(x) if x else None for x in eixos],
                    "por_faixa": {k: {"poses": v[0], "detectadas": v[1], "erro_geo_p50": pct(v[2], 0.5), "erro_geo_p95": pct(v[2], 0.95)}
                                  for k, v in por_faixa.items()}}
    # degradações e HD
    for tipo in ("escuro", "jpeg", "longe", "deslocado", "hd"):
        g, d, t = [], 0, 0
        for nome, q in rs.items():
            if seqs[nome]["tipo"] != tipo:
                continue
            t += 1
            if q[-1][0]:
                d += 1
                g.append(erros(seqs[nome]["quadros"][-1], q[-1])[0])
        out[tipo] = {"poses": t, "detectadas": d, "erro_geo_p50": pct(g, 0.5), "erro_geo_max": max(g) if g else None}
    # parado: tremor depois de 10 quadros
    q = rs["parado"][10:]
    det = [l for l in q if l[0]]
    est = [erros(seqs["parado"]["quadros"][0], l)[2] for l in det]
    def desvio(v):
        m = sum(v) / len(v)
        return math.sqrt(sum((x - m) ** 2 for x in v) / len(v))
    out["parado"] = {"quadros": len(q), "detectados": len(det),
                     "tremor_graus": [desvio([e[i] for e in est]) for i in range(3)] if len(est) > 2 else None,
                     "tremor_nariz_px": [desvio([l[2][i] for l in det]) for i in range(2)] if len(det) > 2 else None}
    # movimento: erro por quadro e atraso pela correlação do giro
    sq, q = seqs["movimento"]["quadros"], rs["movimento"]
    g, ax_est, ax_gt = [], [], []
    for k in range(10, len(q)):
        if q[k][0]:
            ge, _, est = erros(sq[k], q[k])
            g.append(ge)
        ax_est.append(erros(sq[k], q[k])[2][0] if q[k][0] else None)
        ax_gt.append(sq[k]["angulos"][0])
    melhor_atraso, melhor_err = 0, None
    for atraso in range(0, 8):
        pares = [(ax_est[i + atraso], ax_gt[i]) for i in range(len(ax_gt) - atraso) if ax_est[i + atraso] is not None]
        if not pares:
            continue
        e = sum((a - b) ** 2 for a, b in pares) / len(pares)
        if melhor_err is None or e < melhor_err:
            melhor_atraso, melhor_err = atraso, e
    out["movimento"] = {"quadros": len(q) - 10, "detectados": len(g), "erro_geo_p50": pct(g, 0.5), "erro_geo_p95": pct(g, 0.95),
                        "atraso_quadros": melhor_atraso, "atraso_ms": round(melhor_atraso * 1000 / FPS, 1)}
    # perda e volta
    sq, q = seqs["perda"]["quadros"], rs["perda"]
    vazio = [k for k, s in enumerate(sq) if not s["rosto"]]
    falsos = sum(1 for k in vazio if q[k][0])
    volta = next((k - (vazio[-1] + 1) for k in range(vazio[-1] + 1, len(q)) if q[k][0]), None)
    depois = [q[k][0] for k in range(vazio[-1] + 1, len(q))]
    out["perda"] = {"quadros_sem_rosto": len(vazio), "falsos_positivos": falsos,
                    "quadros_para_voltar": volta, "ms_para_voltar": None if volta is None else round((volta + 1) * 1000 / FPS, 1),
                    "detectados_depois": sum(depois), "quadros_depois": len(depois)}
    # tempo e CPU
    for res_nome, filtro in (("tempo_640x480", lambda s: s["W"] == 640), ("tempo_1280x720", lambda s: s["W"] == 1280)):
        ms = [l[3] for n, qq in rs.items() if filtro(seqs[n]) for l in qq]
        tot = [s_ for s_ in res["sequencias"] if filtro(seqs[s_["nome"]])]
        cpu_total = sum(s_.get("cpu_ms", 0) for s_ in tot)
        ms_total = sum(s_.get("ms", 0) for s_ in tot)
        # CPU por quadro pela soma da sequência (o relógio de CPU do Windows anda em passos de 15,6 ms)
        out[res_nome] = {"quadros": len(ms), "ms_p50": pct(ms, 0.5), "ms_p95": pct(ms, 0.95),
                         "cpu_ms_por_quadro": cpu_total / len(ms) if ms else None,
                         "nucleos_em_uso": cpu_total / ms_total if ms_total else None}
    out["ms_criar_mediana"] = pct(res["ms_criar"], 0.5)
    m = res["memoria"]
    out["memoria_mb"] = {"rastreador": round((m["com_rastreador"] - m["antes"]) / 2 ** 20, 1),
                         "fim": round(m["fim"] / 2 ** 20, 1), "pico": round(m["pico"] / 2 ** 20, 1)}
    # expressão no rosto parado (olhos fechados no escaneamento, boca fechada)
    ex = [l[5] for l in rs["grade_0_0_0"] if l[0] and l[5]]
    out["expressao_neutra"] = ex[-1] if ex else None
    return out


def comparar_saidas(a: dict, b: dict) -> dict:
    """Quadro a quadro: o mesmo rastreador por dois caminhos deve dar a mesma pose."""
    difs, detecao_diferente, n = [], 0, 0
    for sa, sb in zip(a["sequencias"], b["sequencias"]):
        for la, lb in zip(sa["quadros"], sb["quadros"]):
            n += 1
            if la[0] != lb[0]:
                detecao_diferente += 1
            elif la[0]:
                difs.append(angulo(mm(mt(mat(la[1])), mat(lb[1]))))
    return {"quadros": n, "detecao_diferente": detecao_diferente, "graus_max": max(difs) if difs else None,
            "graus_p50": pct(difs, 0.5)}


# --------------------------------------------------------------------------------------------
# ambientes

def venv(dest: Path, pacotes: list[str]) -> tuple[Path, dict]:
    t0 = time.perf_counter()
    subprocess.run([sys.executable, "-m", "venv", str(dest)], check=True, timeout=600)
    py = dest / ("Scripts/python.exe" if platform.system() == "Windows" else "bin/python")
    r = subprocess.run([str(py), "-m", "pip", "install", "-q", "--disable-pip-version-check", *pacotes], capture_output=True,
                       text=True, timeout=1800)
    if r.returncode:
        raise SystemExit("pip falhou: " + r.stderr[-2000:])
    freeze = subprocess.run([str(py), "-m", "pip", "freeze", "--disable-pip-version-check"], capture_output=True, text=True).stdout.split()
    site = next(p for p in dest.rglob("site-packages") if p.is_dir())
    tam = sum(f.stat().st_size for f in site.rglob("*") if f.is_file() and not any(x in f.parts for x in ("pip", "setuptools", "_distutils_hack")))
    return py, {"s_instalar": round(time.perf_counter() - t0, 1), "pacotes": freeze, "mb_instalados": round(tam / 2 ** 20, 1)}


def video_de_teste(py: Path, cenas_dir: Path, destino: Path) -> bool:
    """O movimento das cenas como vídeo (MJPEG em AVI, como muitas webcams entregam), para o
    coletor de campo ler no lugar da câmera."""
    codigo = (
        "import json, sys, numpy as np, cv2\n"
        "c = sys.argv[1]; meta = json.load(open(c + '/meta.json', encoding='utf-8'))\n"
        "s = next(x for x in meta['sequencias'] if x['nome'] == 'movimento')\n"
        "q = np.load(c + '/' + s['arquivo'], mmap_mode='r')\n"
        "v = cv2.VideoWriter(sys.argv[2], cv2.VideoWriter_fourcc(*'MJPG'), 30, (s['W'], s['H']))\n"
        "for i in s['indices']: v.write(np.ascontiguousarray(q[i][:, :, ::-1]))\n"
        "v.release()\n")
    r = subprocess.run([str(py), "-c", codigo, str(cenas_dir), str(destino)], capture_output=True, text=True, timeout=600)
    return r.returncode == 0 and destino.is_file() and destino.stat().st_size > 0


def campo(py: Path, tipo: str, fonte: str, modelo: str, video: Path, work: Path) -> dict:
    saida = work / f"campo_{tipo}.json"
    r = subprocess.run([str(py), str(CAMPO), tipo, fonte, modelo, str(video), "60", str(saida)], capture_output=True, text=True,
                       timeout=1200)
    if r.returncode:
        return {"erro": r.stderr[-1500:]}
    return json.loads(saida.read_text(encoding="utf-8"))


def run_compare(work: Path, cenas_dir: Path | None, osf_modelos: list[int], previa: Path | None,
                com_mediapipe: bool = True) -> dict:
    cat = catalog()
    report = {"schema_version": 1, "stage": "P11", "sistema": platform.platform(), "python": sys.version.split()[0],
              "rastreadores": {}}
    cenas_dir = cenas_dir or (work / "cenas")
    if not (cenas_dir / "meta.json").is_file():
        meta = construir_cenas(cenas_dir, work, previa)
    else:
        meta = json.loads((cenas_dir / "meta.json").read_text(encoding="utf-8"))
    report["cenas"] = {k: meta[k] for k in ("quadros", "quadros_renderizados", "quadros_distintos", "s_cenas", "malha", "cabeca", "fov")
                       if k in meta}
    # OpenSeeFace
    osf, osf_info = fetch("openseeface", work)
    py, env = venv(work / "venv-osf", cat["fontes"]["openseeface"]["pip"])
    modelos_mb = round(sum(f.stat().st_size for f in (osf / "models").glob("*.onnx")) / 2 ** 20, 1)
    for m in osf_modelos:
        saida = work / f"osf_{m}.json"
        t0 = time.perf_counter()
        r = subprocess.run([str(py), str(RUNNER), "osf", str(osf), str(m), str(cenas_dir), str(saida)], capture_output=True,
                           text=True, timeout=3600)
        row = {"fonte": osf_info, "ambiente": env, "mb_modelos_onnx": modelos_mb, "s_rodar": round(time.perf_counter() - t0, 1)}
        if r.returncode:
            row["erro"] = r.stderr[-2000:]
        else:
            row.update(avaliar(meta, json.loads(saida.read_text(encoding="utf-8"))))
        report["rastreadores"][f"openseeface_{m}"] = row
    video = work / "movimento.avi"
    report["campo_teste"] = {"video_ok": video_de_teste(py, cenas_dir, video)}
    if report["campo_teste"]["video_ok"]:
        report["campo_teste"]["openseeface_3"] = campo(py, "osf", str(osf), "3", video, work)
    if not com_mediapipe:
        return report
    # MediaPipe
    mp_dir, mp_info = fetch("mediapipe_modelo", work)
    pym, envm = venv(work / "venv-mp", cat["fontes"]["mediapipe"]["pip"])
    saida = work / "mp.json"
    t0 = time.perf_counter()
    r = subprocess.run([str(pym), str(RUNNER), "mediapipe", str(mp_dir / "face_landmarker.task"), "-", str(cenas_dir), str(saida)],
                       capture_output=True, text=True, timeout=3600)
    row = {"fonte": mp_info, "ambiente": envm, "s_rodar": round(time.perf_counter() - t0, 1)}
    if r.returncode:
        row["erro"] = r.stderr[-2000:]
    else:
        row.update(avaliar(meta, json.loads(saida.read_text(encoding="utf-8"))))
    report["rastreadores"]["mediapipe"] = row
    # a mesma biblioteca do pacote, chamada direto do D pela API C (sem Python)
    lib = next((p for p in (work / "venv-mp").rglob("libmediapipe.*") if p.suffix in (".so", ".dll")), None)
    exe = work / ("p11_mp_c.exe" if platform.system() == "Windows" else "p11_mp_c")
    t0 = time.perf_counter()
    b = subprocess.run([shutil.which("ldc2"), "-O", f"-of={exe}", str(D_MP)], capture_output=True, text=True, timeout=900)
    rowc = {"fonte": mp_info, "s_compilar": round(time.perf_counter() - t0, 1)}
    if lib is None or b.returncode:
        rowc["erro"] = "sem libmediapipe" if lib is None else b.stderr[-1500:]
    else:
        rowc["ambiente"] = {"mb_instalados": round((lib.stat().st_size + (mp_dir / "face_landmarker.task").stat().st_size) / 2 ** 20, 1),
                            "biblioteca": lib.name, "mb_executavel": round(exe.stat().st_size / 2 ** 20, 2)}
        saidac = work / "mp_c.json"
        t0 = time.perf_counter()
        r = subprocess.run([str(exe), str(lib), str(mp_dir / "face_landmarker.task"), str(cenas_dir), str(saidac)],
                           capture_output=True, text=True, timeout=3600)
        rowc["s_rodar"] = round(time.perf_counter() - t0, 1)
        if r.returncode:
            rowc["erro"] = r.stderr[-2000:]
        else:
            resc = json.loads(saidac.read_text(encoding="utf-8"))
            rowc.update(avaliar(meta, resc))
            if "erro" not in row:
                rowc["diferenca_do_python"] = comparar_saidas(json.loads(saida.read_text(encoding="utf-8")), resc)
    report["rastreadores"]["mediapipe_c_d"] = rowc
    if report["campo_teste"]["video_ok"]:
        report["campo_teste"]["mediapipe"] = campo(pym, "mediapipe", str(mp_dir / "face_landmarker.task"), "-", video, work)
    return report


def summary(report: dict) -> dict:
    out = {"cenas": report.get("cenas", {}).get("quadros"), "rastreadores": {}}
    for k, v in report["rastreadores"].items():
        if "erro" in v:
            out["rastreadores"][k] = {"erro": v["erro"][-300:]}
            continue
        out["rastreadores"][k] = {
            "grade": f'{v["grade"]["detectadas"]}/{v["grade"]["poses"]}', "erro_geo_p50": v["grade"]["erro_geo_p50"],
            "erro_geo_p95": v["grade"]["erro_geo_p95"], "tremor_graus": v["parado"]["tremor_graus"],
            "movimento_p95": v["movimento"]["erro_geo_p95"], "atraso_ms": v["movimento"]["atraso_ms"],
            "ms_para_voltar": v["perda"]["ms_para_voltar"], "falsos_positivos": v["perda"]["falsos_positivos"],
            "ms_p50": v["tempo_640x480"]["ms_p50"], "ms_p95": v["tempo_640x480"]["ms_p95"],
            "cpu_ms_por_quadro": v["tempo_640x480"]["cpu_ms_por_quadro"], "nucleos": v["tempo_640x480"]["nucleos_em_uso"],
            "memoria_mb": v["memoria_mb"]["rastreador"],
            "ganho": v["grade"]["ganho_por_eixo"],
            "mb_instalados": v.get("ambiente", {}).get("mb_instalados"),
            "degradacoes": {t: f'{v[t]["detectadas"]}/{v[t]["poses"]}' for t in ("escuro", "jpeg", "longe", "deslocado", "hd")}}
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("cenas", "comparar", "resumo"))
    parser.add_argument("--cenas", type=Path, help="pasta das cenas (cenas: onde gravar; comparar: usar esta)")
    parser.add_argument("--previa", type=Path, help="onde gravar a imagem de prévia das cenas")
    parser.add_argument("--osf-modelos", default="-1,0,1,2,3")
    parser.add_argument("--sem-mediapipe", action="store_true", help="só para testar sem acesso ao modelo do MediaPipe")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)

    def save(rep):
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(rep, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    if args.command == "cenas":
        with tempfile.TemporaryDirectory(prefix="ivt-p11c-") as temp:
            meta = construir_cenas(args.cenas, Path(temp), args.previa)
        print(json.dumps({k: meta[k] for k in ("quadros", "quadros_renderizados", "quadros_distintos", "s_cenas", "malha")},
                         ensure_ascii=False))
        return 0
    if args.command == "comparar":
        with tempfile.TemporaryDirectory(prefix="ivt-p11-") as temp:
            report = run_compare(Path(temp), args.cenas, [int(x) for x in args.osf_modelos.split(",")], args.previa,
                                 not args.sem_mediapipe)
        save(report)
        summ = summary(report)
        print("::notice title=p11_comparar::" + json.dumps({k: {"grade": v.get("grade"), "p50": v.get("erro_geo_p50"), "ms": v.get("ms_p50")}
                                                            for k, v in summ["rastreadores"].items()}, ensure_ascii=False))
        ok = (all("erro" not in v for v in report["rastreadores"].values())
              and all("erro" not in v for k, v in report.get("campo_teste", {}).items() if isinstance(v, dict))
              and all(v.get("fonte", {}).get("sha256_ok") for v in report["rastreadores"].values())
              and report.get("cenas", {}).get("cabeca", {}).get("sha256_ok", True))
        return 0 if ok else 1
    if args.command == "resumo":
        text = json.dumps(summary(json.loads(args.report.read_text(encoding="utf-8"))), ensure_ascii=False, indent=1)
        if args.output:
            args.output.write_text(text + "\n", encoding="utf-8")
        print(text)
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
