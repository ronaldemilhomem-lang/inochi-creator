#!/usr/bin/env python3
"""P05 isolated CPU research; no editor dependency selection. BSD-2-Clause."""
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import shlex
import statistics
import subprocess
import time

import abi_pilot as abi
import pinned_deps as pinned
import run_unit_tests as unit
from p04_meshes import ensure_candidate, safe_path, sha
from p05_geometry import (MAX_IO, POLICY_VARIANTS, VARIANTS, components, decode_result, encode_case, encode_sdk_pose,
                         geometry, harmonic_residual, inverse_distance, max_error, proposal_check,
                         project_four, reference_pose, validate_case, weights_check)

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "docs/p05/candidatos.json"
CORPUS = ROOT / "tests/p05/corpus.json"


def check_catalog(catalog):
    if catalog.get("stage") != "P05" or any(catalog.get(k) is not False for k in ("stage_complete","selection_made","production_dependencies_approved")):
        raise ValueError("research must not approve stage or dependencies")
    if [c["name"] for c in catalog["candidates"]] != ["libigl","Eigen"]:
        raise ValueError("missing/reordered candidates")
    for c in catalog["candidates"]:
        allowed = {"libigl":"https://github.com/libigl/libigl", "Eigen":"https://gitlab.com/libeigen/eigen"}
        if c["repository"] != allowed[c["name"]] or c["use"] != "isolated_research_only":
            raise ValueError("candidate source/scope differs")
        for key in ("commit","tree","source_tree"):
            if not re.fullmatch("[0-9a-f]{40}",c[key]): raise ValueError("unfixed revision/tree")
        safe_path(ROOT,c["source_root"])
        if not c.get("license_files") or not c.get("header_files") or not c.get("license_spdx"):
            raise ValueError("missing source/license map")
        paths=set()
        for e in c["header_files"]+c["license_files"]:
            safe_path(ROOT,e["file"])
            if e["file"] in paths or not re.fullmatch("[0-9a-f]{64}",e["sha256"]):
                raise ValueError("duplicate/unfixed mapped file")
            paths.add(e["file"])
    if catalog["original"]["commit"] != "e2235f6f29688d4013a0eec116a37ec8af8f1fb5":
        raise ValueError("SDK changed; explicit source review required")


def load_cases():
    corpus=json.loads(CORPUS.read_text(encoding="utf-8"))
    if [c["id"] for c in corpus["cases"]] != [f"PD{i:02}" for i in range(1,12)] or corpus["license"] != "BSD-2-Clause":
        raise ValueError("corpus IDs/license changed")
    for c in corpus["cases"]: validate_case(c)
    return corpus["cases"]


def gate():
    with (ROOT/"docs/dependencias.csv").open(newline="",encoding="utf-8") as f:
        stages={r["etapa"]:r for r in csv.DictReader(f)}
    deps=stages["P05"]["depende_de"].split(";")
    return {"predecessors":{x:stages[x]["status"] for x in deps},
            "unmet":[x for x in deps if stages[x]["status"]!="concluido"],
            "stage_status":stages["P05"]["status"]}


def expected_rejection(case, variant):
    return variant in ("libigl-harmonic",)+POLICY_VARIANTS and any(not set(case["handles"]) & c for c in components(len(case["vertices"]),case["faces"]))


def evaluate(case, variant, result, raw_result=None):
    n,h=len(case["vertices"]),len(case["handles"])
    wc=weights_check(result["weights"],n,h)
    if len(result["vertices"]) != n: raise ValueError("vertex count changed")
    expected_weights=case["manual_weights"]
    policy_audit={}
    if variant in ("libigl-idw4","libigl-idw4-component"):
        expected_weights=inverse_distance(case,components_only=variant.endswith("-component"))
    if variant in POLICY_VARIANTS:
        if raw_result is None: raise ValueError("unrestricted baseline required for policy audit")
        if variant=="libigl-harmonic4-component":
            expected_weights,policy_audit=project_four(case,raw_result["weights"])
    # Harmonic output is checked against its own boundary conditions and graph
    # Laplace residual, not assumed equal to manually painted/IDW weights.
    out={"weights":wc,"geometry":geometry(case,result["vertices"]),"contract_valid":wc["valid"]}
    tolerance=2e-5 if variant=="sdk-offsets" else 1e-9
    out["pose_reference_max_error"]=max_error(result["vertices"],reference_pose(case,result["weights"]))
    out["contract_valid"] &= out["pose_reference_max_error"]<=tolerance
    if variant!="libigl-harmonic":
        out["weight_reference_max_error"]=max_error(result["weights"],expected_weights)
        out["contract_valid"] &= out["weight_reference_max_error"]<=1e-9
    else:
        boundary=max(abs(result["weights"][b][j]-(i==j)) for i,b in enumerate(case["handles"]) for j in range(h))
        out["dirichlet_boundary_max_error"]=boundary
        out["cotangent_laplace_residual"]=harmonic_residual(case,result["weights"])
        out["contract_valid"] &= boundary<=1e-9 and out["cotangent_laplace_residual"]<=1e-8
    # Disconnected islands expose IDW cross-component influence explicitly.
    leakage=0.
    for comp in components(n,case["faces"]):
        foreign=[j for j,b in enumerate(case["handles"]) if b not in comp]
        if foreign: leakage=max(leakage,max(sum(abs(result["weights"][i][j]) for j in foreign) for i in comp))
    out["cross_component_weight_leakage"]=leakage
    if variant in POLICY_VARIANTS:
        out["contract_valid"] &= leakage<=1e-9 and wc["within_four_influences"]
        out["policy_audit"]={**policy_audit,
                "raw_variant":"libigl-idw4" if variant=="libigl-idw4-component" else "libigl-harmonic",
                "raw_max_influences":weights_check(raw_result["weights"],n,h)["max_influences"],
                "maximum_weight_delta":max_error(result["weights"],raw_result["weights"]),
                "maximum_pose_coordinate_delta":max_error(result["vertices"],raw_result["vertices"]),
                "projected_cotangent_laplace_residual":harmonic_residual(case,result["weights"]) if variant=="libigl-harmonic4-component" else None,
                "automatic_application_approved":False}
        boundary=max(abs(result["weights"][b][j]-(i==j)) for i,b in enumerate(case["handles"]) for j in range(h))
        out["dirichlet_boundary_max_error"]=boundary
        out["contract_valid"] &= boundary<=1e-9
    if result["proposal"]:
        out["smoothing_proposal"]=proposal_check(case,result["vertices"],result["proposal"])
    # Geometry findings and research policies are distinct from implementation correctness.
    out["has_quality_findings"]=bool(out["geometry"]["bad_faces"] or not wc["within_four_influences"] or leakage>1e-9)
    return out


def header_inventory(native, paths):
    if unit.WINDOWS:
        data=json.loads((native/"p05-includes.json").read_text(encoding="utf-8-sig"))
        includes=data["Data"]["Includes"]
    else:
        deps=native/"CMakeFiles/p05_libigl.dir/driver.cpp.o.d"
        text=deps.read_text().replace("\\\n","")
        includes=shlex.split(text.split(":",1)[1])
    entries=[]
    for candidate,root in paths.items():
        root=root.resolve()
        for file in sorted(set(map(Path,includes))):
            file=file.resolve()
            if not file.is_relative_to(root): continue
            relative=file.relative_to(root).as_posix()
            if "/copyleft/" in "/"+relative or "/restricted/" in "/"+relative:
                raise ValueError("unexpected copyleft/restricted header in experiment")
            pinned.git(root,"ls-files","--error-unmatch","--",relative)
            entries.append({"candidate":candidate,"file":relative,"sha256":sha(file)})
    if not all(any(e["candidate"]==c for e in entries) for c in paths):
        raise ValueError("compiler header provenance missing")
    return {"headers":entries,"requires_license_review_before_distribution":True}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=("check","run"))
    parser.add_argument("--work",type=Path,default=ROOT/"build/p05/campaign")
    parser.add_argument("--cache",type=Path,default=ROOT/"build/p05/deps")
    parser.add_argument("--prepare-deps",action="store_true")
    parser.add_argument("--repeat",type=int,default=7)
    parser.add_argument("--output",type=Path,default=ROOT/"artifacts/p05.json")
    args=parser.parse_args(argv)
    catalog=json.loads(CATALOG.read_text(encoding="utf-8")); check_catalog(catalog)
    cases=load_cases(); status=gate()
    if args.command=="check":
        print(json.dumps({"result":"catalog_and_corpus_checked","cases":len(cases),"gate":status,"stage_complete":False,"selection_made":False})); return 0
    if args.work.exists() or not 1<=args.repeat<=100: parser.error("fresh work required; repeat 1..100")
    work=args.work.resolve(); work.mkdir(parents=True)
    report={"schema_version":1,"stage":"P05","scope":"isolated CPU preparation; not editor/Session qualification",
            "source_commit":pinned.git(ROOT,"rev-parse","HEAD"),"toolchain":abi.tool_versions(),
            "catalog_sha256":sha(CATALOG),"corpus_sha256":sha(CORPUS),"gate":status,
            "stage_complete":False,"selection_made":False,"production_dependencies_approved":False,
            "steps":{},"cases":[],"controls":[],"failures":[],
            "limits":["SDK consumes offsets; laboratory reference constructs targets, not a production weight/bone solver.",
                      "libigl harmonic k=1 is not bounded biharmonic weights/ARAP and does not guarantee nonnegative weights on arbitrary meshes.",
                      "No visual/render, rig/FK/IK, Session, GPU, installer or clean Windows qualification.",
                      "Smoothing is a rejected/accepted numeric proposal; no preview/undo feature integrated.",
                      "CPU timings are phase-separated exploratory samples; not a speed winner or P19/Q12 qualification."]}
    report["source_sha256"]={p:sha(ROOT/p) for p in ("tools/p05_deformations.py","tools/p05_geometry.py","pilotos/p05-deformacoes/driver.cpp","pilotos/p05-deformacoes/original_host.d","pilotos/p05-deformacoes/CMakeLists.txt","BASE.lock")}
    def step(name,command):
        r=abi.run_logged(command,work/"logs"/(name+".log"),timeout=900); r.pop("saida",None)
        r["log_sha256"]=sha(Path(r["log"])); report["steps"][name]=r
        if r["codigo_saida"]: raise RuntimeError(name+" failed; see "+r["log"])
    try:
        paths={c["name"]:ensure_candidate(c,args.cache.resolve(),args.prepare_deps) for c in catalog["candidates"]}
        for c in catalog["candidates"]:
            if pinned.git(paths[c["name"]],"rev-parse","HEAD:"+c["source_root"])!=c["source_tree"]:
                raise ValueError("source subtree changed")
        selected={d["name"]:d for d in pinned.load_lock(ROOT/"BASE.lock")["dub_dependencies"]}
        deps=ROOT/".deps"
        for name in unit.PACKAGES:
            if args.prepare_deps: pinned.fetch_one(selected[name],deps/name,False)
            if not pinned.checkout_matches(deps/name,selected[name]): raise ValueError("SDK cache differs: "+name)
        for e in catalog["original"]["modules"]:
            if sha(safe_path(deps/"inochi2d",e["file"]))!=e["sha256"]: raise ValueError("original SDK module differs")
        report["original_dependencies"]={n:{"commit":selected[n]["commit"],"tree":selected[n]["tree"],"patches":[p["sha256"] for p in selected[n].get("patches",[])]} for n in unit.PACKAGES}
        report["dependencies"]={c["name"]:{k:c[k] for k in ("commit","tree","source_tree","license_spdx")} for c in catalog["candidates"]}
        native=work/"native"
        configure=["cmake","-S",str(ROOT/"pilotos/p05-deformacoes"),"-B",str(native),f"-DP05_LIBIGL_ROOT={paths['libigl']}",f"-DP05_EIGEN_ROOT={paths['Eigen']}"]
        configure += ["-G","Visual Studio 17 2022","-A","x64"] if unit.WINDOWS else ["-DCMAKE_BUILD_TYPE=Release"]
        step("configure",configure); step("native-build",["cmake","--build",str(native),"--config","Release","--parallel","2"])
        inventory=header_inventory(native,paths)
        (work/"included-headers.json").write_text(json.dumps(inventory,indent=2)+"\n",encoding="utf-8")
        report["compiler_included_headers"]={"count":len(inventory["headers"]),"sha256":sha(work/"included-headers.json")}
        original=work/("p05_original.exe" if unit.WINDOWS else "p05_original")
        command=unit.build_command(original,deps,False)
        sources={str(p) for p in unit.SOURCES.glob("*.d")}
        step("original-build",[x for x in command if x not in sources]+[str(ROOT/"pilotos/p05-deformacoes/original_host.d")])
        exe=native/"Release/p05_libigl.exe" if unit.WINDOWS else native/"p05_libigl"
        variants={"sdk-offsets":[str(original)],**{"libigl-"+mode:[str(exe),mode] for mode in ("manual","idw4","harmonic","idw4-component","harmonic4-component")}}
        report["binary_sha256"]={name:sha(Path(cmd[0])) for name,cmd in variants.items()}
        # Real host negative controls followed by a successful call: no retry on failure.
        for variant,cmd in variants.items():
            good=encode_case(cases[0],variant)
            tokens=good.decode().split(); n=len(cases[0]["vertices"]); f=len(cases[0]["faces"]); h=len(cases[0]["handles"])
            weight_start=5+2*n+3*f+h+6*h
            zero=tokens[:]; zero[weight_start:weight_start+h]=["0"]*h
            negative=tokens[:]; negative[weight_start]="-1"
            oversized=tokens[:]; oversized[1]="18446744073709551616"
            nonfinite=tokens[:]; nonfinite[5]="nan"
            index=tokens[:]; index[5+2*n]=str(n)
            for control,payload in (("version",good.replace(b"P05_INPUT_V1",b"P05_INPUT_V2",1)),("trailing",good+b"extra\n"),
                    ("zero_weights",(" ".join(zero)).encode()),("negative_weight",(" ".join(negative)).encode()),
                    ("count_overflow",(" ".join(oversized)).encode()),("nonfinite",(" ".join(nonfinite)).encode()),
                    ("face_index",(" ".join(index)).encode()),("truncated",good[:len(good)//2])):
                r=subprocess.run(cmd,input=payload,capture_output=True,timeout=10)
                ok=r.returncode==2 and not r.stdout and bool(r.stderr) and len(r.stderr)<=1024
                report["controls"].append({"variant":variant,"id":control,"passed":ok,"exit":r.returncode,"diagnostic":r.stderr[:512].decode(errors="replace")})
                if not ok: raise RuntimeError("negative host control failed: "+variant+" "+control)
            if variant in ("libigl-harmonic",)+POLICY_VARIANTS:
                orphan=copy.deepcopy(cases[0]); orphan["vertices"].append([99.,99.]); orphan["manual_weights"].append([1.,0.])
                r=subprocess.run(cmd,input=encode_case(orphan,variant),capture_output=True,timeout=10)
                ok=r.returncode==2 and not r.stdout and b"component_without_anchor" in r.stderr and len(r.stderr)<=1024
                report["controls"].append({"variant":variant,"id":"isolated_vertex_without_anchor","passed":ok,"exit":r.returncode,"diagnostic":r.stderr[:512].decode(errors="replace")})
                if not ok: raise RuntimeError("isolated vertex control failed: "+variant)
            decode_result(subprocess.run(cmd,input=good,capture_output=True,timeout=10,check=True).stdout)
        for case in cases:
            baselines={}
            for variant,cmd in variants.items():
                encoded=encode_case(case,variant); timings={k:[] for k in ("setup_ns","evaluation_ns","smooth_ns","serde_ns","process_ns")}
                results={}; hashes=[]; rejected=expected_rejection(case,variant)
                for sample in range(args.repeat+1):
                    start=time.perf_counter_ns(); r=subprocess.run(cmd,input=encoded,capture_output=True,timeout=10)
                    wall=time.perf_counter_ns()-start
                    if len(r.stdout)>MAX_IO or len(r.stderr)>1024: raise ValueError("host output limit")
                    if rejected:
                        if r.returncode!=2 or r.stdout or b"component_without_anchor" not in r.stderr: raise RuntimeError("missing unanchored-component rejection")
                        continue
                    if r.returncode: raise RuntimeError(f"{case['id']} {variant}: exit {r.returncode}: {r.stderr[:512]!r}")
                    result=decode_result(r.stdout)
                    raw_variant="libigl-idw4" if variant=="libigl-idw4-component" else "libigl-harmonic"
                    raw_result=baselines.get(raw_variant)
                    raw=hashlib.sha256(json.dumps([result["weights"],result["vertices"],result["proposal"]]).encode()).hexdigest()
                    if raw not in results:
                        results[raw]=evaluate(case,variant,result,raw_result)
                        (work/(case["id"]+"-"+variant+"-"+raw[:12]+".json")).write_text(json.dumps(result,indent=2)+"\n")
                    if sample:
                        hashes.append(raw)
                        for key in timings: timings[key].append(wall if key=="process_ns" else result[key])
                row={"id":case["id"],"name":case["name"],"variant":variant,"expected_rejection":rejected,"samples":args.repeat,"warmup_runs_discarded":1,"results":results,"unique_geometry_count":len(set(hashes))}
                if not rejected:
                    baselines[variant]=result
                    row["contract_valid"]=all(results[x]["contract_valid"] for x in hashes)
                    row["quality_findings"]=any(results[x]["has_quality_findings"] for x in hashes)
                    row["timings"]={key:{"samples":values,"p50":statistics.median(values),"p95":sorted(values)[math.ceil(.95*len(values))-1]} for key,values in timings.items()}
                    if not row["contract_valid"]: raise RuntimeError("deformation contract failure: "+case["id"]+" "+variant)
                    if variant in POLICY_VARIANTS:
                        replay=subprocess.run(variants["sdk-offsets"],input=encode_sdk_pose(case,result),capture_output=True,timeout=10)
                        if replay.returncode or len(replay.stdout)>MAX_IO or len(replay.stderr)>1024:
                            raise RuntimeError("SDK offset replay failed: "+case["id"]+" "+variant)
                        restored=decode_result(replay.stdout)
                        error=max_error(restored["vertices"],result["vertices"])
                        replay_ok=error<=2e-5 and max_error(restored["weights"],result["weights"])<=1e-9
                        row["sdk_offset_roundtrip"]={"passed":replay_ok,"maximum_coordinate_error":error,
                            "source":"actual C++ posed coordinates -> float32 SDK offsets -> MeshData/Deformation JSON; alpha=1 avoids double blending",
                            "stage_or_session_approval":False}
                        (work/(case["id"]+"-"+variant+"-sdk-replay.json")).write_text(json.dumps(restored,indent=2)+"\n")
                        if not replay_ok: raise RuntimeError("SDK offset replay mismatch: "+case["id"]+" "+variant)
                report["cases"].append(row)
                print(case["id"],variant,"expected_rejection" if rejected else "quality_findings" if row["quality_findings"] else "checked",flush=True)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
        report["failures"].append(str(error))
    report["quality_findings"]=sum(bool(r.get("quality_findings")) for r in report["cases"])
    report["expected_rejections"]=sum(r["expected_rejection"] for r in report["cases"])
    report["sdk_offset_roundtrips"]=sum(bool(r.get("sdk_offset_roundtrip",{}).get("passed")) for r in report["cases"])
    report["result"]="incomplete" if report["failures"] or len(report["cases"])!=len(cases)*len(VARIANTS) else "research_executed_with_findings" if report["quality_findings"] else "research_executed"
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:report[k] for k in ("result","failures","quality_findings","expected_rejections","stage_complete","selection_made")}))
    return 2 if report["result"]=="incomplete" else 0


if __name__=="__main__":
    raise SystemExit(main())
