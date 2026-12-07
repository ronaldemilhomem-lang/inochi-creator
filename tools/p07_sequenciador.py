#!/usr/bin/env python3
"""P07: sequenciador (linha do tempo). Stdlib only.

`original`  roda o build de automação do editor e mede o que existe hoje:
            - o tempo do Inochi2D (ação `animacao_original`): para cada FPS, uma Animation criada
              como a janela do editor cria (timestep = 1.0/fps em float), tocada pelo
              AnimationPlayer por 10 minutos em várias taxas de atualização do aplicativo; compara
              `hframe` e `frame` com o tempo exato, e o FPS que o player informa;
            - a gravação: serializa e lê de volta uma animação com chaves e procura chaves JSON
              repetidas;
            - o painel Timeline do editor (ações `linha_do_tempo` e `medir`): animações de
              tamanhos crescentes abertas no modo Animação, com o tempo de cada quadro e os
              vértices e índices que o ImGui desenha.
`prototipo` compila o protótipo em D (tools/p07) com o ldc2 do PATH, roda os unittests e o
            executável de medida (tempo em tiques, desenho, roteiros de interação e exportação).
`imguizmo`  baixa o ImSequencer em dois commits fixados (docs/p07/candidatos.json) e os fontes do
            imgui do editor, confere os SHA-256, compila um teste sem janela com o compilador C++
            do sistema e roda os roteiros de clique, Shift/Ctrl, arraste, roda e desenho.
`resumo`    resume um relatório de `original`.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import platform
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

FPS = (12, 23.976, 24, 25, 29.97, 30, 48, 50, 60, 120)
APP_RATES = (30, 60, 75, 144, 240)
DURATION_S = 600
# (trilhas, quadros, fps, chaves por trilha): do pequeno ao grande, para sobrar medida se o editor cair
TIMELINES = ((1, 600, 60, 10), (8, 600, 60, 10), (8, 3600, 60, 60), (8, 36000, 60, 600), (32, 36000, 60, 600),
             (8, 72000, 120, 600))
MEASURE_FRAMES = 10


def duplicate_keys(text: str) -> list[str]:
    found = []

    def hook(pairs):
        seen = set()
        for key, _value in pairs:
            if key in seen:
                found.append(key)
            seen.add(key)
        return dict(pairs)

    json.loads(text, object_pairs_hook=hook)
    return found


def quantile(values, q):
    values = sorted(values)
    if not values:
        return None
    return values[max(0, min(len(values) - 1, math.ceil(q * len(values)) - 1))]


def interaction_events() -> list[dict]:
    """Roteiro no protótipo, numa animação de 8 trilhas e 601 quadros com uma chave a cada 10
    quadros (16 px por quadro no zoom inicial)."""
    px = 16.0
    ev = []
    # caixa no vazio: trilha 2 (acima do centro) até a 5 (abaixo), quadros 5 a 65
    ev += [{"quadro": 5, "trilha": 2, "dy": -10, "botao": True}, {"quadro": 35, "trilha": 4, "botao": True},
           {"quadro": 65, "trilha": 5, "dy": 10, "botao": True}, {"quadro": 65, "trilha": 5, "dy": 10, "botao": False}]
    # mover as selecionadas 4,4 quadros (fica 4), pegando a chave do quadro 30 da trilha 2
    ev += [{"quadro": 30, "trilha": 2, "botao": True}] + \
          [{"quadro": 30, "trilha": 2, "dx": px * f, "botao": True} for f in (1.0, 2.2, 3.3, 4.4)] + \
          [{"quadro": 30, "trilha": 2, "dx": px * 4.4, "botao": False}]
    # colisão: +5 vale, +6 leva a chave do quadro 64 para 70 (chave não selecionada): fica +5
    ev += [{"quadro": 34, "trilha": 2, "botao": True}, {"quadro": 34, "trilha": 2, "dx": px * 5, "botao": True},
           {"quadro": 34, "trilha": 2, "dx": px * 6, "botao": True}, {"quadro": 34, "trilha": 2, "dx": px * 6, "botao": False}]
    # zoom ancorado em x = 300
    ev += [{"x": 300, "y": 13, "ctrl": True, "roda": 3}, {"x": 300, "y": 13}]
    return ev


def script(work: Path) -> tuple[list[dict], Path]:
    entrada, saida = work / "animacao-entrada.json", work / "animacao-saida.json"
    entrada.write_text(json.dumps({"fps": FPS, "taxas_app": APP_RATES, "duracao_s": DURATION_S}), encoding="utf-8")
    steps = [{"acao": "animacao_original", "entrada": str(entrada), "saida": str(saida)}]
    for tracks, frames, fps, keys in TIMELINES:
        steps += [{"acao": "linha_do_tempo", "trilhas": tracks, "quadros": frames, "fps": fps, "chaves_por_trilha": keys},
                  {"acao": "esperar", "quadros": 10}, {"acao": "medir", "quadros": MEASURE_FRAMES, "painel": "original"},
                  {"acao": "sequenciador", "abrir": True, "original": False},
                  {"acao": "esperar", "quadros": 10}, {"acao": "medir", "quadros": MEASURE_FRAMES, "painel": "prototipo"},
                  {"acao": "sequenciador_estado"},
                  {"acao": "sequenciador", "abrir": False, "original": False},
                  {"acao": "esperar", "quadros": 10}, {"acao": "medir", "quadros": MEASURE_FRAMES, "painel": "nenhum"}]
    saved = work / "p07-sequenciador.inx"
    steps += [{"acao": "linha_do_tempo", "trilhas": 8, "quadros": 601, "fps": 60, "chaves_por_trilha": 61},
              {"acao": "sequenciador", "abrir": True, "original": False}, {"acao": "esperar", "quadros": 5},
              {"acao": "sequenciador_entrada", "eventos": interaction_events()}, {"acao": "sequenciador_estado"},
              {"acao": "sequenciador_entrada", "eventos": [{"apagar": True}, {}]}, {"acao": "sequenciador_estado"},
              {"acao": "sequenciador_aplicar"}, {"acao": "salvar_como", "arquivo": str(saved)},
              {"acao": "abrir", "arquivo": str(saved)}, {"acao": "animacao_estado", "nome": "ivt_p07_8_601"},
              {"acao": "estado"}]
    return steps, saida


def run_original(out_dir: Path, exe: str, mesa: bool, xvfb: bool, timeout: float) -> dict:
    import a06_roundtrip as roundtrip
    windows = platform.system() == "Windows"
    with tempfile.TemporaryDirectory(prefix="ivt-p07-") as temp:
        work = Path(temp)
        if windows:
            import a06_open_models
            a06_open_models.prepare_app(out_dir, work, mesa, exe=exe)
        else:
            shutil.copytree(out_dir, work / "app")
        steps, anim_out = script(work)
        run = roundtrip.run_script(work / "app", exe, work / "processo", steps, timeout, xvfb)
        anim = json.loads(anim_out.read_text(encoding="utf-8")) if anim_out.is_file() else None
    report = {"schema_version": 1, "stage": "P07", "sistema": platform.platform(),
              "parametros": {"fps": FPS, "taxas_app": APP_RATES, "duracao_s": DURATION_S, "linhas_do_tempo": TIMELINES,
                             "quadros_medidos": MEASURE_FRAMES},
              "processo": {k: run.get(k) for k in ("exit_code", "timeout", "concluido", "crashdumps", "relatorios_de_erro")},
              "passos": run["passos"], "animacao": anim}
    if anim:
        for row in anim["serializar"]:
            row["chaves_json_repetidas"] = duplicate_keys(row["json"])
    return report


def summary(report: dict) -> dict:
    out = {"processo": report["processo"]}
    anim = report.get("animacao")
    if anim:
        by_fps = {}
        for row in anim["tocar"]:
            e = by_fps.setdefault(row["fps"], {"timestep": row["timestep"], "fps_reportado": row["fps_reportado"],
                                               "erro_hframe_max": 0.0, "quadros_errados": 0, "pontos": 0,
                                               "erro_relogio_max_ms": 0.0, "por_taxa": {}})
            if abs(row["erro_hframe_max"]) > abs(e["erro_hframe_max"]):
                e["erro_hframe_max"] = row["erro_hframe_max"]
            if abs(row["erro_relogio_max_ms"]) > abs(e["erro_relogio_max_ms"]):
                e["erro_relogio_max_ms"] = row["erro_relogio_max_ms"]
            e["quadros_errados"] += row["quadro_diferente_do_arredondado"]
            e["pontos"] += row["pontos"]
            e["por_taxa"][str(row["taxa_app"])] = {"erro_hframe_final": row["erro_hframe_final"],
                                                   "quadros_errados": row["quadro_diferente_do_arredondado"]}
        out["tempo"] = by_fps
        out["serializar"] = {str(r["fps"]): {k: r[k] for k in ("timestep_igual", "campos_iguais", "chaves_iguais",
                                                               "json_igual_ao_reescrito", "chaves_json_repetidas")}
                             for r in anim["serializar"]}
    timelines = []
    steps = report["passos"]
    script_steps = {s["indice"]: s for s in steps}
    for i, step in enumerate(steps):
        if step.get("acao") != "linha_do_tempo" or step.get("animacao") == "ivt_p07_8_601":
            continue
        row = {"animacao": step.get("animacao"), "ok": step.get("ok"), "excecao": step.get("excecao")}
        nxt = [s for s in steps[i + 1:i + 10]]
        measures = [s for s in nxt if s.get("acao") == "medir"]
        for name, m in zip(("original", "prototipo", "nenhum"), measures):
            if "vertices" in m:
                row[name] = {"vertices": quantile(m["vertices"], 0.5), "indices": quantile(m["indices"], 0.5),
                             "quadro_ms_mediana": quantile(m["quadros_ms"], 0.5), "quadro_ms_max": max(m["quadros_ms"])}
        state = next((s for s in nxt if s.get("acao") == "sequenciador_estado"), None)
        if state:
            row["prototipo_primitivas"] = state.get("primitivas")
        if "original" in row and "nenhum" in row:
            base = row["nenhum"]["vertices"]
            row["vertices_do_painel"] = {"original": row["original"]["vertices"] - base,
                                         "prototipo": row.get("prototipo", {}).get("vertices", base) - base}
        timelines.append(row)
    out["linha_do_tempo"] = timelines
    out["interacao_no_editor"] = interaction_checks(steps)
    return out


def interaction_checks(steps: list[dict]) -> dict:
    states = [s for s in steps if s.get("acao") == "sequenciador_estado"]
    after = [s for s in steps if s.get("acao") == "animacao_estado"]
    checks = {}
    if len(states) >= 2:
        st, deleted = states[-2], states[-1]
        frames = st.get("quadros", [])
        moved = all(frames[t][1:7] == [k * 10 + 9 for k in range(1, 7)] for t in range(2, 6)) if len(frames) >= 6 else False
        checks["caixa_seleciona_24"] = st.get("selecionadas") == 24
        checks["mover_e_colisao"] = moved and frames[2][0] == 0 and frames[2][7] == 70 and frames[1][1] == 10
        checks["zoom_3_entalhes"] = abs(st.get("tiques_por_pixel", 0) - 11_760_000 / 16 * 1.25 ** -3) < 1
        dframes = deleted.get("quadros", [])
        checks["delete_apaga_24"] = deleted.get("selecionadas") == 0 and len(dframes) >= 6 and \
            all(len(dframes[t]) == 55 for t in range(2, 6)) and len(dframes[1]) == 61
    if after:
        a = after[-1]
        frames = a.get("quadros", [])
        checks["gravado_e_reaberto"] = a.get("ok") and len(frames) >= 6 and \
            all(len(frames[t]) == 55 and frames[t][1] == 0 + 10 * 7 for t in range(2, 6)) and frames[1][1] == 10
    return checks


CATALOG = ROOT / "docs" / "p07" / "candidatos.json"
D_SOURCES = [ROOT / "tools" / "p07" / n for n in ("ivt_sequenciador.d", "p07_seq.d")]
IMGUI_FILES = ("imgui.cpp", "imgui_draw.cpp", "imgui_widgets.cpp", "imgui_tables.cpp", "imgui.h", "imgui_internal.h",
               "imconfig.h", "imstb_rectpack.h", "imstb_textedit.h", "imstb_truetype.h", "LICENSE.txt")


def executable(path: Path) -> Path:
    return path.with_suffix(".exe") if platform.system() == "Windows" and not path.suffix else path


def run_prototype(exe: Path) -> dict:
    import subprocess
    compiler = shutil.which("ldc2")
    if not compiler:
        raise SystemExit("ldc2 não encontrado no PATH")
    exe = executable(exe)
    exe.parent.mkdir(parents=True, exist_ok=True)
    tests = exe.with_name(exe.stem + "_unittest" + exe.suffix)
    unit = subprocess.run([compiler, "-unittest", "-main", f"-of={tests}", str(D_SOURCES[0])], capture_output=True, text=True)
    unit_run = subprocess.run([str(tests)], capture_output=True, text=True) if unit.returncode == 0 else None
    main = subprocess.run([compiler, "-O", "-release", f"-of={exe}", *map(str, D_SOURCES)], capture_output=True, text=True)
    report = {"schema_version": 1, "stage": "P07", "sistema": platform.platform(),
              "compilador": subprocess.run([compiler, "--version"], capture_output=True, text=True).stdout.splitlines()[0],
              "unittest_ok": bool(unit_run and unit_run.returncode == 0),
              "unittest_saida": ((unit_run.stdout + unit_run.stderr) if unit_run else unit.stderr).strip()[-2000:],
              "executavel_ok": main.returncode == 0, "executavel_erro": main.stderr.strip()[-2000:]}
    if main.returncode == 0:
        with tempfile.TemporaryDirectory(prefix="ivt-p07p-") as temp:
            out = Path(temp) / "seq.json"
            run = subprocess.run([str(exe), str(out)], capture_output=True, text=True, timeout=600)
            report["exit_code"] = run.returncode
            if out.is_file():
                report.update(json.loads(out.read_text(encoding="utf-8")))
    return report


def git_fetch(repo: str, commit: str, paths: list[str], dest: Path) -> None:
    import subprocess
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


def run_imguizmo(work: Path) -> dict:
    import subprocess
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    report = {"schema_version": 1, "stage": "P07", "sistema": platform.platform(), "commits": {}}
    imgui = work / "imgui"
    git_fetch(catalog["imgui"]["repositorio"], catalog["imgui"]["commit"], list(IMGUI_FILES), imgui)
    report["imgui_licenca_ok"] = sha256(imgui / "LICENSE.txt") == catalog["imgui"]["arquivos"]["LICENSE.txt"]
    compiler = shutil.which("g++") or shutil.which("clang++")
    report["compilador"] = subprocess.run([compiler, "--version"], capture_output=True, text=True).stdout.splitlines()[0] \
        if compiler else None
    for name, entry in catalog["imguizmo"]["commits"].items():
        dest = work / name
        git_fetch(catalog["imguizmo"]["repositorio"], entry["commit"], list(entry["arquivos"]), dest)
        hashes = {f: sha256(dest / f) == h for f, h in entry["arquivos"].items()}
        source_dir = dest / ("src" if (dest / "src" / "ImSequencer.cpp").is_file() else "")
        row = {"commit": entry["commit"], "sha256_ok": all(hashes.values()), "arquivos": hashes}
        if compiler:
            exe = work / f"seq-{name}"
            build = subprocess.run([compiler, "-O2", "-std=c++17", f"-I{imgui}", f"-I{source_dir}",
                                    str(ROOT / "tools" / "p07" / "p07_imsequencer.cpp"),
                                    *[str(imgui / f) for f in IMGUI_FILES if f.endswith(".cpp")],
                                    str(source_dir / "ImSequencer.cpp"), "-o", str(exe)],
                                   capture_output=True, text=True, timeout=900)
            row["compilou"] = build.returncode == 0
            if build.returncode != 0:
                row["erros"] = [l for l in build.stderr.splitlines() if "error" in l][:5]
            else:
                run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=300)
                row["resultado"] = json.loads(run.stdout) if run.returncode == 0 else {"exit_code": run.returncode}
        report["commits"][name] = row
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("original", "prototipo", "imguizmo", "resumo"))
    parser.add_argument("--exe", type=Path, help="prototipo: onde compilar o executável de medida")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "out")
    parser.add_argument("--app-exe", default=None)
    parser.add_argument("--mesa", action="store_true")
    parser.add_argument("--xvfb", action="store_true")
    parser.add_argument("--timeout", type=float, default=1800)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if args.command == "original":
        exe = args.app_exe or ("inochi-creator-automacao.exe" if platform.system() == "Windows" else "inochi-creator-automacao")
        report = run_original(args.out_dir, exe, args.mesa, args.xvfb, args.timeout)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        failed = [s for s in report["passos"] if not s.get("ok")]
        checks = interaction_checks(report["passos"])
        ok = report["processo"]["concluido"] and report["animacao"] is not None and not failed and checks and all(checks.values())
        print("::notice title=p07_original::" + json.dumps({"passos": len(report["passos"]), "falhas": len(failed),
                                                           "interacao": checks, "processo": report["processo"]},
                                                          ensure_ascii=False))
        return 0 if ok else 1
    if args.command == "prototipo":
        report = run_prototype(args.exe)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        cases = report.get("interacao", [])
        bad = [c["caso"] for c in cases if not c["ok"]]
        print("::notice title=p07_prototipo::" + json.dumps({"unittest_ok": report["unittest_ok"],
                                                            "executavel_ok": report["executavel_ok"],
                                                            "casos": len(cases), "falhas": bad}, ensure_ascii=False))
        return 0 if report["unittest_ok"] and report["executavel_ok"] and cases and not bad else 1
    if args.command == "imguizmo":
        with tempfile.TemporaryDirectory(prefix="ivt-p07g-") as temp:
            report = run_imguizmo(Path(temp))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        ok = report["imgui_licenca_ok"] and all(r["sha256_ok"] for r in report["commits"].values()) and \
            report["commits"]["compativel_1_88"].get("compilou")
        print("::notice title=p07_imguizmo::" + json.dumps({k: {"sha256_ok": r["sha256_ok"], "compilou": r.get("compilou")}
                                                            for k, r in report["commits"].items()}, ensure_ascii=False))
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
    sys.exit(main())
