#!/usr/bin/env python3
"""P04: candidate mesh generators (Earcut, CDT, Clipper2) over the P04 corpus. Stdlib and Git only.

`check`   validates docs/p04/candidatos.json without network: pinned commits, license entries
          (SPDX, file, SHA-256), the list of files used with their SHA-256, and that none of
          those files was copied into this repository.
`fetch`   gets each library at its pinned commit (partial clone, history without trees), checks
          the SHA-256 of every license and every file used, measures maturity from the history
          up to that commit and writes only those files to --dest. Nothing is fetched by name
          or branch.
`build`   compiles tools/p04_harness.cpp against the fetched files (g++/clang++ on Linux,
          cl.exe on Windows with the static CRT, as the editor).
`run`     runs every candidate on every corpus image, one process per image and candidate,
          and scores the meshes with tools/p04_mesh_metrics.py. Exit 1 if a process fails or
          its output is missing; a candidate that reports an error on an image is a result
          (recorded), not a failure of the step.
`table`   prints the comparison table (original report and candidates report) in Markdown.
`resumo`  aggregates many images per generator (medians, worst cases, failures): used for the
          real textures of the Aka and Midori fixtures.
`fuzz`    every candidate on deterministic random masks, with and without the area filter;
          exit 1 if earcut, cdt or cdt-interno has any problem (clipper2 is beta: recorded).
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import platform
import random
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import p02_catalog  # noqa: E402  (git, measure: same maturity rules as the P02)
import p04_mesh_metrics as mesh_metrics  # noqa: E402

CATALOG = ROOT / "docs" / "p04" / "candidatos.json"
HARNESS = ROOT / "tools" / "p04_harness.cpp"
CANDIDATES = ("earcut", "cdt", "cdt-interno", "clipper2")
CATEGORIES = ("permissiva", "copyleft_fraca")  # C07/ADR-004: MPL aceita com as obrigações dela
HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
REPO = re.compile(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
DEFAULTS = {"eps": 1.0, "margin": 1.0, "area_min": 4.0, "spacing": 32.0, "reps": 5}


class CandidateError(ValueError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def safe_path(text: str) -> bool:
    """Relative POSIX path inside the library. Checked by text, not by Path: on Windows
    Path("/etc/passwd").is_absolute() is False (CI 47243309780)."""
    if not text or text.startswith("/") or "\\" in text or ":" in text:
        return False
    return ".." not in PurePosixPath(text).parts


def check(catalog: dict, root: Path = ROOT, allow_local: bool = False) -> dict:
    if catalog.get("schema_version") != 1 or catalog.get("etapa") != "P04":
        raise CandidateError("schema_version 1 e etapa P04 são obrigatórios")
    libs = catalog.get("bibliotecas")
    if not isinstance(libs, list) or not libs:
        raise CandidateError("catálogo sem bibliotecas")
    hashes, seen, files = {}, set(), 0
    for lib in libs:
        lid = lib.get("id", "")
        if not re.fullmatch(r"[a-z0-9-]+", lid) or lid in seen:
            raise CandidateError(f"id inválido ou duplicado: {lid!r}")
        seen.add(lid)
        if not (REPO.match(lib.get("repositorio", "")) or (allow_local and lib.get("repositorio", "").startswith("file://"))):
            raise CandidateError(f"{lid}: repositório deve ser https://github.com/dono/nome")
        if not HEX40.match(lib.get("commit", "")):
            raise CandidateError(f"{lid}: commit deve ter 40 hexadecimais")
        licenses = lib.get("licencas")
        if not isinstance(licenses, list) or not licenses:
            raise CandidateError(f"{lid}: sem licenças")
        for lic in licenses:
            if lic.get("categoria") not in CATEGORIES or not lic.get("spdx") or not lic.get("cobre"):
                raise CandidateError(f"{lid}: licença sem SPDX, categoria aceita ou abrangência")
            if not safe_path(lic.get("arquivo", "")) or not HEX64.match(lic.get("sha256", "")):
                raise CandidateError(f"{lid}: licença sem arquivo/SHA-256")
            hashes[lic["sha256"]] = f"{lid}:{lic['arquivo']}"
        used = lib.get("arquivos")
        if not isinstance(used, dict) or not used:
            raise CandidateError(f"{lid}: lista de arquivos usados vazia")
        for path, digest in used.items():
            if not safe_path(path) or not HEX64.match(digest):
                raise CandidateError(f"{lid}: arquivo inválido {path!r}")
            hashes[digest] = f"{lid}:{path}"
            files += 1
        for key in ("include", "fontes"):
            for path in lib.get(key, []):
                if not safe_path(path):
                    raise CandidateError(f"{lid}: caminho inválido em {key}: {path!r}")
        for path in lib.get("fontes", []):
            if path not in used:
                raise CandidateError(f"{lid}: fonte compilada fora da lista de arquivos: {path}")
        mat = lib.get("maturidade")
        if not isinstance(mat, dict) or any(k not in mat for k in p02_catalog.MATURIDADE):
            raise CandidateError(f"{lid}: maturidade incompleta")
        if not lib.get("riscos") or any(not r.get("id") or not r.get("descricao") for r in lib["riscos"]):
            raise CandidateError(f"{lid}: riscos não registrados")
    copied = p02_catalog.copied_files(root, hashes)
    if copied:
        raise CandidateError("código externo copiado para o repositório: " + "; ".join(copied))
    return {"bibliotecas": len(libs), "arquivos_fixados": files, "arquivos_externos_no_repositorio": 0}


def fetch(catalog: dict, work: Path, dest: Path, metrics: bool = True) -> dict:
    results = []
    for lib in catalog["bibliotecas"]:
        problems, measured = [], None
        try:
            repo = p02_catalog.fetch({"id": lib["id"], "repositorio": lib["repositorio"], "commit": lib["commit"]}, work)
            entries = [(lic["arquivo"], lic["sha256"]) for lic in lib["licencas"]] + list(lib["arquivos"].items())
            for path, digest in entries:
                blob = p02_catalog.git(repo, "cat-file", "blob", f"{lib['commit']}:{path}", binary=True)
                if sha256(blob) != digest:
                    problems.append(f"SHA-256 divergente em {path}")
                    continue
                target = dest / lib["id"] / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(blob)
            if metrics:
                measured = p02_catalog.measure(repo, lib["commit"])
                if measured != lib["maturidade"]:
                    problems.append("maturidade divergente: " + json.dumps(
                        {k: [lib["maturidade"].get(k), measured[k]] for k in measured if lib["maturidade"].get(k) != measured[k]}))
        except (p02_catalog.CatalogError, subprocess.TimeoutExpired) as exc:
            problems.append(str(exc))
        results.append({"id": lib["id"], "commit": lib["commit"], "arquivos": len(lib["arquivos"]),
                        "licencas": len(lib["licencas"]), "maturidade_medida": measured,
                        "ok": not problems, "problemas": problems})
    return {"ferramenta": "tools/p04_candidates.py fetch", "git": p02_catalog.git(Path("."), "--version").strip(),
            "bibliotecas": results, "reprovadas": [r["id"] for r in results if not r["ok"]]}


def build(catalog: dict, deps: Path, output: Path) -> dict:
    includes, sources = [], []
    for lib in catalog["bibliotecas"]:
        includes += [deps / lib["id"] / p for p in lib.get("include", [])]
        sources += [deps / lib["id"] / p for p in lib.get("fontes", [])]
    output.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        version = subprocess.run(["cl"], capture_output=True, text=True).stderr.splitlines()[0].strip()
        command = ["cl", "/nologo", "/O2", "/EHsc", "/std:c++17", "/MT", "/utf-8", f"/Fe:{output}",
                   f"/Fo:{output.parent}\\", str(HARNESS), *map(str, sources)] + [f"/I{p}" for p in includes]
    else:
        compiler = os.environ.get("CXX", "g++")
        version = subprocess.run([compiler, "--version"], capture_output=True, text=True).stdout.splitlines()[0].strip()
        command = [compiler, "-O2", "-std=c++17", "-o", str(output), str(HARNESS), *map(str, sources)] + [f"-I{p}" for p in includes]
    result = subprocess.run(command, capture_output=True, text=True)
    log = (result.stdout + result.stderr).strip()
    if result.returncode != 0:
        raise CandidateError(f"compilação falhou ({result.returncode}): {log[-2000:]}")
    return {"compilador": version, "comando": command[0], "sistema": platform.platform(),
            "harness_sha256": sha256(HARNESS.read_bytes()), "executavel": output.name, "log": log[-2000:]}


def write_pgm(path: Path, width: int, height: int, alpha: bytes) -> None:
    path.write_bytes(f"P5 {width} {height} 255\n".encode("ascii") + alpha)


def run_candidates(exe: Path, images: list[Path], work: Path, timeout: float, params: dict,
                   names: tuple = CANDIDATES, label: str = "") -> list[dict]:
    """`label` marks a variant with other parameters: the rows are named "cdt[label]"."""
    rows = []
    options = ["--eps", str(params["eps"]), "--margin", str(params["margin"]), "--area-min", str(params["area_min"]),
               "--spacing", str(params["spacing"]), "--reps", str(params["reps"])]
    for image in images:
        width, height, alpha = mesh_metrics.read_png_alpha(image)
        pgm = work / f"{image.stem}.pgm"
        write_pgm(pgm, width, height, alpha)
        for name in names:
            output = work / f"{image.stem}-{name}.json"
            row = {"imagem": image.name, "gerador": f"{name}[{label}]" if label else name}
            try:
                proc = subprocess.run([str(exe), name, str(pgm), image.name, str(output), *options],
                                      capture_output=True, text=True, timeout=timeout)
                row["processo"] = {"exit_code": proc.returncode, "timeout": False, "stderr": proc.stderr.strip()[-500:]}
            except subprocess.TimeoutExpired:
                row["processo"] = {"exit_code": None, "timeout": True, "stderr": ""}
            mesh = json.loads(output.read_text(encoding="utf-8")) if output.is_file() else None
            row["ok"] = bool(mesh) and row["processo"]["exit_code"] == 0 and not mesh.get("erro")
            row["erro"] = mesh.get("erro") if mesh else "sem saída"
            if mesh:
                row["tempo_ms"] = round(mesh["tempo_ms"], 3)
                row["tempo_preparo_ms"] = round(mesh["tempo_preparo_ms"], 3)
                row["tempos_ms"] = [round(t, 3) for t in mesh["tempos_ms"]]
                row["contornos"] = mesh["contornos"]
                row["parametros"] = mesh["parametros"]
                row.update(mesh_metrics.metrics(width, height, alpha, mesh["vertices"], mesh["indices"]))
            rows.append(row)
            print(json.dumps({k: row.get(k) for k in ("imagem", "gerador", "ok", "triangulos", "cobertura", "sobra",
                                                     "pixels_sobrepostos", "degenerados", "tempo_ms")}
                             | {"descartados_area": (row.get("contornos") or {}).get("descartados_area")}, ensure_ascii=False), flush=True)
    return rows


def fuzz_masks(count: int, seed: int):
    """Deterministic random alpha masks (stdlib random, sqrt only): half noise at 15-50%
    density, half blobs with holes, soft alpha, thin lines and 1% speckle."""
    rng = random.Random(seed)
    for index in range(count):
        if index % 2 == 0:
            width, height = rng.randint(8, 48), rng.randint(8, 48)
            density = (0.3, 0.5, 0.15)[(index // 2) % 3]
            yield width, height, bytes(255 if rng.random() < density else 0 for _ in range(width * height))
            continue
        width, height = rng.randint(16, 160), rng.randint(16, 160)
        alpha = bytearray(width * height)
        for _ in range(rng.randint(1, 6)):
            cx, cy, radius = rng.uniform(0, width), rng.uniform(0, height), rng.uniform(2, min(width, height) / 2)
            hole = rng.random() < 0.3
            for y in range(height):
                for x in range(width):
                    dx, dy = x + 0.5 - cx, y + 0.5 - cy
                    d = math.sqrt(dx * dx + dy * dy)
                    if d <= radius:
                        alpha[y * width + x] = 0 if hole and d < radius * 0.5 else rng.choice((255, 255, 200, 40, 16))
        for _ in range(rng.randint(0, 4)):
            x0, y0, x1, y1 = rng.uniform(0, width), rng.uniform(0, height), rng.uniform(0, width), rng.uniform(0, height)
            for t in range(200):
                x, y = int(x0 + (x1 - x0) * t / 199), int(y0 + (y1 - y0) * t / 199)
                if 0 <= x < width and 0 <= y < height:
                    alpha[y * width + x] = 255
        for i in range(width * height):
            if rng.random() < 0.01:
                alpha[i] = 255 - alpha[i]
        yield width, height, bytes(alpha)


def fuzz(exe: Path, work: Path, count: int, seed: int, timeout: float) -> dict:
    """Every candidate, with and without the area filter, on random masks. A problem is an error
    of the candidate, an invalid index, a degenerate triangle, an overlapped pixel, a vertex
    outside the image or, without the filter, an opaque pixel left uncovered."""
    problems: dict[str, dict[str, int]] = {name: {} for name in CANDIDATES}
    examples: dict[str, list] = {name: [] for name in CANDIDATES}
    for index, (width, height, alpha) in enumerate(fuzz_masks(count, seed)):
        pgm = work / "mascara.pgm"
        write_pgm(pgm, width, height, alpha)
        for name in CANDIDATES:
            for area in (0.0, DEFAULTS["area_min"]):
                output = work / "malha.json"
                output.unlink(missing_ok=True)
                proc = subprocess.run([str(exe), name, str(pgm), f"fuzz-{index}", str(output), "--reps", "1",
                                       "--area-min", str(area)], capture_output=True, text=True, timeout=timeout)
                found = []
                if proc.returncode != 0 or not output.is_file():
                    found.append("processo")
                else:
                    mesh = json.loads(output.read_text(encoding="utf-8"))
                    if mesh["erro"]:
                        found.append("erro")
                    else:
                        result = mesh_metrics.metrics(width, height, alpha, mesh["vertices"], mesh["indices"])
                        found += [key for key, bad in (
                            ("indice_invalido", not result["indices_validos"]), ("degenerado", result.get("degenerados")),
                            ("sobreposicao", result.get("pixels_sobrepostos")), ("fora_da_imagem", result["vertices_fora_da_imagem"]),
                            ("cobertura", area == 0 and result.get("cobertura") is not None and result["cobertura"] < 1)) if bad]
                for key in found:
                    problems[name][key] = problems[name].get(key, 0) + 1
                if found and len(examples[name]) < 3:
                    examples[name].append({"mascara": index, "area_minima": area, "problemas": found})
    return {"mascaras": count, "semente": seed, "execucoes_por_candidato": 2 * count, "problemas": problems, "exemplos": examples}


def fmt(value, digits=3):
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.{digits}f}".replace(".", ",")
    return str(value)


def table(reports: list[dict]) -> str:
    rows = [r for rep in reports for r in rep["resultados"]]
    order = {name: i for i, name in enumerate(["original-contorno", "original-grade", *CANDIDATES])}
    rows.sort(key=lambda r: (r["imagem"], order.get(r["gerador"], 99)))
    lines = ["| Imagem | Gerador | Triângulos | Vértices internos | Cobertura | Sobra | Px sobrepostos | Degenerados | "
             "Âng. mín. mediano | < 20° | Aresta máx. | ms |", "|" + "---|" * 12]
    for r in rows:
        if not r.get("ok"):
            lines.append(f"| {r['imagem'].removesuffix('.png')} | {r['gerador']} | falhou: {r.get('erro')} |" + " |" * 9)
            continue
        lines.append("| " + " | ".join([
            r["imagem"].removesuffix(".png"), r["gerador"], fmt(r.get("triangulos")), fmt(r.get("vertices_internos")),
            fmt(r.get("cobertura")), fmt(r.get("sobra")), fmt(r.get("pixels_sobrepostos")), fmt(r.get("degenerados")),
            fmt(r.get("angulo_minimo_mediano"), 1), fmt(r.get("fracao_angulo_menor_20"), 2),
            fmt(r.get("aresta_maxima"), 1), fmt(r.get("tempo_ms"), 1)]) + " |")
    return "\n".join(lines)


def quantile(values: list, q: float):
    """Nearest-rank quantile (same rule as the A06); None for an empty list."""
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    return values[max(0, min(len(values) - 1, -(-int(q * 1000) * len(values) // 1000) - 1))]


def summary(reports: list[dict]) -> dict:
    """Per generator over many images: medians, worst cases and failure counts."""
    groups: dict[str, list[dict]] = {}
    for report in reports:
        for row in report["resultados"]:
            groups.setdefault(row["gerador"], []).append(row)
    out = {}
    for name, rows in sorted(groups.items()):
        ok = [r for r in rows if r.get("ok")]
        with_opaque = [r for r in ok if r.get("cobertura") is not None]
        out[name] = {
            "execucoes": len(rows), "ok": len(ok), "falhas": sorted({str(r.get("erro")) for r in rows if not r.get("ok")})[:5],
            "malhas_com_indice_invalido": sum(1 for r in ok if not r.get("indices_validos")),
            "degenerados_total": sum(r.get("degenerados") or 0 for r in ok),
            "malhas_com_sobreposicao": sum(1 for r in ok if r.get("pixels_sobrepostos")),
            "malhas_com_cobertura_menor_que_1": sum(1 for r in with_opaque if r["cobertura"] < 1),
            "cobertura_mediana": quantile([r["cobertura"] for r in with_opaque], 0.5),
            "cobertura_minima": min((r["cobertura"] for r in with_opaque), default=None),
            "sobra_mediana": quantile([r.get("sobra") for r in ok], 0.5),
            "sobra_p90": quantile([r.get("sobra") for r in ok], 0.9),
            "triangulos_mediana": quantile([r.get("triangulos") for r in ok], 0.5),
            "triangulos_maximo": max((r.get("triangulos") or 0 for r in ok), default=None),
            "vertices_internos_mediana": quantile([r.get("vertices_internos") for r in ok], 0.5),
            "angulo_minimo_mediano_mediana": quantile([r.get("angulo_minimo_mediano") for r in ok], 0.5),
            "fracao_angulo_menor_20_mediana": quantile([r.get("fracao_angulo_menor_20") for r in ok], 0.5),
            "tempo_ms_mediana": quantile([r.get("tempo_ms") for r in ok], 0.5),
            "tempo_ms_p95": quantile([r.get("tempo_ms") for r in ok], 0.95),
            "tempo_ms_maximo": max((r.get("tempo_ms") or 0 for r in ok), default=None),
            "pior_cobertura": [(r["imagem"], r["cobertura"]) for r in sorted(with_opaque, key=lambda r: r["cobertura"])[:3]],
            "pior_sobra": [(r["imagem"], r.get("sobra")) for r in sorted(ok, key=lambda r: -(r.get("sobra") or 0))[:3]],
            "mais_sobreposicao": [(r["imagem"], r["pixels_sobrepostos"]) for r in
                                  sorted(ok, key=lambda r: -(r.get("pixels_sobrepostos") or 0))[:3] if r["pixels_sobrepostos"]],
        }
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("check", "fetch", "build", "run", "table", "resumo", "fuzz"))
    parser.add_argument("--mascaras", type=int, default=400, help="fuzz: quantidade de máscaras")
    parser.add_argument("--semente", type=int, default=20261204, help="fuzz: semente")
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    parser.add_argument("--work", type=Path, help="fetch: pasta dos clones parciais")
    parser.add_argument("--deps", type=Path, help="fetch: destino dos arquivos conferidos; build: origem")
    parser.add_argument("--exe", type=Path, help="build: executável a gerar; run: executável do harness")
    parser.add_argument("--corpus", type=Path)
    parser.add_argument("--timeout", type=float, default=300)
    parser.add_argument("--no-metrics", action="store_true", help="fetch: não medir maturidade")
    parser.add_argument("--report", type=Path, action="append", default=[], help="table: relatórios a juntar")
    parser.add_argument("--candidatos", default=",".join(CANDIDATES), help="run: candidatos separados por vírgula")
    parser.add_argument("--rotulo", default="", help="run: nome da variante de parâmetros")
    for key, value in DEFAULTS.items():
        parser.add_argument(f"--{key.replace('_', '-')}", type=type(value), default=value, help=f"run: padrão {value}")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    catalog = json.loads(args.catalog.read_text(encoding="utf-8"))
    if args.command == "table":
        print(table([json.loads(p.read_text(encoding="utf-8")) for p in args.report]))
        return 0
    if args.command == "resumo":
        result = summary([json.loads(p.read_text(encoding="utf-8")) for p in args.report])
        text = json.dumps(result, ensure_ascii=False, indent=1) + "\n"
        if args.output:
            args.output.write_text(text, encoding="utf-8")
        print(text, end="")
        return 0
    if args.command == "check":
        result, code = check(catalog), 0
    elif args.command == "fetch":
        result = fetch(catalog, args.work, args.deps, metrics=not args.no_metrics)
        code = 1 if result["reprovadas"] else 0
    elif args.command == "build":
        result, code = build(catalog, args.deps, args.exe), 0
    elif args.command == "fuzz":
        with tempfile.TemporaryDirectory(prefix="ivt-p04f-") as temp:
            result = fuzz(args.exe.resolve(), Path(temp), args.mascaras, args.semente, args.timeout)
        result["sistema"] = platform.platform()
        # O Triangulate do Clipper2 é beta e fica registrado; os outros três não podem falhar.
        code = 1 if any(result["problemas"][n] for n in CANDIDATES if n != "clipper2") else 0
    else:
        images = sorted(p.resolve() for p in args.corpus.glob("*.png"))
        with tempfile.TemporaryDirectory(prefix="ivt-p04c-") as temp:
            params = {key: getattr(args, key) for key in DEFAULTS}
            names = tuple(n for n in args.candidatos.split(",") if n)
            unknown = sorted(set(names) - set(CANDIDATES))
            if unknown or (params != DEFAULTS and not args.rotulo):
                raise SystemExit(f"candidato desconhecido {unknown} ou variante sem --rotulo")
            rows = run_candidates(args.exe.resolve(), images, Path(temp), args.timeout, params, names, args.rotulo)
        failed = [f"{r['imagem']}/{r['gerador']}" for r in rows
                  if r["processo"]["timeout"] or r["processo"]["exit_code"] != 0 or r.get("erro") == "sem saída"]
        result = {"schema_version": 1, "stage": "P04", "harness_sha256": sha256(HARNESS.read_bytes()),
                  "sistema": platform.platform(), "parametros": params, "rotulo": args.rotulo or None,
                  "limiar_alfa": mesh_metrics.ALPHA_THRESHOLD,
                  "bibliotecas": {lib["id"]: lib["commit"] for lib in catalog["bibliotecas"]},
                  "imagens": [i.name for i in images], "resultados": rows}
        print("::notice title=p04_candidatos::" + json.dumps(
            {"execucoes": len(rows), "ok": sum(r["ok"] for r in rows), "processos_com_falha": failed,
             "erros": sorted({f"{r['gerador']}: {r['erro']}" for r in rows if r.get("erro")})[:8]}, ensure_ascii=False))
        code = 1 if failed or not rows else 0
    text = json.dumps(result, ensure_ascii=False, indent=1) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    if args.command != "run":
        print(text, end="")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
