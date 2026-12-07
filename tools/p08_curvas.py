#!/usr/bin/env python3
"""P08: curvas de animação (interpolação, alças e editor gráfico). Stdlib only.

`prototipo` compila o protótipo em D (tools/p08) com o ldc2 do PATH, roda os unittests e o
            executável de medida: comportamento do original, conversão nos dois sentidos, Bézier no
            tempo, alças automáticas, custo por amostra, casos de interação e desenho.
`original`  roda o build de automação do editor:
            - `AnimationLane.get` do Inochi2D em casos sorteados (os 5 modos, tensões de 0 a 10,
              espaçamento regular e irregular, com e sem "travar no FPS"), em bits do float; com
              `--cli`, a réplica em D (tools/p08/ivt_curvas.d) roda nos mesmos casos e as duas são
              comparadas bit a bit;
            - uma animação com uma trilha por modo (e o Bezier em quatro tensões), convertida para a
              curva nova dentro do editor e conferida contra o player do SDK;
            - o painel do protótipo: roteiro de clique, Shift/Ctrl, caixa, arraste de chave e de
              alça, interpolação, apagar, zoom e desfazer, conferido pelo estado; e o tempo de cada
              quadro e os vértices do ImGui no protótipo e no painel Timeline, nas mesmas animações.
`imgui`     baixa ImGuizmo (ImCurveEdit) e ImPlot em commits fixados (docs/p08/candidatos.json) e os
            fontes do imgui do editor, confere os SHA-256, compila um teste sem janela com o
            compilador C++ do sistema e roda os roteiros de interação e desenho.
`resumo`    resume um relatório de `original`.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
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

MODES = ("Nearest", "Linear", "Stepped", "Cubic", "Bezier")
TENSIONS = (0.0, 0.25, 0.5, 1.0, 1.5, 2.0, 4.5, 5.0, 10.0)
D_DIR = ROOT / "tools" / "p08"
D_LIB = [D_DIR / "ivt_curvas.d", ROOT / "tools" / "p07" / "ivt_sequenciador.d"]
CATALOG = ROOT / "docs" / "p08" / "candidatos.json"
MEASURE_FRAMES = 10
# (nome, trilhas, chaves por trilha, passo em quadros, modo)
HEAVY = (("p08_8x600", 8, 60, 10, "Cubic"), ("p08_32x3600", 32, 3600, 10, "Cubic"),
         ("p08_32x36000", 32, 36000, 1, "Cubic"))


def f32(x: float) -> float:
    return struct.unpack("<f", struct.pack("<f", x))[0]


def quantile(values, q):
    values = sorted(values)
    if not values:
        return None
    return values[max(0, min(len(values) - 1, math.ceil(q * len(values)) - 1))]


def executable(path: Path) -> Path:
    return path.with_suffix(".exe") if platform.system() == "Windows" and not path.suffix else path


def build_cli(exe: Path) -> dict:
    compiler = shutil.which("ldc2")
    if not compiler:
        raise SystemExit("ldc2 não encontrado no PATH")
    exe = executable(exe)
    exe.parent.mkdir(parents=True, exist_ok=True)
    tests = exe.with_name(exe.stem + "_unittest" + exe.suffix)
    imports = [f"-I{ROOT / 'tools' / 'p07'}", f"-I{D_DIR}"]
    unit = subprocess.run([compiler, "-unittest", "-main", *imports, f"-of={tests}", *map(str, D_LIB)],
                          capture_output=True, text=True)
    unit_run = subprocess.run([str(tests)], capture_output=True, text=True) if unit.returncode == 0 else None
    main = subprocess.run([compiler, "-O", "-release", *imports, f"-of={exe}", str(D_DIR / "p08_curvas.d"), *map(str, D_LIB)],
                          capture_output=True, text=True)
    return {"exe": exe,
            "compilador": subprocess.run([compiler, "--version"], capture_output=True, text=True).stdout.splitlines()[0],
            "unittest_ok": bool(unit_run and unit_run.returncode == 0),
            "unittest_saida": ((unit_run.stdout + unit_run.stderr) if unit_run else unit.stderr).strip()[-2000:],
            "executavel_ok": main.returncode == 0, "executavel_erro": main.stderr.strip()[-2000:]}


def run_prototype(exe: Path) -> dict:
    built = build_cli(exe)
    report = {"schema_version": 1, "stage": "P08", "sistema": platform.platform(),
              **{k: v for k, v in built.items() if k != "exe"}}
    if built["executavel_ok"]:
        for mode in ("analise", "conversao", "modelo", "editor", "desenho"):
            run = subprocess.run([str(built["exe"]), mode], capture_output=True, text=True, timeout=900)
            report[mode] = json.loads(run.stdout) if run.returncode == 0 else {"exit_code": run.returncode,
                                                                                 "erro": run.stderr[-2000:]}
    return report


def prototype_ok(report: dict) -> tuple[bool, dict]:
    editor = report.get("editor", {})
    conv = report.get("conversao", {}).get("do_original", [])
    exact = [r for r in conv if r["tensao"][1] <= 10]
    checks = {"unittest": report.get("unittest_ok"), "executavel": report.get("executavel_ok"),
              "editor": editor.get("aprovados") == editor.get("total") and bool(editor.get("total")),
              "conversao_exata_ate_tensao_10": bool(exact) and all(r["diferentes_continuo"] == 0 and
                                                                   r["diferentes_travado"] == 0 for r in exact),
              "limitada_sem_ultrapassar": report.get("analise", {}).get("ultrapassagem", {}).get("limitada_fora") == 0}
    return all(checks.values()), checks


# --------------------------------------------------------------------------------------------
# original

def legacy_cases(seed: int = 808) -> list[dict]:
    rng = random.Random(seed)
    lanes = []
    for mode in MODES:
        lanes.append((mode, "uniforme", [[i * 10, f32(rng.uniform(-1, 1)), 0.5] for i in range(8)]))
        q, keys = rng.randint(0, 4), []
        for _ in range(10):
            keys.append([q, f32(rng.uniform(-1, 1)), f32(rng.uniform(0, 1))])
            q += rng.randint(1, 60)
        lanes.append((mode, "desigual", keys))
        for tension in TENSIONS:
            lanes.append((mode, f"tensao_{tension}", [[i * 12, f32(rng.uniform(-1, 1)), tension] for i in range(6)]))
        lanes.append((mode, "uma_chave", [[7, f32(rng.uniform(-1, 1)), 0.5]]))
    cases = []
    for mode, name, keys in lanes:
        first, last = keys[0][0], keys[-1][0]
        samples = [(first - 3) + j / 8 for j in range((last - first + 6) * 8 + 1)]
        samples += [f32(rng.uniform(first - 3, last + 3)) for _ in range(100)]
        for snap in (False, True):
            cases.append({"modo": mode, "nome": name, "snap": snap, "chaves": keys, "amostras": samples})
    return cases


def compare_bits(cases: list[dict], sdk: dict, replica: dict) -> dict:
    total = equal = 0
    by_mode: dict[str, list[int]] = {}
    examples = []
    for case, a, b in zip(cases, sdk["casos"], replica["casos"]):
        row = by_mode.setdefault(case["modo"], [0, 0])
        for x, y, f in zip(a["bits"], b["bits"], case["amostras"]):
            total += 1
            row[0] += 1
            if x == y:
                equal += 1
                row[1] += 1
            elif len(examples) < 10:
                examples.append({"modo": case["modo"], "caso": case["nome"], "snap": case["snap"], "quadro": f,
                                 "sdk": x, "replica": y})
    return {"amostras": total, "iguais": equal, "por_modo": {m: {"amostras": r[0], "iguais": r[1]} for m, r in by_mode.items()},
            "exemplos_diferentes": examples}


def editor_animation() -> dict:
    keys = [(0, 0.0), (30, 1.0), (60, -0.5), (120, 0.25), (240, 0.0)]
    uneven = [(0, 0.0), (10, 0.6), (100, 0.9), (110, -0.4), (240, 0.2)]
    lanes = [{"modo": "Nearest", "chaves": [[q, v, 0.5] for q, v in keys]},
             {"modo": "Linear", "chaves": [[q, v, 0.5] for q, v in keys]},
             {"modo": "Stepped", "chaves": [[q, v, 0.5] for q, v in keys]},
             {"modo": "Cubic", "chaves": [[q, v, 0.5] for q, v in uneven]}]
    for tension in (0.5, 0.0, 2.0, 6.0):
        lanes.append({"modo": "Bezier", "chaves": [[q, v, tension] for q, v in keys]})
    return {"acao": "curvas_animacao", "nome": "ivt_p08_modos", "fps": 60, "quadros": 241, "trilhas": lanes}


def edit_animation() -> dict:
    """4 trilhas Linear com 13 chaves a cada 10 quadros (a mesma grade dos casos do protótipo)."""
    lanes = []
    for c in range(4):
        lanes.append({"modo": "Linear", "chaves": [[i * 10, ((i + c) % 3 - 1) * 0.5 + c * 0.1, 0.5] for i in range(13)]})
    return {"acao": "curvas_animacao", "nome": "ivt_p08_editar", "fps": 60, "quadros": 121, "trilhas": lanes}


def press(**kw) -> list[dict]:
    return [{**kw, "botao": True}, {**kw, "botao": False}]


def edit_steps() -> list[dict]:
    """Roteiro de interação no painel; cada `curvas_estado` fecha um trecho conferido depois.

    As trilhas abertas são Linear (convertidas do original); antes do estado inicial, todas as
    chaves passam a Bézier com alças limitadas (dois passos de desfazer)."""
    est = {"acao": "curvas_estado"}
    ent = lambda evs: {"acao": "curvas_entrada", "eventos": evs}
    box = lambda q0, q1, **m: [{"q": q0, "yf": 0.01, "botao": True, **m}, {"q": (q0 + q1) / 2, "yf": 0.5, "botao": True, **m},
                               {"q": q1, "yf": 0.99, "botao": True, **m}, {"q": q1, "yf": 0.99, "botao": False, **m}]
    steps = [ent(box(-2, 125) + [{"interp": "bezier"}, {"modo": "limitado"}] + press(q=5, yf=0.5)), est]  # 0
    steps += [ent(box(25, 75)), est]                                                                     # 1: 20
    steps += [ent(box(95, 105, shift=True)), est]                                                        # 2: 24
    steps += [ent(press(q=5, yf=0.5)), est]                                                              # 3: vazio
    steps += [ent(press(chave=[0, 4])), est]                                                             # 4: uma
    # arrastar a chave (0, 4) 3,4 quadros para a direita e 30 px para cima (segurando): quadro 43
    steps += [ent([{"chave": [0, 4], "botao": True}, {"ancora": True, "dq": 1.5, "dy": -10, "botao": True},
                   {"ancora": True, "dq": 3.4, "dy": -30, "botao": True}]), est]                          # 5
    # segue até passar da chave do quadro 50 e solta: para no 49
    steps += [ent([{"ancora": True, "dq": 12, "dy": -30, "botao": True},
                   {"ancora": True, "dq": 12, "dy": -30, "botao": False}]), est]                          # 6
    # alça de saída da chave (1, 6): 50 px para cima, a entrada segue alinhada
    steps += [ent(press(chave=[1, 6])), est]                                                             # 7
    steps += [ent([{"alca": [1, 6, "saida"], "botao": True}, {"ancora": True, "dy": -25, "botao": True},
                   {"ancora": True, "dy": -50, "botao": True}, {"ancora": True, "dy": -50, "botao": False}]), est]  # 8
    # interpolação constante na selecionada e desfazer
    steps += [ent([{"interp": "constante"}]), est]                                                       # 9
    steps += [ent([{"desfazer": True}]), est]                                                            # 10
    # caixa 25..55, apagar, desfazer, refazer
    steps += [ent(box(25, 55)), est]                                                                     # 11
    steps += [ent([{"apagar": True}]), est]                                                              # 12
    steps += [ent([{"desfazer": True}]), est]                                                            # 13
    steps += [ent([{"refazer": True}]), est]                                                             # 14
    # zoom no valor (roda) e no tempo (Ctrl+roda) em x = 600, y = 100
    steps += [ent([{"x": 600, "y": 100, "roda": 3}]), est]                                               # 15
    steps += [ent([{"x": 600, "y": 100, "roda": 2, "ctrl": True}]), est]                                 # 16
    # desfazer os 3 passos depois do estado inicial (arraste, alça, apagar)
    steps += [ent([{"desfazer": True}] * 3), est]                                                        # 17
    return steps


def edit_checks(states: list[dict]) -> dict:
    if len(states) < 18:
        return {"estados": False}

    def keys(st, c):
        return st["curvas"][c]["chaves"]

    def sel(st):
        return st["selecionadas"]

    s = states
    checks = {}
    checks["caixa_20"] = sel(s[1]) == 20
    checks["caixa_shift_24"] = sel(s[2]) == 24
    checks["vazio_limpa"] = sel(s[3]) == 0
    checks["clique_seleciona_1"] = sel(s[4]) == 1 and keys(s[4], 0)[4]["sel"]
    k5 = keys(s[5], 0)[4]
    checks["arrasta_preso_ao_quadro"] = abs(k5["q"] - 43) < 1e-9 and k5["v"] > keys(s[0], 0)[4]["v"] + 0.01
    checks["colisao_para_no_49"] = abs(keys(s[6], 0)[4]["q"] - 49) < 1e-9 and [k["q"] for k in keys(s[6], 0)] == \
        sorted(k["q"] for k in keys(s[6], 0))
    k8 = keys(s[8], 1)[6]
    e, sd = k8["entrada"], k8["saida"]
    checks["alca_alinhada"] = k8["modo"] == "alinhado" and sd[1] != keys(s[7], 1)[6]["saida"][1] and \
        abs(e[1] / e[0] - sd[1] / sd[0]) < 1e-9 * max(1, abs(sd[1] / sd[0]))
    checks["bezier_limitado_no_inicio"] = all(k["interp"] == "bezier" and k["modo"] == "limitado"
                                              for c in s[0]["curvas"] for k in c["chaves"]) and sel(s[0]) == 0
    checks["interp_e_desfazer"] = keys(s[9], 1)[6]["interp"] == "constante" and keys(s[10], 1)[6]["interp"] == "bezier"
    total = lambda st: sum(c["total"] for c in st["curvas"])
    checks["apagar_desfazer_refazer"] = sel(s[11]) == 12 and total(s[12]) == total(s[11]) - 12 and \
        total(s[13]) == total(s[11]) and total(s[14]) == total(s[12])
    v15, v14, v16 = s[15]["vista"], s[14]["vista"], s[16]["vista"]
    checks["zoom_valor_e_tempo"] = abs(v15["vpp"] / v14["vpp"] - 1.25 ** -3) < 1e-9 and v15["tpp"] == v14["tpp"] and \
        abs(v16["tpp"] / v15["tpp"] - 1.25 ** -2) < 1e-9
    strip = lambda st: [[(k["q"], k["v"], k["interp"], k["modo"]) for k in c["chaves"]] for c in st["curvas"]]
    checks["desfazer_tudo_volta_ao_inicio"] = strip(s[17]) == strip(s[0]) and s[17]["desfazer"] == s[0]["desfazer"]
    return checks


def script(work: Path, cases: list[dict]) -> tuple[list[dict], Path, Path]:
    entrada, saida = work / "curvas-entrada.json", work / "curvas-saida.json"
    entrada.write_text(json.dumps({"casos": cases}), encoding="utf-8")
    steps = [{"acao": "curvas_original", "entrada": str(entrada), "saida": str(saida)},
             editor_animation(), {"acao": "curvas", "abrir": True, "original": False}, {"acao": "esperar", "quadros": 5},
             {"acao": "curvas_estado"},
             edit_animation(), {"acao": "curvas", "abrir": True, "original": False}, {"acao": "esperar", "quadros": 5}]
    steps += edit_steps()
    for name, tracks, keys, step, mode in HEAVY:
        gen = {"acao": "curvas_animacao", "nome": name, "fps": 60, "quadros": keys * step,
               "gerar": {"trilhas": tracks, "chaves": keys, "passo": step, "modo": mode}}
        steps += [gen, {"acao": "curvas", "abrir": False, "original": True}, {"acao": "esperar", "quadros": 10},
                  {"acao": "medir", "quadros": MEASURE_FRAMES},
                  {"acao": "curvas", "abrir": True, "original": False, "conferir": keys <= 600},
                  {"acao": "esperar", "quadros": 10},
                  {"acao": "medir", "quadros": MEASURE_FRAMES, "janela": "Curvas IVT###CurvasIVT"},
                  {"acao": "curvas_estado"},
                  {"acao": "curvas", "abrir": False, "original": False}, {"acao": "esperar", "quadros": 10},
                  {"acao": "medir", "quadros": MEASURE_FRAMES}]
    steps += [{"acao": "curvas", "abrir": False, "original": True}, {"acao": "estado"}]
    return steps, entrada, saida


def run_original(out_dir: Path, exe: str, mesa: bool, xvfb: bool, timeout: float, cli: Path | None) -> dict:
    import a06_roundtrip as roundtrip
    windows = platform.system() == "Windows"
    cases = legacy_cases()
    with tempfile.TemporaryDirectory(prefix="ivt-p08-") as temp:
        work = Path(temp)
        if windows:
            import a06_open_models
            a06_open_models.prepare_app(out_dir, work, mesa, exe=exe)
        else:
            shutil.copytree(out_dir, work / "app")
        steps, entrada, saida = script(work, cases)
        run = roundtrip.run_script(work / "app", exe, work / "processo", steps, timeout, xvfb)
        sdk = json.loads(saida.read_text(encoding="utf-8")) if saida.is_file() else None
        replica = None
        if cli and sdk:
            out = work / "replica.json"
            r = subprocess.run([str(executable(cli)), "legado", str(entrada), str(out)], capture_output=True, text=True,
                               timeout=600)
            replica = json.loads(out.read_text(encoding="utf-8")) if r.returncode == 0 and out.is_file() else \
                {"exit_code": r.returncode, "erro": r.stderr[-2000:]}
    report = {"schema_version": 1, "stage": "P08", "sistema": platform.platform(),
              "parametros": {"casos": len(cases), "pesadas": HEAVY, "quadros_medidos": MEASURE_FRAMES},
              "processo": {k: run.get(k) for k in ("exit_code", "timeout", "concluido", "crashdumps", "relatorios_de_erro")},
              "passos": run["passos"]}
    if sdk:
        report["sdk_amostras"] = sdk.get("amostras")
        report["sdk_tempo_ms"] = sdk.get("tempo_ms")
    if sdk and replica and "casos" in replica:
        report["replica"] = compare_bits(cases, sdk, replica)
    elif replica:
        report["replica"] = replica
    return report


def conference(steps: list[dict]) -> dict:
    opened = [s for s in steps if s.get("acao") == "curvas" and "conferencia" in s]
    if not opened:
        return {}
    first = opened[0]
    rows = first["conferencia"]
    return {"trilhas": rows, "todas_iguais": all(r["diferentes"] == 0 and r["diferentes_travado"] == 0 for r in rows),
            "ns_por_amostra_original": first.get("ns_por_amostra_original"),
            "ns_por_amostra_nova": first.get("ns_por_amostra_nova")}


def measures(steps: list[dict]) -> list[dict]:
    """Em cada animação pesada: painel Timeline, protótipo de curvas e nenhum dos dois (ordem do
    roteiro)."""
    out, anim, n = [], None, 0
    for s in steps:
        if s.get("acao") == "curvas_animacao":
            anim, n = s.get("animacao"), 0
        if s.get("acao") == "medir" and "quadros_ms" in s:
            ms, verts = s["quadros_ms"], s["vertices"]
            n += 1
            out.append({"animacao": anim, "painel": ("timeline", "curvas", "nenhum")[min(n, 3) - 1], "ms_mediana": quantile(ms, 0.5),
                        "ms_max": max(ms) if ms else None, "vertices_mediana": quantile(verts, 0.5),
                        "indices_mediana": quantile(s["indices"], 0.5)})
    return out


def summary(report: dict) -> dict:
    steps = report["passos"]
    states = [s for s in steps if s.get("acao") == "curvas_estado"]
    edit_states = states[1:19]
    return {"processo": report["processo"], "falhas": [s.get("acao") for s in steps if not s.get("ok")],
            "replica": {k: v for k, v in report.get("replica", {}).items()},
            "conferencia": conference(steps), "interacao": edit_checks(edit_states), "medidas": measures(steps),
            "pesadas": [{"primitivas": s.get("primitivas"), "recalculos": s.get("recalculos"), "repeticoes": s.get("repeticoes"),
                         "ms_prototipo_mediana": quantile(s.get("ms_prototipo", []), 0.5)} for s in states[19:]]}


def original_ok(summ: dict) -> bool:
    rep = summ.get("replica", {})
    return bool(summ["processo"]["concluido"] and not summ["falhas"] and summ["conferencia"].get("todas_iguais")
                and summ["interacao"] and all(summ["interacao"].values())
                and rep.get("amostras") and rep.get("amostras") == rep.get("iguais"))


# --------------------------------------------------------------------------------------------
# imgui: ImCurveEdit e ImPlot

IMGUI_FILES = ("imgui.cpp", "imgui_draw.cpp", "imgui_widgets.cpp", "imgui_tables.cpp", "imgui.h", "imgui_internal.h",
               "imconfig.h", "imstb_rectpack.h", "imstb_textedit.h", "imstb_truetype.h", "LICENSE.txt")


def git_fetch(repo: str, commit: str, paths: list[str], dest: Path) -> None:
    def git(*args):
        subprocess.run(["git", *args], cwd=dest, check=True, capture_output=True, text=True, timeout=600)
    dest.mkdir(parents=True)
    git("init", "-q")
    git("remote", "add", "origin", repo)
    git("config", "core.sparseCheckout", "true")
    (dest / ".git" / "info" / "sparse-checkout").write_text("\n".join(paths) + "\n", encoding="utf-8")
    git("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", commit)
    git("checkout", "-q", "FETCH_HEAD")


def sha256(path: Path) -> str:
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_imgui(work: Path) -> dict:
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    report = {"schema_version": 1, "stage": "P08", "sistema": platform.platform(), "candidatos": {}}
    imgui = work / "imgui"
    git_fetch(catalog["imgui"]["repositorio"], catalog["imgui"]["commit"], list(IMGUI_FILES), imgui)
    report["imgui_licenca_ok"] = sha256(imgui / "LICENSE.txt") == catalog["imgui"]["arquivos"]["LICENSE.txt"]
    compiler = shutil.which("g++") or shutil.which("clang++")
    report["compilador"] = subprocess.run([compiler, "--version"], capture_output=True, text=True).stdout.splitlines()[0] \
        if compiler else None
    imgui_cpp = [str(imgui / f) for f in IMGUI_FILES if f.endswith(".cpp")]
    for name, entry in catalog["candidatos"].items():
        dest = work / name
        git_fetch(entry["repositorio"], entry["commit"], list(entry["arquivos"]), dest)
        hashes = {f: sha256(dest / f) == h for f, h in entry["arquivos"].items()}
        row = {"repositorio": entry["repositorio"], "commit": entry["commit"], "sha256_ok": all(hashes.values()),
               "arquivos": hashes, "esperado": entry["esperado"]}
        if compiler:
            exe = work / f"h-{name}"
            sources = [str(dest / f) for f in entry["arquivos"] if f.endswith(".cpp")]
            includes = sorted({f"-I{(dest / f).parent}" for f in entry["arquivos"]})
            build = subprocess.run([compiler, "-O2", "-std=c++17", f"-I{imgui}", *includes,
                                    f"-DIVT_{entry['harness'].upper()}", str(ROOT / "tools" / "p08" / "p08_imgui.cpp"),
                                    *imgui_cpp, *sources, "-o", str(exe)],
                                   capture_output=True, text=True, timeout=900)
            row["compilou"] = build.returncode == 0
            if build.returncode != 0:
                row["erros"] = sorted({l.split("error:", 1)[-1].strip() for l in build.stderr.splitlines() if "error:" in l})[:6]
            else:
                run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=300)
                row["resultado"] = json.loads(run.stdout) if run.returncode == 0 else {"exit_code": run.returncode,
                                                                                         "erro": run.stderr[-1000:]}
        report["candidatos"][name] = row
    return report


def imgui_ok(report: dict) -> tuple[bool, dict]:
    checks = {"licenca_imgui": report["imgui_licenca_ok"]}
    for name, row in report["candidatos"].items():
        expected = row["esperado"] == "compila"
        good = row["sha256_ok"] and row.get("compilou") == expected
        if expected and row.get("compilou"):
            res = row.get("resultado", {})
            good = good and bool(res.get("casos")) and all(c["ok"] for c in res["casos"])
        checks[name] = good
    return all(checks.values()), checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("prototipo", "original", "imgui", "resumo"))
    parser.add_argument("--exe", type=Path, help="prototipo: onde compilar o executável de medida")
    parser.add_argument("--cli", type=Path, help="original: executável de medida já compilado (réplica)")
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
        ok, checks = prototype_ok(report)
        print("::notice title=p08_prototipo::" + json.dumps(checks, ensure_ascii=False))
        return 0 if ok else 1
    if args.command == "original":
        exe = args.app_exe or ("inochi-creator-automacao.exe" if platform.system() == "Windows" else "inochi-creator-automacao")
        report = run_original(args.out_dir, exe, args.mesa, args.xvfb, args.timeout, args.cli)
        save(report)
        summ = summary(report)
        print("::notice title=p08_original::" + json.dumps({"falhas": summ["falhas"], "interacao": summ["interacao"],
                                                           "replica": {k: summ["replica"].get(k) for k in ("amostras", "iguais")},
                                                           "conferencia": summ["conferencia"].get("todas_iguais"),
                                                           "processo": summ["processo"]}, ensure_ascii=False))
        return 0 if original_ok(summ) else 1
    if args.command == "imgui":
        with tempfile.TemporaryDirectory(prefix="ivt-p08g-") as temp:
            report = run_imgui(Path(temp))
        save(report)
        ok, checks = imgui_ok(report)
        print("::notice title=p08_imgui::" + json.dumps(checks, ensure_ascii=False))
        return 0 if ok else 1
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
