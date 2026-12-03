#!/usr/bin/env python3
"""P04 research oracle: polygon areas, alpha masks and independent mesh checks.

No triangulation engine and no production/editor code. Raster checks use 64x64
pixel centres; they are not a proof against all subpixel intersections.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import math
import struct

EPS = 1e-9
MAX_VERTICES = 4096
MAX_TRIANGLES = 4 * MAX_VERTICES


def cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def signed_area(ring):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1])) / 2


def on_segment(p, a, b):
    return abs(cross(a, b, p)) <= EPS and all(min(a[k], b[k]) - EPS <= p[k] <= max(a[k], b[k]) + EPS for k in (0, 1))


def intersects(a, b, c, d):
    ca, cb, cc, cd = cross(a, b, c), cross(a, b, d), cross(c, d, a), cross(c, d, b)
    if ca * cb < -EPS and cc * cd < -EPS:
        return True
    return any(on_segment(p, x, y) for p, x, y in ((c, a, b), (d, a, b), (a, c, d), (b, c, d)))


def inside_ring(p, ring, boundary=True):
    inside = False
    for a, b in zip(ring, ring[1:] + ring[:1]):
        if on_segment(p, a, b):
            return boundary
        if (a[1] > p[1]) != (b[1] > p[1]):
            x = a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
            if p[0] < x:
                inside = not inside
    return inside


def in_component(p, component):
    rings = component["rings"]
    return inside_ring(p, rings[0]) and not any(inside_ring(p, h) for h in rings[1:])


def flatten(case):
    return [p for c in case["components"] for group in [*c["rings"], c.get("interior", [])] for p in group]


def domain_area(case):
    return sum(abs(signed_area(c["rings"][0])) - sum(abs(signed_area(h)) for h in c["rings"][1:]) for c in case["components"])


def validate_case(case):
    components = case.get("components")
    if not isinstance(components, list) or not 1 <= len(components) <= 64:
        raise ValueError("invalid component count")
    seen = set()
    for component in components:
        rings = component.get("rings")
        if not isinstance(rings, list) or not 1 <= len(rings) <= 128:
            raise ValueError("invalid ring count")
        for ring in [*rings, component.get("interior", [])]:
            if not isinstance(ring, list):
                raise ValueError("ring/points must be a list")
            for p in ring:
                if not isinstance(p, (list, tuple)) or len(p) != 2 or any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or abs(x) > 1e6 for x in p):
                    raise ValueError("invalid/nonfinite point")
                if tuple(p) in seen:
                    raise ValueError("duplicate point; canonical rings are open")
                seen.add(tuple(p))
        for ring in rings:
            if len(ring) < 3 or abs(signed_area(ring)) <= EPS:
                raise ValueError("degenerate ring")
            edges = list(zip(ring, ring[1:] + ring[:1]))
            for i, (a, b) in enumerate(edges):
                for j in range(i + 1, len(edges)):
                    if j == i + 1 or (i == 0 and j == len(edges) - 1):
                        continue
                    if intersects(a, b, *edges[j]):
                        raise ValueError("self-intersecting ring")
        for h in rings[1:]:
            if not all(inside_ring(p, rings[0], boundary=False) for p in h):
                raise ValueError("hole outside/touching outer ring")
        for i, ring in enumerate(rings):
            for other in rings[i + 1:]:
                if any(intersects(a, b, c, d) for a, b in zip(ring, ring[1:] + ring[:1]) for c, d in zip(other, other[1:] + other[:1])):
                    raise ValueError("intersecting ring boundaries")
        for i, h in enumerate(rings[1:]):
            if any(inside_ring(h[0], other) or inside_ring(other[0], h) for other in rings[i + 2:]):
                raise ValueError("overlapping holes")
        for p in component.get("interior", []):
            if not inside_ring(p, rings[0], boundary=False) or any(inside_ring(p, h) for h in rings[1:]):
                raise ValueError("interior sample outside component")
    if not 3 <= len(seen) <= MAX_VERTICES:
        raise ValueError("vertex limit exceeded")
    for i, component in enumerate(components):
        for other in components[i + 1:]:
            for a_ring in component["rings"]:
                for b_ring in other["rings"]:
                    if any(intersects(a, b, c, d) for a, b in zip(a_ring, a_ring[1:] + a_ring[:1]) for c, d in zip(b_ring, b_ring[1:] + b_ring[:1])):
                        raise ValueError("intersecting component boundaries")
            if in_component(component["rings"][0][0], other) or in_component(other["rings"][0][0], component):
                raise ValueError("overlapping components")
    expected = case.get("expected_area")
    if isinstance(expected, bool) or not isinstance(expected, (int, float)) or not math.isfinite(expected) or abs(expected - domain_area(case)) > EPS:
        raise ValueError("declared area does not match independent polygon area")


def alpha_mask(case, width=64, height=64):
    return bytes(int(any(in_component((x + 0.5, y + 0.5), c) for c in case["components"])) for y in range(height) for x in range(width))


def mask_tga(case):
    # Same deterministic, uncompressed BGRA/top-left representation as Q01.
    header = struct.pack('<BBBHHBHHHHBB', 0, 0, 2, 0, 0, 0, 0, 0, 64, 64, 32, 0x28)
    return header + b''.join(bytes((180, 110, 210, p * 255)) for p in alpha_mask(case))


def convex_hull(points):
    pts = sorted(set(tuple(p) for p in points))
    def half(seq):
        out = []
        for p in seq:
            while len(out) >= 2 and cross(out[-2], out[-1], p) <= EPS:
                out.pop()
            out.append(p)
        return out
    return [list(p) for p in half(pts)[:-1] + half(reversed(pts))[:-1]]


def hull_case(case):
    hull = convex_hull(flatten(case))
    return {"id": case["id"], "expected_area": abs(signed_area(hull)),
            "components": [{"rings": [hull], "interior": []}]}


def validate_mesh(case, mesh):
    """Report geometric findings; never confuse campaign completion with approval."""
    errors = []
    vertices, triangles = mesh.get("vertices"), mesh.get("triangles")
    if not isinstance(vertices, list) or not 3 <= len(vertices) <= MAX_VERTICES:
        return {"valid": False, "errors": ["invalid_vertex_count"]}
    if any(not isinstance(p, (tuple, list)) or len(p) != 2 or any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or abs(x) > 1e6 for x in p) for p in vertices):
        return {"valid": False, "errors": ["invalid_or_nonfinite_vertex"]}
    if not isinstance(triangles, list) or not 1 <= len(triangles) <= MAX_TRIANGLES:
        return {"valid": False, "errors": ["invalid_triangle_count"]}
    if any(not isinstance(t, (tuple, list)) or len(t) != 3 or any(type(i) is not int or not 0 <= i < len(vertices) for i in t) for t in triangles):
        return {"valid": False, "errors": ["invalid_index"]}
    if len({tuple(sorted(t)) for t in triangles}) != len(triangles):
        errors.append("duplicate_triangle")
    area = 0.0
    angles = []
    coverage = bytearray(64 * 64)
    interiors = bytearray(64 * 64)
    winding = Counter()
    edges = Counter()
    for indices in triangles:
        a, b, c = [vertices[i] for i in indices]
        signed = cross(a, b, c)
        area += abs(signed) / 2
        if abs(signed) <= EPS:
            errors.append("degenerate_triangle")
            continue
        winding["ccw" if signed > 0 else "cw"] += 1
        for i, j in zip(indices, indices[1:] + indices[:1]):
            edges[tuple(sorted((i, j)))] += 1
        lengths = [math.dist(a, b), math.dist(b, c), math.dist(c, a)]
        for i in range(3):
            u, v, opposite = lengths[i], lengths[(i + 1) % 3], lengths[(i + 2) % 3]
            angles.append(math.degrees(math.acos(max(-1, min(1, (u*u + v*v - opposite*opposite) / (2*u*v))))))
        for y in range(max(0, math.floor(min(a[1], b[1], c[1]))), min(64, math.ceil(max(a[1], b[1], c[1])))):
            for x in range(max(0, math.floor(min(a[0], b[0], c[0]))), min(64, math.ceil(max(a[0], b[0], c[0])))):
                p = (x + 0.5, y + 0.5)
                signs = [cross(a, b, p), cross(b, c, p), cross(c, a, p)]
                if min(signs) >= -EPS or max(signs) <= EPS:
                    coverage[y * 64 + x] = 1
                if min(signs) > EPS or max(signs) < -EPS:
                    interiors[y * 64 + x] = min(2, interiors[y * 64 + x] + 1)
    expected = case["expected_area"]
    if abs(area - expected) > max(1e-7, abs(expected) * 1e-9):
        errors.append("area_mismatch")
    mask = alpha_mask(case)
    mismatches = sum(a != b for a, b in zip(mask, coverage))
    if mismatches:
        errors.append("pixel_coverage_mismatch")
    overlap = sum(x > 1 for x in interiors)
    if overlap:
        errors.append("overlapping_interiors")
    if any(count > 2 for count in edges.values()):
        errors.append("non_manifold_edges")
    used = {i for t in triangles for i in t}
    for component in case["components"]:
        for p in component.get("interior", []):
            if not any(vertices[i] == p for i in used):
                errors.append("missing_required_interior_sample")
    canonical = sorted(sorted((float(vertices[i][0]) or 0.0, float(vertices[i][1]) or 0.0) for i in t) for t in triangles)
    return {"valid": not errors, "errors": sorted(set(errors)), "area": area,
            "expected_area": expected, "vertices": len(vertices), "triangles": len(triangles),
            "unused_vertices": len(vertices) - len(used), "minimum_angle_degrees": min(angles) if angles else None,
            "angles_below_5_degrees": sum(a < 5 for a in angles), "winding": dict(winding),
            "mask_mismatches": mismatches, "overlap_samples": overlap,
            "geometry_sha256": hashlib.sha256(json.dumps(canonical, separators=(',', ':')).encode()).hexdigest()}
