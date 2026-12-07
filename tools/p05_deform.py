#!/usr/bin/env python3
"""P05: compare mesh deformation methods (editor original, libigl and others). Stdlib only.

Every method gets the same problem: a mesh made by the P04 winner (CDT with interior points),
a centerline from root to tip with 5 control points, and a task that moves the control points
(translate, rotate, bend 90 or 180 degrees, stretch, S wave). Each control point carries a
rigid frame (position and angle). Its handle is a small pin: the vertices within 3% of the
centerline length, at least the 3 nearest. Handle targets come from the reference deformation
of the task (class Task).

`corpus`    writes the synthetic shapes (strip, tapered strand, strip with a hole, strip with a
            loose island) with their centerlines.
`malhas`    meshes each image with the P04 harness (cdt-interno) and records the centerline:
            the given one for the synthetic shapes, the principal axis of the opaque pixels for
            real textures (root at the upper end).
`original`  runs the editor's Path Deform (CatmullSpline) on every mesh and task through the
            automation build. The path is the centerline extended by 15% of its length beyond
            both ends, as a user would draw it so that the whole part lies along the curve.
`tabela`    prints a Markdown table of a report.
`comparar`  the decision tables from saved lines (`linhas`, plain or .gz): per mesh group
            (synthetic, real) and method, inversions overall and where the reference itself does
            not invert, distortion, error and time on the non-rigid tasks, the method's half pose
            against the linear blend, and the R08 weight checks.

Metrics per deformed mesh (`metrics`): inverted triangles, area ratio, conformal distortion
(sigma1/sigma2 of each triangle's linear map) and isometric distortion (max(sigma1, 1/sigma2)),
handle error and non-finite vertices. Each task is also measured at half strength, computed by
the method and as the linear blend of rest and full pose, which is what the Inochi2D runtime shows
between two keypoints.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import p04_corpus  # noqa: E402
import p04_mesh_metrics as mesh_metrics  # noqa: E402

CONTROL_POINTS = 5
INSET = 0.05          # control points from 5% to 95% of the centerline
HANDLE_RADIUS = 0.03  # handle region radius, fraction of the centerline length (small pins)
HANDLE_MIN = 3        # at least the 3 nearest vertices, so a handle also fixes an orientation
PATH_EXTENSION = 0.15  # Path Deform: path extended beyond both ends, fraction of the length
TASKS = ("transladar", "girar45", "dobrar90", "dobrar180", "esticar", "onda")
FRAMES = ("pose", "meio_metodo", "meio_linear")
VERBOSE = True  # one line per mesh, task and method on stdout (off with --silencioso)
LINE_FIELDS = ("malha", "tarefa", "metodo", "quadro", "ok", "erro", "invertidos", "razao_area_total", "conformal_p95",
               "isometrica_p95", "erro_ideal_p95", "erro_ideal_max", "erro_alvo_max", "vertices_sem_alca",
               "deslocamento_sem_alca_max", "ignorados", "tempo_preparo_ms", "tempo_pose_ms", "pesos")


# ---------------------------------------------------------------- shapes

def capsule(x0: float, x1: float, cy: float, r: float):
    def inside(x, y):
        cx = min(max(x, x0), x1)
        return (x - cx) ** 2 + (y - cy) ** 2 <= r * r
    return inside


def strand(x0: float, x1: float, cy: float, r0: float, r1: float, bend: float):
    """Tapered strand from a wide root (x0, radius r0) to a narrow tip (x1, radius r1),
    with the centerline bent by `bend` pixels (half sine)."""
    def centre(x):
        return cy + bend * math.sin(math.pi * (x - x0) / (x1 - x0))

    def inside(x, y):
        if x < x0 - r0 or x > x1 + r1:
            return False
        t = min(max((x - x0) / (x1 - x0), 0.0), 1.0)
        r = r0 + (r1 - r0) * t
        if x0 <= x <= x1:
            return abs(y - centre(x)) <= r
        end, radius = (x0, r0) if x < x0 else (x1, r1)
        return (x - end) ** 2 + (y - centre(end)) ** 2 <= radius * radius
    return inside


SHAPES = {
    # name: (width, height, inside, centerline root, centerline tip)
    "faixa": (512, 192, capsule(70, 442, 96, 36), (34, 96), (478, 96)),
    "mecha": (512, 192, strand(60, 440, 80, 34, 6, 30), (26, 80), (446, 80)),
    "faixa_buraco": (512, 192, lambda x, y: capsule(70, 442, 96, 40)(x, y) and not capsule(150, 362, 96, 14)(x, y),
                     (30, 96), (482, 96)),
    "faixa_ilha": (512, 256, lambda x, y: capsule(70, 380, 96, 36)(x, y) or (x - 460) ** 2 + (y - 210) ** 2 <= 24 ** 2,
                   (34, 96), (416, 96)),
}


def write_corpus(output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, (width, height, inside, root, tip) in SHAPES.items():
        rows = p04_corpus.raster(width, height, lambda x, y, f=inside: 255 if f(x, y) else 0)
        (output / f"{name}.png").write_bytes(p04_corpus.png(width, height, rows))
        files[f"{name}.png"] = {"raiz": list(root), "ponta": list(tip)}
    (output / "eixos.json").write_text(json.dumps(files, indent=1) + "\n", encoding="utf-8")
    return files


def principal_axis(width: int, height: int, alpha: bytes) -> tuple[list[float], list[float]] | None:
    """Ends of the principal axis of the opaque pixel centers; the root is the upper end
    (the left one on a horizontal axis)."""
    points = [(x + 0.5, y + 0.5) for y in range(height) for x in range(width)
              if alpha[y * width + x] >= mesh_metrics.ALPHA_THRESHOLD]
    if len(points) < 3:
        return None
    n = len(points)
    mx = sum(p[0] for p in points) / n
    my = sum(p[1] for p in points) / n
    sxx = sum((p[0] - mx) ** 2 for p in points) / n
    syy = sum((p[1] - my) ** 2 for p in points) / n
    sxy = sum((p[0] - mx) * (p[1] - my) for p in points) / n
    angle = 0.5 * math.atan2(2 * sxy, sxx - syy)
    dx, dy = math.cos(angle), math.sin(angle)
    if dy < 0 or (dy == 0 and dx < 0):
        dx, dy = -dx, -dy
    proj = [(p[0] - mx) * dx + (p[1] - my) * dy for p in points]
    lo, hi = min(proj), max(proj)
    return [mx + lo * dx, my + lo * dy], [mx + hi * dx, my + hi * dy]


# ---------------------------------------------------------------- tasks

def rotate(v, angle):
    c, s = math.cos(angle), math.sin(angle)
    return (c * v[0] - s * v[1], s * v[0] + c * v[1])


class Task:
    """A task as a continuous "strip" deformation: a rest point at distance u along the axis
    (from the root) and w across it goes to C(u) + w * N(u), where C is the posed centerline and
    N its normal. Only [s0, sN] (the control points) bends or stretches; before s0 and after sN
    the strip continues rigidly. This is the reference ("ideal") of every method, and the control
    points with their angles are its samples. `strength` 0.5 is the same task at half (half the
    angle, half the translation, half the extra length)."""

    STEP = 0.25  # px, largest integration step of the centerline; the real step divides [s0, sN] exactly

    def __init__(self, name: str, root, tip, strength: float = 1.0):
        if name not in TASKS:
            raise ValueError(f"tarefa desconhecida: {name}")
        self.name, self.strength = name, strength
        self.root = (float(root[0]), float(root[1]))
        ax, ay = tip[0] - root[0], tip[1] - root[1]
        self.length = math.hypot(ax, ay)
        self.d = (ax / self.length, ay / self.length)
        self.n = (-self.d[1], self.d[0])
        self.s = [self.length * (INSET + (1 - 2 * INSET) * i / (CONTROL_POINTS - 1)) for i in range(CONTROL_POINTS)]
        self.span = self.s[-1] - self.s[0]
        self.step = self.span / math.ceil(self.span / self.STEP)
        self.shift = (0.1 * self.length * strength, -0.05 * self.length * strength) if name == "transladar" else (0.0, 0.0)
        self._table: dict[int, list] = {}

    def theta(self, u: float) -> float:
        v = min(max(u, self.s[0]), self.s[-1]) - self.s[0]
        if self.name == "girar45":
            return math.radians(45) * self.strength
        if self.name in ("dobrar90", "dobrar180"):
            return math.radians(90 if self.name == "dobrar90" else 180) * self.strength * v / self.span
        if self.name == "onda":
            return math.radians(60) * self.strength * math.sin(2 * math.pi * v / self.span)
        return 0.0

    def speed(self, u: float) -> float:
        return 1 + 0.3 * self.strength if self.name == "esticar" and self.s[0] <= u <= self.s[-1] else 1.0

    def centre(self, u: float) -> tuple:
        """C(u): midpoint-rule integration from s0 on a STEP grid, cached in both directions."""
        if not self._table:
            base = (self.root[0] + self.d[0] * self.s[0] + self.shift[0], self.root[1] + self.d[1] * self.s[0] + self.shift[1])
            self._table = {1: [base], -1: [base]}
        k = round((u - self.s[0]) / self.step)
        direction = 1 if k >= 0 else -1
        table = self._table[direction]
        while len(table) <= abs(k):
            j = len(table) - 1
            um = self.s[0] + direction * (j + 0.5) * self.step
            heading = rotate(self.d, self.theta(um))
            x, y = table[-1]
            factor = direction * self.step * self.speed(um)
            table.append((x + factor * heading[0], y + factor * heading[1]))
        x0, y0 = table[abs(k)]
        extra = (u - self.s[0]) - k * self.step  # |extra| <= step / 2
        heading = rotate(self.d, self.theta(u))
        return (x0 + extra * self.speed(u) * heading[0], y0 + extra * self.speed(u) * heading[1])

    def map(self, x) -> tuple:
        rx, ry = x[0] - self.root[0], x[1] - self.root[1]
        u, w = rx * self.d[0] + ry * self.d[1], rx * self.n[0] + ry * self.n[1]
        c = self.centre(u)
        normal = rotate(self.n, self.theta(u))
        return (c[0] + w * normal[0], c[1] + w * normal[1])

    def spec(self) -> dict:
        rest = [(self.root[0] + self.d[0] * si, self.root[1] + self.d[1] * si) for si in self.s]
        return {"tarefa": self.name, "intensidade": self.strength, "comprimento": self.length, "direcao": self.d,
                "repouso": [list(p) for p in rest], "pose": [list(self.centre(si)) for si in self.s],
                "angulos": [self.theta(si) for si in self.s]}


def task(name: str, root, tip, strength: float = 1.0) -> dict:
    """Control points at rest and posed, with the angle of each posed frame."""
    return Task(name, root, tip, strength).spec()


def handles(vertices: list, spec: dict) -> list[list[int]]:
    """Vertices within HANDLE_RADIUS * length of each control point, and at least the
    HANDLE_MIN nearest ones (ties by index)."""
    radius = HANDLE_RADIUS * spec["comprimento"]
    out = []
    for p in spec["repouso"]:
        order = sorted(range(len(vertices)), key=lambda i: (math.dist(vertices[i], p), i))
        near = [i for i in order if math.dist(vertices[i], p) <= radius]
        out.append(sorted(near if len(near) >= HANDLE_MIN else order[:HANDLE_MIN]))
    return out


def handle_targets(vertices: list, regions: list[list[int]], reference: Task) -> dict[int, tuple]:
    """Target of each handle vertex: its image under the reference deformation."""
    return {i: reference.map(vertices[i]) for region in regions for i in region}


def path_points(spec: dict) -> tuple[list, list]:
    """Path Deform input: the control points plus one point beyond each end, along the end
    tangents of the rest and of the pose."""
    ext = PATH_EXTENSION * spec["comprimento"]
    d = spec["direcao"]

    def extend(points, first_angle, last_angle):
        a = rotate(d, first_angle)
        b = rotate(d, last_angle)
        return ([[points[0][0] - ext * a[0], points[0][1] - ext * a[1]]] + [list(p) for p in points]
                + [[points[-1][0] + ext * b[0], points[-1][1] + ext * b[1]]])

    return extend(spec["repouso"], 0.0, 0.0), extend(spec["pose"], spec["angulos"][0], spec["angulos"][-1])


# ---------------------------------------------------------------- metrics

def singular_values(j00, j01, j10, j11):
    """Singular values of [[j00, j01], [j10, j11]]; the second is negative for a reflection."""
    e, f = (j00 + j11) / 2, (j00 - j11) / 2
    g, h = (j10 + j01) / 2, (j10 - j01) / 2
    q, r = math.hypot(e, h), math.hypot(f, g)
    return q + r, q - r


def quantile(values: list, q: float):
    values = sorted(values)
    if not values:
        return None
    return values[max(0, min(len(values) - 1, math.ceil(q * len(values)) - 1))]


def metrics(rest: list, indices: list, deformed: list, targets: dict[int, tuple] | None = None) -> dict:
    nonfinite = sum(1 for v in deformed if not (math.isfinite(v[0]) and math.isfinite(v[1])))
    inverted, area0, area1 = 0, 0.0, 0.0
    log_area, conformal, isometric = [], [], []
    for t in range(0, len(indices) - 2, 3):
        a, b, c = (rest[i] for i in indices[t:t + 3])
        p, q, r = (deformed[i] for i in indices[t:t + 3])
        u = (b[0] - a[0], b[1] - a[1], c[0] - a[0], c[1] - a[1])
        det0 = u[0] * u[3] - u[2] * u[1]
        if abs(det0) < 1e-12:
            continue
        w = (q[0] - p[0], q[1] - p[1], r[0] - p[0], r[1] - p[1])
        if not all(math.isfinite(x) for x in w):
            inverted += 1
            continue
        # J = W * U^-1 (columns are edge vectors).
        inv = (u[3] / det0, -u[2] / det0, -u[1] / det0, u[0] / det0)
        j00, j01 = w[0] * inv[0] + w[2] * inv[2], w[0] * inv[1] + w[2] * inv[3]
        j10, j11 = w[1] * inv[0] + w[3] * inv[2], w[1] * inv[1] + w[3] * inv[3]
        det = j00 * j11 - j01 * j10
        area0 += abs(det0) / 2
        area1 += det * abs(det0) / 2
        if det <= 1e-9:
            inverted += 1
            continue
        s1, s2 = singular_values(j00, j01, j10, j11)
        log_area.append(abs(math.log(det)))
        conformal.append(s1 / s2)
        isometric.append(max(s1, 1 / s2))
    triangles = len(indices) // 3
    result = {
        "triangulos": triangles, "vertices_nao_finitos": nonfinite, "invertidos": inverted,
        "fracao_invertidos": round(inverted / triangles, 4) if triangles else None,
        "razao_area_total": round(area1 / area0, 4) if area0 else None,
        "log_area_mediana": round(quantile(log_area, 0.5), 4) if log_area else None,
        "log_area_p95": round(quantile(log_area, 0.95), 4) if log_area else None,
        "conformal_mediana": round(quantile(conformal, 0.5), 4) if conformal else None,
        "conformal_p95": round(quantile(conformal, 0.95), 4) if conformal else None,
        "conformal_max": round(max(conformal), 3) if conformal else None,
        "isometrica_mediana": round(quantile(isometric, 0.5), 4) if isometric else None,
        "isometrica_p95": round(quantile(isometric, 0.95), 4) if isometric else None,
    }
    if targets:
        errors = [math.dist(deformed[i], t) for i, t in targets.items()
                  if math.isfinite(deformed[i][0]) and math.isfinite(deformed[i][1])]
        result["erro_alvo_mediana"] = round(quantile(errors, 0.5), 3) if errors else None
        result["erro_alvo_max"] = round(max(errors), 3) if errors else None
    return result


def linear_blend(rest: list, pose: list, t: float) -> list:
    return [[a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t] for a, b in zip(rest, pose)]


# ---------------------------------------------------------------- meshes

SPACINGS = (32, 16)  # P04 default, and a denser mesh (the editor will offer presets, P04)


def mesh_images(harness: Path, images: list[Path], axes: dict, output: Path, timeout: float = 300) -> list[dict]:
    """P04 winner (cdt-interno) on each image, with the default 32 px interior spacing and with
    16 px. Mesh names are "<image>-e32" and "<image>-e16"."""
    sys.path.insert(0, str(ROOT / "tools"))
    import p04_candidates
    output.mkdir(parents=True, exist_ok=True)
    meshes = []
    for image in images:
        width, height, alpha = mesh_metrics.read_png_alpha(image)
        axis = axes.get(image.name)
        if axis is None:
            found = principal_axis(width, height, alpha)
            if found is None:
                continue
            axis = {"raiz": found[0], "ponta": found[1]}
        pgm = output / f"{image.stem}.pgm"
        p04_candidates.write_pgm(pgm, width, height, alpha)
        for spacing in SPACINGS:
            raw = output / f"{image.stem}-e{spacing}-cdt.json"
            subprocess.run([str(harness), "cdt-interno", str(pgm), image.name, str(raw), "--reps", "1",
                            "--spacing", str(spacing)], check=True, capture_output=True, timeout=timeout)
            data = json.loads(raw.read_text(encoding="utf-8"))
            raw.unlink()
            mesh = {"imagem": image.name, "malha": f"{image.stem}-e{spacing}", "espacamento": spacing,
                    "largura": width, "altura": height, "eixo": axis,
                    "vertices": data["vertices"], "indices": data["indices"], "erro_malha": data["erro"]}
            (output / f"{mesh['malha']}.json").write_text(json.dumps(mesh) + "\n", encoding="utf-8")
            meshes.append(mesh)
        pgm.unlink()
    return meshes


def problems(mesh: dict) -> list[tuple[str, float, dict]]:
    """(task, strength, spec) for every task at full and half strength."""
    root, tip = mesh["eixo"]["raiz"], mesh["eixo"]["ponta"]
    return [(name, strength, task(name, root, tip, strength)) for name in TASKS for strength in (1.0, 0.5)]


# ---------------------------------------------------------------- original (editor)

def run_original(app: Path, exe: str, meshes: list[dict], work: Path, timeout: float, xvfb: bool) -> list[dict]:
    import a06_roundtrip as roundtrip
    work.mkdir(parents=True, exist_ok=True)
    jobs = []
    for mesh in meshes:
        for name, strength, spec in problems(mesh):
            rest_path, pose_path = path_points(spec)
            stem = f"{mesh['malha']}-{name}-{int(strength * 100)}"
            source, target = work / f"{stem}-entrada.json", work / f"{stem}-saida.json"
            source.write_text(json.dumps({"vertices": mesh["vertices"], "indices": mesh["indices"],
                                          "pontos_repouso": rest_path, "pontos_pose": pose_path}), encoding="utf-8")
            jobs.append((mesh, name, strength, spec, source, target))
    run = roundtrip.run_script(app, exe, work / "processo", [
        {"acao": "deformar_caminho", "entrada": str(source), "saida": str(target)}
        for _mesh, _name, _strength, _spec, source, target in jobs], timeout, xvfb)
    steps = [s for s in run["passos"] if s.get("acao") == "deformar_caminho"]
    outputs = {}
    for index, (mesh, name, strength, spec, source, target) in enumerate(jobs):
        step = steps[index] if index < len(steps) else {}
        ok = bool(step.get("ok")) and target.is_file()
        outputs[(mesh["malha"], name, strength)] = (json.loads(target.read_text(encoding="utf-8")) if ok else None,
                                                     step.get("excecao"))
    process = {k: run[k] for k in ("exit_code", "timeout", "concluido", "crashdumps")}
    return score("original-caminho", meshes, outputs, process)


def components(count: int, indices: list) -> list[int]:
    """Connected component of each vertex (union-find over the triangles)."""
    parent = list(range(count))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for t in range(0, len(indices) - 2, 3):
        a, b, c = (find(i) for i in indices[t:t + 3])
        parent[b] = a
        parent[find(c)] = a
    return [find(i) for i in range(count)]


def evaluate(mesh: dict, deformed: list, reference: Task) -> dict:
    """Metrics of one deformed mesh against the reference task: handle error on the handle
    vertices, and the distance to the reference ("erro_ideal") of the vertices in components
    that have a handle. Components without any handle (a loose island) have no right answer:
    the report gives how many vertices they have and how far they moved from rest."""
    rest = mesh["vertices"]
    regions = handles(rest, reference.spec())
    result = metrics(rest, mesh["indices"], deformed, handle_targets(rest, regions, reference))
    comp = components(len(rest), mesh["indices"])
    anchored = {comp[i] for region in regions for i in region}
    loose = [i for i in range(len(rest)) if comp[i] not in anchored]
    moved = [math.dist(deformed[i], rest[i]) for i in loose]
    result["vertices_sem_alca"] = len(loose)
    result["deslocamento_sem_alca_max"] = (round(max(moved), 3) if all(math.isfinite(m) for m in moved) else "nao_finito") \
        if moved else None
    errors = [math.dist(deformed[i], reference.map(rest[i])) for i in range(len(rest))
              if comp[i] in anchored and math.isfinite(deformed[i][0]) and math.isfinite(deformed[i][1])]
    result["erro_ideal_mediana"] = round(quantile(errors, 0.5), 3) if errors else None
    result["erro_ideal_p95"] = round(quantile(errors, 0.95), 3) if errors else None
    result["erro_ideal_max"] = round(max(errors), 3) if errors else None
    return result


def score(method: str, meshes: list[dict], outputs: dict, process: dict) -> list[dict]:
    """`process` is one dict for the whole run (editor) or a dict per mesh name (harness)."""
    """Rows of one method: for each mesh and task, the full pose, the method at half strength
    and the linear blend at half (the runtime between rest and the full-pose keypoint)."""
    rows = []
    for mesh in meshes:
        root, tip = mesh["eixo"]["raiz"], mesh["eixo"]["ponta"]
        for name in TASKS:
            full, full_error = outputs.get((mesh["malha"], name, 1.0), (None, "sem saída"))
            half, half_error = outputs.get((mesh["malha"], name, 0.5), (None, "sem saída"))
            whole, middle = Task(name, root, tip, 1.0), Task(name, root, tip, 0.5)
            frames = (("pose", full, full_error, whole), ("meio_metodo", half, half_error, middle),
                      ("meio_linear", full, full_error, middle))
            for frame, out, error, reference in frames:
                row = {"imagem": mesh["imagem"], "malha": mesh["malha"], "tarefa": name, "metodo": method,
                       "quadro": frame, "ok": out is not None and not out.get("erro"),
                       "erro": error or (out or {}).get("erro"),
                       "processo": process[mesh["malha"]] if mesh["malha"] in process else process}
                if row["ok"]:
                    deformed = out["vertices"] if frame != "meio_linear" else linear_blend(mesh["vertices"], out["vertices"], 0.5)
                    row.update(evaluate(mesh, deformed, reference))
                    if frame != "meio_linear":
                        row.update({k: out[k] for k in ("tempo_preparo_ms", "tempo_pose_ms", "ignorados", "pesos") if k in out})
                rows.append(row)
            if VERBOSE:
                print(json.dumps({k: rows[-3].get(k) for k in ("malha", "tarefa", "metodo", "ok", "invertidos",
                                                               "conformal_p95", "erro_ideal_max", "ignorados")},
                                 ensure_ascii=False), flush=True)
    return rows


HARNESS_METHODS = ("arap", "biharmonica", "bbw-lbs", "bbw-lbs4", "idw-lbs", "plastic", "nijilive-caminho")
PATH_METHODS = ("nijilive-caminho",)  # get the whole mesh, like the editor's Path Deform


def harness_input(mesh: dict) -> str:
    """Text input of tools/p05_harness.cpp: mesh, control points with their handle vertices, and
    the 12 poses (6 tasks, full and half) with the targets of the handle vertices."""
    root, tip = mesh["eixo"]["raiz"], mesh["eixo"]["ponta"]
    rest = mesh["vertices"]
    reference = Task(TASKS[0], root, tip)
    regions = handles(rest, reference.spec())
    order = sorted({i for region in regions for i in region})
    lines = [f"V {len(rest)}"] + [f"{v[0]!r} {v[1]!r}" for v in rest]
    lines += [f"F {len(mesh['indices']) // 3}"] + [" ".join(map(str, mesh["indices"][t:t + 3]))
                                                    for t in range(0, len(mesh["indices"]), 3)]
    lines.append(f"H {len(regions)}")
    for point, region in zip(reference.spec()["repouso"], regions):
        lines.append(f"{point[0]!r} {point[1]!r} {len(region)} " + " ".join(map(str, region)))
    rest_path, _pose = path_points(reference.spec())
    lines.append(f"C {len(rest_path)}")
    lines += [f"{c[0]!r} {c[1]!r}" for c in rest_path]
    poses = [(name, strength) for name in TASKS for strength in (1.0, 0.5)]
    lines.append(f"P {len(poses)}")
    for name, strength in poses:
        t = Task(name, root, tip, strength)
        spec = t.spec()
        lines.append(f"{name} {strength!r}")
        lines += [f"{q[0]!r} {q[1]!r} {a!r}" for q, a in zip(spec["pose"], spec["angulos"])]
        lines.append(str(len(order)))
        lines += [f"{i} {x!r} {y!r}" for i in order for x, y in [t.map(rest[i])]]
        lines += [f"{c[0]!r} {c[1]!r}" for c in path_points(spec)[1]]
    return "\n".join(lines) + "\n"


def split_loose(mesh: dict) -> tuple[dict, list[int], list[tuple[list[int], int]]]:
    """Loose-component policy of the solvers: the components with a handle form the submesh
    given to the method; every component without a handle moves rigidly with the frame of the
    control point nearest to its centroid. Returns (submesh, submesh -> mesh vertex index,
    [(loose vertex indices, control point)])."""
    rest = mesh["vertices"]
    reference = Task(TASKS[0], mesh["eixo"]["raiz"], mesh["eixo"]["ponta"])
    regions = handles(rest, reference.spec())
    comp = components(len(rest), mesh["indices"])
    anchored = {comp[i] for region in regions for i in region}
    keep = [i for i in range(len(rest)) if comp[i] in anchored]
    index = {old: new for new, old in enumerate(keep)}
    tris = [index[i] for t in range(0, len(mesh["indices"]) - 2, 3) for i in mesh["indices"][t:t + 3]
            if comp[mesh["indices"][t]] in anchored]
    loose: dict[int, list[int]] = {}
    for i in range(len(rest)):
        if comp[i] not in anchored:
            loose.setdefault(comp[i], []).append(i)
    groups = []
    for members in loose.values():
        cx = sum(rest[i][0] for i in members) / len(members)
        cy = sum(rest[i][1] for i in members) / len(members)
        k = min(range(CONTROL_POINTS), key=lambda j: math.dist((cx, cy), reference.spec()["repouso"][j]))
        groups.append((members, k))
    sub = dict(mesh, vertices=[rest[i] for i in keep], indices=tris)
    return sub, keep, groups


def compose(mesh: dict, keep: list[int], groups: list, sub_vertices: list, name: str, strength: float) -> list:
    spec = Task(name, mesh["eixo"]["raiz"], mesh["eixo"]["ponta"], strength).spec()
    out = [None] * len(mesh["vertices"])
    for new, old in enumerate(keep):
        out[old] = sub_vertices[new]
    for members, k in groups:
        p, q, a = spec["repouso"][k], spec["pose"][k], spec["angulos"][k]
        for i in members:
            v = rotate((mesh["vertices"][i][0] - p[0], mesh["vertices"][i][1] - p[1]), a)
            out[i] = [q[0] + v[0], q[1] + v[1]]
    return out


def run_harness(exe: Path, meshes: list[dict], work: Path, methods=HARNESS_METHODS, timeout: float = 900,
                loose_policy: bool = True) -> list[dict]:
    """Every method on every mesh. With `loose_policy` (default) the methods get only the
    components that have a handle (split_loose); without it, the whole mesh, as the CI
    47373881672 measured."""
    work.mkdir(parents=True, exist_ok=True)
    rows = []
    prepared = {}
    for mesh in meshes:
        whole = (work / f"{mesh['malha']}-inteira.txt", list(range(len(mesh["vertices"]))), [])
        whole[0].write_text(harness_input(mesh), encoding="utf-8")
        if loose_policy:
            sub, keep, groups = split_loose(mesh)
            source = work / f"{mesh['malha']}.txt"
            source.write_text(harness_input(sub), encoding="utf-8")
            prepared[mesh["malha"]] = ((source, keep, groups), whole)
        else:
            prepared[mesh["malha"]] = (whole, whole)
    for method in methods:
        outputs, processes = {}, {}
        for mesh in meshes:
            solver, path = prepared[mesh["malha"]]
            source, keep, groups = path if method in PATH_METHODS else solver
            target = work / f"{mesh['malha']}-{method}.json"
            target.unlink(missing_ok=True)
            try:
                code = subprocess.run([str(exe), method, str(source), str(target)], capture_output=True, text=True,
                                      timeout=timeout).returncode
            except subprocess.TimeoutExpired:
                code = None
            processes[mesh["malha"]] = {"exit_code": code, "timeout": code is None,
                                        "vertices_soltos": sum(len(m) for m, _k in groups)}
            if code != 0 or not target.is_file():
                for name in TASKS:
                    for strength in (1.0, 0.5):
                        outputs[(mesh["malha"], name, strength)] = (None, f"processo: {code}")
                continue
            data = json.loads(target.read_text(encoding="utf-8"))
            for pose in data["poses"]:
                vertices = compose(mesh, keep, groups, pose["vertices"], pose["nome"], pose["intensidade"])
                outputs[(mesh["malha"], pose["nome"], pose["intensidade"])] = (
                    {"vertices": vertices, "tempo_pose_ms": pose["tempo_pose_ms"],
                     "tempo_preparo_ms": data["tempo_preparo_ms"], "pesos": data["pesos"]}, None)
            if data["erro"]:
                for name in TASKS:
                    for strength in (1.0, 0.5):
                        outputs[(mesh["malha"], name, strength)] = (None, data["erro"])
        rows += score(method, meshes, outputs, processes)
    return rows


CAGE_SIZES = (3, 5, 9)  # cage nodes per axis


def cage(mesh: dict, n: int) -> tuple[list[float], list[float]]:
    """Axes of an n x n regular cage over the mesh bounding box, 1 px beyond it."""
    xs = [v[0] for v in mesh["vertices"]]
    ys = [v[1] for v in mesh["vertices"]]
    x0, x1, y0, y1 = min(xs) - 1, max(xs) + 1, min(ys) - 1, max(ys) + 1
    return [x0 + (x1 - x0) * i / (n - 1) for i in range(n)], [y0 + (y1 - y0) * j / (n - 1) for j in range(n)]


def grid_weights(mesh: dict, n: int) -> tuple:
    """nijilive GridDeformer (adapted, BSD-2-Clause; source/nijilive/core/nodes/deformer/grid.d at
    0d9589a0): each vertex, clamped to the cage, gets its cell and bilinear weights once."""
    ax, ay = cage(mesh, n)
    cells = []
    for vx, vy in mesh["vertices"]:
        cx, cy = min(max(vx, ax[0]), ax[-1]), min(max(vy, ay[0]), ay[-1])
        i = next(k for k in range(n - 1) if cx <= ax[k + 1] or k == n - 2)
        j = next(k for k in range(n - 1) if cy <= ay[k + 1] or k == n - 2)
        u = (cx - ax[i]) / (ax[i + 1] - ax[i])
        v = (cy - ay[j]) / (ay[j + 1] - ay[j])
        cells.append((i, j, ((1 - u) * (1 - v), u * (1 - v), (1 - u) * v, u * v)))
    return ax, ay, cells


def transfer_grid(prepared: tuple, reference: Task) -> list:
    """Bilinear blend of the posed cage nodes. The cage nodes are posed by the reference: this
    measures the transfer from a coarse cage to the part, not a solver."""
    ax, ay, cells = prepared
    posed = [[reference.map((x, y)) for x in ax] for y in ay]
    out = []
    for i, j, w in cells:
        p00, p10, p01, p11 = posed[j][i], posed[j][i + 1], posed[j + 1][i], posed[j + 1][i + 1]
        out.append([w[0] * p00[0] + w[1] * p10[0] + w[2] * p01[0] + w[3] * p11[0],
                    w[0] * p00[1] + w[1] * p10[1] + w[2] * p01[1] + w[3] * p11[1]])
    return out


def meshgroup_lookup(mesh: dict, n: int) -> tuple:
    """Inochi2D MeshGroup (SDK 0.8.7, core/nodes/meshgroup): the cage cells split in two
    triangles; a pixel mask at integer points says which triangle owns each pixel (the last
    one drawn wins); each vertex takes the triangle of its pixel, or none."""
    ax, ay = cage(mesh, n)
    nodes = [(x, y) for y in ay for x in ax]
    tris = []
    for j in range(n - 1):
        for i in range(n - 1):
            a, b, c, d = j * n + i, j * n + i + 1, (j + 1) * n + i, (j + 1) * n + i + 1
            tris += [(a, b, d), (a, d, c)]
    bx0, by0 = math.floor(min(ax)), math.floor(min(ay))
    bx1, by1 = math.ceil(max(ax)), math.ceil(max(ay))
    width = bx1 - bx0 + 1
    wanted = {}
    for index, (vx, vy) in enumerate(mesh["vertices"]):
        if bx0 <= vx < bx1 and by0 <= vy < by1:
            wanted.setdefault(int(vy - by0) * width + int(vx - bx0), []).append(index)
    owner = [-1] * len(mesh["vertices"])
    for k, t in enumerate(tris):
        (ax_, ay_), (bx, by), (cx, cy) = (nodes[q] for q in t)
        for key, members in wanted.items():
            x, y = bx0 + key % width, by0 + key // width
            d1 = (x - bx) * (ay_ - by) - (ax_ - bx) * (y - by)
            d2 = (x - cx) * (by - cy) - (bx - cx) * (y - cy)
            d3 = (x - ax_) * (cy - ay_) - (cx - ax_) * (y - ay_)
            if not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0)):
                for i in members:
                    owner[i] = k
    return nodes, tris, owner


def transfer_meshgroup(prepared: tuple, mesh: dict, reference: Task) -> list:
    """Affine map of each vertex's triangle, rest cage to posed cage; a vertex without a
    triangle stays where it is."""
    nodes, tris, owner = prepared
    posed = [reference.map(p) for p in nodes]
    affine = []
    for t in tris:
        (a, b, c), (p, q, r) = [nodes[k] for k in t], [posed[k] for k in t]
        u = (b[0] - a[0], b[1] - a[1], c[0] - a[0], c[1] - a[1])
        det = u[0] * u[3] - u[2] * u[1]
        inv = (u[3] / det, -u[2] / det, -u[1] / det, u[0] / det)
        w = (q[0] - p[0], q[1] - p[1], r[0] - p[0], r[1] - p[1])
        affine.append((a, p, (w[0] * inv[0] + w[2] * inv[2], w[0] * inv[1] + w[2] * inv[3],
                              w[1] * inv[0] + w[3] * inv[2], w[1] * inv[1] + w[3] * inv[3])))
    out = []
    for (vx, vy), k in zip(mesh["vertices"], owner):
        if k < 0:
            out.append([vx, vy])
            continue
        a, p, j = affine[k]
        dx, dy = vx - a[0], vy - a[1]
        out.append([p[0] + j[0] * dx + j[1] * dy, p[1] + j[2] * dx + j[3] * dy])
    return out


def run_transfer(meshes: list[dict]) -> list[dict]:
    """Cage transfers, plus the reference itself ("referencia"): a control that says whether
    the task can be done without folding the part at all (a part wider than the bend radius
    folds even in the reference)."""
    outputs = {}
    for mesh in meshes:
        root, tip = mesh["eixo"]["raiz"], mesh["eixo"]["ponta"]
        for name in TASKS:
            for strength in (1.0, 0.5):
                reference = Task(name, root, tip, strength)
                outputs[(mesh["malha"], name, strength)] = ({"vertices": [list(reference.map(v)) for v in mesh["vertices"]]}, None)
    rows = score("referencia", meshes, outputs, {"exit_code": 0, "timeout": False})
    for size in CAGE_SIZES:
        grids = {m["malha"]: grid_weights(m, size) for m in meshes}
        groups = {m["malha"]: meshgroup_lookup(m, size) for m in meshes}
        for method in (f"grade-nijilive-{size}", f"meshgroup-original-{size}"):
            outputs = {}
            for mesh in meshes:
                root, tip = mesh["eixo"]["raiz"], mesh["eixo"]["ponta"]
                for name in TASKS:
                    for strength in (1.0, 0.5):
                        reference = Task(name, root, tip, strength)
                        out = transfer_grid(grids[mesh["malha"]], reference) if method.startswith("grade") \
                            else transfer_meshgroup(groups[mesh["malha"]], mesh, reference)
                        outputs[(mesh["malha"], name, strength)] = ({"vertices": out}, None)
            rows += score(method, meshes, outputs, {"exit_code": 0, "timeout": False})
    return rows


REAL_PARTS = re.compile(r"^(Front Hair::|Side Hair::|Back Side:: Hair::|Arm::|Leg::|Tail)")
REAL_SKIP = re.compile(r"Shadow|Light|Ligth")


def select_real(manifest: dict, images: Path, output: Path) -> list[str]:
    """Long parts of the real models (hair strands, arms, legs, tail), without shadow and light
    layers, one image per distinct pixel content (Aka and Midori share textures)."""
    output.mkdir(parents=True, exist_ok=True)
    chosen, seen = [], set()
    for name, entry in sorted(manifest["files"].items()):
        nodes = [n.replace("\x00", "") for n in entry["nos"]]
        if not any(REAL_PARTS.match(n) and not REAL_SKIP.search(n) for n in nodes):
            continue
        if entry["sha256_pixels"] in seen:
            continue
        seen.add(entry["sha256_pixels"])
        shutil.copyfile(images / name, output / name)
        chosen.append(name)
    return chosen


def summary(reports: list[dict]) -> dict:
    """Per method and frame: meshes with inverted triangles, failures, and medians and worst
    cases of distortion and reference error, over every mesh and task."""
    groups: dict[tuple, list] = {}
    for report in reports:
        for row in report["resultados"]:
            groups.setdefault((row["metodo"], row["quadro"]), []).append(row)
    out = {}
    for (method, frame), rows in sorted(groups.items()):
        ok = [r for r in rows if r["ok"]]
        worst = sorted(ok, key=lambda r: -(r.get("erro_ideal_max") or 0))[:3]
        out[f"{method}|{frame}"] = {
            "linhas": len(rows), "ok": len(ok),
            "falhas": sorted({f"{r['malha']}: {r['erro']}" for r in rows if not r["ok"]})[:6],
            "linhas_com_invertidos": sum(1 for r in ok if r.get("invertidos")),
            "invertidos_total": sum(r.get("invertidos") or 0 for r in ok),
            "vertices_nao_finitos": sum(r.get("vertices_nao_finitos") or 0 for r in ok),
            "conformal_p95_mediana": quantile([r["conformal_p95"] for r in ok if r.get("conformal_p95")], 0.5),
            "conformal_p95_pior": max((r["conformal_p95"] for r in ok if r.get("conformal_p95")), default=None),
            "erro_ideal_p95_mediana": quantile([r["erro_ideal_p95"] for r in ok if r.get("erro_ideal_p95") is not None], 0.5),
            "erro_ideal_max_pior": max((r["erro_ideal_max"] for r in ok if r.get("erro_ideal_max") is not None), default=None),
            "erro_alca_max_mediana": quantile([r["erro_alvo_max"] for r in ok if r.get("erro_alvo_max") is not None], 0.5),
            "tempo_pose_ms_mediana": quantile([r["tempo_pose_ms"] for r in ok if r.get("tempo_pose_ms") is not None], 0.5),
            "tempo_pose_ms_max": max((r["tempo_pose_ms"] for r in ok if r.get("tempo_pose_ms") is not None), default=None),
            "tempo_preparo_ms_mediana": quantile([r["tempo_preparo_ms"] for r in ok if r.get("tempo_preparo_ms") is not None], 0.5),
            "tempo_preparo_ms_max": max((r["tempo_preparo_ms"] for r in ok if r.get("tempo_preparo_ms") is not None), default=None),
            "ignorados_total": sum(r.get("ignorados") or 0 for r in ok),
            "piores": [(r["malha"], r["tarefa"], r.get("erro_ideal_max"), r.get("invertidos")) for r in worst],
        }
    return out


NON_RIGID = ("dobrar90", "dobrar180", "esticar", "onda")


def read_lines(path: Path) -> list[dict]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig") as handle:
        return [json.loads(line) for line in handle if line.startswith("{")]


def mesh_group(name: str) -> str:
    return "sinteticas" if name.rsplit("-e", 1)[0] in SHAPES else "reais"


def compare(rows: list[dict]) -> dict:
    """Decision tables. A row is feasible when the reference deformation of the same mesh, task
    and frame has no inverted triangle (the "referencia" rows of `transferencia`)."""
    reference = {(r["malha"], r["tarefa"], r["quadro"]): r for r in rows if r["metodo"] == "referencia" and r["ok"]}
    out: dict = {}
    groups: dict[tuple, list] = {}
    for r in rows:
        groups.setdefault((mesh_group(r["malha"]), r["metodo"]), []).append(r)
    for (group, method), items in sorted(groups.items()):
        pose = [r for r in items if r["quadro"] == "pose"]
        ok = [r for r in pose if r["ok"]]
        feasible = [r for r in ok if (r["malha"], r["tarefa"], "pose") in reference
                    and not reference[(r["malha"], r["tarefa"], "pose")]["invertidos"]]
        bent = [r for r in ok if r["tarefa"] in NON_RIGID]
        entry = {
            "linhas": len(pose), "falhas": len(pose) - len(ok),
            "linhas_com_invertidos": sum(1 for r in ok if r["invertidos"]),
            "invertidos_total": sum(r["invertidos"] or 0 for r in ok),
            "linhas_viaveis": len(feasible),
            "viaveis_com_invertidos": sum(1 for r in feasible if r["invertidos"]),
            "invertidos_viaveis": sum(r["invertidos"] or 0 for r in feasible),
            "malhas_com_invertidos_por_tarefa": {t: len({r["malha"] for r in ok if r["tarefa"] == t and r["invertidos"]})
                                                 for t in TASKS},
            "nao_rigidas": {
                "conformal_p95_mediana": quantile([r["conformal_p95"] for r in bent if r.get("conformal_p95")], 0.5),
                "erro_ideal_p95_mediana": quantile([r["erro_ideal_p95"] for r in bent if r.get("erro_ideal_p95") is not None], 0.5),
                "erro_alca_max_mediana": quantile([r["erro_alvo_max"] for r in bent if r.get("erro_alvo_max") is not None], 0.5),
            },
            "tempo_pose_ms": [quantile([r["tempo_pose_ms"] for r in ok if r.get("tempo_pose_ms") is not None], q) for q in (0.5, 1.0)],
            "tempo_preparo_ms": [quantile([r["tempo_preparo_ms"] for r in ok if r.get("tempo_preparo_ms") is not None], q)
                                 for q in (0.5, 1.0)],
            "ignorados_total": sum(r.get("ignorados") or 0 for r in ok),
        }
        half = {}
        for task in ("girar45", "dobrar90", "dobrar180"):
            for frame in ("meio_metodo", "meio_linear"):
                sel = [r for r in items if r["quadro"] == frame and r["tarefa"] == task and r["ok"]]
                half[f"{task}|{frame}"] = {
                    "linhas": len(sel), "com_invertidos": sum(1 for r in sel if r["invertidos"]),
                    "razao_area_mediana": quantile([r["razao_area_total"] for r in sel if r.get("razao_area_total") is not None], 0.5),
                    "erro_ideal_p95_mediana": quantile([r["erro_ideal_p95"] for r in sel if r.get("erro_ideal_p95") is not None], 0.5)}
        entry["meia_pose"] = half
        weights = {r["malha"]: r["pesos"] for r in items if r.get("pesos")}
        if weights:
            w = list(weights.values())
            entry["pesos"] = {
                "malhas": len(w),
                "peso_minimo_bruto": min(x["peso_minimo_bruto"] for x in w),
                "desvio_soma_bruto": [quantile([x["desvio_soma_bruto"] for x in w], 0.5), max(x["desvio_soma_bruto"] for x in w)],
                "peso_minimo_final": min(x["peso_minimo_final"] for x in w),
                "malhas_com_peso_final_negativo": sum(1 for x in w if x["peso_minimo_final"] < 0),
                "desvio_soma_final_max": max(x["desvio_soma_final"] for x in w),
                "vertices_sem_influencia": sum(x["vertices_sem_influencia"] for x in w),
                "vertices_com_mais_de_4": sum(x["vertices_com_mais_de_4"] for x in w),
                "malhas_com_mais_de_4": sum(1 for x in w if x["vertices_com_mais_de_4"]),
            }
        out[f"{group}|{method}"] = entry
    return out


def fmt(value, digits=3):
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.{digits}f}".replace(".", ",")
    return str(value)


def table(reports: list[dict], frame: str = "pose") -> str:
    rows = [r for rep in reports for r in rep["resultados"] if r["quadro"] == frame]
    rows.sort(key=lambda r: (r["malha"], TASKS.index(r["tarefa"]) if r["tarefa"] in TASKS else 99, r["metodo"]))
    lines = ["| Malha | Tarefa | Método | Invertidos | Área total | Conformal p95 | Isométrica p95 | "
             "Erro ideal p95 / máx. (px) | Erro alça máx. (px) | Ignorados | ms pose |", "|" + "---|" * 11]
    for r in rows:
        if not r.get("ok"):
            lines.append(f"| {r['malha']} | {r['tarefa']} | {r['metodo']} | falhou: {r.get('erro')} |" + " |" * 7)
            continue
        lines.append("| " + " | ".join([
            r["malha"], r["tarefa"], r["metodo"], fmt(r.get("invertidos")),
            fmt(r.get("razao_area_total")), fmt(r.get("conformal_p95")), fmt(r.get("isometrica_p95")),
            f"{fmt(r.get('erro_ideal_p95'), 1)} / {fmt(r.get('erro_ideal_max'), 1)}", fmt(r.get("erro_alvo_max"), 1),
            fmt(r.get("ignorados")), fmt(r.get("tempo_pose_ms"), 2)]) + " |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("corpus", "reais", "malhas", "original", "candidatos", "transferencia", "tabela",
                                            "resumo", "linhas", "comparar"))
    parser.add_argument("--silencioso", action="store_true", help="original/candidatos: sem uma linha por resultado")
    parser.add_argument("--manifesto", type=Path, help="reais: manifest.json de p04_corpus.py modelos")
    parser.add_argument("--harness", type=Path, help="candidatos: executável de tools/p05_harness.cpp")
    parser.add_argument("--metodos", default=",".join(HARNESS_METHODS))
    parser.add_argument("--sem-politica", action="store_true",
                        help="candidatos: a malha inteira, sem tratar componentes sem alça")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--imagens", type=Path, help="malhas: pasta de PNGs")
    parser.add_argument("--eixos", type=Path, help="malhas: eixos conhecidos (eixos.json do corpus)")
    parser.add_argument("--p04-harness", type=Path, help="malhas: executável do harness da P04")
    parser.add_argument("--malhas", type=Path, help="original: pasta de malhas")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "out")
    parser.add_argument("--exe", default=None)
    parser.add_argument("--xvfb", action="store_true")
    parser.add_argument("--mesa", action="store_true", help="original no Windows: Mesa llvmpipe (como a A06)")
    parser.add_argument("--timeout", type=float, default=900)
    parser.add_argument("--report", type=Path, action="append", default=[])
    parser.add_argument("--quadro", default="pose", choices=FRAMES)
    parser.add_argument("--linhas", type=Path, action="append", default=[], help="comparar: saída de `linhas` (.jsonl ou .gz)")
    args = parser.parse_args(argv)
    global VERBOSE
    VERBOSE = not args.silencioso
    if args.command == "linhas":
        for path in args.report:
            for row in json.loads(path.read_text(encoding="utf-8"))["resultados"]:
                print(json.dumps({k: row.get(k) for k in LINE_FIELDS if k in row}, ensure_ascii=False))
        return 0
    if args.command == "corpus":
        print(json.dumps(write_corpus(args.output), indent=1))
        return 0
    if args.command == "reais":
        chosen = select_real(json.loads(args.manifesto.read_text(encoding="utf-8")), args.imagens, args.output)
        print(json.dumps({"imagens": len(chosen), "lista": chosen}, ensure_ascii=False))
        return 0 if chosen else 1
    if args.command == "resumo":
        result = summary([json.loads(p.read_text(encoding="utf-8")) for p in args.report])
        text = json.dumps(result, ensure_ascii=False, indent=1) + "\n"
        if args.output:
            args.output.write_text(text, encoding="utf-8")
        print(text, end="")
        return 0
    if args.command == "comparar":
        result = compare([row for path in args.linhas for row in read_lines(path)])
        text = json.dumps(result, ensure_ascii=False, indent=1) + "\n"
        if args.output:
            args.output.write_text(text, encoding="utf-8")
        print(text, end="")
        return 0 if result else 1
    if args.command == "tabela":
        print(table([json.loads(p.read_text(encoding="utf-8")) for p in args.report], args.quadro))
        return 0
    if args.command == "malhas":
        axes = json.loads(args.eixos.read_text(encoding="utf-8")) if args.eixos else {}
        images = sorted(p.resolve() for p in args.imagens.glob("*.png"))
        meshes = mesh_images(args.p04_harness.resolve(), images, axes, args.output)
        print(json.dumps({"malhas": len(meshes), "vertices": sum(len(m["vertices"]) for m in meshes),
                          "falhas": [m["imagem"] for m in meshes if m["erro_malha"]]}))
        return 0 if meshes and not any(m["erro_malha"] for m in meshes) else 1
    meshes = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(args.malhas.glob("*.json"))
              if not p.name.startswith("eixos")]
    params = {"pontos_controle": CONTROL_POINTS, "recuo": INSET, "raio_alca": HANDLE_RADIUS,
              "extensao_caminho": PATH_EXTENSION}
    if args.command == "transferencia":
        rows = run_transfer(meshes)
        report = {"schema_version": 1, "stage": "P05", "sistema": platform.platform(), "metodo": "transferencia",
                  "parametros": dict(params, gaiolas=CAGE_SIZES), "malhas": [m["malha"] for m in meshes], "resultados": rows}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print("::notice title=p05_transferencia::" + json.dumps({"linhas": len(rows)}))
        return 0
    if args.command == "candidatos":
        with tempfile.TemporaryDirectory(prefix="ivt-p05c-") as temp:
            rows = run_harness(args.harness.resolve(), meshes, Path(temp), tuple(args.metodos.split(",")), args.timeout,
                               not args.sem_politica)
        failed = [f"{r['malha']}/{r['tarefa']}/{r['metodo']}" for r in rows if not r["ok"] and r["quadro"] == "pose"]
        crashed = sorted({f"{r['metodo']}/{r['malha']}: {r['processo']['exit_code']}" for r in rows
                          if r["processo"]["exit_code"] != 0})
        report = {"schema_version": 1, "stage": "P05", "sistema": platform.platform(), "metodo": args.metodos,
                  "parametros": params, "malhas": [m["malha"] for m in meshes], "resultados": rows}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print("::notice title=p05_candidatos::" + json.dumps(
            {"linhas": len(rows), "poses_com_falha": len(failed), "processos_abortados": crashed[:8], "exemplos": sorted(set(
                f"{r['metodo']}: {r['erro']}" for r in rows if not r["ok"]))[:8]}, ensure_ascii=False))
        # Um método que aborta numa malha é resultado (registrado), não falha do passo; o passo
        # reprova se o harness não rodar em nenhuma malha.
        return 1 if not any(r["ok"] for r in rows) else 0
    windows = platform.system() == "Windows"
    exe = args.exe or ("inochi-creator-automacao.exe" if windows else "inochi-creator-automacao")
    with tempfile.TemporaryDirectory(prefix="ivt-p05-") as temp:
        work = Path(temp)
        if windows:
            import a06_open_models
            a06_open_models.prepare_app(args.out_dir, work, args.mesa, exe=exe)
            app = work / "app"
        else:
            app = work / "app"
            shutil.copytree(args.out_dir, app)
        rows = run_original(app, exe, meshes, work / "deformar", args.timeout, args.xvfb)
    failed = [f"{r['malha']}/{r['tarefa']}/{r['quadro']}" for r in rows if not r["ok"]]
    report = {"schema_version": 1, "stage": "P05", "sistema": platform.platform(), "metodo": "original-caminho",
              "parametros": params,
              "malhas": [m["malha"] for m in meshes], "resultados": rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("::notice title=p05_original::" + json.dumps({"linhas": len(rows), "falhas": failed[:8]}, ensure_ascii=False))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
