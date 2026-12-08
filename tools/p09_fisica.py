#!/usr/bin/env python3
"""P09: física (SimplePhysics do Inochi2D) contra Box2D, PBD e um protótipo nativo. Stdlib only.

`prototipo` compila tools/p09 com o ldc2 do PATH, roda os unittests e mede os motores em D:
            original (a física do SDK, bit a bit), fixo (o mesmo modelo em passos fixos), xpbd
            (corrente nativa) e corrigida (a mola do SDK com o amortecimento pretendido). Mede a
            dependência do FPS (15 a 240 FPS, FPS variável e engasgos, contra o mesmo motor a
            1440 FPS) em 5 movimentos da âncora, a estabilidade numa varredura de parâmetros, a
            energia sem amortecimento e o custo.
`motores`   baixa Box2D e PositionBasedDynamics (com o Eigen) em commits fixados
            (docs/p09/candidatos.json), confere os SHA-256, compila um teste com o compilador C/C++
            do sistema e roda os mesmos roteiros.
`original`  roda o build de automação do editor: o SimplePhysics do SDK num boneco de teste, nos
            mesmos roteiros, comparado bit a bit com a réplica (`--cli`); com `--inx`, também com as
            configurações dos nós de física dos modelos reais, que também passam pela medida de FPS.
`resumo`    resume um relatório de `original`.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import platform
import random
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

D_DIR = ROOT / "tools" / "p09"
CATALOG = ROOT / "docs" / "p09" / "candidatos.json"
REF_FPS = 1440
FPS = (15, 24, 30, 60, 120, 144, 240, "variavel", "engasgo")
SCENARIOS = ("balanco", "degrau", "tremor", "pulo", "parado")
DURATION = 6.0
# configurações de teste (as mesmas chaves do nó SimplePhysics, em português)
CONFIGS = {
    "pendulo": {"mola": False, "comprimento": 100, "amort_angulo": 0.5},
    "mola": {"mola": True, "comprimento": 100, "frequencia": 2, "amort_angulo": 0.5, "amort_comprimento": 0.5},
}
D_ENGINES = ("original", "fixo", "xpbd", "corrigida")


def f32(x: float) -> float:
    return struct.unpack("<f", struct.pack("<f", x))[0]


def executable(path: Path) -> Path:
    return path.with_suffix(".exe") if platform.system() == "Windows" and not path.suffix else path


def anchor(scenario: str, t: float) -> tuple[float, float]:
    if scenario == "balanco":       # cabeça balançando
        return 60 * math.sin(2 * math.pi * 0.5 * t), 0.0
    if scenario == "degrau":        # teletransporte da âncora
        return (80.0 if t >= 0.5 else 0.0), 0.0
    if scenario == "tremor":        # tremido rápido do rastreamento
        return (8 * math.sin(2 * math.pi * 6 * t) + 3 * math.sin(2 * math.pi * 11 * t), 4 * math.sin(2 * math.pi * 7 * t))
    if scenario == "pulo":          # pulos
        return 0.0, -40 * abs(math.sin(2 * math.pi * 1 * t))
    return 0.0, 0.0


def frame_times(fps, duration: float = DURATION, seed: int = 909) -> list[float]:
    """Tempos dos quadros: FPS fixo, variável (60 ± 40%) ou 60 FPS com dois engasgos."""
    if isinstance(fps, int):
        return [i / fps for i in range(int(round(duration * fps)) + 1)]
    rng = random.Random(seed)
    times, t = [0.0], 0.0
    while t < duration:
        if fps == "variavel":
            dt = (1 / 60) * rng.uniform(0.6, 1.4)
        else:
            dt = 1 / 60
            if abs(t - 2.0) < 1 / 120:
                dt = 0.3
            elif abs(t - 4.0) < 1 / 120:
                dt = 1.2
        t = t + dt
        times.append(t)
    return times


def frames(scenario: str, fps) -> list[tuple[float, float, float]]:
    return [(t, f32(anchor(scenario, t)[0]), f32(anchor(scenario, t)[1])) for t in frame_times(fps)]


def write_frames(path: Path, fr) -> None:
    path.write_text("".join(f"{t!r} {x!r} {y!r}\n" for t, x, y in fr), encoding="utf-8")


def read_trace(path: Path) -> tuple[list[tuple[float, float]], dict]:
    out, meta = [], {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            meta = dict(p.split("=", 1) for p in line[1:].split() if "=" in p)
            continue
        a, b = line.split()
        out.append((float(a), float(b)))
    return out, meta


def angles(trace, fr, length: float):
    """Ângulo do bob em relação à vertical (graus) e comprimento relativo, por quadro."""
    out = []
    for (bx, by), (_, ax, ay) in zip(trace, fr):
        dx, dy = bx - ax, by - ay
        out.append((math.degrees(math.atan2(dx, dy)) if math.isfinite(dx + dy) else float("nan"),
                    math.hypot(dx, dy) / length if math.isfinite(dx + dy) else float("nan")))
    return out


def interp(ts: list[float], vs: list[float], t: float) -> float:
    import bisect
    i = bisect.bisect_right(ts, t)
    if i <= 0:
        return vs[0]
    if i >= len(ts):
        return vs[-1]
    t0, t1 = ts[i - 1], ts[i]
    return vs[i - 1] + (vs[i] - vs[i - 1]) * ((t - t0) / (t1 - t0) if t1 > t0 else 0)


def compare(run, ref) -> dict:
    """run e ref: (tempos, ângulos, comprimentos). Diferença do run contra a referência
    interpolada nos tempos do run."""
    ts, a, r = run
    tr, ar, rr = ref
    da, dr = [], []
    for t, x, y in zip(ts, a, r):
        if not (math.isfinite(x) and math.isfinite(y)):
            return {"max_graus": None, "rms_graus": None, "max_comprimento": None, "nao_finito": True}
        da.append(abs((x - interp(tr, ar, t) + 180) % 360 - 180))  # ângulo com a volta
        dr.append(abs(y - interp(tr, rr, t)))
    return {"max_graus": max(da), "rms_graus": math.sqrt(sum(d * d for d in da) / len(da)),
            "max_comprimento": max(dr), "nao_finito": False}


def run_engine(cmd: list[str], engine: str, cfg: dict, fr, work: Path) -> tuple[list, dict]:
    cfg_path, fr_path, out = work / "cfg.json", work / "quadros.txt", work / "saida.txt"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    write_frames(fr_path, fr)
    run = subprocess.run([*cmd, engine, str(cfg_path), str(fr_path), str(out)], capture_output=True, text=True,
                         timeout=600)
    if run.returncode != 0:
        raise RuntimeError(f"{engine}: {run.stderr[-500:]}")
    return read_trace(out)


FINE = {"original": "fino", "fixo": "fino", "corrigida": None, "xpbd": "xpbd_fino"}


def fps_matrix(cmd: list[str], engines, configs: dict, work: Path, scenarios=SCENARIOS, fps_list=FPS,
               same_input: bool = False) -> dict:
    """Para cada motor, configuração e movimento: cada FPS contra o mesmo motor a 1440 FPS (e, com
    `same_input`, contra o mesmo modelo em passos muito pequenos com a mesma entrada); e a
    referência de cada motor contra a do original."""
    out = {}
    refs = {}
    for engine in engines:
        for cname, cfg in configs.items():
            length = cfg.get("comprimento", 100)
            for sc in scenarios:
                fr_ref = frames(sc, REF_FPS)
                tr, meta = run_engine(cmd, engine, cfg, fr_ref, work)
                ang = angles(tr, fr_ref, length)
                ref = ([f[0] for f in fr_ref], [a for a, _ in ang], [r for _, r in ang])
                refs[(engine, cname, sc)] = ref
                row = {"reversoes_ref": int(meta.get("reversoes", 0))}
                fine = FINE.get(engine) if same_input else None
                for fps in fps_list:
                    fr = frames(sc, fps)
                    t, m = run_engine(cmd, engine, cfg, fr, work)
                    ang = angles(t, fr, length)
                    run = ([f[0] for f in fr], [a for a, _ in ang], [r for _, r in ang])
                    res = compare(run, ref)
                    res["reversoes"] = int(m.get("reversoes", 0))
                    if fine:
                        # mesma entrada (âncora só nos quadros), integrada em passos muito pequenos
                        tf, _ = run_engine(cmd, fine, cfg, fr, work)
                        angf = angles(tf, fr, length)
                        same = compare(run, ([f[0] for f in fr], [a for a, _ in angf], [r for _, r in angf]))
                        res["max_graus_mesma_entrada"] = same["max_graus"]
                    row[str(fps)] = res
                out.setdefault(engine, {}).setdefault(cname, {})[sc] = row
    # comportamento: cada motor (1440 FPS) contra o original (1440 FPS)
    behaviour = {}
    for (engine, cname, sc), ref in refs.items():
        base = refs.get(("original", cname, sc))
        if base and engine != "original":
            behaviour.setdefault(engine, {}).setdefault(cname, {})[sc] = compare(ref, base)
    return {"fps": out, "contra_original": behaviour}


def worst(matrix: dict, engine: str, fps_keys=None, key: str = "max_graus", scenarios=None) -> dict:
    """Maior diferença (graus) por FPS, em todas as configurações e movimentos."""
    res = {}
    for cname, rows in matrix["fps"].get(engine, {}).items():
        for sc, row in rows.items():
            if scenarios and sc not in scenarios:
                continue
            for fps, v in row.items():
                if not isinstance(v, dict) or (fps_keys and fps not in fps_keys) or key not in v:
                    continue
                cur = res.setdefault(fps, 0.0)
                res[fps] = float("inf") if v[key] is None else max(cur, v[key])
    return res


# --------------------------------------------------------------------------------------------
# prototipo

def build_cli(exe: Path) -> dict:
    compiler = shutil.which("ldc2")
    if not compiler:
        raise SystemExit("ldc2 não encontrado no PATH")
    exe = executable(exe)
    exe.parent.mkdir(parents=True, exist_ok=True)
    tests = exe.with_name(exe.stem + "_unittest" + exe.suffix)
    lib = D_DIR / "ivt_fisica.d"
    unit = subprocess.run([compiler, "-unittest", "-main", f"-of={tests}", str(lib)], capture_output=True, text=True)
    unit_run = subprocess.run([str(tests)], capture_output=True, text=True) if unit.returncode == 0 else None
    main = subprocess.run([compiler, "-O", "-release", f"-I{D_DIR}", f"-of={exe}", str(D_DIR / "p09_fisica.d"), str(lib)],
                          capture_output=True, text=True)
    return {"exe": exe,
            "compilador": subprocess.run([compiler, "--version"], capture_output=True, text=True).stdout.splitlines()[0],
            "unittest_ok": bool(unit_run and unit_run.returncode == 0),
            "unittest_saida": ((unit_run.stdout + unit_run.stderr) if unit_run else unit.stderr).strip()[-2000:],
            "executavel_ok": main.returncode == 0, "executavel_erro": main.stderr.strip()[-2000:]}


def run_cli_json(exe: Path, mode: str) -> dict:
    run = subprocess.run([str(exe), mode], capture_output=True, text=True, timeout=1200)
    return json.loads(run.stdout) if run.returncode == 0 else {"exit_code": run.returncode, "erro": run.stderr[-2000:]}


def run_prototype(exe: Path) -> dict:
    built = build_cli(exe)
    report = {"schema_version": 1, "stage": "P09", "sistema": platform.platform(),
              **{k: v for k, v in built.items() if k != "exe"}}
    if built["executavel_ok"]:
        with tempfile.TemporaryDirectory(prefix="ivt-p09-") as temp:
            report["fps"] = fps_matrix([str(built["exe"]), "trilha"], D_ENGINES, CONFIGS, Path(temp), same_input=True)
        for mode in ("estabilidade", "energia", "custo"):
            report[mode] = run_cli_json(built["exe"], mode)
        est = report["estabilidade"]
        if "casos" in est:
            # só o que não deu "ok", agrupado: {motor: {"mola 20 Hz": [[amort, fps, desfecho], ...]}}
            falhas = {}
            for c in est.pop("casos"):
                for engine in ("original", "fixo", "xpbd"):
                    if c[engine] != "ok":
                        key = f"mola {c['frequencia']:g} Hz" if c["mola"] else f"pendulo {c['comprimento']:g} px"
                        falhas.setdefault(engine, {}).setdefault(key, []).append([c["amort"], c["fps"], c[engine]])
            est["falhas"] = falhas
    return report


def prototype_checks(report: dict) -> dict:
    checks = {"unittest": report.get("unittest_ok"), "executavel": report.get("executavel_ok")}
    if "fps" in report:
        # no balanço (movimento suave), o passo fixo fica perto da referência em qualquer FPS
        keys = [str(f) for f in (15, 24, 30, 60, 120, 144, 240, "variavel")]
        for engine in ("fixo", "xpbd"):
            w = worst(report["fps"], engine, keys, scenarios=("balanco",))
            checks[f"{engine}_independe_do_fps"] = bool(w) and all(v < 0.2 for v in w.values())
        orig = worst(report["fps"], "original", ["60"], scenarios=("balanco",))
        checks["original_depende_do_fps"] = orig.get("60", 0) > 0.5
    est = report.get("estabilidade", {})
    checks["xpbd_estavel_na_varredura"] = bool(est.get("contagem")) and est["contagem"].get("xpbd", {}).get("ok") == sum(
        est["contagem"]["xpbd"].values())
    energy = report.get("energia", {}).get("casos", [])
    checks["energia_corrigida_conservada"] = bool(energy) and all(
        abs(c["relativa_20s"] - 1) < 1e-3 for c in energy if c["tipo"] == "mola_corrigida")
    return checks


# --------------------------------------------------------------------------------------------
# original (editor)

def sdk_cases(real_configs: dict | None = None) -> list[dict]:
    configs = {**CONFIGS,
               "mola_rigida": {"mola": True, "comprimento": 60, "frequencia": 5, "amort_angulo": 0.2, "amort_comprimento": 0.3},
               "pendulo_curto": {"mola": False, "comprimento": 30, "amort_angulo": 0.1},
               "mola_sem_amortecimento": {"mola": True, "comprimento": 100, "frequencia": 2, "amort_angulo": 0,
                                          "amort_comprimento": 0}}
    cases = []
    for cname, cfg in configs.items():
        for sc in ("balanco", "degrau", "tremor"):
            for fps in (15, 60, 144, "variavel", "engasgo"):
                cases.append({"nome": f"{cname}/{sc}/{fps}", "config": cfg, "quadros": [list(f) for f in frames(sc, fps)]})
    for name, cfg in (real_configs or {}).items():
        for fps in (60, "engasgo"):
            cases.append({"nome": f"real:{name}/balanco/{fps}", "config": cfg,
                          "quadros": [list(f) for f in frames("balanco", fps)]})
    return cases


def compare_sdk(cases: list[dict], sdk: dict, replica: dict) -> dict:
    total = equal_bob = equal_param = 0
    examples, per_case = [], []
    for case, a, b in zip(cases, sdk["casos"], replica["casos"]):
        n = len(a["bits"]) // 4
        eb = sum(1 for i in range(n) if a["bits"][4 * i:4 * i + 2] == b["bits"][4 * i:4 * i + 2])
        ep = sum(1 for i in range(n) if a["bits"][4 * i + 2:4 * i + 4] == b["bits"][4 * i + 2:4 * i + 4])
        total += n
        equal_bob += eb
        equal_param += ep
        if eb != n and len(examples) < 8:
            i = next(i for i in range(n) if a["bits"][4 * i:4 * i + 2] != b["bits"][4 * i:4 * i + 2])
            fl = lambda u: struct.unpack("<f", struct.pack("<I", u))[0]
            examples.append({"caso": case["nome"], "quadro": i, "sdk": [fl(u) for u in a["bits"][4 * i:4 * i + 2]],
                             "replica": [fl(u) for u in b["bits"][4 * i:4 * i + 2]]})
        per_case.append({"caso": case["nome"], "quadros": n, "bob_iguais": eb, "parametro_iguais": ep,
                         "reversoes_replica": b.get("reversoes", 0)})
    return {"quadros": total, "bob_iguais": equal_bob, "parametro_iguais": equal_param,
            "exemplos_diferentes": examples, "casos": per_case}


def real_physics(paths: list[Path]) -> dict:
    """Nós SimplePhysics dos modelos (.inx), com a física do boneco."""
    out = {}
    for path in paths:
        data = path.read_bytes()
        n = struct.unpack(">I", data[8:12])[0]
        puppet = json.loads(data[12:12 + n])
        phys = puppet.get("physics") or {}

        def walk(node, trail):
            if node.get("type") == "SimplePhysics":
                name = f"{path.stem}:{node.get('name', '?')}#{node.get('uuid')}"
                out[name] = {"mola": node.get("model_type") == "spring_pendulum",
                             "gravidade": node.get("gravity", 1.0), "comprimento": node.get("length", 100.0),
                             "frequencia": node.get("frequency", 1.0), "amort_angulo": node.get("angle_damping", 0.5),
                             "amort_comprimento": node.get("length_damping", 0.5),
                             "gravidade_boneco": phys.get("gravity", 9.8), "pixels_por_metro": phys.get("pixelsPerMeter", 1000),
                             "map_mode": node.get("map_mode"), "local_only": node.get("local_only", False)}
            for child in node.get("children") or []:
                walk(child, trail + [node.get("name", "")])

        walk(puppet.get("nodes") or {}, [])
    return out


def run_original(out_dir: Path, exe: str, mesa: bool, xvfb: bool, timeout: float, cli: Path, inx: list[Path]) -> dict:
    import a06_roundtrip as roundtrip
    windows = platform.system() == "Windows"
    reals = real_physics(inx) if inx else {}
    cases = sdk_cases(reals)
    with tempfile.TemporaryDirectory(prefix="ivt-p09-") as temp:
        work = Path(temp)
        if windows:
            import a06_open_models
            a06_open_models.prepare_app(out_dir, work, mesa, exe=exe)
        else:
            shutil.copytree(out_dir, work / "app")
        entrada, saida = work / "fisica-entrada.json", work / "fisica-saida.json"
        entrada.write_text(json.dumps({"casos": cases}), encoding="utf-8")
        steps = [{"acao": "fisica_original", "entrada": str(entrada), "saida": str(saida)}, {"acao": "estado"}]
        run = roundtrip.run_script(work / "app", exe, work / "processo", steps, timeout, xvfb)
        sdk = json.loads(saida.read_text(encoding="utf-8")) if saida.is_file() else None
        replica = None
        if sdk:
            out = work / "replica.json"
            r = subprocess.run([str(executable(cli)), "legado", str(entrada), str(out)], capture_output=True, text=True,
                               timeout=900)
            replica = json.loads(out.read_text(encoding="utf-8")) if r.returncode == 0 and out.is_file() else \
                {"exit_code": r.returncode, "erro": r.stderr[-2000:]}
        real_fps = {}
        if reals:
            # modelos reais: original e passo fixo em cada FPS, no balanço e no tremor
            configs = {k: {kk: vv for kk, vv in v.items() if kk not in ("map_mode", "local_only")} for k, v in reals.items()}
            real_fps = fps_matrix([str(executable(cli)), "trilha"], ("original", "fixo"), configs, work,
                                  scenarios=("balanco", "tremor"), fps_list=(15, 30, 60, 144, "variavel", "engasgo"))
    report = {"schema_version": 1, "stage": "P09", "sistema": platform.platform(),
              "processo": {k: run.get(k) for k in ("exit_code", "timeout", "concluido", "crashdumps", "relatorios_de_erro")},
              "passos": run["passos"], "casos": len(cases), "modelos_reais": reals}
    if sdk:
        report["sdk_quadros"] = sdk.get("quadros")
        report["sdk_us_por_quadro"] = sdk.get("us_por_quadro")
    if sdk and replica and "casos" in replica:
        report["replica"] = compare_sdk(cases, sdk, replica)
    elif replica:
        report["replica"] = replica
    if real_fps:
        report["reais_fps"] = real_fps
    return report


def summary(report: dict) -> dict:
    rep = report.get("replica", {})
    out = {"processo": report["processo"], "falhas": [s.get("acao") for s in report["passos"] if not s.get("ok")],
           "casos": report.get("casos"), "sdk_us_por_quadro": report.get("sdk_us_por_quadro"),
           "replica": {k: rep.get(k) for k in ("quadros", "bob_iguais", "parametro_iguais", "exemplos_diferentes")},
           "modelos_reais": report.get("modelos_reais")}
    if "reais_fps" in report:
        out["reais_pior_graus"] = {e: worst(report["reais_fps"], e) for e in ("original", "fixo")}
        por_no = {}
        for e in ("original", "fixo"):
            for node, rows in report["reais_fps"]["fps"].get(e, {}).items():
                for fps in ("15", "60", "144", "engasgo"):
                    vals = [row[fps]["max_graus"] for row in rows.values() if fps in row]
                    por_no.setdefault(node, {})[f"{e}_{fps}"] = None if any(v is None for v in vals) else max(vals)
        out["reais_por_no"] = por_no
        out["reais_reversoes"] = sum(v.get("reversoes", 0) for e in report["reais_fps"]["fps"].values()
                                     for c in e.values() for sc in c.values() for v in sc.values() if isinstance(v, dict))
    return out


def original_ok(summ: dict) -> bool:
    rep = summ["replica"]
    return bool(summ["processo"]["concluido"] and not summ["falhas"] and rep.get("quadros")
                and rep.get("bob_iguais") == rep.get("quadros"))


# --------------------------------------------------------------------------------------------
# motores (Box2D e PBD)

def git_fetch(repo: str, commit: str, paths: list[str], dest: Path) -> None:
    def git(*args):
        subprocess.run(["git", *args], cwd=dest, check=True, capture_output=True, text=True, timeout=900)
    dest.mkdir(parents=True)
    git("init", "-q")
    git("remote", "add", "origin", repo)
    git("config", "core.sparseCheckout", "true")
    (dest / ".git" / "info" / "sparse-checkout").write_text("\n".join(paths) + "\n", encoding="utf-8")
    git("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", commit)
    git("checkout", "-q", "FETCH_HEAD")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def behaviour(cmd_a: list[str], engine_a: str, cmd_b: list[str], engine_b: str, work: Path) -> dict:
    """Motor A contra motor B, os dois a 1440 FPS, em cada configuração e movimento."""
    out = {}
    for cname, cfg in CONFIGS.items():
        for sc in SCENARIOS:
            fr = frames(sc, REF_FPS)
            ta, _ = run_engine(cmd_a, engine_a, cfg, fr, work)
            tb, _ = run_engine(cmd_b, engine_b, cfg, fr, work)
            aa, ab = angles(ta, fr, cfg["comprimento"]), angles(tb, fr, cfg["comprimento"])
            ts = [f[0] for f in fr]
            out.setdefault(cname, {})[sc] = compare((ts, [a for a, _ in aa], [r for _, r in aa]),
                                                    (ts, [a for a, _ in ab], [r for _, r in ab]))
    return out


def run_engines(work: Path, cli: Path | None = None) -> dict:
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    report = {"schema_version": 1, "stage": "P09", "sistema": platform.platform(), "candidatos": {}}
    cc, cxx = shutil.which("gcc") or shutil.which("clang") or shutil.which("cc"), shutil.which("g++") or shutil.which("clang++")
    report["compiladores"] = [subprocess.run([c, "--version"], capture_output=True, text=True).stdout.splitlines()[0]
                              for c in (cc, cxx) if c]
    srcs = {}
    for name, entry in catalog["candidatos"].items():
        dest = work / name
        git_fetch(entry["repositorio"], entry["commit"], entry["sparse"], dest)
        hashes = {f: sha256(dest / f) == h for f, h in entry["arquivos"].items()}
        srcs[name] = dest
        report["candidatos"][name] = {"repositorio": entry["repositorio"], "commit": entry["commit"],
                                      "sha256_ok": all(hashes.values()), "arquivos": hashes,
                                      "linhas_fonte": sum(len(p.read_text(errors="replace").splitlines())
                                                          for p in dest.rglob("*") if p.is_file() and ".git" not in p.parts
                                                          and (p.suffix in (".c", ".cpp", ".h", ".hpp")
                                                               or ("Eigen" in p.parts and not p.suffix)))}
    harness = D_DIR / "p09_motores.cpp"
    builds = {}
    if "box2d" in srcs and cc and cxx:
        b2 = srcs["box2d"]
        objs = []
        errors = []
        for c in sorted((b2 / "src").glob("*.c")):
            o = work / "b2obj" / (c.stem + ".o")
            o.parent.mkdir(exist_ok=True)
            r = subprocess.run([cc, "-O2", "-std=c17", "-DNDEBUG", f"-I{b2 / 'include'}", f"-I{b2 / 'src'}", "-c", str(c),
                                "-o", str(o)], capture_output=True, text=True, timeout=600)
            if r.returncode:
                errors.append(r.stderr[-300:])
            objs.append(str(o))
        exe = executable(work / "h-box2d")
        r = subprocess.run([cxx, "-O2", "-std=c++17", "-DIVT_BOX2D", f"-I{b2 / 'include'}", str(harness), *objs, "-o", str(exe),
                            *([] if platform.system() == "Windows" else ["-lm", "-lpthread"])],
                           capture_output=True, text=True, timeout=600)
        builds["box2d"] = exe if r.returncode == 0 and not errors else None
        report["candidatos"]["box2d"]["compilou"] = builds["box2d"] is not None
        if builds["box2d"] is None:
            report["candidatos"]["box2d"]["erros"] = (errors + [r.stderr[-600:]])[:4]
    if "pbd" in srcs and cxx:
        pbd = srcs["pbd"]
        eigen = pbd / "extern" / "eigen"
        exe = executable(work / "h-pbd")
        cpps = [pbd / "PositionBasedDynamics" / f for f in ("PositionBasedDynamics.cpp", "XPBD.cpp", "MathFunctions.cpp",
                                                             "TimeIntegration.cpp")]
        r = subprocess.run([cxx, "-O2", "-std=c++17", "-DIVT_PBD", f"-I{pbd}", f"-I{eigen}", str(harness),
                            *map(str, cpps), "-o", str(exe)], capture_output=True, text=True, timeout=900)
        builds["pbd"] = exe if r.returncode == 0 else None
        report["candidatos"]["pbd"]["compilou"] = builds["pbd"] is not None
        if builds["pbd"] is None:
            report["candidatos"]["pbd"]["erros"] = [l for l in r.stderr.splitlines() if "error" in l][:6]
    engines = {"box2d": ("box2d_variavel", "box2d_fixo"), "pbd": ("pbd",)}
    for name, exe in builds.items():
        if exe is None:
            continue
        mtx = fps_matrix([str(exe)], engines[name], CONFIGS, work)
        report["candidatos"][name]["fps"] = mtx["fps"]
        report["candidatos"][name]["pior_graus"] = {e: worst(mtx, e) for e in engines[name]}
        cost = subprocess.run([str(exe), "custo"], capture_output=True, text=True, timeout=600)
        report["candidatos"][name]["custo"] = json.loads(cost.stdout) if cost.returncode == 0 else {"erro": cost.stderr[-500:]}
        if cli:
            # comportamento (1440 FPS) contra a física do SDK (réplica em D)
            report["candidatos"][name]["contra_original"] = {
                e: behaviour([str(exe)], e, [str(executable(cli)), "trilha"], "original", work) for e in engines[name]}
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("prototipo", "motores", "original", "resumo"))
    parser.add_argument("--exe", type=Path, help="prototipo: onde compilar o executável de medida")
    parser.add_argument("--cli", type=Path, help="original e motores: executável de medida já compilado (réplica)")
    parser.add_argument("--inx", type=Path, action="append", default=[], help="original: modelos reais")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "out")
    parser.add_argument("--app-exe", default=None)
    parser.add_argument("--mesa", action="store_true")
    parser.add_argument("--xvfb", action="store_true")
    parser.add_argument("--timeout", type=float, default=1800)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)

    def save(report):
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    if args.command == "prototipo":
        report = run_prototype(args.exe)
        save(report)
        checks = prototype_checks(report)
        print("::notice title=p09_prototipo::" + json.dumps(checks, ensure_ascii=False))
        return 0 if all(checks.values()) else 1
    if args.command == "motores":
        with tempfile.TemporaryDirectory(prefix="ivt-p09m-") as temp:
            report = run_engines(Path(temp), args.cli)
        save(report)
        checks = {k: v.get("sha256_ok") and v.get("compilou", True) for k, v in report["candidatos"].items()}
        print("::notice title=p09_motores::" + json.dumps(checks, ensure_ascii=False))
        return 0 if all(checks.values()) else 1
    if args.command == "original":
        exe = args.app_exe or ("inochi-creator-automacao.exe" if platform.system() == "Windows" else "inochi-creator-automacao")
        report = run_original(args.out_dir, exe, args.mesa, args.xvfb, args.timeout, args.cli, args.inx)
        save(report)
        summ = summary(report)
        print("::notice title=p09_original::" + json.dumps({"falhas": summ["falhas"], "replica": {
            k: summ["replica"].get(k) for k in ("quadros", "bob_iguais", "parametro_iguais")}}, ensure_ascii=False))
        return 0 if original_ok(summ) else 1
    if args.command == "resumo":
        result = summary(json.loads(args.report.read_text(encoding="utf-8")))
        text = json.dumps(result, ensure_ascii=False, indent=1)
        if args.output:
            args.output.write_text(text + "\n", encoding="utf-8")
        print(text)
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
