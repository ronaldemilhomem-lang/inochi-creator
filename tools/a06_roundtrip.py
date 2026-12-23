#!/usr/bin/env python3
"""A06 / QC05 and QC09 in the real editor, driven by its automation build. Stdlib only.

The editor built with the *-automacao configuration (version InAutomation, source/creator/automacao.d)
runs a JSON script given in IVT_AUTOMACAO: open, save as, capture the Inochi2D scene, report state.
Each scenario runs in a new process with an isolated configuration.

QC05 (per fixture): process 1 opens a copy, captures the scene and saves as salvo-1.inx; process 2
opens salvo-1.inx, captures and saves as salvo-2.inx. The tool compares the inspector measurements
(tools/inx_inspect.py) of original, salvo-1 and salvo-2, and the two captures with the M13 visual
tolerance. Differences must be listed in docs/qualidade/a06-diferencas.json to be accepted.

QC09 (per invalid file): one process opens a disposable project (a copy of chibi-30), then the
invalid file. Expected: the second open refused with a dialog, the disposable project still active,
no crash dump, a normal exit and no file changed.

QC06, first part (per fixture): process A opens the model, exports INP with the export window's
defaults and captures a set of poses (neutral, each parameter at its minimum and maximum, and all of
them at the maximum together); process B imports the exported INP and captures the same poses. Poses
are compared with the M13 tolerance; what the INP loses (inspector measurements) is listed. Opening
it in Inochi Session is a later step.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import a06_open_models as opener  # noqa: E402
import inx_inspect  # noqa: E402

ALLOWED = ROOT / "docs/qualidade/a06-diferencas.json"
COMPARED = ("nodes", "node_types", "drawables", "masked_drawables", "max_depth", "vertices", "triangles",
            "max_vertices_per_mesh", "grid_meshes", "parameters", "parameters_2d", "bindings", "automation",
            "animations", "physics", "textures", "texture_max_width", "texture_max_height", "texture_encodings",
            "extension_names", "meta", "malformed_meshes", "invalid_texture_refs", "trailing_bytes")
MAX_POSE_PARAMETERS = 12
# Exportação: primeiro as opções padrão da janela; se falhar, o que o usuário tentaria na própria janela.
EXPORT_ATTEMPTS = ({}, {"atlas": 4096}, {"atlas": 4096, "nao_linear": True})
M13_PIXEL_TOLERANCE = 4
M13_PIXEL_FRACTION = 0.99
M13_SSIM = 0.98
SETTLE_FRAMES = 60


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def measurements(path: Path) -> dict:
    report = inx_inspect.inspect(path.read_bytes())
    report["extension_names"] = sorted(e["name"] for e in report["extensions"])
    return {key: report.get(key) for key in COMPARED}


def decode_tga(blob: bytes) -> bytes | None:
    """Pixels of an uncompressed or RLE TGA (24/32 bits), top row first; None if not supported."""
    if len(blob) < 18 or blob[2] not in (2, 10) or blob[16] not in (24, 32):
        return None
    width, height = struct.unpack("<HH", blob[12:16])
    size = blob[16] // 8
    pos, total = 18 + blob[0], width * height * size
    if blob[2] == 2:
        pixels = blob[pos:pos + total]
    else:
        out = bytearray()
        while len(out) < total and pos < len(blob):
            head = blob[pos]
            pos += 1
            count = (head & 0x7F) + 1
            if head & 0x80:
                out += blob[pos:pos + size] * count
                pos += size
            else:
                out += blob[pos:pos + count * size]
                pos += count * size
        pixels = bytes(out)
    if len(pixels) != total:
        return None
    if not blob[17] & 0x20:  # origem embaixo: inverter as linhas
        row = width * size
        pixels = b"".join(pixels[y * row:(y + 1) * row] for y in reversed(range(height)))
    return struct.pack("<HHB", width, height, size) + pixels


def pixel_changes(before: bytes, after: bytes) -> dict:
    """How two decoded textures differ, by alpha class (alpha 0 is invisible with premultiplied alpha)."""
    if before[:5] != after[:5]:
        return {"dimensoes_diferentes": True}
    width, _height, size = struct.unpack("<HHB", before[:5])
    a, b = before[5:], after[5:]
    stats = {"pixels_diferentes": 0, "alfa_mudou": 0, "rgb_sob_alfa_zero": 0, "rgb_sob_alfa_parcial": 0,
             "rgb_opaco": 0, "max_delta_parcial": 0, "max_delta_opaco": 0, "parcial_fora_do_arredondamento": 0}
    row = width * size
    for start in range(0, len(a), row):
        if a[start:start + row] == b[start:start + row]:
            continue
        for i in range(start, start + row, size):
            if a[i:i + size] == b[i:i + size]:
                continue
            stats["pixels_diferentes"] += 1
            alpha_a = a[i + 3] if size == 4 else 255
            alpha_b = b[i + 3] if size == 4 else 255
            if alpha_a != alpha_b:
                stats["alfa_mudou"] += 1
                continue
            delta = max(abs(a[i + c] - b[i + c]) for c in range(3))
            if alpha_a == 0:
                stats["rgb_sob_alfa_zero"] += 1
            elif alpha_a == 255:
                stats["rgb_opaco"] += 1
                stats["max_delta_opaco"] = max(stats["max_delta_opaco"], delta)
            else:
                stats["rgb_sob_alfa_parcial"] += 1
                stats["max_delta_parcial"] = max(stats["max_delta_parcial"], delta)
                if delta > math.ceil(255 / alpha_a):
                    stats["parcial_fora_do_arredondamento"] += 1
    return stats


def invisible_texture_change(stats: dict) -> bool:
    """Alpha unchanged, opaque pixels unchanged, RGB changed only under alpha 0 or within the
    rounding of premultiplying and un-premultiplying (at most ceil(255/alpha) per channel)."""
    return (not stats.get("dimensoes_diferentes") and stats["alfa_mudou"] == 0 and stats["rgb_opaco"] == 0
            and stats["parcial_fora_do_arredondamento"] == 0)


@functools.lru_cache(maxsize=4)
def decoded_textures(path: Path) -> list[bytes | None]:
    data = path.read_bytes()
    reader = inx_inspect.Reader(data)
    reader.take(8, "magic")
    reader.take(reader.u32("json"), "json")
    reader.take(8, "tex")
    pixels = []
    for _ in range(reader.u32("slots")):
        length = reader.u32("len")
        reader.take(1, "enc")
        pixels.append(decode_tga(reader.take(length, "blob")))
    return pixels


@functools.lru_cache(maxsize=16)
def texture_contents(path: Path) -> tuple[dict, list[str | None]]:
    """Texture references per node uuid and the SHA-256 of each slot's decoded pixels."""
    data = path.read_bytes()
    reader = inx_inspect.Reader(data)
    reader.take(8, "magic")
    puppet = json.loads(reader.take(reader.u32("json"), "json"))
    reader.take(8, "tex")
    hashes = []
    for _ in range(reader.u32("slots")):
        length = reader.u32("len")
        reader.take(1, "enc")
        pixels = decode_tga(reader.take(length, "blob"))
        hashes.append(hashlib.sha256(pixels).hexdigest() if pixels is not None else None)
    refs = {}

    def walk(node: dict) -> None:
        if isinstance(node.get("textures"), list):
            refs[node.get("uuid")] = node["textures"]
        for child in node.get("children") or []:
            walk(child)

    walk(puppet.get("nodes") or {})
    return refs, hashes


def used(refs: list, count: int) -> list[int]:
    """Texture references that point to a slot; unused entries (e.g. 4294967295) are left out."""
    return [i for i in refs if isinstance(i, int) and 0 <= i < count]


def texture_check(before: Path, after: Path) -> dict:
    """Each node must reference textures with the same decoded pixels (slots may be reordered).

    Nodes whose reference list was rewritten without changing the pixels they point to (slots
    reordered, or unused entries written by the SDK as 4294967295) are counted apart."""
    refs_a, hashes_a = texture_contents(before)
    refs_b, hashes_b = texture_contents(after)
    if None in hashes_a or None in hashes_b:
        return {"comparavel": False, "motivo": "textura em formato não decodificado (só TGA)", "aprovado": False}
    pick = lambda refs, hashes, uuid: [hashes[i] for i in used(refs.get(uuid, []), len(hashes))]  # noqa: E731
    nodes = set(refs_a) | set(refs_b)
    differing = sorted(u for u in nodes if pick(refs_a, hashes_a, u) != pick(refs_b, hashes_b, u))
    rewritten = [u for u in nodes if u not in differing and refs_a.get(u) != refs_b.get(u)]
    result = {"comparavel": True, "nos_com_textura": len(refs_a), "slots": [len(hashes_a), len(hashes_b)],
              "mesma_ordem_de_slots": hashes_a == hashes_b, "nos_com_pixels_diferentes": len(differing),
              "nos_com_referencias_reescritas": len(rewritten),
              "exemplo_referencias_reescritas": [refs_a.get(rewritten[0]), refs_b.get(rewritten[0])] if rewritten else None,
              "aprovado": not differing and sorted(hashes_a) == sorted(hashes_b)}
    if differing:
        pairs = sorted({(i, j) for u in differing
                        for i, j in zip(used(refs_a.get(u, []), len(hashes_a)), used(refs_b.get(u, []), len(hashes_b)))})
        pixels_a, pixels_b = decoded_textures(before), decoded_textures(after)
        totals: dict = {}
        for i, j in pairs:
            for key, value in pixel_changes(pixels_a[i], pixels_b[j]).items():
                totals[key] = max(totals.get(key, 0), value) if key.startswith("max") else totals.get(key, 0) + value
        result["texturas_diferentes"] = len(pairs)
        result["mudancas_de_pixel"] = totals
        result["mudanca_invisivel"] = invisible_texture_change(totals)
    return result


def meta_normalized_by_sdk(before: dict, after: dict) -> bool:
    """Saving rewrites meta.version with the SDK version and writes the optional fields with defaults."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        return False
    expected = {key: (None if value == "" else value) for key, value in before.items()}  # "" vira null
    expected["version"] = after.get("version")
    for key, default in (("contact", None), ("reference", None), ("preservePixels", False)):
        expected.setdefault(key, default)
    return expected == after and str(after.get("version", "")).startswith("v")


RULES = {"meta_normalizada_pelo_sdk": meta_normalized_by_sdk}


def differences(before: dict, after: dict) -> list[dict]:
    return [{"campo": key, "antes": before.get(key), "depois": after.get(key)}
            for key in COMPARED if before.get(key) != after.get(key)]


def accepted(diffs: list[dict], allowed: list[dict], fixture: str, step: str) -> tuple[list, list]:
    ok, bad = [], []
    for diff in diffs:
        rule = next((a for a in allowed if a["campo"] == diff["campo"] and a["passo"] == step
                     and fixture in a["fixtures"]
                     and (RULES[a["regra"]](diff["antes"], diff["depois"]) if "regra" in a else
                          (a.get("antes") == diff["antes"] and a.get("depois") == diff["depois"]))), None)
        (ok if rule else bad).append(dict(diff, justificativa=rule["justificativa"]) if rule else diff)
    return ok, bad


def luminance(data: bytes) -> list[float]:
    return [0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2] for i in range(0, len(data), 4)]


def compare_rgba(a: bytes, b: bytes, width: int, height: int, block: int = 8) -> dict:
    """M13: fraction of pixels within 4/255 in every channel, and SSIM on luminance.

    SSIM is the mean over non-overlapping block x block windows (an approximation of the Gaussian
    11x11 SSIM, recorded as such in the report)."""
    if len(a) != len(b) or len(a) != width * height * 4:
        return {"comparavel": False, "motivo": "tamanhos diferentes", "aprovado": False}
    within = sum(1 for p in range(0, len(a), 4)
                 if all(abs(a[p + c] - b[p + c]) <= M13_PIXEL_TOLERANCE for c in range(4)))
    fraction = within / (width * height)
    ya, yb = luminance(a), luminance(b)
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    values = []
    for by in range(0, height - block + 1, block):
        for bx in range(0, width - block + 1, block):
            xs = [ya[(by + j) * width + bx + i] for j in range(block) for i in range(block)]
            ys = [yb[(by + j) * width + bx + i] for j in range(block) for i in range(block)]
            n = len(xs)
            mx, my = sum(xs) / n, sum(ys) / n
            vx = sum((x - mx) ** 2 for x in xs) / (n - 1)
            vy = sum((y - my) ** 2 for y in ys) / (n - 1)
            cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (n - 1)
            values.append(((2 * mx * my + c1) * (2 * cov + c2)) / ((mx * mx + my * my + c1) * (vx + vy + c2)))
    ssim = sum(values) / len(values) if values else 1.0
    nonblank = sum(1 for p in range(0, len(a), 4) if a[p + 3] > 0) / (width * height)
    return {"comparavel": True, "largura": width, "altura": height, "pixels_dentro_4": round(fraction, 6),
            "ssim_blocos_8": round(ssim, 6), "fracao_nao_transparente": round(nonblank, 4),
            "identico": a == b,
            "aprovado": fraction >= M13_PIXEL_FRACTION and ssim >= M13_SSIM and nonblank > 0}


def puppet_json(path: Path) -> dict:
    reader = inx_inspect.Reader(path.read_bytes())
    reader.take(8, "magic")
    return json.loads(reader.take(reader.u32("json"), "json"))


def poses(params: list[dict], limit: int = MAX_POSE_PARAMETERS) -> list[dict]:
    """Neutral pose, each of the first `limit` parameters at min and max, and all of them at max."""
    chosen = [p for p in params if p.get("name")][:limit]
    result = [{"pose": "neutra", "valores": {}}]
    for param in chosen:
        defaults = [float(v) for v in param.get("defaults", [0, 0])]
        for end in ("min", "max"):
            value = [float(v) for v in param[end]]
            if not param.get("is_vec2"):
                value[1] = defaults[1]
            result.append({"pose": f"{param['name']}={end}", "valores": {param["name"]: value}})
    if len(chosen) > 1:
        result.append({"pose": "combinacao_max", "valores": {
            p["name"]: [float(p["max"][0]), float(p["max"][1]) if p.get("is_vec2") else float(p.get("defaults", [0, 0])[1])]
            for p in chosen}})
    return result


def pose_steps(pose_list: list[dict], folder: Path, prefix: str) -> list[dict]:
    steps = []
    for index, pose in enumerate(pose_list):
        steps += [{"acao": "parametro", "nome": n, "valor": v} for n, v in pose["valores"].items()]
        steps += [{"acao": "esperar", "quadros": 10},
                  {"acao": "capturar", "arquivo": str(folder / f"{prefix}-{index:02d}.rgba")}]
        steps += [{"acao": "parametro", "nome": n, "valor": "neutro"} for n in pose["valores"]]
    return steps


def qc09_verdict(steps: list[dict], disposable: str) -> dict:
    by_action = [s for s in steps if s["acao"] == "abrir"]
    states = [s for s in steps if s["acao"] == "estado"]
    if len(by_action) < 2 or len(states) < 2:
        return {"comportamento": "incompleto", "descartavel_aberto": bool(by_action and by_action[0].get("ok")),
                "projeto_preservado": None, "mensagem": None, "aprovado": False}
    first, second = by_action[0], by_action[1]
    preserved = states[1].get("projeto") == disposable and states[1].get("nos") == states[0].get("nos")
    if second.get("ok"):
        behaviour = "aceitou"
    elif second.get("dialogos"):
        behaviour = "recusou_com_mensagem"
    else:
        behaviour = "recusou_sem_mensagem"
    return {"comportamento": behaviour, "descartavel_aberto": bool(first.get("ok")),
            "projeto_preservado": preserved, "mensagem": (second.get("dialogos") or [None])[-1],
            "aprovado": bool(first.get("ok")) and behaviour == "recusou_com_mensagem" and preserved}


# ------------------------------------------------------------------------------ running the editor

def _dump_files(state_dir: Path) -> set[str]:
    names = {p.name for p in state_dir.rglob("*") if p.name.startswith("inochi-creator")}
    return names | (opener._dumps() if os.name == "nt" else set())


def split_dumps(names: set[str]) -> tuple[list[str], list[str]]:
    """Crash dumps (the editor fell) apart from runtime error reports (an error handled with a dialog)."""
    return sorted(n for n in names if "crashdump" in n), sorted(n for n in names if "runtime-error" in n)


def run_script(app: Path, exe: str, work: Path, steps: list[dict], timeout: float, xvfb: bool,
               settings: dict | None = None, layout: Path | None = None) -> dict:
    config = work / "config"
    state = work / "state"
    config.mkdir(parents=True)
    state.mkdir()
    (config / "settings.json").write_text(json.dumps(settings or opener.SETTINGS), encoding="utf-8")
    if layout:
        shutil.copyfile(layout, config / "imgui.ini")
    report = work / "automacao.json"
    script = work / "roteiro.json"
    script.write_text(json.dumps({"saida": str(report), "passos": steps}, ensure_ascii=False), encoding="utf-8")
    env = dict(os.environ, INOCHI_CONFIG_PATH=str(config), IVT_AUTOMACAO=str(script), GALLIUM_DRIVER="llvmpipe",
               LIBGL_ALWAYS_SOFTWARE="1", XDG_STATE_HOME=str(state), HOME=str(work))
    command = [str(app / exe)]
    if xvfb:  # Linux: o dportals precisa de um barramento D-Bus de sessão (como no smoke da A04)
        command = ["xvfb-run", "-a", "-s", "-screen 0 1600x900x24", "dbus-run-session", "--"] + command
    before = _dump_files(state)
    try:
        completed = subprocess.run(command, cwd=app, env=env, timeout=timeout,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        exit_code, timed_out, output = completed.returncode, False, completed.stdout
    except subprocess.TimeoutExpired as exc:
        exit_code, timed_out, output = None, True, exc.stdout or b""
    (work / "saida.log").write_bytes(output)
    log = json.loads(report.read_text(encoding="utf-8")) if report.is_file() else {"concluido": False, "passos": []}
    crashdumps, reports = split_dumps(_dump_files(state) - before)
    return {"exit_code": exit_code, "timeout": timed_out, "concluido": log.get("concluido", False),
            "passos": log.get("passos", []), "crashdumps": crashdumps, "relatorios_de_erro": reports}


def qc05(app: Path, exe: str, fixture: Path, work: Path, timeout: float, xvfb: bool, allowed: list[dict]) -> dict:
    copy = work / "original" / fixture.name
    copy.parent.mkdir(parents=True)
    shutil.copy2(fixture, copy)
    saved1, saved2 = work / "salvo-1" / fixture.name, work / "salvo-2" / fixture.name
    saved1.parent.mkdir()
    saved2.parent.mkdir()
    cap1, cap2 = work / "captura-1.rgba", work / "captura-2.rgba"
    script = lambda src, cap, dst: [  # noqa: E731
        {"acao": "abrir", "arquivo": str(src)}, {"acao": "estado"},
        {"acao": "esperar", "quadros": SETTLE_FRAMES}, {"acao": "capturar", "arquivo": str(cap)},
        {"acao": "salvar_como", "arquivo": str(dst)}, {"acao": "estado"}]
    run1 = run_script(app, exe, work / "processo-1", script(copy, cap1, saved1), timeout, xvfb)
    run2 = run_script(app, exe, work / "processo-2", script(saved1, cap2, saved2), timeout, xvfb) \
        if saved1.is_file() else None
    result = {"fixture": fixture.name, "processo_1": run1, "processo_2": run2, "failures": []}
    failures = result["failures"]
    for name, run in (("processo_1", run1), ("processo_2", run2)):
        if run is None:
            failures.append(f"{name}: não executado (salvo-1 ausente)")
            continue
        if run["timeout"] or run["exit_code"] != 0 or not run["concluido"] or run["crashdumps"]:
            failures.append(f"{name}: saída {run['exit_code']}, timeout {run['timeout']}, concluído {run['concluido']}")
        if any(not s.get("ok") for s in run["passos"]):
            failures.append(f"{name}: passo com falha {[s['acao'] for s in run['passos'] if not s.get('ok')]}")
    if not failures:
        original, first, second = measurements(fixture), measurements(saved1), measurements(saved2)
        result["medicoes_original"] = original
        for step, (a, b) in {"original_para_salvo_1": (original, first), "salvo_1_para_salvo_2": (first, second)}.items():
            ok, bad = accepted(differences(a, b), allowed, fixture.name, step)
            result[step] = {"diferencas_documentadas": ok, "diferencas_nao_documentadas": bad}
            failures += [f"{step}: {d['campo']} {d['antes']} -> {d['depois']}" for d in bad]
        result["salvo_1_igual_salvo_2_em_bytes"] = saved1.read_bytes() == saved2.read_bytes()
        for step, (a, b) in {"texturas_original_para_salvo_1": (fixture, saved1),
                             "texturas_salvo_1_para_salvo_2": (saved1, saved2)}.items():
            result[step] = check = texture_check(a, b)
            if check["aprovado"]:
                continue
            rule = next((r for r in allowed if r["campo"] == "texturas" and r["passo"] == step
                         and fixture.name in r["fixtures"] and r.get("regra") == "texturas_rgb_invisivel"
                         and check.get("mudanca_invisivel")), None)
            if rule:
                check["documentada"] = rule["justificativa"]
            else:
                failures.append(f"{step}: {check}")
        shot1 = next(s for s in run1["passos"] if s["acao"] == "capturar")
        visual = compare_rgba(cap1.read_bytes(), cap2.read_bytes(), shot1["largura"], shot1["altura"])
        result["m13"] = visual
        if not visual["aprovado"]:
            failures.append(f"m13: {visual}")
    result["original_preservado"] = sha256(fixture) == sha256(copy)
    if not result["original_preservado"]:
        failures.append("cópia do original alterada")
    result["aprovado"] = not failures
    return result


def qc09(app: Path, exe: str, invalid: Path, disposable: Path, work: Path, timeout: float, xvfb: bool) -> dict:
    project = work / "projeto" / disposable.name
    target = work / "invalido" / invalid.name
    project.parent.mkdir(parents=True)
    target.parent.mkdir()
    shutil.copy2(disposable, project)
    shutil.copy2(invalid, target)
    hashes = {"projeto": sha256(project), "invalido": sha256(target)}
    run = run_script(app, exe, work / "processo", [
        {"acao": "abrir", "arquivo": str(project)}, {"acao": "estado"},
        {"acao": "abrir", "arquivo": str(target)}, {"acao": "estado"}], timeout, xvfb)
    verdict = qc09_verdict(run["passos"], str(project))
    unchanged = sha256(project) == hashes["projeto"] and sha256(target) == hashes["invalido"]
    normal_exit = not run["timeout"] and run["exit_code"] == 0 and run["concluido"] and not run["crashdumps"]
    if not normal_exit:
        verdict["comportamento"] = "travou" if run["timeout"] else "caiu"
    findings = []
    if run["relatorios_de_erro"]:
        findings.append("A06-QC09-RELATORIO: arquivo inválido gera relatório de erro do programa e a mensagem pede "
                        "para enviá-lo aos desenvolvedores (mensagem enganosa para arquivo do usuário)")
    if verdict["comportamento"] == "aceitou":
        findings.append("arquivo inválido aceito pelo editor")
    return {"arquivo": invalid.name, **verdict, "saida_normal": normal_exit, "arquivos_inalterados": unchanged,
            "achados": findings, "aprovado": verdict["aprovado"] and normal_exit and unchanged, "execucao": run}


def qc06(app: Path, exe: str, fixture: Path, work: Path, timeout: float, xvfb: bool) -> dict:
    copy = work / "original" / fixture.name
    copy.parent.mkdir(parents=True)
    shutil.copy2(fixture, copy)
    (work / "exportado").mkdir()
    targets = [work / "exportado" / f"{fixture.stem}-{i}.inp" for i in range(len(EXPORT_ATTEMPTS))]
    shots = work / "capturas"
    shots.mkdir()
    pose_list = poses(puppet_json(fixture).get("param") or [])
    exports = [dict({"acao": "exportar_inp", "arquivo": str(t)}, **opts) for t, opts in zip(targets, EXPORT_ATTEMPTS)]
    run_a = run_script(app, exe, work / "processo-a", [
        {"acao": "abrir", "arquivo": str(copy)}, {"acao": "esperar", "quadros": SETTLE_FRAMES}]
        + exports + pose_steps(pose_list, shots, "original"), timeout, xvfb)
    attempts = [{"opcoes": opts or "padrão", "ok": bool(s.get("ok")), "escala": s.get("escala"), "erro": s.get("excecao")}
                for opts, s in zip(EXPORT_ATTEMPTS, [s for s in run_a["passos"] if s["acao"] == "exportar_inp"])]
    chosen = next((i for i, a in enumerate(attempts) if a["ok"] and targets[i].is_file()), None)
    exported = targets[chosen] if chosen is not None else targets[0]
    # Mesmo número de passos antes das poses nos dois processos (o tempo avança por quadro).
    run_b = run_script(app, exe, work / "processo-b", [
        {"acao": "importar_inp", "arquivo": str(exported)}, {"acao": "esperar", "quadros": SETTLE_FRAMES}]
        + [{"acao": "estado"}] * len(EXPORT_ATTEMPTS) + pose_steps(pose_list, shots, "exportado"), timeout, xvfb) \
        if chosen is not None else None
    result = {"fixture": fixture.name, "poses": len(pose_list), "processo_a": run_a, "processo_b": run_b,
              "tentativas_de_exportacao": attempts, "opcoes_usadas": attempts[chosen]["opcoes"] if chosen is not None else None}
    result["exportou"] = chosen is not None
    result["exportou_com_opcoes_padrao"] = bool(attempts and attempts[0]["ok"])
    result["escala_exportacao"] = attempts[chosen]["escala"] if chosen is not None else None
    import_step = next((s for s in run_b["passos"] if s["acao"] == "importar_inp"), {}) if run_b else {}
    result["abriu_exportado"] = bool(import_step.get("ok"))
    problems = [f"{name}: saída {run['exit_code']}, timeout {run['timeout']}, concluído {run['concluido']}"
                for name, run in (("processo_a", run_a), ("processo_b", run_b))
                if run and (run["timeout"] or run["exit_code"] != 0 or not run["concluido"] or run["crashdumps"])]
    bad_params = [s["nome"] for run in (run_a, run_b) if run for s in run["passos"]
                  if s["acao"] == "parametro" and not s.get("ok")]
    if bad_params:
        problems.append(f"parâmetros não encontrados: {sorted(set(bad_params))[:10]}")
    comparisons = []
    if result["exportou"] and result["abriu_exportado"] and not problems:
        shot = next(s for s in run_a["passos"] if s["acao"] == "capturar")
        for index, pose in enumerate(pose_list):
            a = (shots / f"original-{index:02d}.rgba").read_bytes()
            b = (shots / f"exportado-{index:02d}.rgba").read_bytes()
            visual = compare_rgba(a, b, shot["largura"], shot["altura"])
            comparisons.append({"pose": pose["pose"], **{k: visual.get(k) for k in
                                ("pixels_dentro_4", "ssim_blocos_8", "identico", "aprovado")}})
        result["perdas"] = differences(measurements(fixture), measurements(exported))
    result["comparacoes"] = comparisons
    result["poses_dentro_m13"] = sum(1 for c in comparisons if c["aprovado"])
    result["problemas"] = problems
    result["abre_e_responde"] = result["exportou"] and result["abriu_exportado"] and not problems
    result["aprovado"] = (result["abre_e_responde"] and result["exportou_com_opcoes_padrao"]
                          and bool(comparisons) and all(c["aprovado"] for c in comparisons))
    return result


def exit_code(report: dict) -> int:
    """1 for S1-level problems: QC05 failing, or an invalid file that hangs, crashes or changes files.

    Invalid files the editor accepts and misleading messages are findings in the report (QC09)."""
    broken = [r for r in report["qc09"] if r["comportamento"] in ("travou", "caiu", "incompleto")
              or not r["arquivos_inalterados"] or (r["comportamento"].startswith("recusou") and not r["projeto_preservado"])]
    exports_broken = [r for r in report.get("qc06", []) if not r["abre_e_responde"]]  # S2: não abre
    return 0 if report["qc05_aprovado"] and not broken and not exports_broken else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--exe", default="inochi-creator-automacao.exe" if os.name == "nt" else "inochi-creator-automacao")
    parser.add_argument("--fixture", type=Path, action="append", default=[], help="QC05")
    parser.add_argument("--invalid", type=Path, action="append", default=[], help="QC09")
    parser.add_argument("--disposable", type=Path, help="QC09: projeto aberto antes de cada inválido")
    parser.add_argument("--export", type=Path, action="append", default=[], help="QC06: exportar INP e comparar poses")
    parser.add_argument("--mesa", action="store_true", help="Windows sem GPU: Mesa llvmpipe")
    parser.add_argument("--xvfb", action="store_true", help="Linux: executar sob xvfb-run")
    parser.add_argument("--timeout", type=float, default=240)
    parser.add_argument("--keep", type=Path, help="Copiar a pasta de trabalho para cá (capturas e logs)")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.invalid and not args.disposable:
        parser.error("--invalid exige --disposable")
    allowed = json.loads(ALLOWED.read_text(encoding="utf-8"))["diferencas"] if ALLOWED.is_file() else []
    with tempfile.TemporaryDirectory(prefix="ivt-a06-rt-") as temp:
        work = Path(temp)
        if os.name == "nt":
            app_info = opener.prepare_app(args.out_dir, work, args.mesa, exe=args.exe)
        else:
            shutil.copytree(args.out_dir, work / "app")
            app_info = {"executable_sha256": sha256(work / "app" / args.exe),
                        "gl_backend": "Mesa llvmpipe sob Xvfb" if args.xvfb else "GL do sistema"}
        app = work / "app"
        roundtrips = [qc05(app, args.exe, f, work / "qc05" / f.stem, args.timeout, args.xvfb, allowed)
                      for f in args.fixture]
        invalids = [qc09(app, args.exe, f, args.disposable, work / "qc09" / f.stem, args.timeout, args.xvfb)
                    for f in args.invalid]
        exports = [qc06(app, args.exe, f, work / "qc06" / f.stem, args.timeout, args.xvfb) for f in args.export]
        if args.keep:
            shutil.copytree(work, args.keep, dirs_exist_ok=True, ignore=shutil.ignore_patterns("app", "*.7z"))
    report = {"schema_version": 1, "stage": "A06", "app": app_info,
              "m13": {"pixel": M13_PIXEL_TOLERANCE, "fracao": M13_PIXEL_FRACTION, "ssim": M13_SSIM,
                      "ssim_metodo": "média em janelas 8x8 sem sobreposição, sobre a luminância",
                      "quadros_antes_da_captura": SETTLE_FRAMES},
              "qc05": roundtrips, "qc09": invalids, "qc06": exports,
              "qc05_aprovado": all(r["aprovado"] for r in roundtrips),
              "qc09_resumo": {r["arquivo"]: r["comportamento"] for r in invalids},
              "qc09_aprovados": sum(r["aprovado"] for r in invalids), "qc09_total": len(invalids),
              "clean_windows_validated": False, "gpu_validated": False}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    summary = {"qc05": {r["fixture"]: ("aprovado" if r["aprovado"] else r["failures"][:3]) for r in roundtrips},
               "qc09": report["qc09_resumo"], "qc09_aprovados": f"{report['qc09_aprovados']}/{report['qc09_total']}",
               "qc06": {r["fixture"]: {"abre_e_responde": r["abre_e_responde"], "opcoes": r["opcoes_usadas"],
                                        "poses_m13": f"{r['poses_dentro_m13']}/{r['poses']}",
                                        "perdas": [d["campo"] for d in r.get("perdas", [])]} for r in exports}}
    print("::notice title=a06_qc05_qc09::" + json.dumps(summary, ensure_ascii=False))
    return exit_code(report)


if __name__ == "__main__":
    raise SystemExit(main())
