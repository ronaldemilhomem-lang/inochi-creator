#!/usr/bin/env python3
"""P04 preparation: pinned, isolated comparison; never selects a production engine.

SPDX-License-Identifier: BSD-2-Clause. Standard library only. All external headers
stay under build/, with licenses unchanged; no change to BASE.lock or the editor.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import statistics
import subprocess
import time

import abi_pilot as abi
import pinned_deps as pinned
import run_unit_tests as unit
from p04_geometry import MAX_TRIANGLES, MAX_VERTICES, alpha_mask, flatten, hull_case, mask_tga, validate_case, validate_mesh

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "docs/p04/candidatos.json"
CORPUS = ROOT / "tests/p04/corpus.json"
MAX_IO = 1048576
METHODS = ("mImport", "mExport", "regen", "regenConnections", "this", "import_", "export_", "reset", "refresh", "remove", "getBounds", "autoTriangulate")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def notice_sha(path, normalization):
    if normalization != "lf":
        raise ValueError("unsupported notice normalization")
    # Root LICENSE may be checked out as CRLF. Only line-ending representation
    # changes; copyright, terms and every other byte remain checked.
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def safe_path(base, relative):
    path = (base / relative).resolve()
    if not path.is_relative_to(base.resolve()) or Path(relative).is_absolute():
        raise ValueError("path outside research cache")
    return path


def catalog_check(catalog):
    if catalog.get("stage") != "P04" or catalog.get("stage_complete") is not False or catalog.get("production_dependencies_approved") is not False:
        raise ValueError("research must not approve stage or dependencies")
    if set(c["name"] for c in catalog["candidates"]) != {"CDT", "earcut"} or len(catalog["candidates"]) != 2:
        raise ValueError("missing/duplicate candidate")
    original = catalog["original"]
    if sha(safe_path(ROOT, original["file"])) != original["sha256"]:
        raise ValueError("original source changed; explicit review required")
    if not original.get("license_files"):
        raise ValueError("original notices missing")
    for entry in original["license_files"]:
        if notice_sha(safe_path(ROOT, entry["file"]), entry["hash_normalization"]) != entry["sha256"]:
            raise ValueError("original license/notice changed")
    for candidate in catalog["candidates"]:
        if not re.fullmatch(r"https://github.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", candidate["repository"]):
            raise ValueError("unsupported source repository")
        if any(not re.fullmatch(r"[0-9a-f]{40}", candidate[k]) for k in ("commit", "tree")):
            raise ValueError("candidate must use exact commit/tree")
        if candidate["use"] != "isolated_research_only" or not candidate.get("license_spdx") or not candidate.get("license_files") or not candidate.get("header_files"):
            raise ValueError("candidate scope/license/source missing")
        paths = set()
        for entry in candidate["license_files"] + candidate["header_files"]:
            safe_path(ROOT / "build/p04/cache", entry["file"])
            if not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]):
                raise ValueError("unfixed header/license")
            if entry["file"] in paths:
                raise ValueError("duplicate mapped file")
            paths.add(entry["file"])


def load_corpus():
    corpus = json.loads(CORPUS.read_text())
    if corpus["canvas"] != [64, 64] or len(corpus["cases"]) != 10:
        raise ValueError("research corpus changed")
    ids = [c["id"] for c in corpus["cases"]]
    if ids != [f"PM{i:02}" for i in range(1, 11)]:
        raise ValueError("missing/reordered corpus ID")
    for case in corpus["cases"]:
        validate_case(case)
    return corpus


def gate():
    with (ROOT / "docs/dependencias.csv").open(newline="") as f:
        stages = {r["etapa"]: r for r in csv.DictReader(f)}
    predecessors = stages["P04"]["depende_de"].split(";")
    return {"predecessors": {x: stages[x]["status"] for x in predecessors},
            "unmet": [x for x in predecessors if stages[x]["status"] != "concluido"],
            "stage_status": stages["P04"]["status"], "stage_complete": False,
            "selection_made": False}


def ensure_candidate(candidate, cache, prepare):
    dest = cache / candidate["name"]
    if not (dest / ".git").is_dir():
        if not prepare:
            raise ValueError("cache missing; fetching requires --prepare-deps")
        if dest.exists() and any(dest.iterdir()):
            raise ValueError("refusing to overwrite nonempty cache")
        dest.mkdir(parents=True, exist_ok=True)
        pinned.git(dest, "init", "-q")
        pinned.git(dest, "config", "core.autocrlf", "false")
        pinned.git(dest, "fetch", "-q", "--depth", "1", candidate["repository"], candidate["commit"])
        pinned.git(dest, "-c", "advice.detachedHead=false", "checkout", "-q", "--detach", candidate["commit"])
    if pinned.git(dest, "rev-parse", "HEAD") != candidate["commit"] or pinned.git(dest, "rev-parse", "HEAD^{tree}") != candidate["tree"]:
        raise ValueError("cache commit/tree differs from research catalog")
    if pinned.git(dest, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("candidate cache is dirty")
    for entry in candidate["header_files"] + candidate["license_files"]:
        pinned.git(dest, "ls-files", "--error-unmatch", "--", entry["file"])
        if sha(safe_path(dest, entry["file"])) != entry["sha256"]:
            raise ValueError("candidate header/license hash differs: " + entry["file"])
    return dest


def extract_method(source, name):
    pattern = rf"(?m)^    (?:(?:void|MeshData|IncMesh) )?{re.escape(name)}\([^\n]*\)\s*\{{"
    matches = list(re.finditer(pattern, source))
    if len(matches) != 1:
        raise ValueError("original CPU method missing/ambiguous: " + name)
    match = matches[0]
    end = re.search(r"(?m)^    \}[ \t]*$", source[match.end():])
    if not end:
        raise ValueError("original CPU method ending missing: " + name)
    return source[match.start():match.end() + end.end()]


def original_host(catalog, work):
    source = safe_path(ROOT, catalog["original"]["file"]).read_text()
    notice = source[:source.index("module creator.")]
    helpers = source[source.index("struct MeshVertex {"):source.index("class IncMesh {")]
    methods = {name: extract_method(source, name) for name in METHODS}
    template = (ROOT / "pilotos/p04-malhas/original_host.d.in").read_text()
    generated = template.replace("@@NOTICE@@", notice).replace("@@HELPERS@@", helpers).replace("@@METHODS@@", "\n\n".join(methods.values()))
    path = work / "p04_original.d"
    path.write_text(generated, newline="\n")
    return path, {name: hashlib.sha256(body.encode()).hexdigest() for name, body in methods.items()}


def encode_case(case):
    validate_case(case)
    rows = [f"P04_INPUT_V1 {len(case['components'])}"]
    for component in case["components"]:
        rows.append(f"{len(component['rings'])} {len(component.get('interior', []))}")
        for ring in component["rings"]:
            rows.append(str(len(ring)))
            rows += [f"{x:.17g} {y:.17g}" for x, y in ring]
        rows += [f"{x:.17g} {y:.17g}" for x, y in component.get("interior", [])]
    encoded = ("\n".join(rows) + "\n").encode()
    if len(encoded) > MAX_IO:
        raise ValueError("input byte limit")
    return encoded


def decode_mesh(output):
    if len(output) > MAX_IO:
        raise ValueError("output byte limit")
    tokens = output.decode("ascii").split()
    if len(tokens) < 4 or tokens[0] != "P04_RESULT_V1":
        raise ValueError("invalid output protocol/version")
    n, count, nanos = (int(x) for x in tokens[1:4])
    if not 3 <= n <= MAX_VERTICES or not 0 <= count <= MAX_TRIANGLES or nanos < 0:
        raise ValueError("invalid output counts/time")
    if len(tokens) != 4 + 2*n + 3*count:
        raise ValueError("truncated/trailing output")
    vertices = [[float(tokens[4+2*i]), float(tokens[5+2*i])] for i in range(n)]
    if any(not all(math.isfinite(v) and abs(v) <= 1e6 for v in p) for p in vertices):
        raise ValueError("nonfinite/out-of-range output")
    start = 4 + 2*n
    triangles = [[int(tokens[start+3*i+j]) for j in range(3)] for i in range(count)]
    if any(not 0 <= v < n for t in triangles for v in t):
        raise ValueError("out-of-range output index")
    return {"vertices": vertices, "triangles": triangles, "solver_ns": nanos}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "run"))
    parser.add_argument("--work", type=Path, default=ROOT / "build/p04/campaign")
    parser.add_argument("--cache", type=Path, default=ROOT / "build/p04/deps")
    parser.add_argument("--prepare-deps", action="store_true")
    parser.add_argument("--repeat", type=int, default=7)
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/p04.json")
    args = parser.parse_args(argv)
    catalog = json.loads(CATALOG.read_text())
    catalog_check(catalog)
    corpus = load_corpus()
    status = gate()
    if args.command == "check":
        print(json.dumps({"result": "catalog_and_corpus_checked", "cases": len(corpus["cases"]), **status}, ensure_ascii=False))
        return 0
    if not 1 <= args.repeat <= 100 or args.work.exists():
        parser.error("repeat must be 1..100 and work must be fresh")
    work = args.work.resolve(); work.mkdir(parents=True)
    cache = args.cache.resolve()
    report = {"schema_version": 1, "stage": "P04", "scope": "isolated CPU research; not editor qualification",
              "source_commit": pinned.git(ROOT, "rev-parse", "HEAD"), "toolchain": abi.tool_versions(),
              "catalog_sha256": sha(CATALOG), "corpus_sha256": sha(CORPUS), "gate": status,
              "stage_complete": False, "selection_made": False, "steps": {}, "cases": [], "failures": [],
              "limits": ["A06/P01 gate is preserved; no production selection or integration.",
                         "Original uses float32 and unordered point-cloud semantics; C++ candidates use double precision.",
                         "Original host executes exact CPU method bodies, excluding UI/OpenGL and alpha-contour extraction.",
                         "Raster oracle checks 64x64 pixel centres plus area/indices/degeneracy/manifoldness; not a complete geometric proof.",
                         "Timing is exploratory CPU call/result assembly with subprocess startup/IO excluded; not Q12/P19 hardware qualification."]}
    report["production_dependencies_approved"] = False
    report["source_sha256"] = {p: sha(ROOT / p) for p in (
        "tools/p04_geometry.py", "tools/p04_meshes.py", "pilotos/p04-malhas/driver.cpp",
        "pilotos/p04-malhas/CMakeLists.txt", "pilotos/p04-malhas/original_host.d.in", "BASE.lock")}
    def step(name, command):
        result = abi.run_logged(command, work / "logs" / (name + ".log"), timeout=900)
        result.pop("saida", None)
        result["log_sha256"] = sha(Path(result["log"]))
        report["steps"][name] = result
        if result["codigo_saida"]:
            raise RuntimeError(name + " failed; see " + result["log"])
    try:
        paths = {c["name"]: ensure_candidate(c, cache, args.prepare_deps) for c in catalog["candidates"]}
        selected = {d["name"]: d for d in pinned.load_lock(ROOT / "BASE.lock")["dub_dependencies"]}
        deps = ROOT / ".deps"
        for name in unit.PACKAGES:
            if args.prepare_deps:
                pinned.fetch_one(selected[name], deps / name, False)
            if not pinned.checkout_matches(deps / name, selected[name]):
                raise ValueError("original-host SDK differs from BASE.lock: " + name)
        report["original_dependencies"] = {name: {"commit": selected[name]["commit"], "tree": selected[name]["tree"],
                "patches": [p["sha256"] for p in selected[name].get("patches", [])]} for name in unit.PACKAGES}
        report["dependencies"] = {c["name"]: {"commit": c["commit"], "tree": c["tree"], "license": c["license_spdx"]} for c in catalog["candidates"]}
        original, methods = original_host(catalog, work)
        report["original_method_sha256"] = methods
        report["original_host_sha256"] = sha(original)
        native = work / "native"
        configure = ["cmake", "-S", str(ROOT / "pilotos/p04-malhas"), "-B", str(native),
                     f"-DP04_CDT_ROOT={paths['CDT']}", f"-DP04_EARCUT_ROOT={paths['earcut']}"]
        configure += ["-G", "Visual Studio 17 2022", "-A", "x64"] if unit.WINDOWS else ["-DCMAKE_BUILD_TYPE=Release"]
        step("configure", configure)
        step("native-build", ["cmake", "--build", str(native), "--config", "Release", "--parallel", "2"])
        original_exe = work / ("p04_original.exe" if unit.WINDOWS else "p04_original")
        command = unit.build_command(original_exe, deps, False)
        sources = {str(p) for p in unit.SOURCES.glob("*.d")}
        step("original-build", [x for x in command if x not in sources] + [str(original)])
        exe_dir = native / "Release" if unit.WINDOWS else native
        suffix = ".exe" if unit.WINDOWS else ""
        variants = [("original-pontos", [str(original_exe)], True),
                    ("cdt-pontos", [str(exe_dir / ("p04_cdt" + suffix)), "--point-cloud"], True),
                    ("cdt-contornos", [str(exe_dir / ("p04_cdt" + suffix))], False),
                    ("earcut-contornos", [str(exe_dir / ("p04_earcut" + suffix))], False),
                    ("earcut-refine", [str(exe_dir / ("p04_earcut" + suffix)), "--refine"], False)]
        report["binary_sha256"] = {name: sha(Path(cmd[0])) for name, cmd, _ in variants}
        fixtures = work / "fixtures"; fixtures.mkdir()
        for case in corpus["cases"]:
            (fixtures / (case["id"] + ".tga")).write_bytes(mask_tga(case))
            encoded = encode_case(case)
            for name, command, cloud in variants:
                samples, wall_samples, checks, raw_hashes = [], [], {}, []
                for sample in range(args.repeat + 1):
                    started = time.perf_counter_ns()
                    result = subprocess.run(command, input=encoded, capture_output=True, timeout=10)
                    wall = time.perf_counter_ns() - started
                    if result.returncode:
                        raise RuntimeError(f"{case['id']} {name}: exit {result.returncode}: {result.stderr[:512]!r}")
                    mesh = decode_mesh(result.stdout)
                    raw = hashlib.sha256(json.dumps([mesh['vertices'], mesh['triangles']]).encode()).hexdigest()
                    if raw not in checks:
                        checks[raw] = {"geometry": validate_mesh(hull_case(case) if cloud else case, mesh),
                                       "target_domain": validate_mesh(case, mesh)}
                        (work / (case['id'] + '-' + name + '-' + raw[:12] + '.json')).write_text(json.dumps(mesh, indent=2) + '\n')
                    if sample:
                        samples.append(mesh['solver_ns']); wall_samples.append(wall); raw_hashes.append(raw)
                geometries = {checks[x]['geometry'].get('geometry_sha256') for x in raw_hashes}
                valid = all(checks[x]['geometry']['valid'] for x in raw_hashes)
                report['cases'].append({'id': case['id'], 'name': case['name'], 'variant': name,
                     'profile': 'convex_hull' if cloud else 'constrained_domain', 'valid_in_profile': valid,
                     'valid_for_target_domain': all(checks[x]['target_domain']['valid'] for x in raw_hashes),
                     'checks': checks, 'mask_sha256': hashlib.sha256(alpha_mask(case)).hexdigest(),
                     'solver_ns_samples': samples, 'process_ns_samples': wall_samples,
                     'solver_p50_ns': statistics.median(samples), 'solver_p95_ns': sorted(samples)[math.ceil(.95*len(samples))-1],
                     'unique_geometry_count': len(geometries), 'warmup_runs_discarded': 1})
                print(case['id'], name, 'valid' if valid else 'GEOMETRY_FINDING', flush=True)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        report['failures'].append(str(error))
    report['invalid_in_profile'] = sum(not x['valid_in_profile'] for x in report['cases'])
    report['target_domain_gaps'] = sum(not x['valid_for_target_domain'] for x in report['cases'])
    report['result'] = 'incomplete' if report['failures'] or len(report['cases']) != 50 else 'research_executed_with_findings' if report['invalid_in_profile'] or report['target_domain_gaps'] else 'research_executed'
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k: report[k] for k in ('result', 'failures', 'invalid_in_profile', 'target_domain_gaps', 'stage_complete', 'selection_made')}, ensure_ascii=False))
    return 2 if report['result'] == 'incomplete' else 0


if __name__ == '__main__':
    raise SystemExit(main())
