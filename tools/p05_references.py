#!/usr/bin/env python3
"""P05 original weight functions from Rigby2D/OpenBone; isolated research. BSD-2-Clause."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import statistics
import subprocess
import time

import pinned_deps as pinned
import run_unit_tests as unit
from p04_meshes import ensure_candidate, sha
import p05_geometry as geom
import p05_deformations as core

ROOT=Path(__file__).resolve().parents[1]
CATALOG=ROOT/"docs/p05/referencias.json"
CASES=ROOT/"tests/p05/reference_cases.json"
HOST=ROOT/"pilotos/p05-deformacoes/references.mjs"
FIELDS=("library","op","handles","rows","points","bone_points","scale","locked","before_rows","bone","value","center","radius","strength","subtract","max_influences","keep_order")
VARIANTS=("rigby-auto-scale1","rigby-auto-scale64","rigby-normalize-harmonic","openbone-normalize-harmonic")


def catalog_check(c):
    if c.get("stage")!="P05" or any(c.get(k) is not False for k in ("stage_complete","selection_made","production_dependencies_approved")):
        raise ValueError("research cannot approve stage or dependencies")
    expected={"rigby2d":("https://github.com/jaisurya-dev-art/rigby2d","f8878d11bbf5cff1cb38b4ec3c030d57e8e0ff49","src/core/meshgeom.js"),
              "openbone":("https://github.com/UXCentury/open-bone","4f9cd63270c9962bb6f1b10992d1afc8b84cca0a","packages/core/src/weights.ts")}
    if len(c["references"])!=2 or {x["name"] for x in c["references"]}!=set(expected) or c["node_version"]!="v24.22.3":
        raise ValueError("reference/toolchain changed; explicit review required")
    for r in c["references"]:
        if (r["repository"],r["commit"],r["module"])!=expected[r["name"]] or r["use"]!="isolated_research_only":
            raise ValueError("reference revision/scope differs from P02")
        if not r.get("license_files") or not r.get("header_files"):raise ValueError("missing license/source map")


def load_operations():
    c=json.loads(CASES.read_text(encoding="utf-8"))
    if c["license"]!="BSD-2-Clause" or [x["id"] for x in c["cases"]]!=[f"PR{i:02}" for i in range(1,18)]:
        raise ValueError("operation corpus changed")
    for x in c["cases"]:
        if len(x["rows"])!=len(x["expected_weights"]) or any(len(r)!=x["handles"] for r in x["expected_weights"]):raise ValueError("operation shape")
        if any(not geom.number(v) for row in x["expected_weights"] for v in row):raise ValueError("operation oracle nonfinite")
    return c["cases"]


def request(case, repeat):
    # Expected results stay in the independent parent; never sent to the module.
    data={k:case[k] for k in FIELDS if k in case}
    encoded=json.dumps({"protocol":"P05_REFS_V1","repeat":repeat,**data},allow_nan=False,separators=(",",":")).encode("ascii")
    if len(encoded)>geom.MAX_IO:raise ValueError("reference input byte limit")
    return encoded


def decode(data, n, h, repeat):
    if len(data)>geom.MAX_IO:raise ValueError("reference output byte limit")
    r=json.loads(data)
    if r.get("protocol")!="P05_REFS_RESULT_V1" or r.get("node")!="v24.22.3" or type(r.get("unique_outputs")) is not int or r["unique_outputs"]!=1 or type(r.get("warmup_calls_discarded")) is not int or r["warmup_calls_discarded"]!=1:
        raise ValueError("reference protocol/version/determinism")
    geom.weights_check(r["weights"],n,h) # Shape and finite values, including unassigned rows.
    orders=r["orders"]
    if len(orders)!=n or any(not isinstance(row,list) or len(row)!=len(set(row)) or any(type(i) is not int or not 0<=i<h for i in row) for row in orders):
        raise ValueError("reference influence order")
    if any(any(w!=0 and j not in orders[i] for j,w in enumerate(row)) for i,row in enumerate(r["weights"])):
        raise ValueError("reference order omitted a nonzero influence")
    if len(r["algorithm_ns_samples"])!=repeat or any(type(x) is not int or not 0<=x<=10**12 for x in r["algorithm_ns_samples"]):
        raise ValueError("reference timing samples")
    returns=r["return_values"]
    if not isinstance(returns,list) or len(returns) not in (0,n) or any(x is not None and type(x) is not bool for x in returns):
        raise ValueError("reference return values")
    changed=r["changed_indices"]
    if changed is not None and (not isinstance(changed,list) or len(changed)!=len(set(changed)) or any(type(i) is not int or not 0<=i<n for i in changed)):
        raise ValueError("reference changed indices")
    return r


def normalize_reference(row, *, rigby):
    entries=[(i,w) for i,w in enumerate(row) if w>1e-3] if rigby else [(i,w) for i,w in enumerate(row) if w>=1e-4]
    if rigby:entries=sorted(entries,key=lambda e:-e[1])[:4]
    total=sum(w for _,w in entries)
    if total<=0:raise ValueError("unassigned reference row")
    out=[0.]*len(row)
    for i,w in entries:out[i]=w/total
    return out


def rigby_point_reference(case, scale):
    out=[]
    for p in case["vertices"]:
        raw=[(1+scale*math.dist(p,case["vertices"][b]))**-4 for b in case["handles"]]
        total=sum(raw);out.append(normalize_reference([w/total for w in raw],rigby=True))
    return out


def dense(row,h):
    result=[0.]*h
    for i,w in row:result[i]=w
    return result


def audit_operation(case,result):
    error=geom.max_error(result["weights"],case["expected_weights"])
    passed=error<=1e-12 and result["orders"]==case["expected_orders"]
    if "expected_returns" in case:passed &= result["return_values"]==case["expected_returns"]
    if "expected_changed" in case:passed &= result["changed_indices"]==case["expected_changed"]
    before=case.get("before_rows") if case["op"]=="restore" else case["rows"]
    before_dense=[dense(row,case["handles"]) for row in before]
    locked=case.get("locked",[])
    drift=max((abs(row[j]-old[j]) for row,old in zip(result["weights"],before_dense) for j in locked),default=0.)
    wc=geom.weights_check(result["weights"],len(case["rows"]),case["handles"])
    return {"source_behavior_matches":bool(passed),"oracle_max_error":error,"weight_checks":wc,
            "maximum_locked_weight_change":drift,"locked_weights_preserved":drift<=1e-12,
            "input_influence_layout_changed":result["orders"]!=[[i for i,_ in row] for row in case["rows"]],
            "quality_findings":bool(not wc["valid"] or not wc["within_four_influences"] or drift>1e-12),
            "adoption_approved":False}


def verify_core(work, report_path):
    r=json.loads(report_path.read_text(encoding="utf-8"))
    if r.get("failures") or r.get("stage_complete") is not False or len(r.get("cases",[]))!=66 or r.get("sdk_offset_roundtrips")!=20:
        raise ValueError("complete existing P05 campaign required")
    for path,expected in r["source_sha256"].items():
        if sha(ROOT/path)!=expected:raise ValueError("core source differs from compiled host: "+path)
    suffix=".exe" if unit.WINDOWS else ""
    native=work/"native"/("Release" if unit.WINDOWS else "")/("p05_libigl"+suffix)
    sdk=work/("p05_original"+suffix)
    if sha(native)!=r["binary_sha256"]["libigl-manual"] or sha(sdk)!=r["binary_sha256"]["sdk-offsets"]:
        raise ValueError("existing host binary hash differs")
    return r,[str(native),"manual"],[str(sdk)]


def reference_command(catalog, cache, prepare_deps):
    """Find the original modules and pinned interpreter for P05 research."""
    catalog_check(catalog)
    paths = {r["name"]: ensure_candidate(r, cache.resolve(), prepare_deps) for r in catalog["references"]}
    node = shutil.which("node")
    if not node or subprocess.check_output([node, "--version"], text=True).strip() != catalog["node_version"]:
        raise ValueError("Node v24.22.3 required; no implicit installation")
    modules = {r["name"]: paths[r["name"]] / r["module"] for r in catalog["references"]}
    command = [node, str(HOST), str(modules["rigby2d"]), str(modules["openbone"])]
    return command, paths


def check_clean_references(paths):
    for path in paths.values():
        if pinned.git(path, "status", "--porcelain", "--untracked-files=all"):
            raise ValueError("reference source cache was changed")


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=("check","run"))
    parser.add_argument("--work",type=Path,default=ROOT/"build/p05/references/campaign")
    parser.add_argument("--cache",type=Path,default=ROOT/"build/p05/references/deps")
    parser.add_argument("--core-work",type=Path,default=ROOT/"build/p05/campaign")
    parser.add_argument("--core-report",type=Path,default=ROOT/"artifacts/p05.json")
    parser.add_argument("--prepare-deps",action="store_true")
    parser.add_argument("--repeat",type=int,default=7)
    parser.add_argument("--output",type=Path,default=ROOT/"artifacts/p05-references.json")
    args=parser.parse_args(argv)
    catalog=json.loads(CATALOG.read_text(encoding="utf-8"));catalog_check(catalog)
    operations=load_operations();cases=core.load_cases();gate=core.gate()
    if args.command=="check":
        print(json.dumps({"operations":len(operations),"mesh_combinations":44,"gate":gate,"stage_complete":False,"selection_made":False}));return 0
    if args.work.exists() or not 1<=args.repeat<=32:parser.error("fresh work required; repeat 1..32")
    work=args.work.resolve();work.mkdir(parents=True)
    report={"schema_version":1,"stage":"P05","scope":"original reference weight functions; not third-party editors/runtimes",
            "source_commit":pinned.git(ROOT,"rev-parse","HEAD"),"gate":gate,"stage_complete":False,"selection_made":False,
            "production_dependencies_approved":False,"operations":[],"meshes":[],"controls":[],"failures":[],
            "source_sha256":{p:sha(ROOT/p) for p in ("tools/p05_references.py","pilotos/p05-deformacoes/references.mjs","tests/p05/reference_cases.json","docs/p05/referencias.json","BASE.lock")},
            "limits":["Node is a research executor only; original JS/TS modules imported without npm packages or source rewriting.",
                      "Rigby point-bone distance uses (distance+1)^-4; scales 1 and 64 are measured, not selected as a product convention.",
                      "OpenBone helpers normalize/edit weights; they do not generate automatic weights.",
                      "Original source behavior may conflict with future lock/cap policies; matches do not approve adoption.",
                      "Common LBS/SDK pose path does not validate third-party skeletal runtimes, renderer, rig, Session, UI or clean Windows.",
                      "One warm call is discarded within each Node process; algorithm timings exclude import/JSON/Map preparation and are not P19/Q12 qualification."]}
    def call_node(req):
        payload=request(req,args.repeat)
        start=time.perf_counter_ns();r=subprocess.run(command,input=payload,capture_output=True,timeout=10)
        if r.returncode:
            (work/"failed-node-request.json").write_bytes(payload)
            (work/"failed-node-stderr.log").write_bytes(r.stderr)
            raise RuntimeError("reference host failed: "+r.stderr[:512].decode(errors="replace"))
        n=len(req["points"]) if req["op"]=="auto" else len(req["rows"])
        result=decode(r.stdout,n,req["handles"],args.repeat);result["process_wall_ns"]=time.perf_counter_ns()-start
        return result
    try:
        command,paths=reference_command(catalog,args.cache,args.prepare_deps)
        report["node"]={"version":catalog["node_version"],"binary_sha256":sha(Path(command[0]).resolve()),"scope":"research only"}
        report["references"]={r["name"]:{k:r[k] for k in ("commit","tree","module","license_spdx")} for r in catalog["references"]}
        base,native,sdk=verify_core(args.core_work.resolve(),args.core_report.resolve())
        report["existing_core"]={"source_commit":base["source_commit"],"report_sha256":sha(args.core_report),"binary_sha256":base["binary_sha256"],"dependencies":base["dependencies"],"original_dependencies":base["original_dependencies"]}
        # A valid call after invalid inputs confirms only fresh-process recovery.
        good={**operations[0],"repeat":args.repeat}
        good_bytes=request(good,args.repeat)
        for name,payload in (("version",good_bytes.replace(b'P05_REFS_V1',b'P05_REFS_V2',1)),
                ("truncated",good_bytes[:len(good_bytes)//2]),("trailing",good_bytes+b'extra'),
                ("count_limit",request(dict(good,handles=17),args.repeat)),
                ("duplicate_influence",request(dict(good,rows=[[[0,.5],[0,.5]]]),args.repeat)),
                ("unknown_bone",request(dict(good,rows=[[[99,1]]]),args.repeat)),
                ("nonfinite",good_bytes.replace(b'0.2',b'1e999',1)),
                ("zero_radius",request(dict(operations[14],radius=0),args.repeat))):
            r=subprocess.run(command,input=payload,capture_output=True,timeout=10)
            ok=r.returncode==2 and not r.stdout and 0<len(r.stderr)<=1024
            report["controls"].append({"id":name,"passed":ok,"exit":r.returncode,"diagnostic":r.stderr[:512].decode(errors="replace")})
            if not ok:raise RuntimeError("reference protocol control failed: "+name)
        for case in operations:
            result=call_node(case);audit=audit_operation(case,result)
            (work/(case["id"]+".json")).write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
            report["operations"].append({"id":case["id"],"library":case["library"],"op":case["op"],**audit,"result":result})
            if not audit["source_behavior_matches"]:raise RuntimeError("reference behavior differs from hand oracle: "+case["id"])
        core_cases={(c["id"],c["variant"]):c for c in base["cases"]}
        for case in cases:
            for variant in VARIANTS:
                row={"id":case["id"],"variant":variant}
                source_weights=None
                if variant.endswith("harmonic"):
                    source=core_cases[(case["id"],"libigl-harmonic")]
                    if source["expected_rejection"]:
                        row["status"]="source_unavailable_expected";report["meshes"].append(row);continue
                    files=list(args.core_work.glob(case["id"]+"-libigl-harmonic-*.json"))
                    if len(files)!=1:raise ValueError("unique raw harmonic result required")
                    raw=json.loads(files[0].read_text(encoding="utf-8"))
                    source_weights=raw["weights"]
                    digest=hashlib.sha256(json.dumps([raw["weights"],raw["vertices"],raw["proposal"]]).encode()).hexdigest()
                    if digest not in source["results"]:raise ValueError("raw harmonic result hash differs")
                    lib="rigby2d" if variant.startswith("rigby") else "openbone"
                    req={"library":lib,"op":"normalize","handles":len(case["handles"]),"rows":[[[j,w] for j,w in enumerate(weights) if w>0] for weights in raw["weights"]]}
                    expected=[normalize_reference(weights,rigby=lib=="rigby2d") for weights in raw["weights"]]
                else:
                    scale=1 if variant.endswith("scale1") else 64
                    req={"library":"rigby2d","op":"auto","handles":len(case["handles"]),"points":case["vertices"],"bone_points":[case["vertices"][i] for i in case["handles"]],"scale":scale}
                    expected=rigby_point_reference(case,scale)
                result=call_node(req);weights=result["weights"]
                oracle_error=geom.max_error(weights,expected)
                wc=geom.weights_check(weights,len(case["vertices"]),len(case["handles"]))
                if not wc["valid"] or oracle_error>1e-9:raise RuntimeError("mesh weight contract failure: "+case["id"]+" "+variant)
                transferred=dict(case,manual_weights=weights)
                cpp_run=subprocess.run(native,input=geom.encode_case(transferred,"libigl-manual"),capture_output=True,timeout=10,check=True)
                cpp=geom.decode_result(cpp_run.stdout);cpp_check=core.evaluate(transferred,"libigl-manual",cpp)
                if not cpp_check["contract_valid"]:raise RuntimeError("common C++ LBS disagrees")
                sdk_run=subprocess.run(sdk,input=geom.encode_sdk_pose(transferred,cpp),capture_output=True,timeout=10,check=True)
                restored=geom.decode_result(sdk_run.stdout);sdk_error=geom.max_error(restored["vertices"],cpp["vertices"])
                if sdk_error>2e-5:raise RuntimeError("SDK coordinate replay differs")
                anchors=max(abs(weights[b][j]-(i==j)) for i,b in enumerate(case["handles"]) for j in range(len(case["handles"])))
                row.update(status="checked",weights=wc,weight_oracle_max_error=oracle_error,
                    maximum_anchor_weight_error=anchors,common_pose=cpp_check,sdk_coordinate_error=sdk_error,sdk_roundtrip_passed=True,
                    algorithm_ns_samples=result["algorithm_ns_samples"],algorithm_p50_ns=statistics.median(result["algorithm_ns_samples"]),
                    algorithm_p95_ns=sorted(result["algorithm_ns_samples"])[math.ceil(.95*args.repeat)-1],process_wall_ns=result["process_wall_ns"],
                    influence_orders=result["orders"],adoption_approved=False)
                if source_weights is not None:
                    row["maximum_normalization_weight_delta"]=geom.max_error(weights,source_weights)
                    row["source_weights_sha256"]=hashlib.sha256(json.dumps(source_weights).encode()).hexdigest()
                (work/(case["id"]+"-"+variant+".json")).write_text(json.dumps({"source_weights":source_weights,"reference":result,"cpp":cpp,"sdk":restored},indent=2)+"\n",encoding="utf-8")
                report["meshes"].append(row)
                print(case["id"],variant,"checked",flush=True)
        check_clean_references(paths)
    except (OSError,ValueError,RuntimeError,KeyError,TypeError,IndexError,subprocess.SubprocessError) as error:
        report["failures"].append(str(error))
    report["sdk_roundtrips"]=sum(bool(c.get("sdk_roundtrip_passed")) for c in report["meshes"])
    report["unavailable_sources"]=sum(c["status"]=="source_unavailable_expected" for c in report["meshes"])
    complete=not report["failures"] and len(report["operations"])==17 and len(report["meshes"])==44 and report["sdk_roundtrips"]==42 and report["unavailable_sources"]==2
    report["result"]="research_executed_with_characterized_limits" if complete else "incomplete"
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:report[k] for k in ("result","failures","sdk_roundtrips","unavailable_sources","stage_complete","selection_made")}))
    return 0 if complete else 2


if __name__=="__main__":raise SystemExit(main())
