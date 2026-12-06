#!/usr/bin/env python3
"""P05: libraries of the deformation candidates (libigl and Eigen), pinned by commit. Stdlib and Git.

`check`  validates docs/p05/candidatos.json without network.
`fetch`  measures maturity from the history up to the pinned commit (as the P02), downloads
         that commit only (depth 1), and checks the SHA-256 of each license and the manifest
         hash of each folder: SHA-256 of the sorted lines "path<TAB>sha256 of the blob". Blobs
         are read with git cat-file, so line-ending settings of the machine do not matter. Only
         those folders and licenses are written to --deps. `--descobrir` prints the hashes found
         instead of failing on a divergence (used once, to fill the catalog).
`build`  compiles tools/p05_harness.cpp (g++ on Linux, cl /MT on Windows) and lists every header
         the compiler opened. Exit 1 if a header comes from a forbidden folder of a library
         (libigl copyleft, triangle, ...) or from outside the allowed folders.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import p02_catalog  # noqa: E402

CATALOG = ROOT / "docs" / "p05" / "candidatos.json"
HARNESS = ROOT / "tools" / "p05_harness.cpp"
CATEGORIES = ("permissiva", "copyleft_fraca")  # C07/ADR-004
HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
REPO = re.compile(r"^https://(github\.com|gitlab\.com)/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class CandidateError(ValueError):
    pass


def safe_path(text: str) -> bool:
    if not text or text.startswith("/") or "\\" in text or ":" in text:
        return False
    return ".." not in PurePosixPath(text).parts


def check(catalog: dict, root: Path = ROOT) -> dict:
    if catalog.get("schema_version") != 1 or catalog.get("etapa") != "P05":
        raise CandidateError("schema_version 1 e etapa P05 são obrigatórios")
    libs = catalog.get("bibliotecas")
    if not isinstance(libs, list) or not libs:
        raise CandidateError("catálogo sem bibliotecas")
    seen = set()
    for lib in libs:
        lid = lib.get("id", "")
        if not re.fullmatch(r"[a-z0-9-]+", lid) or lid in seen:
            raise CandidateError(f"id inválido ou duplicado: {lid!r}")
        seen.add(lid)
        if not REPO.match(lib.get("repositorio", "")) or not HEX40.match(lib.get("commit", "")):
            raise CandidateError(f"{lid}: repositório (GitHub/GitLab) e commit de 40 hexadecimais são obrigatórios")
        for lic in lib.get("licencas") or []:
            if lic.get("categoria") not in CATEGORIES or not lic.get("spdx") or not lic.get("cobre"):
                raise CandidateError(f"{lid}: licença sem SPDX, categoria aceita ou abrangência")
            if not safe_path(lic.get("arquivo", "")) or not HEX64.match(lic.get("sha256", "")):
                raise CandidateError(f"{lid}: licença sem arquivo/SHA-256")
        if not lib.get("licencas"):
            raise CandidateError(f"{lid}: sem licenças")
        folders = lib.get("pastas")
        if not isinstance(folders, dict) or not folders:
            raise CandidateError(f"{lid}: sem pastas fixadas")
        for path, digest in folders.items():
            if not safe_path(path) or not HEX64.match(digest):
                raise CandidateError(f"{lid}: pasta inválida {path!r}")
        for key in ("include", "permitidos", "proibidos"):
            for path in lib.get(key, []):
                if not safe_path(path.rstrip("/")):
                    raise CandidateError(f"{lid}: caminho inválido em {key}: {path!r}")
        for allowed in lib.get("permitidos", []):
            if not any(allowed.startswith(f.rstrip("/") + "/") or allowed == f for f in folders):
                raise CandidateError(f"{lid}: permitido fora das pastas fixadas: {allowed}")
        mat = lib.get("maturidade")
        if not isinstance(mat, dict) or any(k not in mat for k in p02_catalog.MATURIDADE):
            raise CandidateError(f"{lid}: maturidade incompleta")
        if not lib.get("riscos") or any(not r.get("id") or not r.get("descricao") for r in lib["riscos"]):
            raise CandidateError(f"{lid}: riscos não registrados")
    adapted = catalog.get("adaptados", [])
    for item in adapted:
        aid = item.get("id", "?")
        if not HEX40.match(item.get("commit", "")) or not HEX64.match(item.get("sha256_original", "")):
            raise CandidateError(f"{aid}: commit e SHA-256 do arquivo original são obrigatórios")
        if any(not safe_path(k) or not HEX64.match(v) for k, v in item.get("outros_arquivos", {}).items()):
            raise CandidateError(f"{aid}: outro arquivo de origem sem caminho ou SHA-256")
        lic = item.get("licenca") or {}
        if not lic.get("spdx") or not HEX64.match(lic.get("sha256", "")):
            raise CandidateError(f"{aid}: licença sem SPDX/SHA-256")
        local = root / item.get("arquivo_local", "")
        if not safe_path(item.get("arquivo_local", "")) or not local.is_file():
            raise CandidateError(f"{aid}: arquivo adaptado ausente")
        text = local.read_text(encoding="utf-8")
        if f"SPDX-License-Identifier: {lic['spdx']}" not in text or item.get("aviso", "\0") not in text:
            raise CandidateError(f"{aid}: o arquivo adaptado precisa manter o aviso e o SPDX da origem")
    return {"bibliotecas": len(libs), "pastas": sum(len(lib["pastas"]) for lib in libs), "adaptados": len(adapted)}


def blobs(repo: Path, commit: str, folder: str) -> list[tuple[str, str]]:
    """(path, blob id) of every file under folder at commit."""
    out = p02_catalog.git(repo, "ls-tree", "-r", "-z", commit, "--", folder, binary=True)
    entries = []
    for item in out.split(b"\0"):
        if not item:
            continue
        meta, path = item.split(b"\t", 1)
        mode, kind, oid = meta.decode().split()
        if kind == "blob":
            entries.append((path.decode("utf-8"), oid))
    return sorted(entries)


def read_blobs(repo: Path, oids: list[str]) -> dict[str, bytes]:
    proc = subprocess.run(["git", "-C", str(repo), "cat-file", "--batch"], input="\n".join(oids).encode() + b"\n",
                          capture_output=True, timeout=900, check=True)
    data, pos, out = proc.stdout, 0, {}
    for oid in oids:
        end = data.index(b"\n", pos)
        header = data[pos:end].decode().split()
        size = int(header[2])
        out[oid] = data[end + 1:end + 1 + size]
        pos = end + 1 + size + 1
    return out


def manifest_hash(files: list[tuple[str, bytes]]) -> str:
    lines = "".join(f"{path}\t{hashlib.sha256(content).hexdigest()}\n" for path, content in sorted(files))
    return hashlib.sha256(lines.encode("utf-8")).hexdigest()


def history(lib: dict, work: Path) -> Path:
    """History up to the pinned commit without trees (as the P02); GitLab may refuse the tree
    filter, then without blobs."""
    try:
        return p02_catalog.fetch({"id": lib["id"], "repositorio": lib["repositorio"], "commit": lib["commit"]}, work)
    except p02_catalog.CatalogError:
        repo = work / lib["id"]
        p02_catalog.git(repo, "config", "remote.origin.partialclonefilter", "blob:none")
        p02_catalog.git(repo, "fetch", "-q", "--filter=blob:none", "origin", lib["commit"])
        return repo


def fetch(catalog: dict, work: Path, dest: Path, discover: bool = False, metrics: bool = True) -> dict:
    results = []
    for lib in catalog["bibliotecas"]:
        problems, found, measured = [], {}, None
        try:
            if metrics:
                measured = p02_catalog.measure(history(lib, work / "historico"), lib["commit"])
                if measured != lib["maturidade"]:
                    problems.append("maturidade divergente: " + json.dumps(measured))
            repo = work / "conteudo" / lib["id"]
            if not (repo / ".git").is_dir():
                repo.mkdir(parents=True, exist_ok=True)
                p02_catalog.git(repo, "init", "-q")
                p02_catalog.git(repo, "remote", "add", "origin", lib["repositorio"])
            p02_catalog.git(repo, "fetch", "-q", "--depth", "1", "origin", lib["commit"])
            wanted = [(lic["arquivo"], lic["sha256"]) for lic in lib["licencas"]]
            for path, digest in wanted:
                (oid,) = [o for p, o in blobs(repo, lib["commit"], path) if p == path] or [None]
                content = read_blobs(repo, [oid])[oid] if oid else b""
                found[path] = hashlib.sha256(content).hexdigest()
                if found[path] != digest:
                    problems.append(f"SHA-256 divergente em {path}")
                (dest / lib["id"] / path).parent.mkdir(parents=True, exist_ok=True)
                (dest / lib["id"] / path).write_bytes(content)
            for folder, digest in lib["pastas"].items():
                entries = blobs(repo, lib["commit"], folder)
                contents = read_blobs(repo, [oid for _p, oid in entries])
                files = [(path, contents[oid]) for path, oid in entries]
                found[folder] = manifest_hash(files)
                if found[folder] != digest:
                    problems.append(f"manifesto divergente em {folder} ({len(files)} arquivos)")
                for path, content in files:
                    target = dest / lib["id"] / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(content)
        except (p02_catalog.CatalogError, subprocess.SubprocessError, ValueError) as exc:
            problems.append(str(exc))
        results.append({"id": lib["id"], "commit": lib["commit"], "hashes_encontrados": found,
                        "maturidade_medida": measured, "ok": not problems, "problemas": problems})
    failed = [r["id"] for r in results if not r["ok"]]
    return {"ferramenta": "tools/p05_candidates.py fetch", "git": p02_catalog.git(Path("."), "--version").strip(),
            "descoberta": discover, "bibliotecas": results, "reprovadas": failed}


def header_paths(text: str, windows: bool) -> list[str]:
    """Headers the compiler opened: cl /showIncludes lines, or a g++ -MMD dependency file."""
    if windows:
        return [line.split(":", 2)[-1].strip() for line in text.splitlines()
                if line.startswith("Note: including file:") or line.startswith("Observação: incluindo arquivo:")]
    body = text.replace("\\\n", " ")
    return [p for p in body.split(":", 1)[1].split() if p.endswith((".h", ".hpp", ".cpp"))] if ":" in body else []


def license_gate(catalog: dict, deps: Path, headers: list[str]) -> dict:
    """Headers under --deps grouped by library; violations: a forbidden prefix, or outside
    the library's allowed folders."""
    root = deps.resolve()
    used: dict[str, set] = {lib["id"]: set() for lib in catalog["bibliotecas"]}
    violations = []
    for header in headers:
        try:
            rel = Path(header).resolve().relative_to(root).as_posix()
        except ValueError:
            continue  # system or compiler header
        lid, _, path = rel.partition("/")
        lib = next((lib for lib in catalog["bibliotecas"] if lib["id"] == lid), None)
        if lib is None:
            violations.append(f"{rel}: fora das bibliotecas do catálogo")
            continue
        used[lid].add(path)
        if any(path.startswith(p) for p in lib.get("proibidos", [])):
            violations.append(f"{rel}: pasta proibida")
        elif not any(path.startswith(p) for p in lib.get("permitidos", [])):
            violations.append(f"{rel}: fora das pastas permitidas")
    return {"cabecalhos": {lid: len(paths) for lid, paths in used.items()}, "violacoes": violations}


def build(catalog: dict, deps: Path, output: Path) -> dict:
    includes = [deps / lib["id"] / p for lib in catalog["bibliotecas"] for p in lib.get("include", [])]
    defines = [d for lib in catalog["bibliotecas"] for d in lib.get("definicoes", [])]
    output.parent.mkdir(parents=True, exist_ok=True)
    windows = os.name == "nt"
    if windows:
        version = subprocess.run(["cl"], capture_output=True, text=True).stderr.splitlines()[0].strip()
        command = ["cl", "/nologo", "/O2", "/EHsc", "/std:c++17", "/MT", "/bigobj", "/utf-8", "/showIncludes",
                   f"/Fe:{output}", f"/Fo:{output.parent}\\", str(HARNESS)] + [f"/D{d}" for d in defines] \
            + [f"/I{p}" for p in includes]
    else:
        compiler = os.environ.get("CXX", "g++")
        version = subprocess.run([compiler, "--version"], capture_output=True, text=True).stdout.splitlines()[0].strip()
        depfile = output.with_suffix(".d")
        command = [compiler, "-O2", "-std=c++17", "-MMD", "-MF", str(depfile), "-o", str(output), str(HARNESS)] \
            + [f"-D{d}" for d in defines] + [f"-I{p}" for p in includes]
    result = subprocess.run(command, capture_output=True, text=True)
    log = result.stdout + result.stderr
    if result.returncode != 0:
        raise CandidateError(f"compilação falhou ({result.returncode}): {log[-3000:]}")
    headers = header_paths(log if windows else depfile.read_text(encoding="utf-8"), windows)
    gate = license_gate(catalog, deps, headers)
    return {"compilador": version, "sistema": platform.platform(), "definicoes": defines,
            "harness_sha256": hashlib.sha256(HARNESS.read_bytes()).hexdigest(), "executavel": output.name,
            **gate, "avisos": [line for line in log.splitlines() if "warning" in line.lower()][:20]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("check", "fetch", "build"))
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    parser.add_argument("--work", type=Path)
    parser.add_argument("--deps", type=Path)
    parser.add_argument("--exe", type=Path)
    parser.add_argument("--descobrir", action="store_true")
    parser.add_argument("--no-metrics", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    catalog = json.loads(args.catalog.read_text(encoding="utf-8"))
    if args.command == "check":
        result, code = check(catalog), 0
    elif args.command == "fetch":
        result = fetch(catalog, args.work, args.deps, args.descobrir, not args.no_metrics)
        code = 0 if args.descobrir or not result["reprovadas"] else 1
    else:
        result = build(catalog, args.deps, args.exe)
        code = 1 if result["violacoes"] else 0
    text = json.dumps(result, ensure_ascii=False, indent=1) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    print(text, end="")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
