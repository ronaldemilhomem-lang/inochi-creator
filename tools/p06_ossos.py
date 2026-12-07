#!/usr/bin/env python3
"""P06: protótipo de ossos 2D (FK, FABRIK, IK de dois ossos, CCD e limites). Stdlib only.

O protótipo é D (tools/p06/): `ivt_ossos.d` (hierarquia, FK, limites, CCD, skinning linear) e
`ivt_ik_godot.d` (FABRIK e IK analítico de dois ossos adaptados do Godot, MIT). Este script
compila, roda os testes do D e mede os cenários.

`build`  compila o executável e os unittests do D com o ldc2 do PATH; sai com 1 se um teste
         falhar.
`ik`     roda os cenários de IK em três esqueletos (braço de 2 e de 3 ossos, cauda de 6) e
         mede, por método, com e sem limites, com 10 (padrão do Godot) e 50 iterações:
         - alvos parados numa grade polar, de 10% a 150% do alcance, partindo da cadeia reta
           ou dobrada 15° por articulação: quanto a ponta fica acima da referência (o melhor
           de CCD e FABRIK com 500 iterações e 16 partidas sorteadas dentro dos limites);
           nos fora do alcance, o desvio de direção e quanto a ponta fica além do mínimo;
         - alvos em movimento a 60 quadros por segundo, partindo da pose anterior, depois de
           1 s parado no primeiro alvo: o maior salto de ângulo entre quadros, saltos acima
           de 30° e o tremor da ponta com o alvo parado;
         - excesso sobre os limites, iterações e tempo por solução.
         A FK do Python refaz as juntas a partir dos desvios e confere com as do D.
`bake`   em cada malha da P05 (`p05_deform.py malhas`), um rig de 3 ossos ao longo do eixo e
         3 parâmetros, um por osso (±45° na raiz, ±90° nos outros). Pesos BBW de 4 influências
         (decisão da P05, pelo harness da P05 com `pesos-bbw4`), com os componentes sem alça
         presos ao osso mais próximo. Compara o skinning exato (o runtime estendido) com o bake
         em ligações de deformação do Inochi2D: uma ligação 1D por parâmetro, somadas, ou a
         grade 2D dos dois primeiros mais a 1D do terceiro; interpolação linear ou cúbica; 3,
         5, 9 ou 17 chaves por eixo. Amostras: cada parâmetro sozinho, dois juntos e três
         juntos. Mede erro até a pose exata, triângulos invertidos a mais que a exata, razão de
         área, bytes das chaves e tempo.
`resumo` agrega um relatório (de `ik` ou de `bake`).
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCES = [ROOT / "tools" / "p06" / name for name in ("ivt_ossos.d", "ivt_ik_godot.d", "ivt_bake.d", "p06_ossos.d")]
DEG = math.pi / 180
FPS = 60
JUMP_DEG = 30.0


def executable(path: Path) -> Path:
    return path.with_suffix(".exe") if platform.system() == "Windows" and not path.suffix else path


def build(exe: Path) -> dict:
    exe = executable(exe)
    compiler = shutil.which("ldc2")
    if not compiler:
        raise SystemExit("ldc2 não encontrado no PATH")
    exe.parent.mkdir(parents=True, exist_ok=True)
    version = subprocess.run([compiler, "--version"], capture_output=True, text=True).stdout.splitlines()[0]
    tests = exe.with_name(exe.stem + "_unittest" + exe.suffix)
    lib = SOURCES[:3]
    unit = subprocess.run([compiler, "-unittest", "-main", f"-of={tests}", *map(str, lib)], capture_output=True, text=True)
    run = subprocess.run([str(tests)], capture_output=True, text=True) if unit.returncode == 0 else None
    main = subprocess.run([compiler, "-O", "-release", f"-of={exe}", *map(str, SOURCES)], capture_output=True, text=True)
    return {"compilador": version, "unittest_compilou": unit.returncode == 0,
            "unittest_saida": ((run.stdout + run.stderr).strip() if run else unit.stderr.strip())[-2000:],
            "unittest_ok": bool(run and run.returncode == 0), "executavel_ok": main.returncode == 0,
            "executavel_erro": main.stderr.strip()[-2000:]}


# --- esqueletos ------------------------------------------------------------------------------

def chain_skeleton(lengths: list[float], limits: list, root=(0.0, 0.0), rest0: float = 0.0) -> dict:
    bones = []
    for i, (length, limit) in enumerate(zip(lengths, limits)):
        bones.append({"pai": i - 1, "origem": list(root) if i == 0 else [lengths[i - 1], 0.0],
                      "repouso": rest0 if i == 0 else 0.0, "comprimento": length,
                      "limite": None if limit is None else [limit[0] * DEG, limit[1] * DEG]})
    return {"ossos": bones}


SKELETONS = {
    # ombro livre, cotovelo dobra para um lado só
    "braco2": chain_skeleton([100, 90], [None, (0, 150)]),
    # ombro livre, cotovelo de um lado, punho ±40°
    "braco3": chain_skeleton([100, 80, 40], [None, (0, 150), (-40, 40)]),
    # cauda ou mecha: 6 ossos de 40 px, ±35° cada a partir do segundo
    "cauda6": chain_skeleton([40] * 6, [None] + [(-35, 35)] * 5),
}


def methods_for(name: str) -> list[str]:
    n = len(SKELETONS[name]["ossos"])
    return (["dois-ossos"] if n == 2 else []) + ["fabrik", "fabrik-original", "ccd"]


def reach(skel: dict) -> float:
    return sum(b["comprimento"] for b in skel["ossos"])


def grid_targets(skel: dict) -> list[list[float]]:
    r = reach(skel)
    out = []
    for f in (0.1, 0.3, 0.5, 0.7, 0.9, 0.99, 1.2, 1.5):
        for k in range(24):
            a = 2 * math.pi * k / 24
            out.append([r * f * math.cos(a), r * f * math.sin(a)])
    return out


def live_paths(skel: dict) -> dict[str, list[list[float]]]:
    r = reach(skel)
    frames = 4 * FPS
    paths = {
        # círculo inteiro dentro do alcance
        "circulo": [[0.7 * r * math.cos(2 * math.pi * t / frames), 0.7 * r * math.sin(2 * math.pi * t / frames)]
                    for t in range(frames)],
        # círculo deslocado: parte fora do alcance
        "circulo_fora": [[0.6 * r + 0.7 * r * math.cos(2 * math.pi * t / frames), 0.7 * r * math.sin(2 * math.pi * t / frames)]
                         for t in range(frames)],
        # reta que passa pela raiz, de um lado ao outro
        "reta_pela_raiz": [[-0.8 * r + 1.6 * r * t / (frames - 1), 0.02 * r] for t in range(frames)],
    }
    # alvo parado por 2 s, depois de um salto
    paths["parado"] = [[0.45 * r, 0.35 * r]] * (2 * FPS)
    return paths


# --- FK de conferência -------------------------------------------------------------------------

def fk(skel: dict, deltas: list[float]) -> list[tuple[float, float, float]]:
    frames = []
    for b, d in zip(skel["ossos"], deltas):
        if b["pai"] < 0:
            frames.append((b["origem"][0], b["origem"][1], b["repouso"] + d))
        else:
            px, py, pa = frames[b["pai"]]
            ox, oy = b["origem"]
            frames.append((px + math.cos(pa) * ox - math.sin(pa) * oy, py + math.sin(pa) * ox + math.cos(pa) * oy,
                           pa + b["repouso"] + d))
    return frames


def tip(skel: dict, frames, chain) -> tuple[float, float]:
    x, y, a = frames[chain[-1]]
    length = skel["ossos"][chain[-1]]["comprimento"]
    return x + length * math.cos(a), y + length * math.sin(a)


def wrap(a: float) -> float:
    t = (a + math.pi) % (2 * math.pi) - math.pi
    return math.pi if t <= -math.pi else t


def limit_excess(skel: dict, deltas: list[float]) -> float:
    worst = 0.0
    for b, d in zip(skel["ossos"], deltas):
        if b["limite"] is None:
            continue
        lo, hi = b["limite"]
        w = wrap(d)
        if not lo <= w <= hi:
            worst = max(worst, min(abs(wrap(w - lo)), abs(wrap(w - hi))))
    return worst


def quantile(values: list, q: float):
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    return values[max(0, min(len(values) - 1, math.ceil(q * len(values)) - 1))]


# --- cenários e medidas ----------------------------------------------------------------------

ITERATIONS = (10, 50)  # 10 é o padrão do FABRIK do Godot
BEND_DEG = 15.0
REFERENCE_ITERATIONS = 500
REFERENCE_STARTS = 16


def clamp_limit(bone: dict, delta: float) -> float:
    if bone["limite"] is None:
        return delta
    lo, hi = bone["limite"]
    return min(max(delta, lo), hi)


def bent_start(skel: dict) -> list[float]:
    """Partida dobrada: 15° em cada articulação depois da raiz, dentro do limite."""
    return [0.0] + [clamp_limit(b, BEND_DEG * DEG) for b in skel["ossos"][1:]]


def cases(name: str) -> list[dict]:
    skel = SKELETONS[name]
    chain = list(range(len(skel["ossos"])))
    targets = grid_targets(skel)
    rest = [0.0] * len(chain)
    out = []
    for limits in (False, True):
        out.append({"nome": f"referencia|{int(limits)}|grade|{REFERENCE_ITERATIONS}|reta", "metodo": "referencia",
                    "cadeia": chain, "limites": limits, "max_iter": REFERENCE_ITERATIONS, "partida": rest,
                    "partidas_referencia": REFERENCE_STARTS, "alvos": targets})
    for method in methods_for(name):
        analytic = method == "dois-ossos"
        for limits in (False, True):
            for iterations in ((0,) if analytic else ITERATIONS):
                base = {"metodo": method, "cadeia": chain, "limites": limits, "tolerancia": 0.01,
                        "max_iter": iterations or 1}
                for start, pose in ((("reta", rest),) if analytic else (("reta", rest), ("dobrada", bent_start(skel)))):
                    out.append(dict(base, nome=f"{method}|{int(limits)}|grade|{iterations}|{start}", partida=pose,
                                    repeticoes=20, alvos=targets))
                for path, moving in live_paths(skel).items():
                    # Parte da pose dobrada e fica 1 s parado no primeiro alvo para assentar; as
                    # medidas começam depois. Da cadeia reta, o FABRIK fica preso com o alvo na
                    # mesma linha (o primeiro alvo do círculo), o que a grade já mede.
                    out.append(dict(base, nome=f"{method}|{int(limits)}|{path}|{iterations}|anterior", partida="anterior",
                                    partida_inicial=bent_start(skel), repeticoes=1, alvos=[moving[0]] * FPS + moving))
    return out


def evaluate(name: str, case: dict, result: dict, reference: list[float] | None) -> dict:
    skel = SKELETONS[name]
    chain = case["cadeia"]
    total = reach(skel)
    method, limits, scenario, iterations, start = case["nome"].split("|")
    live = scenario != "grade"
    skip = FPS if live else 0
    reach_err, ref_gap, hit_tol, hit_1px = [], [], 0, 0
    dir_err, beyond, excess, iters, times, fk_diff = [], [], [], [], [], 0.0
    jumps, big_jumps, previous, tips = [], 0, None, []
    for index, (target, frame) in enumerate(zip(case["alvos"], result["quadros"])):
        deltas = frame["desvios"]
        frames = fk(skel, deltas)
        tx, ty = tip(skel, frames, chain)
        for (x, y, _a), joint in zip(frames, frame["juntas"]):
            fk_diff = max(fk_diff, math.hypot(x - joint[0], y - joint[1]))
        fk_diff = max(fk_diff, math.hypot(tx - frame["juntas"][-1][0], ty - frame["juntas"][-1][1]))
        if index < skip:
            previous = deltas
            continue
        tips.append((tx, ty))
        root_x, root_y = frames[chain[0]][0], frames[chain[0]][1]
        dist = math.hypot(target[0] - root_x, target[1] - root_y)
        err = math.hypot(tx - target[0], ty - target[1])
        if reference is not None:
            gap = err - reference[index]
            ref_gap.append(gap)
            hit_tol += gap <= case.get("tolerancia", 0.01) + 1e-9
            hit_1px += gap <= 1.0
        if dist <= total:
            reach_err.append(err)
        else:
            want = math.atan2(target[1] - root_y, target[0] - root_x)
            got = math.atan2(ty - root_y, tx - root_x)
            dir_err.append(abs(wrap(got - want)) / DEG)
            beyond.append(err - (dist - total))
        excess.append(limit_excess(skel, deltas) / DEG)
        iters.append(frame["iteracoes"])
        times.append(frame["ns"])
        if live and previous is not None:
            jump = max(abs(wrap(a - b)) for a, b in zip(deltas, previous)) / DEG
            jumps.append(jump)
            big_jumps += jump > JUMP_DEG
        previous = deltas
    row = {"esqueleto": name, "metodo": method, "limites": limits == "1", "cenario": scenario,
           "max_iter": int(iterations), "partida": start, "quadros": len(tips), "fk_divergencia_px": fk_diff,
           "alcancaveis": len(reach_err),
           "erro_alcance_px": [quantile(reach_err, 0.5), quantile(reach_err, 0.95), max(reach_err, default=None)],
           "fora_do_alcance": len(dir_err),
           "erro_direcao_graus": [quantile(dir_err, 0.5), max(dir_err, default=None)],
           "alem_do_minimo_px": [quantile(beyond, 0.5), max(beyond, default=None)],
           "excesso_limite_graus": max(excess, default=0.0),
           "iteracoes": [quantile(iters, 0.5), max(iters, default=None)],
           "ns": [quantile(times, 0.5), max(times, default=None)]}
    if reference is not None:
        row.update({"atingiu_referencia_tol": hit_tol, "atingiu_referencia_1px": hit_1px,
                    "acima_da_referencia_px": [quantile(ref_gap, 0.5), quantile(ref_gap, 0.95), max(ref_gap, default=None)]})
    if live:
        row["salto_max_graus"] = max(jumps, default=0.0)
        row["saltos_acima_30"] = big_jumps
    if scenario == "parado":
        row["tremor_px"] = max(math.hypot(x - tips[-1][0], y - tips[-1][1]) for x, y in tips)
    return row


def run_ik(exe: Path, timeout: float = 900) -> dict:
    rows = []
    with tempfile.TemporaryDirectory(prefix="ivt-p06-") as temp:
        for name, skel in SKELETONS.items():
            payload = {"esqueleto": skel, "casos": cases(name)}
            source, target = Path(temp) / f"{name}.json", Path(temp) / f"{name}-saida.json"
            source.write_text(json.dumps(payload), encoding="utf-8")
            done = subprocess.run([str(exe), str(source), str(target)], capture_output=True, text=True, timeout=timeout)
            if done.returncode != 0:
                rows.append({"esqueleto": name, "erro": f"processo {done.returncode}: {done.stderr.strip()[-400:]}"})
                continue
            results = {c["nome"]: c for c in json.loads(target.read_text(encoding="utf-8"))["casos"]}
            references = {}
            for limits in (False, True):
                key = f"referencia|{int(limits)}|grade|{REFERENCE_ITERATIONS}|reta"
                references[limits] = [q["distancia"] for q in results[key]["quadros"]]
            for case in payload["casos"]:
                grid = case["nome"].split("|")[2] == "grade"
                rows.append(evaluate(name, case, results[case["nome"]], references[case["limites"]] if grid else None))
    return {"schema_version": 1, "stage": "P06", "sistema": platform.platform(),
            "esqueletos": SKELETONS,
            "parametros": {"fps": FPS, "salto_graus": JUMP_DEG, "tolerancia": 0.01, "iteracoes": ITERATIONS,
                           "dobra_partida_graus": BEND_DEG, "referencia": {"iteracoes": REFERENCE_ITERATIONS,
                                                                            "partidas": REFERENCE_STARTS}},
            "resultados": rows}


def summary(report: dict) -> dict:
    grid, live = {}, {}
    for r in report["resultados"]:
        if "erro" in r:
            grid[r["esqueleto"]] = {"erro": r["erro"]}
            continue
        key = f"{r['esqueleto']}|{r['metodo']}|{'limites' if r['limites'] else 'livre'}|{r['max_iter']}"
        if r["cenario"] == "grade":
            grid[f"{key}|{r['partida']}"] = {k: r.get(k) for k in (
                "atingiu_referencia_tol", "atingiu_referencia_1px", "acima_da_referencia_px", "alcancaveis",
                "erro_alcance_px", "erro_direcao_graus", "alem_do_minimo_px", "excesso_limite_graus", "iteracoes", "ns",
                "fk_divergencia_px")}
        else:
            live.setdefault(key, {})[r["cenario"]] = {k: r.get(k) for k in (
                "salto_max_graus", "saltos_acima_30", "tremor_px", "erro_alcance_px", "excesso_limite_graus",
                "fk_divergencia_px") if k in r}
    return {"grade": grid, "ao_vivo": live}


# --- bake contra runtime estendido ---------------------------------------------------------

BAKE_PARAMS = ((0, -45.0, 45.0), (1, -90.0, 90.0), (2, -90.0, 90.0))  # osso, mínimo, máximo (graus)
BAKE_KEYS = (3, 5, 9, 17)
BAKE_SWEEP = 13
BAKE_RANDOM = 32
BAKE_SEED = 606
HANDLE_RADIUS = 0.03  # fração do comprimento do eixo, como a P05
HANDLE_CORE = (0.15, 0.85)  # parte de cada osso que vira alça; as juntas ficam livres para misturar


def bake_variants() -> list[dict]:
    return [{"nome": f"{kind}-{'cubico' if cubic else 'linear'}-{k}", "tipo": kind, "chaves": k, "cubico": cubic}
            for kind in ("1d", "2d+1d") for cubic in (False, True) for k in BAKE_KEYS]


def bake_samples() -> dict:
    import random
    rng = random.Random(BAKE_SEED)
    ranges = [(lo * DEG, hi * DEG) for _b, lo, hi in BAKE_PARAMS]
    one = []
    for p, (lo, hi) in enumerate(ranges):
        for j in range(BAKE_SWEEP):
            v = [0.0, 0.0, 0.0]
            v[p] = lo + (hi - lo) * j / (BAKE_SWEEP - 1)
            one.append(v)
    two = [[rng.uniform(*ranges[0]), rng.uniform(*ranges[1]), 0.0] for _ in range(BAKE_RANDOM)]
    three = [[rng.uniform(*r) for r in ranges] for _ in range(BAKE_RANDOM)]
    return {"um_parametro": one, "dois_parametros": two, "tres_parametros": three}


def segment_distance(p, a, b) -> float:
    ax, ay, bx, by = a[0], a[1], b[0], b[1]
    dx, dy = bx - ax, by - ay
    t = ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy or 1.0)
    t = min(1.0, max(0.0, t))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def mesh_rig(mesh: dict) -> tuple[dict, list[tuple[tuple, tuple]]]:
    """Três ossos iguais ao longo do eixo da P05 (raiz para ponta)."""
    root, end = mesh["eixo"]["raiz"], mesh["eixo"]["ponta"]
    length = math.dist(root, end)
    angle = math.atan2(end[1] - root[1], end[0] - root[0])
    skel = chain_skeleton([length / 3] * 3, [None] * 3, root=tuple(root), rest0=angle)
    segments = []
    for k in range(3):
        a = (root[0] + (end[0] - root[0]) * k / 3, root[1] + (end[1] - root[1]) * k / 3)
        b = (root[0] + (end[0] - root[0]) * (k + 1) / 3, root[1] + (end[1] - root[1]) * (k + 1) / 3)
        segments.append((a, b))
    return skel, segments


def bone_handles(mesh: dict, segments) -> list[list[int]]:
    """Alça de cada osso: os vértices a até 3% do eixo do miolo do osso (15% a 85% dele), cada
    um no osso mais próximo; no mínimo os 3 mais próximos do meio do osso."""
    rest = mesh["vertices"]
    length = math.dist(mesh["eixo"]["raiz"], mesh["eixo"]["ponta"])
    radius = HANDLE_RADIUS * length
    cores = []
    for a, b in segments:
        lo, hi = HANDLE_CORE
        cores.append(((a[0] + (b[0] - a[0]) * lo, a[1] + (b[1] - a[1]) * lo), (a[0] + (b[0] - a[0]) * hi, a[1] + (b[1] - a[1]) * hi)))
    regions = [[] for _ in segments]
    for i, p in enumerate(rest):
        d = [segment_distance(p, a, b) for a, b in cores]
        k = min(range(len(d)), key=d.__getitem__)
        if d[k] <= radius:
            regions[k].append(i)
    for k, (a, b) in enumerate(cores):
        if len(regions[k]) < 3:
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            taken = {i for r in regions for i in r}
            near = sorted((i for i in range(len(rest)) if i not in taken), key=lambda i: math.dist(rest[i], mid))
            regions[k] += near[:3 - len(regions[k])]
    return regions


def bone_weights(mesh: dict, segments, harness: Path, temp: Path) -> tuple[list[list[float]] | None, dict]:
    """Pesos BBW de 4 influências (harness da P05) nos componentes com alça; cada componente sem
    alça fica inteiro no osso mais próximo do seu centro (política da P05)."""
    import p05_deform as pd
    rest, indices = mesh["vertices"], mesh["indices"]
    regions = bone_handles(mesh, segments)
    comp = pd.components(len(rest), indices)
    anchored = {comp[i] for r in regions for i in r}
    keep = [i for i in range(len(rest)) if comp[i] in anchored]
    local = {g: j for j, g in enumerate(keep)}
    tris = [indices[t:t + 3] for t in range(0, len(indices) - 2, 3) if comp[indices[t]] in anchored]
    lines = [f"V {len(keep)}"] + [f"{rest[i][0]!r} {rest[i][1]!r}" for i in keep]
    lines += [f"F {len(tris)}"] + [" ".join(str(local[i]) for i in t) for t in tris]
    lines.append(f"H {len(regions)}")
    for (a, b), region in zip(segments, regions):
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        lines.append(f"{mid[0]!r} {mid[1]!r} {len(region)} " + " ".join(str(local[i]) for i in region))
    lines += ["C 0", "P 0"]
    source, target = temp / f"{mesh['malha']}-pesos.txt", temp / f"{mesh['malha']}-pesos.json"
    source.write_text("\n".join(lines) + "\n", encoding="utf-8")
    done = subprocess.run([str(harness), "pesos-bbw4", str(source), str(target)], capture_output=True, text=True, timeout=600)
    info = {"vertices_soltos": len(rest) - len(keep), "alcas": [len(r) for r in regions], "exit_code": done.returncode}
    if done.returncode != 0 or not target.is_file():
        info["erro"] = f"processo {done.returncode}"
        return None, info
    data = json.loads(target.read_text(encoding="utf-8"))
    if data["erro"]:
        info["erro"] = data["erro"]
        return None, info
    info["pesos"] = data["pesos"]
    info["tempo_preparo_ms"] = data["tempo_preparo_ms"]
    weights = [[0.0] * len(segments) for _ in rest]
    for j, g in enumerate(keep):
        weights[g] = data["matriz_pesos"][j]
    loose = {}
    for i in range(len(rest)):
        if comp[i] not in anchored:
            loose.setdefault(comp[i], []).append(i)
    for members in loose.values():
        cx = sum(rest[i][0] for i in members) / len(members)
        cy = sum(rest[i][1] for i in members) / len(members)
        k = min(range(len(segments)), key=lambda s: segment_distance((cx, cy), *segments[s]))
        for i in members:
            weights[i] = [1.0 if s == k else 0.0 for s in range(len(segments))]
    return weights, info


def python_lbs(skel: dict, rest: list, weights: list, values: list[float]) -> list[tuple[float, float]]:
    """Skinning de conferência, independente do D."""
    frames0 = fk(skel, [0.0] * len(skel["ossos"]))
    deltas = [0.0] * len(skel["ossos"])
    for (bone, _lo, _hi), v in zip(BAKE_PARAMS, values):
        deltas[bone] += v
    frames1 = fk(skel, deltas)
    out = []
    for p, w in zip(rest, weights):
        x = y = 0.0
        for (x0, y0, a0), (x1, y1, a1), wj in zip(frames0, frames1, w):
            if wj == 0:
                continue
            lx = math.cos(-a0) * (p[0] - x0) - math.sin(-a0) * (p[1] - y0)
            ly = math.sin(-a0) * (p[0] - x0) + math.cos(-a0) * (p[1] - y0)
            x += wj * (x1 + math.cos(a1) * lx - math.sin(a1) * ly)
            y += wj * (y1 + math.sin(a1) * lx + math.cos(a1) * ly)
        out.append((x, y))
    return out


def python_1d_linear(skel: dict, rest: list, weights: list, values: list[float], keys: int) -> list[tuple[float, float]]:
    """Bake "1d" linear de conferência: soma de uma ligação por parâmetro, como o runtime."""
    out = [list(p) for p in rest]
    for p, (_bone, lo, hi) in enumerate(BAKE_PARAMS):
        lo, hi = lo * DEG, hi * DEG
        t = min(1.0, max(0.0, (values[p] - lo) / (hi - lo)))
        axis = [j / (keys - 1) for j in range(keys)]
        i = next(i for i in range(keys - 1) if axis[i + 1] > t or i == keys - 2)
        f = (t - axis[i]) / (axis[i + 1] - axis[i])
        def at(j):
            v = [0.0, 0.0, 0.0]
            v[p] = lo + (hi - lo) * j / (keys - 1)
            return python_lbs(skel, rest, weights, v)
        a, b = at(i), at(i + 1)
        for n, (pa, pb, r) in enumerate(zip(a, b, rest)):
            out[n][0] += (pa[0] - r[0]) + ((pb[0] - r[0]) - (pa[0] - r[0])) * f
            out[n][1] += (pa[1] - r[1]) + ((pb[1] - r[1]) - (pa[1] - r[1])) * f
    return [tuple(p) for p in out]


SDK_VARIANTS = ("1d-linear-5", "1d-cubico-5", "2d+1d-linear-5", "2d+1d-cubico-5")
SDK_SET = "tres_parametros"


def run_bake(meshes_dir: Path, harness: Path, exe: Path, timeout: float = 900,
             export: tuple[list[str], Path] | None = None) -> dict:
    import p05_deform as pd
    meshes = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(meshes_dir.glob("*.json")) if not p.name.startswith("eixos")]
    rows = []
    with tempfile.TemporaryDirectory(prefix="ivt-p06b-") as temp:
        temp = Path(temp)
        for mesh in meshes:
            row = {"malha": mesh["malha"], "grupo": pd.mesh_group(mesh["malha"]), "vertices": len(mesh["vertices"]),
                   "triangulos": len(mesh["indices"]) // 3}
            skel, segments = mesh_rig(mesh)
            weights, info = bone_weights(mesh, segments, harness, temp)
            row["pesos"] = info
            if weights is None:
                row["erro"] = info.get("erro")
                rows.append(row)
                continue
            payload = {"esqueleto": skel, "bake": {
                "vertices": mesh["vertices"], "indices": mesh["indices"], "pesos": weights,
                "parametros": [{"osso": b, "min": lo * DEG, "max": hi * DEG} for b, lo, hi in BAKE_PARAMS],
                "variantes": bake_variants(), "amostras": bake_samples(), "repeticoes_tempo": 20}}
            exporting = export is not None and mesh["malha"] in export[0]
            if exporting:
                payload["bake"]["exportar"] = {"variantes": list(SDK_VARIANTS), "conjunto": SDK_SET}
            source, target = temp / f"{mesh['malha']}-bake.json", temp / f"{mesh['malha']}-bake-saida.json"
            source.write_text(json.dumps(payload), encoding="utf-8")
            done = subprocess.run([str(exe), str(source), str(target)], capture_output=True, text=True, timeout=timeout)
            if done.returncode != 0:
                row["erro"] = f"processo {done.returncode}: {done.stderr.strip()[-300:]}"
                rows.append(row)
                continue
            out = json.loads(target.read_text(encoding="utf-8"))["bake"]
            if exporting:
                export[1].mkdir(parents=True, exist_ok=True)
                (export[1] / f"{mesh['malha']}.json").write_text(json.dumps(
                    {"malha": mesh["malha"], "vertices": mesh["vertices"], "indices": mesh["indices"],
                     "exportacao": out.pop("exportacao")}), encoding="utf-8")
            conf = out["conferencia"]
            exact_py = python_lbs(skel, mesh["vertices"], weights, conf["valores"])
            row["conferencia_lbs_px"] = max(math.dist(a, b) for a, b in zip(exact_py, conf["exata"]))
            lin_py = python_1d_linear(skel, mesh["vertices"], weights, conf["valores"], 5)
            row["conferencia_bake_px"] = max(math.dist(a, b) for a, b in zip(lin_py, conf["variantes"]["1d-linear-5"]))
            row["ns_exata"] = out["ns_exata_mediana"]
            row["exata"] = {s: {"invertidos": [m[2] for m in ms], "razao_area": [m[3] for m in ms]}
                            for s, ms in out["exata"].items()}
            row["variantes"] = {}
            for name, data in out["variantes"].items():
                entry = {"chaves": data["chaves"], "bytes": data["bytes"], "ns": data["ns_mediana"]}
                for s, ms in data.items():
                    if not isinstance(ms, list):
                        continue
                    ex = out["exata"][s]
                    entry[s] = {"erro_max": [m[0] for m in ms], "erro_p95": [m[1] for m in ms],
                                "invertidos_a_mais": [max(0, m[2] - e[2]) for m, e in zip(ms, ex)],
                                "razao_area": [m[3] for m in ms]}
                row["variantes"][name] = entry
            rows.append(row)
    return {"schema_version": 1, "stage": "P06", "sistema": platform.platform(),
            "parametros": {"ossos": 3, "parametros_graus": BAKE_PARAMS, "chaves": BAKE_KEYS, "varredura": BAKE_SWEEP,
                           "sorteios": BAKE_RANDOM, "semente": BAKE_SEED, "raio_alca": HANDLE_RADIUS,
                           "miolo_alca": HANDLE_CORE},
            "resultados": rows}


def bake_summary(report: dict) -> dict:
    """Por grupo de malhas (sintéticas, reais), variante e conjunto de amostras: o pior erro e o
    p95 do erro máximo entre amostras, amostras com triângulos invertidos a mais que a pose exata,
    a menor razão de área; e os bytes e o tempo medianos por malha."""
    out: dict = {}
    for row in report["resultados"]:
        if "erro" in row:
            out.setdefault("falhas", []).append(f"{row['malha']}: {row['erro']}")
            continue
        g = row["grupo"]
        w = out.setdefault(f"{g}|pesos", {"malhas": 0, "peso_minimo_final": None, "desvio_soma_final_max": 0.0,
                                           "vertices_sem_influencia": 0, "vertices_com_mais_de_4": 0, "vertices_soltos": 0,
                                           "tempo_preparo_ms": []})
        stats = row["pesos"]["pesos"]
        w["malhas"] += 1
        w["peso_minimo_final"] = stats["peso_minimo_final"] if w["peso_minimo_final"] is None else \
            min(w["peso_minimo_final"], stats["peso_minimo_final"])
        w["desvio_soma_final_max"] = max(w["desvio_soma_final_max"], stats["desvio_soma_final"])
        w["vertices_sem_influencia"] += stats["vertices_sem_influencia"]
        w["vertices_com_mais_de_4"] += stats["vertices_com_mais_de_4"]
        w["vertices_soltos"] += row["pesos"]["vertices_soltos"]
        w["tempo_preparo_ms"].append(row["pesos"]["tempo_preparo_ms"])
        base = out.setdefault(f"{g}|exata", {"malhas": 0, "ns": [], "conferencia_lbs_px": 0.0, "conferencia_bake_px": 0.0,
                                               "amostras_com_invertidos": 0, "amostras": 0})
        base["malhas"] += 1
        base["ns"].append(row["ns_exata"])
        base["conferencia_lbs_px"] = max(base["conferencia_lbs_px"], row["conferencia_lbs_px"])
        base["conferencia_bake_px"] = max(base["conferencia_bake_px"], row["conferencia_bake_px"])
        for s, data in row["exata"].items():
            base["amostras"] += len(data["invertidos"])
            base["amostras_com_invertidos"] += sum(1 for x in data["invertidos"] if x)
        for name, data in row["variantes"].items():
            for s, m in data.items():
                if not isinstance(m, dict):
                    continue
                e = out.setdefault(f"{g}|{name}|{s}", {"erro_max": [], "erro_p95": [], "com_invertidos": 0, "amostras": 0,
                                                        "razao_area_min": None, "bytes": [], "ns": []})
                e["erro_max"] += m["erro_max"]
                e["erro_p95"] += m["erro_p95"]
                e["com_invertidos"] += sum(1 for x in m["invertidos_a_mais"] if x)
                e["amostras"] += len(m["erro_max"])
                low = min(m["razao_area"])
                e["razao_area_min"] = low if e["razao_area_min"] is None else min(e["razao_area_min"], low)
                e["bytes"].append(data["bytes"])
                e["ns"].append(data["ns"])
    for key, e in out.items():
        if key == "falhas":
            continue
        if key.endswith("|exata"):
            e["ns"] = [quantile(e["ns"], 0.5), max(e["ns"])]
            continue
        if key.endswith("|pesos"):
            e["tempo_preparo_ms"] = [quantile(e["tempo_preparo_ms"], 0.5), max(e["tempo_preparo_ms"])]
            continue
        e["erro_max_px"] = [quantile(e["erro_max"], 0.5), quantile(e["erro_max"], 0.95), max(e["erro_max"])]
        e["erro_p95_px"] = quantile(e["erro_p95"], 0.5)
        e["bytes"] = [quantile(e["bytes"], 0.5), max(e["bytes"])]
        e["ns"] = [quantile(e["ns"], 0.5), max(e["ns"])]
        del e["erro_max"], e["erro_p95"]
    return out


# --- conferência da réplica no SDK -----------------------------------------------------------

def sdk_input(export: dict, variant: str) -> dict:
    """Entrada da ação `avaliar_parametros`: um parâmetro do Inochi2D por ligação da variante."""
    ranges = [(lo * DEG, hi * DEG) for _b, lo, hi in BAKE_PARAMS]
    data = export["exportacao"]["variantes"][variant]
    params = []
    for n, lig in enumerate(data["ligacoes"]):
        used = lig["usa"]
        two = len(used) == 2
        lo = [ranges[used[0]][0], ranges[used[1]][0] if two else 0.0]
        hi = [ranges[used[0]][1], ranges[used[1]][1] if two else 1.0]
        keys = [{"x": x, "y": y, "deslocamentos": lig["valores"][x][y]}
                for x in range(len(lig["valores"])) for y in range(len(lig["valores"][x]))]
        params.append({"nome": f"p{n}", "vec2": two, "min": lo, "max": hi, "eixos": [lig["eixoX"], lig["eixoY"]],
                       "cubico": lig["cubico"], "chaves": keys})
    samples = [[[v[lig["usa"][0]], v[lig["usa"][1]] if len(lig["usa"]) == 2 else 0.0] for lig in data["ligacoes"]]
               for v in export["exportacao"]["amostras"]]
    return {"vertices": export["vertices"], "indices": export["indices"], "parametros": params, "amostras": samples}


def run_sdk(app: Path, exe: str, exports: list[dict], work: Path, timeout: float, xvfb: bool) -> list[dict]:
    import a06_roundtrip as roundtrip
    work.mkdir(parents=True, exist_ok=True)
    jobs = []
    for export in exports:
        for variant in export["exportacao"]["variantes"]:
            stem = f"{export['malha']}-{variant}".replace("+", "_")
            source, target = work / f"{stem}-entrada.json", work / f"{stem}-saida.json"
            source.write_text(json.dumps(sdk_input(export, variant)), encoding="utf-8")
            jobs.append((export, variant, source, target))
    run = roundtrip.run_script(app, exe, work / "processo", [
        {"acao": "avaliar_parametros", "entrada": str(source), "saida": str(target)} for *_x, source, target in jobs],
        timeout, xvfb)
    steps = [s for s in run["passos"] if s.get("acao") == "avaliar_parametros"]
    rows = []
    for index, (export, variant, _source, target) in enumerate(jobs):
        step = steps[index] if index < len(steps) else {}
        row = {"malha": export["malha"], "variante": variant, "ok": bool(step.get("ok")) and target.is_file(),
               "excecao": step.get("excecao")}
        if row["ok"]:
            got = json.loads(target.read_text(encoding="utf-8"))
            want = export["exportacao"]["variantes"][variant]["avaliacoes"]
            rest = export["vertices"]
            diffs = [max(math.dist((r[0] + d[0], r[1] + d[1]), w) for r, d, w in zip(rest, deform, expected))
                     for deform, expected in zip(got["deformacoes"], want)]
            row.update({"amostras": len(diffs), "diferenca_max_px": max(diffs), "diferenca_mediana_px": quantile(diffs, 0.5),
                        "tempo_sdk_ms": got["tempo_ms"]})
        rows.append(row)
    process = {k: run.get(k) for k in ("exit_code", "timeout", "concluido")}
    return [dict(r, processo=process) for r in rows]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("build", "ik", "bake", "sdk", "resumo"))
    parser.add_argument("--exportar", default="", help="bake: malhas (vírgulas) exportadas para a conferência no SDK")
    parser.add_argument("--exportacao", type=Path, help="bake/sdk: pasta das exportações")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "out", help="sdk: saída do build de automação")
    parser.add_argument("--app-exe", default=None, help="sdk: nome do executável de automação")
    parser.add_argument("--mesa", action="store_true", help="sdk no Windows: Mesa llvmpipe (como a A06)")
    parser.add_argument("--xvfb", action="store_true")
    parser.add_argument("--timeout", type=float, default=900)
    parser.add_argument("--malhas", type=Path, help="bake: malhas da P05 (p05_deform.py malhas)")
    parser.add_argument("--harness", type=Path, help="bake: harness da P05 (pesos-bbw4)")
    parser.add_argument("--exe", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if args.command == "build":
        result = build(args.exe)
        text = json.dumps(result, ensure_ascii=False, indent=1)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(text + "\n", encoding="utf-8")
        print(text)
        return 0 if result["unittest_ok"] and result["executavel_ok"] else 1
    if args.command == "ik":
        report = run_ik(executable(args.exe).resolve())
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        failed = [r for r in report["resultados"] if "erro" in r]
        print("::notice title=p06_ik::" + json.dumps({"linhas": len(report["resultados"]), "falhas": len(failed)}))
        return 1 if failed else 0
    if args.command == "bake":
        names = [n for n in args.exportar.split(",") if n]
        report = run_bake(args.malhas, executable(args.harness).resolve(), executable(args.exe).resolve(),
                          export=(names, args.exportacao) if names else None)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False) + "\n", encoding="utf-8")
        failed = [r for r in report["resultados"] if "erro" in r]
        print("::notice title=p06_bake::" + json.dumps({"malhas": len(report["resultados"]), "falhas": len(failed),
                                                        "exemplos": [f"{r['malha']}: {r['erro']}" for r in failed][:3]}))
        return 1 if failed or not report["resultados"] else 0
    if args.command == "sdk":
        exports = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(args.exportacao.glob("*.json"))]
        windows = platform.system() == "Windows"
        app_exe = args.app_exe or ("inochi-creator-automacao.exe" if windows else "inochi-creator-automacao")
        with tempfile.TemporaryDirectory(prefix="ivt-p06s-") as temp:
            work = Path(temp)
            if windows:
                import a06_open_models
                a06_open_models.prepare_app(args.out_dir, work, args.mesa, exe=app_exe)
            else:
                shutil.copytree(args.out_dir, work / "app")
            rows = run_sdk(work / "app", app_exe, exports, work / "avaliar", args.timeout, args.xvfb)
        report = {"schema_version": 1, "stage": "P06", "sistema": platform.platform(), "acao": "avaliar_parametros",
                  "resultados": rows}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        failed = [f"{r['malha']}/{r['variante']}: {r.get('excecao')}" for r in rows if not r["ok"]]
        worst = max((r["diferenca_max_px"] for r in rows if r["ok"]), default=None)
        print("::notice title=p06_sdk::" + json.dumps({"linhas": len(rows), "falhas": failed[:6], "diferenca_max_px": worst},
                                                       ensure_ascii=False))
        return 1 if failed or not rows else 0
    if args.command == "resumo":
        report = json.loads(args.report.read_text(encoding="utf-8"))
        result = bake_summary(report) if report["resultados"] and "variantes" in report["resultados"][0] or \
            any("grupo" in r for r in report["resultados"]) else summary(report)
        text = json.dumps(result, ensure_ascii=False, indent=1)
        if args.output:
            args.output.write_text(text + "\n", encoding="utf-8")
        print(text)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
