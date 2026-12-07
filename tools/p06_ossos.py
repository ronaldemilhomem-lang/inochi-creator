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
`resumo` agrega um relatório por esqueleto, método e limites.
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
SOURCES = [ROOT / "tools" / "p06" / name for name in ("ivt_ossos.d", "ivt_ik_godot.d", "p06_ossos.d")]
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
    lib = SOURCES[:2]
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("build", "ik", "resumo"))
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
    if args.command == "resumo":
        result = summary(json.loads(args.report.read_text(encoding="utf-8")))
        text = json.dumps(result, ensure_ascii=False, indent=1)
        if args.output:
            args.output.write_text(text + "\n", encoding="utf-8")
        print(text)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
