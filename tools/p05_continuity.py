#!/usr/bin/env python3
"""Measure weight editing discontinuities and SDK parameter sweeps for P05/R08.

SPDX-License-Identifier: BSD-2-Clause
"""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys

import p05_deformations as core
import p05_geometry as geometry
import p05_references as references
import p05_visual as visual
import p05_weight_edits as edits
import pinned_deps
from p05_smoothing import unphysical, verified_visual_report

ROOT = Path(__file__).resolve().parents[1]
EPSILONS = (.01, .0001, .000001)
DELTAS = (*(-epsilon for epsilon in EPSILONS), 0., *reversed(EPSILONS))
POSE_SAMPLES = tuple(i / 32 for i in range(33)) + tuple(i / 32 for i in range(31, -1, -1))
TRANSLATION = .75
COORDINATE_TOLERANCE = 2e-5
IMAGE_ORDER = ("tie-left", "tie-right", "edit-start", "edit-zero", "edit-end", "pose")
SOURCES = (
    "BASE.lock", "tools/p05_continuity.py", "tools/p05_weight_edits.py", "tools/p05_geometry.py",
    "tools/p05_deformations.py", "tools/p05_references.py", "tools/p05_visual.py", "tools/p05_smoothing.py",
    "tools/a06_roundtrip.py", "pilotos/p05-deformacoes/references.mjs",
    "pilotos/p05-deformacoes/driver.cpp", "pilotos/p05-deformacoes/visual_host.d",
    "docs/p05/referencias.json", "tests/p05/visual_cases.json",
) + visual.SHARED_SOURCES


def require(condition, message):
    if not condition:
        raise ValueError(message)


def original_references(command):
    def operation(library, name, rows, **options):
        request = dict(library=library, op=name, handles=5, rows=rows, **options)
        result = subprocess.run(command, input=references.request(request, 1), capture_output=True, timeout=10)
        if result.returncode:
            raise ValueError("pinned reference failed: " + result.stderr[:512].decode(errors="replace"))
        return references.decode(result.stdout, len(rows), 5, 1)

    tie_rows = [[.26, .25, .23, .13 + delta, .13 - delta] for delta in DELTAS]
    sparse = [list(enumerate(row)) for row in tie_rows]
    rigby = operation("rigby2d", "normalize", sparse, keep_order=True)
    openbone = operation("openbone", "normalize", sparse)
    start = [[[index, weight] for index, weight in enumerate(edits.START) if weight > 0]]
    crossing = edits.START[3] / (1 + edits.START[3])
    painted = []
    for delta in (-EPSILONS[-1], EPSILONS[-1]):
        result = operation("rigby2d", "paint", start, points=[[0, 0]], center=[0, 0], radius=1,
                           strength=crossing + delta, bone=4)
        require(result["changed_indices"] == [0], "paint must touch the test vertex")
        painted.append(result["weights"][0])
    set_full = operation("openbone", "set", start, bone=4, value=.1, locked=list(edits.LOCKED))
    zero_rows = [[[0, 0], [1, 0]], []]
    unbound_rigby = operation("rigby2d", "normalize", zero_rows)["weights"]
    unbound_openbone = operation("openbone", "normalize", zero_rows)["weights"]
    require(unbound_rigby == [[1, 0, 0, 0, 0], [0]*5] and unbound_openbone == [[0]*5, [0]*5],
            "unbound behavior differs from the previous reference campaign")
    require(set_full["return_values"] == [True] and sum(w > 0 for w in set_full["weights"][0]) == 5,
            "original setInfluence capacity finding differs")
    require(all(set_full["weights"][0][i] == edits.START[i] for i in edits.LOCKED), "setInfluence lock finding differs")
    return tie_rows, rigby["weights"], openbone["weights"], {
        "rigby_paint_strengths": [crossing - EPSILONS[-1], crossing + EPSILONS[-1]],
        "rigby_paint_weights": painted,
        "rigby_paint_locked_index_changes": [[row[i] - edits.START[i] for i in edits.LOCKED] for row in painted],
        "openbone_set_when_full": set_full["weights"][0],
        "rigby_zero_and_empty": unbound_rigby,
        "openbone_zero_and_empty": unbound_openbone,
    }


def refusal_controls():
    scenarios = (
        (edits.START, 0, .1, edits.LOCKED, "target_locked"),
        (edits.START, 4, .1, edits.LOCKED, "influence_limit"),
        (edits.START, 3, .6, edits.LOCKED, "locked_budget"),
        ((.4, .6, 0., 0., 0.), 1, .2, (0,), "no_unlocked_recipient"),
        ((0., 0., 0., 0., 0.), 4, .1, (), "unbound"),
    )
    results = []
    for row, target, value, locked, expected in scenarios:
        after, reason = edits.edit_weight(row, target, value, locked)
        require(after == row and reason == expected, "refused edit changed the original")
        results.append({"reason": reason, "before": row, "after": after})
    return results


def native_pose(native, case, weights):
    request = dict(case, manual_weights=weights)
    result = subprocess.run([str(native), "manual"], input=geometry.encode_case(request, "libigl-manual"),
                            capture_output=True, timeout=30, check=True)
    posed = geometry.decode_result(result.stdout)
    expected = geometry.reference_pose(request, weights)
    error = geometry.max_error(expected, posed["vertices"])
    require(error <= 1e-9 and geometry.max_error(weights, posed["weights"]) <= 1e-12,
            "native LBS diverges from scalar pose or supplied weights")
    return posed["vertices"], error


def render_case(entry, frame, name, target, alpha=1, samples=None):
    target = visual.physical(target, frame)
    case = {"id": "R08-" + entry["id"] + "-" + name, "uuid": entry["uuid"], "alpha": alpha,
            "unit": frame["unit"], "center": frame["center"], "zoom": visual.SIZE / (12 * frame["unit"]),
            "target": target, "reference": target}
    if samples is not None:
        case["sample_alphas"] = samples
    return case


def plan_part(native, model, entry, original):
    part = visual.find_part(model, entry)
    case, frame = visual.make_case(part, "local-full")
    weights = geometry.inverse_distance(case, components_only=True)
    end, native_error = native_pose(native, case, weights)
    controlled = dict(case, transforms=[[1, 0, shift, 0, 1, 0] for shift in (0, 0, 0, TRANSLATION, -TRANSLATION)])
    vertex = min((i for i in range(len(weights)) if i not in case["handles"]),
                 key=lambda i: (math.hypot(*case["vertices"][i]), i))
    poses = {}
    def pose(row, project=False):
        nonlocal native_error
        matrix = list(weights)
        matrix[vertex] = row
        if project:
            matrix, _ = geometry.project_four(case, matrix)
        chosen = matrix[vertex]
        points, error = native_pose(native, controlled, matrix)
        native_error = max(native_error, error)
        return points, chosen

    ties = {}
    for name, rows in zip(("local_top_four", "rigby_top_four", "openbone_normalize"), original[:3]):
        results = [pose(row, project=name == "local_top_four") for row in rows]
        poses[name] = [vertices for vertices, _ in results]
        jumps = []
        for epsilon in EPSILONS:
            left = results[DELTAS.index(-epsilon)][0][vertex]
            right = results[DELTAS.index(epsilon)][0][vertex]
            jump = math.dist(left, right)
            expected = (4 * TRANSLATION * epsilon if name == "openbone_normalize" else
                        2 * TRANSLATION * (.13 + epsilon) / (.87 + epsilon))
            require(abs(jump - expected) <= 1e-9, "tie sweep differs from analytic translation")
            jumps.append({"epsilon": epsilon, "distance": jump, "viewport_pixels": jump * visual.SIZE / 12})
        ties[name] = {"jumps": jumps, "weights": [row for _, row in results],
                      "max_influences": max(sum(w > 0 for w in row) for _, row in results)}
    near_left, near_right = (poses["local_top_four"][DELTAS.index(sign * EPSILONS[-1])] for sign in (-1, 1))

    progression = edits.replacement_sweep()
    progression_poses = []
    for index, row in enumerate(progression):
        require(all(row[i] == edits.START[i] for i in edits.LOCKED), "locked weight drift")
        require(abs(math.fsum(row) - 1) <= .001 and all(w >= 0 for w in row) and sum(w > 0 for w in row) <= 4,
                "edited row outside weight contract")
        positions, _ = pose(row)
        base_x, base_y = case["vertices"][vertex]
        expected = [base_x + TRANSLATION * edits.START[3] * (1 - index/8), base_y]
        require(math.dist(positions[vertex], expected) <= 1e-9, "explicit replacement path jumped")
        progression_poses.append(positions)
    painted = [pose(row)[0][vertex] for row in original[3]["rigby_paint_weights"]]
    paint_jump = math.dist(*painted)
    require(paint_jump > .15, "original paint crossing did not reproduce the support change")
    step = max(math.dist(left[vertex], right[vertex]) for left, right in zip(progression_poses, progression_poses[1:]))
    requests = [render_case(entry, frame, name, target) for name, target in zip(
        IMAGE_ORDER[:-1], (near_left, near_right, progression_poses[0], progression_poses[8], progression_poses[-1]))]
    requests.append(render_case(entry, frame, "pose", end, alpha=.5, samples=POSE_SAMPLES))
    data = {"part": entry["id"], "uuid": entry["uuid"], "edited_vertex": vertex, "native_max_error": native_error,
            "tie": ties, "rigby_paint_jump": paint_jump, "edit_weights": progression,
            "edit_vertex_positions": [positions[vertex] for positions in progression_poses], "edit_max_step": step,
            "edit_max_bad_faces": max(geometry.geometry(case, positions)["bad_faces"] for positions in progression_poses)}
    return requests, data, case, frame, weights


def measure_sweep(positions, case, frame, weights):
    require(len(positions) == len(POSE_SAMPLES), "incorrect number of sampled SDK poses")
    snapshots = [unphysical(row, frame) for row in positions]
    expected = [geometry.reference_pose(dict(case, alpha=alpha), weights) for alpha in POSE_SAMPLES]
    error = max(geometry.max_error(a, b) for a, b in zip(snapshots, expected))
    reverse_error = max(geometry.max_error(a, b) for a, b in zip(snapshots, reversed(snapshots)))
    require(error <= COORDINATE_TOLERANCE and reverse_error == 0, "SDK sample drift or discontinuity")
    flags = [geometry.geometry(case, row) for row in snapshots[:33]]
    return {"samples": len(snapshots), "max_reference_error": error, "max_reverse_error": reverse_error,
            "forward_samples_with_inversions": sum(v["inverted_faces"] > 0 for v in flags),
            "forward_samples_with_collapses": sum(v["collapsed_faces"] > 0 for v in flags),
            "max_step": max(math.dist(a, b) for left, right in zip(snapshots, snapshots[1:]) for a, b in zip(left, right))}


def run_model(path, parts, native, host, work, original, report):
    model = visual.read_model(path)
    before = visual.sha(path)
    plans = [plan_part(native, model, entry, original) for entry in parts]
    entries = [entry for plan in plans for entry in plan[0]]
    folder = work / path.stem
    folder.mkdir()
    request = {"protocol": "P05_VISUAL_V1", "cases": entries}
    request_file = folder / "request.json"
    request_file.write_text(json.dumps(request, allow_nan=False), encoding="utf-8")
    env = dict(os.environ, LIBGL_ALWAYS_SOFTWARE="1", GALLIUM_DRIVER="llvmpipe")
    def invoke(source, output, timeout):
        return subprocess.run([str(host), str(path.resolve()), str(source), str(output)],
                              capture_output=True, timeout=timeout, env=env)

    if not report["sample_protocol_controls"]:
        for label, value in (("empty", []), ("count", [0]*66), ("range", [1.1]), ("boolean", [True])):
            entry = dict(entries[-1], sample_alphas=value)
            source = folder / ("invalid-" + label + ".json")
            source.write_text(json.dumps(dict(request, cases=[entry])), encoding="utf-8")
            target = folder / ("invalid-" + label)
            result = invoke(source, target, 20)
            require(result.returncode == 2 and not result.stdout and 0 < len(result.stderr) <= 1024
                    and not target.exists(), "pose sample input accepted: " + label)
            report["sample_protocol_controls"].append({"id": label, "exit": result.returncode})
    rendered = invoke(request_file, folder, 600)
    if rendered.returncode:
        raise ValueError("SDK rendering failed: " + rendered.stderr[-1024:].decode(errors="replace"))
    raw = folder / "host.json"
    result = json.loads(raw.read_text(encoding="utf-8"))
    require(result["protocol"] == "P05_VISUAL_RESULT_V1" and result["source_state_unchanged"] is True
            and (result["width"], result["height"]) == (visual.SIZE, visual.SIZE)
            and [entry["id"] for entry in entries] == [item["id"] for item in result["cases"]],
            "unexpected renderer result")
    by_id = {item["id"]: item for item in result["cases"]}
    for requests, data, case, frame, weights in plans:
        buffers = {}
        data["fidelity"] = []
        for name, entry in zip(IMAGE_ORDER, requests):
            item = by_id[entry["id"]]
            require(item["uuid"] == entry["uuid"] and all(item[key] is True for key in
                    ("mesh_uv_origin_indices_uuid_preserved", "texture_pixels_preserved", "inp_state_equal")),
                    "SDK state or geometry changed")
            reference, binding, reopened = [
                (folder / (entry["id"] + "-" + kind + ".rgba")).read_bytes()
                for kind in ("reference", "binding", "reopened")
            ]
            fidelity = [visual.compare_rgba(reference, image, visual.SIZE, visual.SIZE) for image in (binding, reopened)]
            coordinate_error = item["normalized_coordinate_error"]
            require(all(metric["aprovado"] for metric in fidelity)
                    and geometry.number(coordinate_error) and 0 <= coordinate_error <= COORDINATE_TOLERANCE,
                    "render or INP fidelity failed")
            data["fidelity"].append({"name": name, "comparisons": fidelity})
            buffers[name] = binding
            if name == "pose":
                data["pose_sweep"] = measure_sweep(item["sample_positions"], case, frame, weights)
        data["tie_pixels"] = visual.compare_rgba(buffers["tie-left"], buffers["tie-right"], visual.SIZE, visual.SIZE)
        report["parts"].append(data)
        yield [buffers[name] for name in IMAGE_ORDER]
    after = visual.sha(path)
    require(before == after, "fixture changed")
    report["models"].append({"file": path.name, "sha256_before": before, "sha256_after": after,
                             "renderer": result["renderer"], "host_json_sha256": visual.sha(raw)})


def contact_sheet(rows, target):
    size = visual.SIZE
    width, height = len(IMAGE_ORDER) * size, len(rows) * size
    pixels = bytearray()
    for row in rows:
        for y in range(size):
            for data in row:
                pixels.extend(data[y*size*4:(y+1)*size*4])
    visual.save_png(target, pixels, width, height)
    return {"file": target.name, "sha256": visual.sha(target), "columns": IMAGE_ORDER}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core-report", type=Path, default=ROOT / "artifacts/p05.json")
    parser.add_argument("--native-host", type=Path)
    parser.add_argument("--visual-report", type=Path, default=ROOT / "artifacts/p05-visual.json")
    parser.add_argument("--visual-work", type=Path, default=ROOT / "build/p05/visual/campaign")
    parser.add_argument("--models", type=Path, default=ROOT / "build/p05/visual/models")
    parser.add_argument("--reference-cache", type=Path, default=ROOT / "build/p05/references/deps")
    parser.add_argument("--work", type=Path, default=ROOT / "build/p05/continuity/campaign")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/p05-continuity.json")
    args = parser.parse_args(argv)
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=False)
    spec = visual.load_spec()
    report = {"schema_version": 1, "stage": "P05", "audit": "R08", "stage_complete": False,
              "production_dependencies_approved": False, "source_commit": pinned_deps.git(ROOT, "rev-parse", "HEAD"),
              "source_sha256": {path: visual.sha(ROOT / path) for path in SOURCES},
              "license": spec["license"], "attribution": spec["attribution"], "models_commit": spec["models_commit"],
              "models": [], "parts": [], "failures": [], "sample_protocol_controls": []}
    try:
        require(spec["normalized_coordinate_tolerance"] == COORDINATE_TOLERANCE, "visual coordinate tolerance changed")
        require(not core.gate()["unmet"], "P05 predecessors incomplete")
        existing = verified_visual_report(args.visual_report)
        host = args.visual_work.resolve() / ("visual_host.exe" if visual.unit.WINDOWS else "visual_host")
        require(visual.sha(host) == existing["visual_binary_sha256"], "visual host binary changed")
        if "mesa_archive_sha256" in existing:
            require(visual.sha(host.parent / "mesa.7z") == existing["mesa_archive_sha256"] == visual.windows.MESA_SHA256,
                    "Windows Mesa archive changed")
        native = visual.native_binary(args.core_report, args.native_host)
        require(visual.sha(native) == existing["native_binary_sha256"], "visual campaign used a different native host")
        sdk = visual.verified_sdk()
        catalog = json.loads(references.CATALOG.read_text(encoding="utf-8"))
        command, paths = references.reference_command(catalog, args.reference_cache, False)
        report.update(sdk_commit=sdk["inochi2d"]["commit"], dependencies=existing["dependencies"],
                      references=[{key: ref[key] for key in ("name", "commit", "tree", "module", "license_spdx")}
                                  for ref in catalog["references"]],
                      node={"version": catalog["node_version"], "binary_sha256": visual.sha(Path(command[0]).resolve())},
                      binaries={"native": visual.sha(native), "visual": visual.sha(host)},
                      visual_report_sha256=visual.sha(args.visual_report), core_report_sha256=visual.sha(args.core_report))
        original = original_references(command)
        references.check_clean_references(paths)
        report["reference_edits"] = original[3]
        report["refused_edits"] = refusal_controls()
        rows = []
        for path in visual.verified_models(args.models, False):
            parts = [entry for entry in spec["parts"] if entry["model"] == path.name]
            rows.extend(run_model(path, parts, native, host, work, original, report))
        require(len(rows) == 4 and len(report["models"]) == 2, "missing model or Part")
        report["contact_sheet"] = contact_sheet(rows, work / "comparison-sheet.png")
        report["contact_sheet"]["rows"] = [part["part"] for part in report["parts"]]
        report["result"] = "verified_with_weight_policy_findings"
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError) as error:
        report["result"] = "incomplete"
        # No commands, environment dumps or absolute paths in the numeric report.
        detail = str(error) if isinstance(error, (ValueError, RuntimeError, KeyError)) else type(error).__name__
        report["failures"].append(detail[:512])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    args.output.write_text(payload, encoding="utf-8")
    print(json.dumps({"result": report["result"], "parts": len(report["parts"]),
                      "samples": sum(p["pose_sweep"]["samples"] for p in report["parts"]),
                      "sample_protocol_controls": len(report["sample_protocol_controls"]), "failures": report["failures"]}))
    return int(bool(report["failures"]))


if __name__ == "__main__":
    sys.exit(main())
