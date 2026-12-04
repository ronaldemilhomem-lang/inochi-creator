#!/usr/bin/env python3
"""P05 real textured Part renders: C++ LBS -> SDK binding -> INP reload. Stdlib only.

Reuses P05 binaries/dependencies, Q02 EGL/WGL inventory, Q01 licensed fixtures and
A06 M13. Outputs are research evidence, never an editor/runtime or installer.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import shlex
import struct
import subprocess
import sys
import urllib.request
import zlib

import a06_medicao_dono as models
import a06_open_models as windows
from a06_roundtrip import compare_rgba
import abi_pilot as abi
import pinned_deps as pinned
import run_unit_tests as unit
import p05_deformations as core
import p05_geometry as g

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "tests/p05/visual_cases.json"
MODES = ("manual", "idw4", "harmonic", "idw4-component", "harmonic4-component")
SIZE = 256
SHARED_SOURCES = ("pilotos/p05-deformacoes/visual_common.d", "pilotos/p05-deformacoes/visual_context.d")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_spec():
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    lock = json.loads((ROOT / "BASE.lock").read_text(encoding="utf-8"))["test_fixtures"]
    if (spec["models_commit"] != lock["commit"] or spec["license"] != lock["license"]
            or models.MODELS_COMMIT != lock["commit"]
            or any(models.MODELS[n] != (lock["files"][n]["sha256"], lock["files"][n]["bytes"]) for n in models.MODELS)
            or spec["poses"] != ["identity", "affine", "local-half", "local-full"]
            or spec["variants"] != ["libigl-" + m for m in MODES]
            or spec["stage_complete"] is not False or spec["production_dependencies_approved"] is not False
            or spec["normalized_coordinate_tolerance"] != 2e-5
            or [p["id"] for p in spec["parts"]] != [f"VR{i:02}" for i in range(1, 5)]):
        raise ValueError("visual scope/revision differs")
    if len({(p["model"], p["uuid"]) for p in spec["parts"]}) != 4:
        raise ValueError("duplicate Part")
    return spec


def read_model(path):
    blob = path.read_bytes()
    if blob[:8] != b"TRNSRTS\0" or len(blob) > 32 * 1024 * 1024:
        raise ValueError("trusted model container differs")
    length, = struct.unpack_from(">I", blob, 8)
    if 12 + length > len(blob):
        raise ValueError("truncated model JSON")
    return json.loads(blob[12:12 + length])


def find_part(model, entry):
    def walk(node):
        yield node
        for child in node.get("children", []):
            yield from walk(child)
    matches = [p for p in walk(model["nodes"]) if p.get("uuid") == entry["uuid"]]
    if len(matches) != 1 or matches[0]["type"] != "Part" or matches[0].get("masks"):
        raise ValueError("Part absent, ambiguous or masked")
    part = matches[0]
    if (len(part["mesh"]["verts"]) != entry["vertices"] * 2
            or len(part["mesh"]["indices"]) != entry["triangles"] * 3):
        raise ValueError("real source mesh counts changed")
    return part


def handles(vertices, count=5):
    # Deterministic farthest-point selection; these are laboratory point handles,
    # not bones or weights from the artist's rig.
    chosen = [min(range(len(vertices)), key=lambda i: (vertices[i][1], vertices[i][0], i))]
    while len(chosen) < count:
        chosen.append(max((i for i in range(len(vertices)) if i not in chosen),
                          key=lambda i: (min(math.dist(vertices[i], vertices[j]) for j in chosen), -i)))
    return chosen


def make_case(part, pose):
    raw = list(zip(part["mesh"]["verts"][::2], part["mesh"]["verts"][1::2]))
    lo, hi = ([min(p[k] for p in raw) for k in (0, 1)], [max(p[k] for p in raw) for k in (0, 1)])
    center = [(a + b) / 2 for a, b in zip(lo, hi)]
    unit_size = max(b - a for a, b in zip(lo, hi)) / 8
    vertices = [[(p[k] - center[k]) / unit_size for k in (0, 1)] for p in raw]
    anchors = handles(vertices)
    weights = []
    for i, p in enumerate(vertices):
        if i in anchors:
            weights.append([float(j == anchors.index(i)) for j in range(5)])
        else:
            distances = [math.dist(p, vertices[j]) for j in anchors]
            unscaled = [min(distances) / d for d in distances]
            weights.append([w / sum(unscaled) for w in unscaled])
    transforms = []
    for j, anchor in enumerate(anchors):
        if pose == "identity":
            transforms.append([1, 0, 0, 0, 1, 0])
        elif pose == "affine":
            angle = math.radians(12)
            transforms.append([math.cos(angle), -math.sin(angle), .35, math.sin(angle), math.cos(angle), -.25])
        elif pose in ("local-half", "local-full"):
            # Several distinct local affine motions, blended at 0.5/1 in SDK.
            angle = math.radians((j - 2) * 9)
            c, s = math.cos(angle), math.sin(angle)
            x, y = vertices[anchor]
            transforms.append([c, -s, x - c*x + s*y + .14*(j - 2),
                               s, c, y - s*x - c*y + .10*(2 - j)])
        else:
            raise ValueError("unknown pose")
    indices = part["mesh"]["indices"]
    case = {"vertices": vertices, "faces": [indices[i:i+3] for i in range(0, len(indices), 3)],
            "handles": anchors, "manual_weights": weights, "transforms": transforms, "alpha": 1}
    g.validate_case(case)
    return case, {"center": center, "unit": unit_size, "alpha": .5 if pose == "local-half" else 1}


def physical(vertices, frame):
    return [[v[k] * frame["unit"] + frame["center"][k] for k in (0, 1)] for v in vertices]


def native_binary(report_path, explicit=None):
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if report["result"] not in ("research_executed", "research_executed_with_findings") or report["failures"]:
        raise ValueError("passing P05 core report required")
    for name in ("pilotos/p05-deformacoes/driver.cpp", "pilotos/p05-deformacoes/CMakeLists.txt", "tools/p05_geometry.py"):
        if report["source_sha256"][name] != sha(ROOT / name):
            raise ValueError("P05 native/reference source changed")
    # All previous variants point to the same native host; find its recorded path.
    if explicit is None:
        command = shlex.split(report["steps"]["native-build"]["comando"], posix=not unit.WINDOWS)
        native = Path(command[command.index("--build") + 1])
        explicit = native / ("Release/p05_libigl.exe" if unit.WINDOWS else "p05_libigl")
    if sha(explicit) != report["binary_sha256"]["libigl-manual"]:
        raise ValueError("P05 native binary differs from verified core campaign")
    return explicit.resolve()


def save_png(path, data, width=SIZE, height=SIZE):
    # Lossless encoding of SDK raw RGBA; no external imaging package or resampling.
    if len(data) != width * height * 4:
        raise ValueError("RGBA size")
    def chunk(kind, payload):
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xffffffff)
    rows = b"".join(b"\0" + data[y*width*4:(y+1)*width*4] for y in range(height))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def image_controls(data):
    # Same oracle, genuine render. Ensure blank, translation, channel swap and
    # alpha corruption are detected; an empty or off-screen render cannot pass.
    rows = [data[i:i+SIZE*4] for i in range(0, len(data), SIZE*4)]
    shift = b"".join(b"\0" * 32*4 + row[:-32*4] for row in rows)
    swapped, alpha = bytearray(data), bytearray(data)
    for p in range(0, len(data), 4):
        swapped[p], swapped[p+2] = data[p+2], data[p]
        alpha[p+3] = 0
    candidates = {"blank": bytes(len(data)), "shift32": shift,
                  "red_blue_swap": bytes(swapped), "zero_alpha": bytes(alpha)}
    return [{"id": key, "detected": not compare_rgba(data, value, SIZE, SIZE)["aprovado"]}
            for key, value in candidates.items()]


def verified_sdk():
    selected = {d["name"]: d for d in pinned.load_lock(ROOT / "BASE.lock")["dub_dependencies"]}
    for name in unit.PACKAGES:
        if not pinned.checkout_matches(ROOT / ".deps" / name, selected[name]):
            raise ValueError("SDK dependency cache differs: " + name)
    return selected


def verified_models(directory, allow_download):
    directory.mkdir(parents=True, exist_ok=True)
    supplied = [directory / n for n in models.MODELS if (directory / n).is_file()]
    if len(supplied) != 2 and not allow_download:
        raise ValueError("verified Aka/Midori required; downloads need --prepare-deps")
    found, notes = models.fetch_models(directory, supplied)
    if len(found) != 2 or notes:
        raise ValueError("official model download/hash verification failed: " + str(notes))
    for path in found:
        os.chmod(path, 0o444)
    return found


def build_host(work, source_name, step):
    binary = work / (source_name + (".exe" if unit.WINDOWS else ""))
    command = unit.build_command(binary, ROOT / ".deps", False)
    sources = {str(p) for p in unit.SOURCES.glob("*.d")}
    command = [x for x in command if x not in sources] + [f"-I{ROOT / 'pilotos/p05-deformacoes'}",
        str(ROOT / ("pilotos/p05-deformacoes/" + source_name + ".d"))]
    if unit.WINDOWS:
        command += ["-Luser32.lib", "-Lgdi32.lib"]
    step(source_name + "-build", command)
    return binary


def prepare_mesa(work, enabled, step, archive_source=None):
    if not enabled:
        return None
    if not unit.WINDOWS:
        raise ValueError("--mesa prepares Windows WGL only")
    archive = archive_source if archive_source and archive_source.is_file() else work / "mesa.7z"
    if not archive.is_file():
        urllib.request.urlretrieve(windows.MESA_URL, archive)
    if sha(archive) != windows.MESA_SHA256:
        raise ValueError("pinned Windows Mesa archive hash differs")
    step("mesa-extract", ["7z", "e", "-y", f"-o{work}", str(archive)]
         + [f"x64\\{d}" for d in windows.MESA_DLLS])
    for name in windows.MESA_DLLS:
        if not (work/name).is_file():
            raise ValueError("Mesa DLL absent")
    return sha(archive)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "run"))
    parser.add_argument("--work", type=Path, default=ROOT / "build/p05/visual/campaign")
    parser.add_argument("--models", type=Path, default=ROOT / "build/p05/visual/models")
    parser.add_argument("--core-report", type=Path, default=ROOT / "artifacts/p05.json")
    parser.add_argument("--native-host", type=Path)
    parser.add_argument("--prepare-deps", action="store_true")
    parser.add_argument("--mesa", action="store_true", help="Windows CI software GL, existing pinned Mesa")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/p05-visual.json")
    args = parser.parse_args(argv)
    spec = load_spec()
    if args.command == "check":
        print(json.dumps({"result": "visual_spec_checked", "parts": len(spec["parts"]), "stage_complete": False}))
        return 0
    if args.work.exists():
        parser.error("fresh work directory required")
    args.work = args.work.resolve(); args.work.mkdir(parents=True)
    report = {"schema_version": 1, "stage": "P05", "scope": spec["scope"],
              "source_commit": pinned.git(ROOT, "rev-parse", "HEAD"), "spec_sha256": sha(SPEC),
              "stage_complete": False, "production_dependencies_approved": False,
              "source_sha256": {p: sha(ROOT/p) for p in ("tools/p05_visual.py", "pilotos/p05-deformacoes/visual_host.d", "tools/a06_roundtrip.py", "BASE.lock") + SHARED_SOURCES},
              "models_commit": spec["models_commit"], "license": spec["license"], "attribution": spec["attribution"],
              "steps": {}, "models": [], "cases": [], "controls": [], "findings": [], "failures": [],
              "limits": ["Isolated diffuse textured Parts, neutral material; original masks, hierarchy, artist parameter rig/physics not replayed.",
                         "Five point handles and weights are controlled laboratory inputs, not artist bones/weights.",
                         "Mesa software render tests; no real GPU, editor UI, Session, FK/IK, installer or clean Windows qualification.",
                         "M13 compares same context/driver; no cross-GPU byte identity or visual quality winner claimed."]}
    def step(name, command, timeout=900, env=None):
        entry = abi.run_logged(command, args.work / "logs" / (name + ".log"), timeout=timeout, env=env)
        report["steps"][name] = {"exit": entry["codigo_saida"], "seconds": entry["segundos"],
                               "log_sha256": sha(args.work / "logs" / (name + ".log"))}
        if entry["codigo_saida"]:
            # Bounded process diagnostic, not a complete CI job log or dump of
            # environment/commands. Makes a failed render independently diagnosable.
            detail = entry["saida"].strip()[-1536:]
            report["steps"][name]["diagnostic"] = detail
            raise RuntimeError(name + " failed: " + detail)
    try:
        if core.gate()["unmet"]:
            raise ValueError("P05 predecessors not complete")
        native = native_binary(args.core_report, args.native_host)
        selected = verified_sdk()
        report["sdk_commit"] = selected["inochi2d"]["commit"]
        report["core_report_sha256"] = sha(args.core_report)
        core_provenance = json.loads(args.core_report.read_text(encoding="utf-8"))
        report["dependencies"] = core_provenance["dependencies"]
        report["original_dependencies"] = core_provenance["original_dependencies"]
        report["native_binary_sha256"] = sha(native)
        found = verified_models(args.models, args.prepare_deps)
        binary = build_host(args.work, "visual_host", step)
        report["visual_binary_sha256"] = sha(binary)
        if args.mesa:
            report["mesa_archive_sha256"] = prepare_mesa(args.work, True, step)
        env = dict(os.environ, LIBGL_ALWAYS_SOFTWARE="1", GALLIUM_DRIVER="llvmpipe")
        for model in found:
            before = sha(model); content = read_model(model)
            request = {"protocol": "P05_VISUAL_V1", "cases": []}
            metadata = []
            native_results = {}
            for entry in (p for p in spec["parts"] if p["model"] == model.name):
                part = find_part(content, entry)
                for pose in spec["poses"]:
                    case, frame = make_case(part, pose)
                    for mode in MODES:
                        variant = "libigl-" + mode
                        invocation = subprocess.run([str(native), mode], input=g.encode_case(case, variant), capture_output=True, timeout=30)
                        if invocation.returncode:
                            # A real mesh may violate harmonic positivity. Never
                            # normalize this away or count a missing render as pass.
                            if mode == "harmonic4-component" and any(m.get("raw_harmonic_invalid") for m in metadata if m["part"] == entry["id"] and m["pose"] == pose):
                                report["findings"].append({"part": entry["id"], "pose": pose, "variant": variant,
                                    "rendered": False, "reason": invocation.stderr[:512].decode(errors="replace")})
                                continue
                            raise ValueError("native host failed for " + entry["id"] + "/" + mode)
                        result = g.decode_result(invocation.stdout)
                        native_results[entry["id"], pose, mode] = result
                        audit = g.weights_check(result["weights"], len(case["vertices"]), 5)
                        if not audit["valid"]:
                            if mode != "harmonic":
                                raise ValueError("invalid non-harmonic weights")
                            metadata.append({"part": entry["id"], "pose": pose, "raw_harmonic_invalid": True})
                            report["findings"].append({"part": entry["id"], "pose": pose, "variant": variant,
                                "rendered": False, "reason": "invalid raw harmonic weights", "weights": audit})
                            continue
                        expected = g.reference_pose(case, result["weights"])
                        error = g.max_error(expected, result["vertices"])
                        if error > 1e-9:
                            raise ValueError("C++ LBS differs from independent scalar oracle")
                        raw_mode = "idw4" if mode == "idw4-component" else "harmonic"
                        audit_full = core.evaluate(case, variant, result,
                            native_results.get((entry["id"], pose, raw_mode)) if mode.endswith("-component") else None)
                        if not audit_full["contract_valid"]:
                            raise ValueError("real mesh weight solver contract failed: " + entry["id"] + "/" + mode)
                        id_ = entry["id"] + "-" + pose + "-" + mode
                        request["cases"].append({"id": id_, "uuid": entry["uuid"], "alpha": frame["alpha"],
                            "unit": frame["unit"], "target": physical(result["vertices"], frame),
                            "reference": physical(expected, frame), "center": frame["center"],
                            "zoom": SIZE / (12 * frame["unit"])})
                        blended = dict(case, alpha=frame["alpha"])
                        metadata.append({"id": id_, "part": entry["id"], "model": model.name, "pose": pose, "variant": variant,
                            "uuid": entry["uuid"], "vertices": len(case["vertices"]), "triangles": len(case["faces"]),
                            "handles": case["handles"], "alpha": frame["alpha"], "weights": audit,
                            "cpp_reference_error": error, "solver_audit": audit_full,
                            "geometry": g.geometry(case, g.reference_pose(blended, result["weights"]))})
            folder = args.work / model.stem; folder.mkdir()
            path = folder / "request.json"; path.write_text(json.dumps(request, allow_nan=False), encoding="utf-8")
            if model == found[0]:
                bad_alpha = copy.deepcopy(request); bad_alpha["cases"][0]["alpha"] = 1.1
                bad_id = copy.deepcopy(request); bad_id["cases"][0]["id"] = "../escape"
                bad_count = copy.deepcopy(request); bad_count["cases"][0]["target"] = []
                bad_uuid = copy.deepcopy(request); bad_uuid["cases"][0]["uuid"] = True
                duplicate = copy.deepcopy(request); duplicate["cases"] = [request["cases"][0]] * 2
                bad_inputs = {
                    "version": json.dumps(dict(request, protocol="P05_VISUAL_V2")).encode(),
                    "alpha": json.dumps(bad_alpha).encode(), "unsafe_id": json.dumps(bad_id).encode(),
                    "vertex_count": json.dumps(bad_count).encode(), "uuid_bool": json.dumps(bad_uuid).encode(),
                    "duplicate_id": json.dumps(duplicate).encode(), "truncated": b'{"protocol":',
                    "byte_limit": b" " * (4 * 1024 * 1024 + 1)}
                for control, payload in bad_inputs.items():
                    malformed = args.work / ("invalid-" + control + ".json"); malformed.write_bytes(payload)
                    destination = args.work / ("invalid-" + control)
                    probe = subprocess.run([str(binary), str(model.resolve()), str(malformed), str(destination)],
                                           capture_output=True, timeout=20, env=env)
                    detected = probe.returncode == 2 and not probe.stdout and 0 < len(probe.stderr) <= 1024 and not destination.exists()
                    report["controls"].append({"id": "protocol-" + control, "detected": detected, "exit": probe.returncode})
                    if not detected:
                        raise ValueError("visual protocol control failed: " + control)
            step(model.stem + "-render", [str(binary), str(model.resolve()), str(path), str(folder)], timeout=600, env=env)
            observed = json.loads((folder / "host.json").read_text(encoding="utf-8"))
            if observed.get("protocol") != "P05_VISUAL_RESULT_V1" or not observed["source_state_unchanged"] or (observed["width"], observed["height"]) != (SIZE, SIZE):
                raise ValueError("visual host protocol/context differs")
            valid_meta = [m for m in metadata if "id" in m]
            if [c["id"] for c in observed["cases"]] != [c["id"] for c in valid_meta]:
                raise ValueError("visual result IDs/order differ")
            for entry, actual in zip(valid_meta, observed["cases"]):
                buffers = {kind: (folder / (entry["id"] + "-" + kind + ".rgba")).read_bytes()
                           for kind in ("reference", "binding", "reopened")}
                comparisons = {kind: compare_rgba(buffers["reference"], buffers[kind], SIZE, SIZE)
                               for kind in ("binding", "reopened")}
                mode = entry["variant"].removeprefix("libigl-")
                baseline_id = entry["part"] + "-" + entry["pose"] + "-manual"
                baseline = (folder / (baseline_id + "-reference.rgba")).read_bytes()
                differences = {"manual": compare_rgba(baseline, buffers["reference"], SIZE, SIZE)}
                if mode.endswith("-component"):
                    raw_mode = "idw4" if mode == "idw4-component" else "harmonic"
                    raw_id = entry["part"] + "-" + entry["pose"] + "-" + raw_mode
                    differences[raw_mode] = compare_rgba((folder / (raw_id + "-reference.rgba")).read_bytes(),
                                                        buffers["reference"], SIZE, SIZE)
                accepted = (all(m["aprovado"] for m in comparisons.values())
                            and actual["normalized_coordinate_error"] <= spec["normalized_coordinate_tolerance"]
                            and all(actual[k] is True for k in ("mesh_uv_origin_indices_uuid_preserved", "texture_pixels_preserved", "inp_state_equal")))
                snapshots = {}
                for kind, data in buffers.items():
                    png = folder / (entry["id"] + "-" + kind + ".png")
                    save_png(png, data)
                    snapshots[kind] = {"file": model.stem + "/" + png.name, "png_sha256": sha(png),
                                       "rgba_sha256": hashlib.sha256(data).hexdigest()}
                report["cases"].append(dict(entry, sdk=actual, m13=comparisons, images=snapshots,
                                          visual_difference_only=differences, accepted=accepted))
                if entry["geometry"]["bad_faces"] or not entry["weights"]["within_four_influences"]:
                    report["findings"].append({"part": entry["part"], "pose": entry["pose"], "variant": entry["variant"],
                        "reason": "geometry/influence limit", "geometry": entry["geometry"], "weights": entry["weights"]})
                if not accepted:
                    report["failures"].append(entry["id"] + ": visual or persistence check failed")
                if entry["pose"] == "identity" and entry["variant"] == "libigl-manual":
                    controls = image_controls(buffers["reference"])
                    report["controls"] += [dict(c, part=entry["part"]) for c in controls]
                    if not all(c["detected"] for c in controls):
                        report["failures"].append(entry["part"] + ": insensitive image control")
            after = sha(model)
            report["models"].append({"file": model.name, "sha256_before": before, "sha256_after": after,
                                     "original_preserved": before == after, "renderer": observed["renderer"]})
            if before != after:
                raise ValueError("original fixture modified")
        # Contact sheet contains unmodified SDK pixels; rows = VR01..VR04,
        # columns = neutral/manual, local/manual, local/harmonic, local/harmonic4.
        sheet = bytearray(SIZE*4 * SIZE*4 * 4)
        for row, part in enumerate(spec["parts"]):
            for col, (pose, mode) in enumerate((("identity", "manual"), ("local-full", "manual"),
                                                ("local-full", "harmonic"), ("local-full", "harmonic4-component"))):
                image = args.work / Path(part["model"]).stem / (part["id"] + "-" + pose + "-" + mode + "-reference.rgba")
                if not image.exists():
                    continue # Unavailable solver data stays transparent, never synthesized.
                data = image.read_bytes()
                for y in range(SIZE):
                    start = ((row*SIZE + y)*SIZE*4 + col*SIZE)*4
                    sheet[start:start+SIZE*4] = data[y*SIZE*4:(y+1)*SIZE*4]
        save_png(args.work / "comparison-sheet.png", sheet, SIZE*4, SIZE*4)
        report["contact_sheet"] = {"file": "comparison-sheet.png", "sha256": sha(args.work / "comparison-sheet.png"),
            "rows": [p["id"] for p in spec["parts"]],
            "columns": ["identity-manual", "local-full-manual", "local-full-harmonic", "local-full-harmonic4-component"]}
        report["result"] = "incomplete" if report["failures"] else "research_executed_with_findings" if report["findings"] else "research_executed"
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError) as error:
        report["result"] = "incomplete"; report["failures"].append(str(error))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"result": report["result"], "rendered_cases": len(report["cases"]),
                      "comparisons": len(report["cases"]) * 2, "controls": len(report["controls"]),
                      "findings": len(report["findings"]), "failures": report["failures"], "stage_complete": False}, ensure_ascii=False))
    return int(bool(report["failures"]))


if __name__ == "__main__":
    sys.exit(main())
