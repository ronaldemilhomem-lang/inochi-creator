#!/usr/bin/env python3
"""P13: comparação de filtros para o rastreamento — One Euro contra o Dampen original.

`fidelidade` confere que a cópia do `inmath.dampen` em tools/p13/ivt_filtros.d dá os mesmos bits
             da função original (com só o import que falta), e registra que a original não
             compila com o LDC do editor.
`sintetico`  sinais montados com resposta conhecida: piscada (blendshape) e amostra repetida
             (rastreador a 30 qps, filtro rodando a 144 qps).
`comparar`   as cenas com pose conhecida da P11 numa série contínua de 20 s (parado, parado com
             muito ruído, giro lento, aceno rápido, viradas, parado virado); OpenSeeFace −1 e
             MediaPipe pela API C dão as séries de ângulos; cada filtro roda sobre elas e se
             mede tremor, atraso, amplitude e degrau, e o custo por amostra.
`resumo`     resume um relatório.

Precisa de numpy (e, em `comparar`, de pillow), de ldc2 no PATH, de git e de curl.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "p11"))
import p11_rastreamento as p11  # noqa: E402

CATALOG = ROOT / "docs" / "p13" / "candidatos.json"
D_DIR = ROOT / "tools" / "p13"
FPS = 30
DT = 1.0 / FPS
FAIXA = (-45.0, 45.0)    # faixa de entrada do Original para os ângulos (graus), sem cortar o giro de 35°

# segmentos da série (quadros a 30 qps)
SEGMENTOS = [("parado", 90), ("ruido_forte", 90), ("giro_lento", 150), ("aceno_rapido", 60), ("viradas", 156),
             ("parado_virado", 60)]


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def fetch(name: str, work: Path) -> tuple[Path, dict]:
    e = json.loads(CATALOG.read_text(encoding="utf-8"))["fontes"][name]
    dest = work / name
    p11.git_fetch(e["repositorio"], e["commit"], e.get("sparse"), dest)
    ok = {f: (dest / f).is_file() and sha256(dest / f) == h for f, h in e["arquivos"].items()}
    return dest, {"repositorio": e["repositorio"], "commit": e["commit"], "versao": e.get("versao"), "sha256_ok": all(ok.values())}


def exe_nome(p: Path) -> Path:
    return p.with_suffix(".exe") if platform.system() == "Windows" else p


# --------------------------------------------------------------------------------------------
# compilação

def compilar(work: Path, inmath: Path) -> dict:
    ldc = shutil.which("ldc2")
    objs = work / "inmath_obj"
    objs.mkdir(exist_ok=True)
    fontes = sorted(str(p) for p in (inmath / "inmath").glob("*.d"))
    r0 = subprocess.run([ldc, "-O", f"-I{inmath}", "-c", *fontes, f"-od={objs}"], capture_output=True, text=True, timeout=900)
    o = sorted(str(p) for p in objs.glob("*.o*"))
    teste = exe_nome(work / "ivt_filtros_unittest")
    r1 = subprocess.run([ldc, "-unittest", "-main", f"-I{inmath}", f"-I{D_DIR}", str(D_DIR / "ivt_filtros.d"), *o, f"-of={teste}"],
                        capture_output=True, text=True, timeout=900)
    u = subprocess.run([str(teste)], capture_output=True, text=True) if r1.returncode == 0 else None
    exe = exe_nome(work / "p13_filtros")
    r2 = subprocess.run([ldc, "-O", "-release", f"-I{inmath}", f"-I{D_DIR}", str(D_DIR / "p13_filtros.d"), str(D_DIR / "ivt_filtros.d"),
                         *o, f"-of={exe}"], capture_output=True, text=True, timeout=900)
    return {"exe": exe, "inmath_compilou": r0.returncode == 0, "unittest_ok": bool(u and u.returncode == 0),
            "unittest_saida": ((u.stdout + u.stderr) if u else r1.stderr)[-1500:], "compilou": r2.returncode == 0,
            "erro": (r0.stderr + r2.stderr)[-1500:]}


def rodar(exe: Path, series: list[dict], filtros: list[dict], work: Path) -> dict:
    t = work / "trabalho.json"
    s = work / "saida.json"
    t.write_text(json.dumps({"series": series, "filtros": filtros}), encoding="utf-8")
    subprocess.run([str(exe), str(t), str(s)], check=True, timeout=1800)
    return json.loads(s.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------------------------
# filtros comparados

def grade(lo: float, hi: float, betas=(0, 0.01, 0.03, 0.1, 0.3, 1.0), r: float = 0.05) -> list[dict]:
    f = [{"id": "nenhum", "tipo": "nenhum"}]
    for n in (1, 5, 10):
        f.append({"id": f"original_{n}", "tipo": "original", "nivel": n, "lo": lo, "hi": hi})
    for tau in (0.033, 0.066, 0.1, 0.15, 0.2, 0.3):
        f.append({"id": f"mmea_{int(tau * 1000)}", "tipo": "mmea", "tau": tau})
    for tempo in (0.05, 0.1, 0.2, 0.3):
        f.append({"id": f"amortecido_{int(tempo * 1000)}", "tipo": "amortecido", "tempo": tempo})
    for mc in (0.5, 1.0, 1.5, 2.0, 3.0, 5.0):
        for b in betas:
            f.append({"id": f"um_euro_{mc}_{b}", "tipo": "um_euro", "min_corte": mc, "beta": b, "corte_d": 1.0})
    for q in (10, 100, 1000, 10000):
        f.append({"id": f"kalman_{q}", "tipo": "kalman", "q": q * r, "r": r})
    return f


# --------------------------------------------------------------------------------------------
# métricas

def _np():
    import numpy as np
    return np


def tremor(y, a: int, b: int, assenta: int = 15) -> float | None:
    np = _np()
    v = np.asarray(y[a + assenta:b], dtype=float)
    v = v[~np.isnan(v)]
    return float(v.std()) if len(v) > 5 else None


def atraso_ms(ref, y, a: int, b: int, maximo: int = 12) -> float | None:
    """Atraso de y em relação a ref no trecho: o deslocamento (com refino parabólico) que menos
    erra, depois de tirar a média e igualar a amplitude."""
    np = _np()
    r = np.asarray(ref[a:b], dtype=float)
    v = np.asarray(y[a:b], dtype=float)
    erros = []
    for k in range(0, maximo + 1):
        rr, vv = r[:len(r) - k] if k else r, v[k:]
        m = ~(np.isnan(rr) | np.isnan(vv))
        if m.sum() < 10:
            erros.append(float("inf"))
            continue
        x1, x2 = rr[m] - rr[m].mean(), vv[m] - vv[m].mean()
        g = (x1 @ x2) / (x1 @ x1) if (x1 @ x1) > 0 else 1.0
        # ganho negativo é o sinal meio período depois, não um atraso
        erros.append(float(((x2 - g * x1) ** 2).mean()) if g > 0 else float("inf"))
    k = int(np.argmin(erros))
    if 0 < k < maximo and all(math.isfinite(erros[i]) for i in (k - 1, k, k + 1)):
        e0, e1, e2 = erros[k - 1], erros[k], erros[k + 1]
        den = e0 - 2 * e1 + e2
        k = k + (0.5 * (e0 - e2) / den if den > 0 else 0)
    return k * 1000 / FPS


def amplitude(ref, y, a: int, b: int) -> float | None:
    np = _np()
    r, v = np.asarray(ref[a:b], dtype=float), np.asarray(y[a:b], dtype=float)
    m = ~(np.isnan(r) | np.isnan(v))
    return float(v[m].std() / r[m].std()) if m.sum() > 10 and r[m].std() > 0 else None


def degrau(y, inicio: int, fim: int, antes: float, depois: float) -> tuple[float | None, float | None]:
    """Tempo até 90% do degrau (ms, desde o começo da rampa) e passagem do ponto final (%)."""
    np = _np()
    v = np.asarray(y[inicio:fim], dtype=float)
    d = depois - antes
    if d == 0:
        return None, None
    frac = (v - antes) / d
    idx = next((i for i, f in enumerate(frac) if not math.isnan(f) and f >= 0.9), None)
    ultra = float(np.nanmax(frac) - 1) * 100 if len(v) else None
    return (None if idx is None else idx * 1000 / FPS), max(0.0, ultra) if ultra is not None else None


# --------------------------------------------------------------------------------------------
# série com pose conhecida

def limites() -> dict:
    out, a = {}, 0
    for nome, n in SEGMENTOS:
        out[nome] = (a, a + n)
        a += n
    return out


def gt_serie() -> list[tuple[float, float, float]]:
    """Ângulos reais por quadro."""
    out = []
    for nome, n in SEGMENTOS:
        for k in range(n):
            t = k / FPS
            if nome in ("parado", "ruido_forte"):
                out.append((0.0, 0.0, 0.0))
            elif nome == "giro_lento":
                out.append((round(35 * math.sin(2 * math.pi * t / 5.0), 4), 0.0, 0.0))
            elif nome == "aceno_rapido":
                out.append((0.0, round(15 * math.sin(2 * math.pi * 2.0 * t), 4), 0.0))
            elif nome == "viradas":
                out.append(viradas(k))
            else:
                out.append((25.0, 10.0, 5.0))
    return out


RAMPAS = [  # (quadro do começo no segmento, eixo, de, para): rampa de 4 quadros (133 ms)
    (20, 0, 0.0, 30.0), (64, 0, 30.0, 0.0), (88, 1, 0.0, 20.0), (132, 1, 20.0, 0.0)]


def viradas(k: int) -> tuple[float, float, float]:
    v = [0.0, 0.0, 0.0]
    for ini, eixo, de, para in RAMPAS:
        if k >= ini + 4:
            v[eixo] = para
        elif k >= ini:
            v[eixo] = round(de + (para - de) * (k - ini) / 4, 4)
    return tuple(v)


def sequencia() -> dict:
    gt = gt_serie()
    lim = limites()
    quadros = []
    for i, ang in enumerate(gt):
        forte = lim["ruido_forte"][0] <= i < lim["ruido_forte"][1]
        quadros.append({"angulos": list(ang), "dist": p11.DIST, "desloc": [0.0, 0.0], "degr": "ruido_forte" if forte else "ruido",
                        "semente": 20000 + i, "rosto": True})
    return {"nome": "serie", "tipo": "serie", "W": 640, "H": 480, "quadros": quadros}


def angulos_do_rastreador(res: dict, gt) -> dict:
    """Séries (ax, ay, az) calibradas pela média do trecho parado e na convenção de eixos que
    melhor acerta (uma das 24, como na P11); e as saídas de expressão."""
    np = _np()
    linhas = res["sequencias"][0]["quadros"]
    a, b = limites()["parado"]
    Rs = [np.array(l[1]).reshape(3, 3) for l in linhas[a + 10:b] if l[0]]
    if not Rs:
        return {"erro": "sem rosto no trecho parado"}
    u, _, vt = np.linalg.svd(sum(Rs) / len(Rs))
    Rn = (u @ vt).tolist()

    def rel(l, C):
        return p11.mm(p11.mt(C), p11.mm(p11.mm(p11.mat(l[1]), p11.mt(Rn)), C))
    melhor = None
    amostra = [i for i in range(0, len(linhas), 3) if linhas[i][0]]
    for C in p11.trocas_de_eixo():
        e = sorted(p11.angulo(p11.mm(p11.mt(rel(linhas[i], C)), p11.rot(*gt[i]))) for i in amostra)
        if melhor is None or e[len(e) // 2] < melhor[0]:
            melhor = (e[len(e) // 2], C)
    C = melhor[1]
    eixos = [[], [], []]
    for l in linhas:
        est = p11.decompor(rel(l, C)) if l[0] else (float("nan"),) * 3
        for i in range(3):
            eixos[i].append(est[i])
    extras = {}
    for k in ("olho_e", "olho_d", "boca_abre"):
        extras[k] = [(l[5] or {}).get(k) if l[0] else None for l in linhas]
    return {"convencao": C, "eixos": eixos, "extras": extras, "detectados": sum(1 for l in linhas if l[0])}


def avaliar_filtros(saidas: dict, gt, ids: list[str]) -> dict:
    """Para cada filtro: tremor nos trechos parados, atraso e amplitude no giro e no aceno (em
    relação ao sinal cru do próprio rastreador), degraus nas viradas e erro contra a pose real."""
    np = _np()
    lim = limites()
    cru = {e: saidas[f"eixo{e}"]["nenhum"] for e in range(3)}
    out = {}
    for fid in ids:
        y = {e: [np.nan if v is None else v for v in saidas[f"eixo{e}"][fid]] for e in range(3)}
        m = {}
        for seg in ("parado", "ruido_forte", "parado_virado"):
            a, b = lim[seg]
            m[f"tremor_{seg}"] = [tremor(y[e], a, b) for e in range(3)]
        a, b = lim["giro_lento"]
        m["atraso_giro_ms"] = atraso_ms([np.nan if v is None else v for v in cru[0]], y[0], a, b)
        a, b = lim["aceno_rapido"]
        cy = [np.nan if v is None else v for v in cru[1]]
        m["atraso_aceno_ms"] = atraso_ms(cy, y[1], a, b)
        m["amplitude_aceno"] = amplitude(cy, y[1], a, b)
        a0 = lim["viradas"][0]
        t90, ultra = [], []
        for ini, eixo, de, para in RAMPAS:
            s = a0 + ini
            c = [np.nan if v is None else v for v in cru[eixo]]
            antes = float(np.nanmean(c[s - 6:s]))
            depois = float(np.nanmean(c[s + 14:s + 24]))
            t, u = degrau(y[eixo], s, s + 24, antes, depois)
            t90.append(t)
            ultra.append(u)
        m["degrau_t90_ms"] = t90
        m["degrau_ultrapassa_pct"] = ultra
        err = []
        for i, g in enumerate(gt):
            if lim["giro_lento"][0] <= i < lim["viradas"][1]:
                for e in range(3):
                    if not math.isnan(y[e][i]):
                        err.append((y[e][i] - g[e]) ** 2)
        m["rmse_contra_real"] = math.sqrt(sum(err) / len(err)) if err else None
        out[fid] = m
    return out


def escolher(av: dict) -> dict:
    """Regra da escolha: no máximo um quadro (33 ms) de atraso a mais no aceno rápido, amplitude
    do aceno ≥ 90% e degrau sem passar mais de 5%; entre os que passam, o menor tremor médio no
    trecho de muito ruído. Uma escolha por família de filtro."""
    base = av["nenhum"]
    familias = {}
    for fid, m in av.items():
        fam = fid.rsplit("_", 2)[0] if fid.startswith("um_euro") else fid.split("_")[0]
        extra = (m["atraso_aceno_ms"] or 0) - (base["atraso_aceno_ms"] or 0)
        t90 = [x for x in m["degrau_t90_ms"] if x is not None]
        ok = (extra <= 1000 / FPS + 1e-6 and (m["amplitude_aceno"] or 0) >= 0.9
              and all((u or 0) <= 5 for u in m["degrau_ultrapassa_pct"]) and len(t90) == len(m["degrau_t90_ms"]))
        tre = [x for x in m["tremor_ruido_forte"] if x is not None]
        nota = sum(tre) / len(tre) if tre else float("inf")
        c = familias.setdefault(fam, {"aprovados": 0, "testados": 0, "melhor": None})
        c["testados"] += 1
        if ok:
            c["aprovados"] += 1
            if c["melhor"] is None or nota < c["melhor"]["tremor_ruido_forte_medio"]:
                c["melhor"] = {"filtro": fid, "tremor_ruido_forte_medio": nota, "atraso_extra_aceno_ms": extra,
                               "amplitude_aceno": m["amplitude_aceno"], "degrau_t90_ms": m["degrau_t90_ms"]}
    bt = [x for x in base["tremor_ruido_forte"] if x is not None]
    return {"tremor_ruido_forte_cru": sum(bt) / len(bt) if bt else None, "familias": familias}


# --------------------------------------------------------------------------------------------
# testes montados

def piscadas(fps: float, ruido: float, semente: int = 7):
    """Blendshape de piscada: fecha em 70 ms, fica 80 ms, abre em 120 ms; uma a cada 3 s."""
    np = _np()
    n = int(12 * fps)
    t = np.arange(n) / fps
    g = np.zeros(n)
    for c in (2.0, 5.0, 8.0, 11.0):
        for i, ti in enumerate(t):
            d = ti - c
            if 0 <= d < 0.07:
                g[i] = d / 0.07
            elif 0.07 <= d < 0.15:
                g[i] = 1.0
            elif 0.15 <= d < 0.27:
                g[i] = 1 - (d - 0.15) / 0.12
    rng = np.random.default_rng(semente)
    return t, g, np.clip(g + rng.normal(0, ruido, n), 0, 1)


def avaliar_piscadas(t, g, y) -> dict:
    np = _np()
    y = np.asarray([np.nan if v is None else v for v in y], dtype=float)
    picos, atrasos = [], []
    for c in (2.0, 5.0, 8.0, 11.0):
        j = (t >= c) & (t < c + 0.6)
        picos.append(float(np.nanmax(y[j])))
        k = int(np.nanargmax(np.where(j, y, -1)))
        atrasos.append((t[k] - (c + 0.11)) * 1000)   # meio do trecho fechado
    calmo = (t >= 0.5) & (t < 1.8)
    return {"pico_retido": sum(picos) / len(picos), "atraso_pico_ms": sum(atrasos) / len(atrasos), "tremor_aberto": float(y[calmo].std())}


def amostra_repetida(exe: Path, filtros: list[dict], ruido: float, work: Path) -> dict:
    """O rastreador manda 30 amostras por segundo; o programa desenha a 144 qps. Filtrar a cada
    quadro desenhado (com a mesma amostra repetida) contra filtrar só quando chega amostra nova."""
    np = _np()
    rng = np.random.default_rng(11)
    n30 = 30 * 6
    t30 = np.arange(n30) / 30
    gt = np.where((t30 >= 2) & (t30 < 4), 15 * np.sin(2 * np.pi * 1.5 * (t30 - 2)), 0.0)
    x30 = gt + rng.normal(0, ruido, n30)
    t144 = np.arange(int(6 * 144)) / 144
    idx = np.minimum((t144 * 30).astype(int), n30 - 1)
    x144 = x30[idx]
    r = rodar(exe, [{"id": "a30", "t": t30.tolist(), "x": x30.tolist()}, {"id": "a144", "t": t144.tolist(), "x": x144.tolist()}],
              filtros, work)["saidas"]
    out = {}
    for f in filtros:
        y30 = np.array(r["a30"][f["id"]], dtype=float)
        y144 = np.array(r["a144"][f["id"]], dtype=float)
        # amostra o de 144 no instante de cada amostra de 30 (o último quadro antes da próxima)
        y144_30 = np.array([y144[min(len(y144) - 1, int(np.searchsorted(t144, t30[i] + 1 / 30 - 1e-9)) - 1)] for i in range(n30)])
        calmo = (t30 >= 0.5) & (t30 < 1.9)
        mov = (t30 >= 2) & (t30 < 4)
        out[f["id"]] = {"tremor_30": float(y30[calmo].std()), "tremor_144": float(y144_30[calmo].std()),
                        "erro_mov_30": float(np.sqrt(((y30[mov] - gt[mov]) ** 2).mean())),
                        "erro_mov_144": float(np.sqrt(((y144_30[mov] - gt[mov]) ** 2).mean()))}
    return out


def run_sintetico(exe: Path, work: Path, ruido_piscada: float = 0.03, ruido_angulo: float = 0.3) -> dict:
    t, g, x = piscadas(30, ruido_piscada)
    filtros = grade(0.0, 1.0, betas=(0, 0.1, 0.3, 1, 3, 10), r=ruido_piscada ** 2)
    r = rodar(exe, [{"id": "p", "t": t.tolist(), "x": x.tolist()}], filtros, work)
    pis = {f["id"]: avaliar_piscadas(t, g, r["saidas"]["p"][f["id"]]) for f in filtros}
    cru = pis["nenhum"]
    melhor = {}
    for fid, m in pis.items():
        fam = fid.rsplit("_", 2)[0] if fid.startswith("um_euro") else fid.split("_")[0]
        if (0.9 * cru["pico_retido"] <= m["pico_retido"] <= 1.05 and m["atraso_pico_ms"] - cru["atraso_pico_ms"] <= 1000 / 30 + 1e-6):
            if fam not in melhor or m["tremor_aberto"] < melhor[fam][1]["tremor_aberto"]:
                melhor[fam] = (fid, m)
    ang = grade(*FAIXA, r=ruido_angulo ** 2)
    ang = [f for f in ang if f["id"] in ("nenhum", "original_5", "mmea_100", "um_euro_1.0_0.03", "um_euro_1.5_0.1", "amortecido_100",
                                        "kalman_100")]
    return {"piscada": {"ruido": ruido_piscada, "filtros": pis, "melhor_por_familia": {k: {"filtro": v[0], **v[1]} for k, v in melhor.items()}},
            "amostra_repetida": {"ruido_graus": ruido_angulo, "filtros": amostra_repetida(exe, ang, ruido_angulo, work)},
            "custo": r["ns_por_amostra"]}


# --------------------------------------------------------------------------------------------
# fidelidade do Original

def run_fidelidade(work: Path, inmath: Path) -> dict:
    ldc = shutil.which("ldc2")
    out = {}
    # a função original, como está, no LDC do editor
    t = work / "orig.d"
    t.write_text("import inmath.dampen;\nvoid main() { float a = dampen(0.0f, 1.0f, 0.033f, 5.0f); }\n")
    r = subprocess.run([ldc, f"-I{inmath}", "-c", str(t), f"-of={work / 'orig.o'}"], capture_output=True, text=True)
    out["original_compila_no_ldc_do_editor"] = r.returncode == 0
    out["erro_original"] = [l for l in r.stderr.splitlines() if "Error" in l][:2]
    # a original com só o import que falta, contra a cópia de ivt_filtros
    corr = work / "corrigido" / "inmath"
    shutil.copytree(inmath / "inmath", corr)
    d = (corr / "dampen.d").read_text(encoding="utf-8")
    d = d.replace("import inmath.math : pow, max, clamp, sqrt;", "import inmath.math : pow, max, clamp, sqrt;\nimport std.algorithm : min;", 1)
    (corr / "dampen.d").write_text(d, encoding="utf-8")
    prog = work / "fid.d"
    prog.write_text(
        "import ivt_filtros : dampenInmath;\nimport inmath.dampen : dampen;\nimport std.random, std.stdio;\n"
        "void main() { auto rng = Random(42); size_t dif; foreach (i; 0 .. 1_000_000) {\n"
        "  float c = uniform(-1.0f, 2.0f, rng), t = uniform(-1.0f, 2.0f, rng), d = uniform(0.0f, 0.1f, rng), s = uniform(0.5f, 12.0f, rng);\n"
        "  if (i % 97 == 0) t = c;\n"
        "  float a = dampen(c, t, d, s), b = dampenInmath!float(c, t, d, s);\n"
        "  if (!(a is b) && !(a != a && b != b)) dif++; }\n  writeln(dif); }\n")
    exe = exe_nome(work / "fid")
    fontes = [str(p) for p in corr.glob("*.d")]
    r = subprocess.run([ldc, "-O", f"-I{work / 'corrigido'}", f"-I{D_DIR}", str(prog), str(D_DIR / "ivt_filtros.d"), *fontes,
                        f"-of={exe}"], capture_output=True, text=True, timeout=900)
    if r.returncode:
        out["erro_compilar"] = r.stderr[-1000:]
        out["amostras_diferentes"] = None
    else:
        out["amostras"] = 1_000_000
        out["amostras_diferentes"] = int(subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout.strip())
    return out


# --------------------------------------------------------------------------------------------
# comparar

def run_compare(work: Path, exe: Path, com_mediapipe: bool, previa: Path | None) -> dict:
    report = {"rastreadores": {}}
    cenas = work / "cenas"
    seq = sequencia()
    meta = p11.construir_cenas(cenas, work, previa, seqs=[seq],
                               escolha_previa=[("serie", 40), ("serie", 130), ("serie", 220), ("serie", 330), ("serie", 420), ("serie", 580)])
    report["cenas"] = {k: meta[k] for k in ("quadros", "quadros_distintos", "s_cenas", "cabeca") if k in meta}
    gt = gt_serie()
    series = {}
    # OpenSeeFace −1 (a alternativa mais leve da P11)
    cat11 = p11.catalog()
    osf, osf_info = p11.fetch("openseeface", work)
    py, _ = p11.venv(work / "venv-osf", cat11["fontes"]["openseeface"]["pip"])
    s = work / "osf.json"
    r = subprocess.run([str(py), str(p11.RUNNER), "osf", str(osf), "-1", str(cenas), str(s)], capture_output=True, text=True, timeout=3600)
    series["openseeface_-1"] = (json.loads(s.read_text()) if r.returncode == 0 else {"erro": r.stderr[-1500:]}, osf_info)
    if com_mediapipe:
        mp_dir, mp_info = p11.fetch("mediapipe_modelo", work)
        p11.venv(work / "venv-mp", cat11["fontes"]["mediapipe"]["pip"])
        lib = next((p for p in (work / "venv-mp").rglob("libmediapipe.*") if p.suffix in (".so", ".dll")), None)
        mpexe = exe_nome(work / "p11_mp_c")
        b = subprocess.run([shutil.which("ldc2"), "-O", f"-of={mpexe}", str(p11.D_MP)], capture_output=True, text=True, timeout=900)
        s = work / "mp.json"
        if lib is None or b.returncode:
            series["mediapipe"] = ({"erro": "sem libmediapipe" if lib is None else b.stderr[-1500:]}, mp_info)
        else:
            r = subprocess.run([str(mpexe), str(lib), str(mp_dir / "face_landmarker.task"), str(cenas), str(s)], capture_output=True,
                               text=True, timeout=3600)
            series["mediapipe"] = (json.loads(s.read_text()) if r.returncode == 0 else {"erro": r.stderr[-1500:]}, mp_info)
    for nome, (res, info) in series.items():
        row = {"fonte": info}
        if "erro" in res:
            row["erro"] = res["erro"]
            report["rastreadores"][nome] = row
            continue
        ang = angulos_do_rastreador(res, gt)
        if "erro" in ang:
            row["erro"] = ang["erro"]
            report["rastreadores"][nome] = row
            continue
        row["convencao"] = ang["convencao"]
        row["detectados"] = ang["detectados"]
        a, b = limites()["parado"]
        ruido = [tremor(ang["eixos"][e], a, b) or 0.05 for e in range(3)]
        r_med = max(1e-4, (sum(ruido) / 3) ** 2)
        filtros = grade(*FAIXA, r=r_med)
        t = [i * DT for i in range(len(gt))]
        sx = [{"id": f"eixo{e}", "t": t, "x": [None if math.isnan(v) else v for v in ang["eixos"][e]]} for e in range(3)]
        out = rodar(exe, sx, filtros, work)
        row["filtros"] = avaliar_filtros(out["saidas"], gt, [f["id"] for f in filtros])
        row["escolha"] = escolher(row["filtros"])
        orig = [out["saidas"][f"eixo{e}"] for e in range(3)]
        row["original_niveis_iguais"] = all(o["original_1"] == o["original_5"] == o["original_10"] for o in orig)
        # ruído das expressões no trecho de muito ruído (para o teste da piscada)
        a2, b2 = limites()["ruido_forte"]
        ex = {}
        for k, v in ang["extras"].items():
            vv = [x for x in v[a2 + 15:b2] if x is not None]
            if len(vv) > 5:
                m = sum(vv) / len(vv)
                ex[k] = {"media": m, "desvio": math.sqrt(sum((x - m) ** 2 for x in vv) / len(vv))}
        row["ruido_expressoes"] = ex
        row["custo_ns_por_amostra"] = out["ns_por_amostra"]
        report["rastreadores"][nome] = row
    return report


def summary(rep: dict) -> dict:
    out = {"fidelidade": rep.get("fidelidade"), "compilacao": {k: rep.get("compilacao", {}).get(k) for k in ("unittest_ok", "compilou")}}
    for nome, r in rep.get("rastreadores", {}).items():
        if "erro" in r:
            out[nome] = {"erro": r["erro"][-300:]}
            continue
        f = r["filtros"]
        def linha(fid):
            m = f[fid]
            return {"tremor_ruido_forte": m["tremor_ruido_forte"], "atraso_aceno_ms": m["atraso_aceno_ms"],
                    "amplitude_aceno": m["amplitude_aceno"], "degrau_t90_ms": m["degrau_t90_ms"]}
        out[nome] = {"escolha": {k: v["melhor"] for k, v in r["escolha"]["familias"].items()},
                     "tremor_cru": r["escolha"]["tremor_ruido_forte_cru"], "original_niveis_iguais": r["original_niveis_iguais"],
                     "nenhum": linha("nenhum"), "original_5": linha("original_5"), "ruido_expressoes": r["ruido_expressoes"]}
    if "sintetico" in rep:
        s = rep["sintetico"]
        out["piscada"] = {k: v for k, v in s["piscada"]["melhor_por_familia"].items()}
        out["piscada_original_5"] = s["piscada"]["filtros"]["original_5"]
        out["piscada_nenhum"] = s["piscada"]["filtros"]["nenhum"]
        out["amostra_repetida"] = s["amostra_repetida"]["filtros"]
        out["custo"] = s["custo"]
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("comparar", "sintetico", "resumo"))
    ap.add_argument("--sem-mediapipe", action="store_true")
    ap.add_argument("--sem-rastreadores", action="store_true")
    ap.add_argument("--previa", type=Path)
    ap.add_argument("--report", type=Path)
    ap.add_argument("--output", type=Path)
    a = ap.parse_args(argv)
    if a.command == "resumo":
        text = json.dumps(summary(json.loads(a.report.read_text(encoding="utf-8"))), ensure_ascii=False, indent=1)
        if a.output:
            a.output.write_text(text + "\n", encoding="utf-8")
        print(text)
        return 0
    with tempfile.TemporaryDirectory(prefix="ivt-p13-") as temp:
        work = Path(temp)
        t0 = time.perf_counter()
        inmath, info = fetch("inmath", work)
        _, ses = fetch("inochi_session", work)
        comp = compilar(work, inmath)
        rep = {"schema_version": 1, "stage": "P13", "sistema": platform.platform(), "fontes": {"inmath": info, "inochi_session": ses},
               "compilacao": {k: v for k, v in comp.items() if k != "exe"}}
        ok = comp["compilou"] and comp["unittest_ok"] and info["sha256_ok"] and ses["sha256_ok"]
        if comp["compilou"]:
            rep["fidelidade"] = run_fidelidade(work, inmath)
            ok = ok and rep["fidelidade"].get("amostras_diferentes") == 0
            # o ruído das piscadas: o desvio que o MediaPipe deu no trecho de muito ruído, se houver
            if a.command == "comparar" and not a.sem_rastreadores:
                rep.update(run_compare(work, comp["exe"], not a.sem_mediapipe, a.previa))
                ok = ok and all("erro" not in r for r in rep["rastreadores"].values())
            rp = 0.03
            mp = rep.get("rastreadores", {}).get("mediapipe", {}).get("ruido_expressoes", {})
            if "olho_e" in mp:
                rp = max(0.005, mp["olho_e"]["desvio"])
            rep["sintetico"] = run_sintetico(comp["exe"], work, ruido_piscada=rp)
        rep["s_total"] = round(time.perf_counter() - t0, 1)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(rep, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    s = summary(rep)
    print("::notice title=p13::" + json.dumps({"fidelidade": s.get("fidelidade"), "ok": ok}, ensure_ascii=False)[:900])
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
