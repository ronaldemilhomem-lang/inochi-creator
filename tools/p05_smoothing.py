#!/usr/bin/env python3
"""P05/R06: real C++ smoothing proposals, SDK preview/cancel and M13. Stdlib only.
The host always restores the original test pose; this is not editor UI or auto repair.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import os
from pathlib import Path
import subprocess
import sys

import p05_deformations as core
import p05_geometry as g
import p05_visual as visual
import pinned_deps as pinned

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "tests/p05/smoothing_cases.json"
SOURCE_FILES = ("tools/p05_smoothing.py", "tools/p05_visual.py", "tools/p05_geometry.py",
                "tools/a06_roundtrip.py", "pilotos/p05-deformacoes/smoothing_host.d", "BASE.lock") + visual.SHARED_SOURCES


def load_spec():
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    if (spec["poses"] != ["local-half", "local-full"] or spec["modes"] != list(visual.MODES)
            or spec["bad_geometry_strengths"] != [.125, .25, .5, 1.]
            or spec["healthy_geometry_strengths"] != [1.] or spec["real_proposals"] != 46
            or spec["control_part"] != "VR01" or spec["controls"] != ["positive", "no-change", "anchor", "budget", "interrupt"]
            or spec["stage_complete"] is not False or spec["production_dependencies_approved"] is not False):
        raise ValueError("smoothing research scope differs")
    visual.load_spec()
    return spec


def verified_visual_report(path):
    report = json.loads(path.read_text(encoding="utf-8"))
    required = {"tools/p05_visual.py", "pilotos/p05-deformacoes/visual_host.d", "tools/a06_roundtrip.py", "BASE.lock", *visual.SHARED_SOURCES}
    if (report["result"] not in ("research_executed", "research_executed_with_findings") or report["failures"]
            or len(report["cases"]) != 80 or not all(c["accepted"] for c in report["cases"])
            or not required.issubset(report["source_sha256"])):
        raise ValueError("passing current P05 visual campaign required")
    for name, digest in report["source_sha256"].items():
        # Names must come from the existing closed source map, not arbitrary paths.
        if name not in required or visual.sha(ROOT/name) != digest:
            raise ValueError("visual source hash differs: " + name)
    return report


def blend(before, proposal, strength):
    if type(strength) not in (int, float) or not math.isfinite(strength) or not 0 < strength <= 1:
        raise ValueError("invalid proposal strength")
    g.max_error(before, proposal) # Shape validation; geometry validates finite coordinates.
    return [[x + strength*(y-x) for x,y in zip(a,b)] for a,b in zip(before,proposal)]


def controlled_repair(case):
    """Positive control only: reflect one free vertex across a real face edge.

    Repair = known unchanged rest mesh. Never attributed to the C++ solver.
    Deterministic minimum displacement, independent of the eventual image test.
    """
    candidates = []
    for face_id, face in enumerate(case["faces"]):
        for position, vertex in enumerate(face):
            if vertex in case["handles"]:
                continue
            a,b = [case["vertices"][face[j]] for j in range(3) if j != position]
            p = case["vertices"][vertex]
            dx,dy = b[0]-a[0], b[1]-a[1]
            t = ((p[0]-a[0])*dx + (p[1]-a[1])*dy) / (dx*dx+dy*dy)
            reflected = [2*(a[0]+t*dx)-p[0], 2*(a[1]+t*dy)-p[1]]
            candidates.append((math.dist(p,reflected),vertex,face_id,reflected))
    if not candidates:
        raise ValueError("positive control needs a free vertex")
    distance,vertex,face,reflected = min(candidates)
    before = copy.deepcopy(case["vertices"]); before[vertex] = reflected
    proposal = copy.deepcopy(case["vertices"])
    if not g.proposal_check(case,before,proposal)["accepted"]:
        raise ValueError("controlled repair does not meet the unchanged geometric criteria")
    return before,proposal,{"vertex":vertex, "face":face, "displacement":distance,
                            "origin":"analytic test control; not a native solver result"}


def screen(geometry, sdk_geometry, deviation, cancelled=False):
    reasons = []
    if not geometry["accepted"]: reasons.append("geometric_criteria_failed")
    if not sdk_geometry["accepted"]: reasons.append("sdk_geometric_criteria_failed")
    if not deviation["aprovado"]: reasons.append("visual_deviation_budget_exceeded")
    if cancelled: reasons.append("controlled_preview_interrupted")
    return {"accepted_in_lab":not reasons, "reasons":reasons, "automatic_application":False,
            "final_pose":"original_after_preview_cancel"}


def unphysical(points, frame):
    if any(len(p)!=2 or not all(g.number(x) for x in p) for p in points):
        raise ValueError("invalid backend coordinates")
    return [[(p[k]-frame["center"][k])/frame["unit"] for k in (0,1)] for p in points]


def backend_invariants(sdk, kind):
    interrupted = kind == "interrupt_control"
    return (all(sdk.get(k) is True for k in ("state_restored", "rollback_pixels_identical", "rollback_reload_pixels_identical",
                "rollback_inp_equal", "mesh_uv_origin_indices_uuid_preserved", "texture_pixels_preserved"))
            and sdk.get("preview_cancelled_by_control") is interrupted
            and sdk.get("preview_inp_exercised") is (not interrupted)
            and sdk.get("final_state") == "original_pose_after_preview_cancel")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check","run"))
    parser.add_argument("--work", type=Path, default=ROOT/"build/p05/smoothing/campaign")
    parser.add_argument("--models", type=Path, default=ROOT/"build/p05/visual/models")
    parser.add_argument("--core-report", type=Path, default=ROOT/"artifacts/p05.json")
    parser.add_argument("--native-host", type=Path)
    parser.add_argument("--visual-report", type=Path, default=ROOT/"artifacts/p05-visual.json")
    parser.add_argument("--visual-work", type=Path, default=ROOT/"build/p05/visual/campaign")
    parser.add_argument("--prepare-deps", action="store_true")
    parser.add_argument("--mesa", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT/"artifacts/p05-smoothing.json")
    args = parser.parse_args(argv); spec = load_spec(); image_spec = visual.load_spec()
    if args.command == "check":
        print(json.dumps({"result":"smoothing_spec_checked","real_proposals":46,"controls":5,"stage_complete":False}));return 0
    if args.work.exists(): parser.error("fresh work directory required")
    args.work = args.work.resolve(); args.work.mkdir(parents=True)
    report = {"schema_version":1,"stage":"P05","audit":"R06","scope":spec["scope"],
        "source_commit":pinned.git(ROOT,"rev-parse","HEAD"),"source_sha256":{p:visual.sha(ROOT/p) for p in SOURCE_FILES},
        "spec_sha256":visual.sha(SPEC),"visual_spec_sha256":visual.sha(visual.SPEC),
        "stage_complete":False,"production_dependencies_approved":False,"automatic_application":False,
        "license":image_spec["license"],"attribution":image_spec["attribution"],"models_commit":image_spec["models_commit"],
        "models":[],"cases":[],"protocol_controls":[],"steps":{},"failures":[],
        "limits":["Isolated real textured Parts, laboratory point handles/poses; not artist rig, FK/IK, Session or UI.",
                  "M13 between original pose and preview is a conservative deviation budget, not ground truth for artistic quality.",
                  "Positive/negative controls are analytic test data, not automatic repair successes.",
                  "Every preview is cancelled. No production project or dependency approval is changed.",
                  "Software GL only; not physical GPUs, installer or clean Windows qualification."]}
    def step(name, command, timeout=900, env=None):
        r=visual.abi.run_logged(command,args.work/"logs"/(name+".log"),timeout=timeout,env=env)
        report["steps"][name]={"exit":r["codigo_saida"],"seconds":r["segundos"],"log_sha256":visual.sha(args.work/"logs"/(name+".log"))}
        if r["codigo_saida"]:
            detail=r["saida"].strip()[-1536:];report["steps"][name]["diagnostic"]=detail
            raise RuntimeError(name+" failed: "+detail)
    try:
        if core.gate()["unmet"]:raise ValueError("P05 predecessors not complete")
        native=visual.native_binary(args.core_report,args.native_host)
        previous=verified_visual_report(args.visual_report)
        selected=visual.verified_sdk();found=visual.verified_models(args.models,args.prepare_deps)
        report.update(sdk_commit=selected["inochi2d"]["commit"],dependencies=previous["dependencies"],
            original_dependencies=previous["original_dependencies"],core_report_sha256=visual.sha(args.core_report),
            visual_report_sha256=visual.sha(args.visual_report),native_binary_sha256=visual.sha(native))
        binary=visual.build_host(args.work,"smoothing_host",step);report["visual_binary_sha256"]=visual.sha(binary)
        if args.mesa:report["mesa_archive_sha256"]=visual.prepare_mesa(args.work,True,step,args.visual_work/"mesa.7z")
        env=dict(os.environ,LIBGL_ALWAYS_SOFTWARE="1",GALLIUM_DRIVER="llvmpipe")
        generated=[];sheet_rows=[]
        for model in found:
            source_hash=visual.sha(model);content=visual.read_model(model)
            pending=[];request={"protocol":"P05_SMOOTHING_V1","cases":[]}
            def add(id_, entry, case, frame, before, proposal, kind, **extra):
                geometric=g.proposal_check(case,before,proposal)
                pending.append({"id":id_,"part":entry["id"],"model":model.name,"uuid":entry["uuid"],
                    "kind":kind,"case":case,"frame":frame,"before":before,"proposal":proposal,
                    "geometry":geometric,**extra})
                request["cases"].append({"id":id_,"uuid":entry["uuid"],"unit":frame["unit"],"center":frame["center"],
                    "zoom":visual.SIZE/(12*frame["unit"]),"before":visual.physical(before,frame),
                    "proposal":visual.physical(proposal,frame),"cancel_after_preview":kind=="interrupt_control"})
            for entry in (p for p in image_spec["parts"] if p["model"]==model.name):
                part=visual.find_part(content,entry)
                for pose in spec["poses"]:
                    case,frame=visual.make_case(part,pose);case["alpha"]=frame["alpha"]
                    natives={}
                    for mode in spec["modes"]:
                        r=subprocess.run([str(native),mode],input=g.encode_case(case,"libigl-"+mode),capture_output=True,timeout=30)
                        if r.returncode:raise ValueError("native proposal failed: "+entry["id"]+"/"+mode)
                        result=g.decode_result(r.stdout);natives[mode]=result
                        raw="idw4" if mode=="idw4-component" else "harmonic"
                        audit=core.evaluate(case,"libigl-"+mode,result,natives.get(raw) if mode.endswith("-component") else None)
                        if not audit["contract_valid"] or len(result["proposal"])!=len(case["vertices"]):
                            raise ValueError("native solver/proposal contract differs")
                        strengths=spec["bad_geometry_strengths"] if audit["geometry"]["bad_faces"] else spec["healthy_geometry_strengths"]
                        for strength in strengths:
                            id_="SR-"+entry["id"]+"-"+pose+"-"+mode+"-s"+str(int(strength*1000))
                            proposed=blend(result["vertices"],result["proposal"],strength)
                            add(id_,entry,case,frame,result["vertices"],proposed,"native_proposal",pose=pose,
                                variant="libigl-"+mode,strength=strength,solver_audit=audit)
                if entry["id"]==spec["control_part"]:
                    case,frame=visual.make_case(part,"identity");before,proposal,origin=controlled_repair(case)
                    for control in spec["controls"]:
                        candidate=copy.deepcopy(proposal)
                        if control=="no-change":candidate=copy.deepcopy(before)
                        elif control=="anchor":candidate[case["handles"][0]][0]+=.02
                        elif control=="budget":candidate=[[x+.6,y] for x,y in proposal]
                        kind="positive_control" if control=="positive" else "interrupt_control" if control=="interrupt" else "negative_control"
                        add("SC-"+control,entry,case,frame,before,candidate,kind,control=control,control_origin=origin)
            folder=args.work/model.stem;folder.mkdir();path=folder/"request.json"
            path.write_text(json.dumps(request,allow_nan=False),encoding="utf-8")
            if model==found[0]:
                malformed={}
                for name,key,value in (("version","protocol","P05_SMOOTHING_V2"),):
                    malformed[name]=json.dumps(dict(request,**{key:value})).encode()
                for name,key,value in (("unit","unit",0),("unsafe_id","id","../escape"),("uuid_bool","uuid",True),
                                       ("count","before",[]),("cancel_type","cancel_after_preview",1)):
                    bad=copy.deepcopy(request);bad["cases"][0][key]=value;malformed[name]=json.dumps(bad).encode()
                bad=copy.deepcopy(request);bad["cases"][0]["proposal"][0][0]=float("nan");malformed["nonfinite"]=json.dumps(bad).encode()
                malformed["duplicate"]=json.dumps(dict(request,cases=[request["cases"][0]]*2)).encode()
                malformed["truncated"]=b'{"protocol":';malformed["byte_limit"]=b" "*(4*1024*1024+1)
                for name,data in malformed.items():
                    bad=args.work/("invalid-"+name+".json");bad.write_bytes(data);dest=args.work/("invalid-"+name)
                    probe=subprocess.run([str(binary),str(model.resolve()),str(bad),str(dest)],capture_output=True,timeout=20,env=env)
                    passed=probe.returncode==2 and not probe.stdout and 0<len(probe.stderr)<=1024 and not dest.exists()
                    report["protocol_controls"].append({"id":name,"passed":passed,"exit":probe.returncode})
                    if not passed:raise ValueError("protocol control failed: "+name)
            step(model.stem+"-preview",[str(binary),str(model.resolve()),str(path),str(folder)],timeout=600,env=env)
            host=json.loads((folder/"host.json").read_text(encoding="utf-8"))
            if (host["protocol"]!="P05_SMOOTHING_RESULT_V1" or not host["source_state_unchanged"]
                    or (host["width"],host["height"])!=(visual.SIZE,visual.SIZE)
                    or [x["id"] for x in host["cases"]]!=[x["id"] for x in pending]):raise ValueError("SDK result IDs/schema differ")
            for item,sdk in zip(pending,host["cases"]):
                names=["before","before-reference","preview","preview-reference","rollback","rollback-reloaded"]
                if sdk["preview_inp_exercised"]:names.append("preview-reloaded")
                buffers={kind:(folder/(item["id"]+"-"+kind+".rgba")).read_bytes() for kind in names}
                fidelity={"before":visual.compare_rgba(buffers["before-reference"],buffers["before"],256,256),
                    "preview":visual.compare_rgba(buffers["preview-reference"],buffers["preview"],256,256)}
                if sdk["preview_inp_exercised"]:fidelity["preview_reloaded"]=visual.compare_rgba(buffers["preview"],buffers["preview-reloaded"],256,256)
                deviation=visual.compare_rgba(buffers["before"],buffers["preview"],256,256)
                frame=item["frame"];sdk_case=dict(item["case"],vertices=unphysical(sdk["rest_vertices"],frame))
                sdk_before=unphysical(sdk["before_vertices"],frame);sdk_after=unphysical(sdk["preview_vertices"],frame)
                sdk_geometry=g.proposal_check(sdk_case,sdk_before,sdk_after)
                decision=screen(item["geometry"],sdk_geometry,deviation,sdk["preview_cancelled_by_control"])
                tolerance=image_spec["normalized_coordinate_tolerance"]
                errors={"rest":g.max_error(sdk_case["vertices"],item["case"]["vertices"]),
                        "before":g.max_error(sdk_before,item["before"]),"preview":g.max_error(sdk_after,item["proposal"])}
                invariants=backend_invariants(sdk,item["kind"])
                valid=(invariants and sdk["uuid"]==item["uuid"] and all(x["aprovado"] for x in fidelity.values())
                       and max(errors.values())<=tolerance and max(sdk[k] for k in ("before_coordinate_error","preview_coordinate_error","rollback_coordinate_error"))<=tolerance
                       and buffers["before"]==buffers["rollback"]==buffers["rollback-reloaded"])
                if item["kind"]!="native_proposal":
                    valid &= decision["accepted_in_lab"] == (item["kind"]=="positive_control")
                valid &= sdk["preview_cancelled_by_control"] == (item["kind"]=="interrupt_control")
                images={}
                for kind in ("before","preview","rollback"):
                    png=folder/(item["id"]+"-"+kind+".png");visual.save_png(png,buffers[kind])
                    images[kind]={"file":model.stem+"/"+png.name,"png_sha256":visual.sha(png)}
                sdk={k:v for k,v in sdk.items() if k not in ("rest_vertices","before_vertices","preview_vertices")}
                result={k:v for k,v in item.items() if k not in ("case","frame","before","proposal")}
                result.update(sdk=sdk,sdk_geometry=sdk_geometry,coordinate_errors=errors,fidelity=fidelity,
                              visual_deviation=deviation,screening=decision,images=images,verified=bool(valid))
                report["cases"].append(result)
                if not valid:report["failures"].append(item["id"]+": preview/rollback/control verification failed")
                if (item["kind"]!="native_proposal" or item["geometry"]["before"]["bad_faces"] and item.get("variant")=="libigl-idw4"):
                    sheet_rows.append((model.stem,item["id"]))
            report["models"].append({"file":model.name,"sha256_before":source_hash,"sha256_after":visual.sha(model),
                "original_preserved":source_hash==visual.sha(model),"renderer":host["renderer"],"host_json_sha256":visual.sha(folder/"host.json")})
            if source_hash!=visual.sha(model):raise ValueError("original model changed")
            generated+=pending
        if sum(c["kind"]=="native_proposal" for c in generated)!=spec["real_proposals"] or len(generated)!=51:
            raise ValueError("proposal/control count differs from pinned corpus")
        width,height=3*256,len(sheet_rows)*256;sheet=bytearray(width*height*4)
        for row,(model,id_) in enumerate(sheet_rows):
            for col,kind in enumerate(("before","preview","rollback")):
                data=(args.work/model/(id_+"-"+kind+".rgba")).read_bytes()
                for y in range(256):
                    start=((row*256+y)*width+col*256)*4;sheet[start:start+1024]=data[y*1024:(y+1)*1024]
        visual.save_png(args.work/"comparison-sheet.png",sheet,width,height)
        report["contact_sheet"]={"file":"comparison-sheet.png","sha256":visual.sha(args.work/"comparison-sheet.png"),
            "columns":["before","preview","rollback"],"rows":[i for _,i in sheet_rows]}
        report["result"]="incomplete" if report["failures"] else "research_executed_with_characterized_rejections"
    except (OSError,ValueError,RuntimeError,KeyError,subprocess.SubprocessError) as error:
        report["result"]="incomplete";report["failures"].append(str(error))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({"result":report["result"],"previews":len(report["cases"]),
        "real_accepted":sum(c["kind"]=="native_proposal" and c["screening"]["accepted_in_lab"] for c in report["cases"]),
        "positive_controls_accepted":sum(c["kind"]=="positive_control" and c["screening"]["accepted_in_lab"] for c in report["cases"]),
        "protocol_controls":len(report["protocol_controls"]),"failures":report["failures"],"stage_complete":False},ensure_ascii=False))
    return int(bool(report["failures"]))


if __name__=="__main__":sys.exit(main())
