#!/usr/bin/env python3
"""Independent scalar oracles for the P05 CPU experiment. BSD-2-Clause."""
from __future__ import annotations

import math

MAX_VERTICES, MAX_FACES, MAX_HANDLES, MAX_IO = 1024, 4096, 16, 1048576
POLICY_VARIANTS = ("libigl-idw4-component", "libigl-harmonic4-component")
VARIANTS = ("sdk-offsets", "libigl-manual", "libigl-idw4", "libigl-harmonic") + POLICY_VARIANTS


def number(x):
    return type(x) in (int, float) and math.isfinite(x) and abs(x) <= 1e6


def area2(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def components(n, faces):
    graph = [set() for _ in range(n)]
    for a, b, c in faces:
        for x, y in ((a,b),(b,c),(c,a)):
            graph[x].add(y); graph[y].add(x)
    left, found = set(range(n)), []
    while left:
        queue, comp = [min(left)], set()
        while queue:
            x = queue.pop()
            if x in comp:
                continue
            comp.add(x); queue.extend(graph[x]-comp)
        left -= comp; found.append(comp)
    return found


def weights_check(weights, n, h):
    if len(weights) != n or any(len(row) != h for row in weights):
        raise ValueError("weight matrix shape")
    if any(not number(w) for row in weights for w in row):
        raise ValueError("nonfinite weights")
    minimum = min(w for row in weights for w in row)
    error = max(abs(sum(row)-1) for row in weights)
    influences = max(sum(w > 1e-9 for w in row) for row in weights)
    return {"valid": minimum >= -1e-9 and error <= .001,
            "minimum": minimum, "max_sum_error": error,
            "max_influences": influences, "within_four_influences": influences <= 4}


def validate_case(case):
    v, f, b, t, w = (case[k] for k in ("vertices", "faces", "handles", "transforms", "manual_weights"))
    if not 3 <= len(v) <= MAX_VERTICES or not 1 <= len(f) <= MAX_FACES or not 1 <= len(b) <= MAX_HANDLES:
        raise ValueError("case count limit")
    if any(len(p) != 2 or not all(number(x) for x in p) for p in v):
        raise ValueError("invalid vertex")
    if len(set(map(tuple,v))) != len(v):
        raise ValueError("duplicate vertex")
    if len(b) != len(set(b)) or any(type(x) is not int or not 0 <= x < len(v) for x in b):
        raise ValueError("invalid handle")
    if len(t) != len(b) or any(len(a) != 6 or not all(number(x) for x in a) for a in t):
        raise ValueError("invalid affine transform")
    if not number(case["alpha"]) or not 0 <= case["alpha"] <= 1:
        raise ValueError("invalid blend")
    keys = set()
    for face in f:
        if len(face) != 3 or any(type(x) is not int or not 0 <= x < len(v) for x in face) or len(set(face)) != 3:
            raise ValueError("invalid face")
        key = tuple(sorted(face))
        if key in keys or abs(area2(*(v[i] for i in face))) <= 1e-12:
            raise ValueError("duplicate/degenerate rest face")
        keys.add(key)
    if not weights_check(w,len(v),len(b))["valid"]:
        raise ValueError("invalid manual weights")


def reference_pose(case, weights):
    result = []
    for (x,y), row in zip(case["vertices"],weights):
        px = sum(w*(a*x+b*y+c) for w,(a,b,c,d,e,f) in zip(row,case["transforms"]))
        py = sum(w*(d*x+e*y+f) for w,(a,b,c,d,e,f) in zip(row,case["transforms"]))
        result.append([x+case["alpha"]*(px-x),y+case["alpha"]*(py-y)])
    return result


def inverse_distance(case, *, components_only=False):
    """Reference, inverse squared Euclidean distance; deterministic top-four."""
    out = []
    membership = {}
    if components_only:
        for comp in components(len(case["vertices"]),case["faces"]):
            allowed = [i for i,b in enumerate(case["handles"]) if b in comp]
            if not allowed: raise ValueError("component_without_anchor")
            for i in comp: membership[i]=allowed
    for vertex,(x,y) in enumerate(case["vertices"]):
        allowed = membership[vertex] if components_only else range(len(case["handles"]))
        distances = [(math.hypot(x-case["vertices"][case["handles"][i]][0],y-case["vertices"][case["handles"][i]][1]),i) for i in allowed]
        chosen = sorted(distances)[:4]
        row = [0.] * len(case["handles"])
        if chosen[0][0] == 0:
            row[chosen[0][1]] = 1.
        else:
            scale = chosen[0][0]
            raw = [(i,(scale/d)**2) for d,i in chosen]
            total = sum(w for _,w in raw)
            for i,w in raw:
                row[i] = w/total
        out.append(row)
    return out


def project_four(case, raw):
    """Reference policy; retain top four local weights, audit all removed mass."""
    n,h=len(case["vertices"]),len(case["handles"])
    if not weights_check(raw,n,h)["valid"]: raise ValueError("invalid raw weights")
    allowed={}
    for comp in components(n,case["faces"]):
        local=[j for j,b in enumerate(case["handles"]) if b in comp]
        if not local: raise ValueError("component_without_anchor")
        for i in comp: allowed[i]=local
    result=[]; removed=[]; roundoff=0
    for i,row in enumerate(raw):
        roundoff += sum(w<0 for w in row)
        selected=sorted(allowed[i],key=lambda j:(-max(0,row[j]),j))[:4]
        total=sum(max(0,row[j]) for j in selected)
        if total<=1e-15: raise ValueError("vertex_without_influence")
        result.append([max(0,w)/total if j in selected else 0. for j,w in enumerate(row)])
        removed.append(sum(max(0,w) for j,w in enumerate(row) if j not in selected))
    return result,{"maximum_removed_positive_mass":max(removed),"negative_roundoff_values_clipped":roundoff}


def max_error(a, b):
    if len(a) != len(b) or any(len(x) != len(y) for x,y in zip(a,b)):
        raise ValueError("comparison shape")
    return max(abs(x-y) for row,other in zip(a,b) for x,y in zip(row,other))


def harmonic_residual(case, weights):
    """Independent 2D cotangent Laplace residual, scaled by absolute row sum."""
    v=case["vertices"]; edges=[{} for _ in v]
    for face in case["faces"]:
        for a,b,c in ((face[0],face[1],face[2]),(face[1],face[2],face[0]),(face[2],face[0],face[1])):
            u=[v[a][j]-v[c][j] for j in (0,1)]; t=[v[b][j]-v[c][j] for j in (0,1)]
            cot=(u[0]*t[0]+u[1]*t[1])/abs(u[0]*t[1]-u[1]*t[0])
            edges[a][b]=edges[a].get(b,0)+cot/2
            edges[b][a]=edges[b].get(a,0)+cot/2
    residual=0.
    for i,row in enumerate(edges):
        if i in case["handles"]: continue
        scale=max(1.,sum(abs(x) for x in row.values()))
        for k in range(len(case["handles"])):
            residual=max(residual,abs(sum(c*(weights[i][k]-weights[j][k]) for j,c in row.items()))/scale)
    return residual


def geometry(case, vertices):
    rest, faces = case["vertices"], case["faces"]
    if len(rest) != len(vertices) or any(len(p) != 2 or not all(number(x) for x in p) for p in vertices):
        raise ValueError("invalid deformed vertices")
    inverted = collapsed = 0
    area_rest = area_deformed = 0.
    ratios, stretches = [], []
    edges = set()
    for face in faces:
        a = area2(*(rest[i] for i in face)); b = area2(*(vertices[i] for i in face))
        ratio = b/a
        collapsed += abs(ratio) <= 1e-8
        inverted += ratio < -1e-8
        ratios.append(ratio); area_rest += abs(a); area_deformed += abs(b)
        for i,j in zip(face,face[1:]+face[:1]):
            edges.add(tuple(sorted((i,j))))
    for i,j in edges:
        stretches.append(math.dist(vertices[i],vertices[j])/math.dist(rest[i],rest[j]))
    return {"inverted_faces": inverted, "collapsed_faces": collapsed,
            "bad_faces": inverted+collapsed, "unsigned_area_ratio": area_deformed/area_rest,
            "minimum_signed_area_ratio": min(ratios), "max_edge_stretch": max(stretches)}


def proposal_check(case, posed, proposed):
    before, after = geometry(case,posed), geometry(case,proposed)
    anchors = max(math.dist(posed[i],proposed[i]) for i in case["handles"])
    drift = max(math.dist(a,b) for a,b in zip(posed,proposed))
    reasons = []
    if anchors > 1e-9: reasons.append("anchor_moved")
    if drift > .5: reasons.append("displacement_budget_exceeded")
    if after["bad_faces"] >= before["bad_faces"]: reasons.append("no_strict_reduction_of_bad_faces")
    for key in ("inverted_faces","collapsed_faces","max_edge_stretch"):
        if after[key] > before[key]+1e-8: reasons.append(key+"_worsened")
    return {"accepted": not reasons, "reasons": reasons, "anchor_error": anchors,
            "maximum_displacement": drift, "before": before, "after": after,
            "rollback_keeps_original": bool(reasons)}


def encode_case(case, variant):
    validate_case(case)
    # SDK receives a known target as offsets. It does not generate weights.
    rows = [f"P05_INPUT_V1 {len(case['vertices'])} {len(case['faces'])} {len(case['handles'])} {case['alpha']:.17g}"]
    rows += [" ".join(format(x,'.17g') for x in row) for row in case["vertices"]]
    rows += [" ".join(map(str,row)) for row in case["faces"]]
    rows += [" ".join(map(str,case["handles"]))]
    rows += [" ".join(format(x,'.17g') for x in row) for row in case["transforms"]]
    rows += [" ".join(format(x,'.17g') for x in row) for row in case["manual_weights"]]
    if variant == "sdk-offsets":
        full = dict(case,alpha=1)
        rows += [" ".join(format(x-y,'.17g') for x,y in zip(p,v)) for p,v in zip(reference_pose(full,case["manual_weights"]),case["vertices"])]
    encoded = ("\n".join(rows)+"\n").encode("ascii")
    if len(encoded) > MAX_IO: raise ValueError("input byte limit")
    return encoded


def encode_sdk_pose(case, native_result):
    """Send actual posed C++ coordinates as SDK offsets, with no second blend."""
    geometry(case,native_result["vertices"])
    request=dict(case,alpha=1,manual_weights=native_result["weights"])
    prefix=encode_case(request,"libigl-manual")
    offsets="".join(" ".join(format(x-y,'.17g') for x,y in zip(p,v))+"\n"
                    for p,v in zip(native_result["vertices"],case["vertices"]))
    data=prefix+offsets.encode("ascii")
    if len(data)>MAX_IO: raise ValueError("input byte limit")
    return data


def decode_result(data):
    if len(data) > MAX_IO: raise ValueError("output byte limit")
    tokens = data.decode("ascii").split()
    if len(tokens) < 8 or tokens[0] != "P05_RESULT_V1": raise ValueError("protocol version")
    n,h,p,setup,evaluation,smooth,serde = map(int,tokens[1:8])
    if not 3 <= n <= MAX_VERTICES or not 1 <= h <= MAX_HANDLES or p not in (0,n) or any(x < 0 or x > 10**12 for x in (setup,evaluation,smooth,serde)):
        raise ValueError("output counts/time limit")
    if len(tokens) != 8+n*h+2*n+2*p: raise ValueError("truncated/trailing output")
    values = list(map(float,tokens[8:]))
    if any(not number(x) for x in values): raise ValueError("nonfinite output")
    w = [values[i*h:(i+1)*h] for i in range(n)]
    start = n*h
    v = [values[start+2*i:start+2*i+2] for i in range(n)]
    start += 2*n
    proposal = [values[start+2*i:start+2*i+2] for i in range(p)]
    return {"weights":w,"vertices":v,"proposal":proposal,"setup_ns":setup,"evaluation_ns":evaluation,"smooth_ns":smooth,"serde_ns":serde}
