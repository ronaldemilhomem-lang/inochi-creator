#!/usr/bin/env python3
"""Obtain DUB dependencies at the Git revisions recorded in BASE.lock (stdlib only).

The DUB registry is never consulted. Every package is fetched from its source
repository at the recorded commit, its commit and tree are verified, recorded
native submodules are initialised and verified, license files are compared with
the recorded hashes, and dub.selections.json is written with path entries.
Build tools invoked by dependencies (gitver/semver) are registered in an
isolated DUB_HOME. Nothing here approves a build.

A dependency may declare "patches" (files in this repository with their SHA-256,
ADR-007). They are applied after the pristine checkout has been verified; the pinned
commit/tree stay those of upstream, and `checkout_matches` accepts the checkout only
when its tracked content equals the pinned tree plus exactly those patches.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ROLES = {"linked_windows", "linked_linux_only", "resolution_only", "build_tool"}
# LF checkouts on every platform: recorded license hashes and sources stay byte-identical.
GIT_SAFE = ["-c", "protocol.file.allow=never", "-c", "core.autocrlf=false", "-c", "core.eol=lf",
            "-c", "core.longpaths=true"]


class LockError(ValueError):
    pass


def load_lock(path: Path) -> dict:
    lock = json.loads(path.read_text(encoding="utf-8"))
    deps = lock.get("dub_dependencies")
    if not isinstance(deps, list) or not deps:
        raise LockError("BASE.lock sem dub_dependencies")
    names = [d["name"] for d in deps]
    if len(names) != len(set(names)):
        raise LockError("Pacote duplicado em dub_dependencies")
    for dep in deps:
        for key in ("name", "version", "repository", "tag", "role"):
            if not dep.get(key):
                raise LockError(f"{dep.get('name')}: campo obrigatório ausente: {key}")
        if dep["role"] not in ROLES:
            raise LockError(f"{dep['name']}: papel desconhecido {dep['role']}")
        pinned = bool(dep.get("commit")) and bool(dep.get("tree"))
        if not pinned and dep.get("pin_status") != "tag_only_pending_ci":
            raise LockError(f"{dep['name']}: sem commit/tree e sem pendência declarada")
        for value in (dep.get("commit"), dep.get("tree")):
            if value and (len(value) != 40 or any(c not in "0123456789abcdef" for c in value)):
                raise LockError(f"{dep['name']}: SHA inválido {value}")
        if not dep["repository"].startswith("https://"):
            raise LockError(f"{dep['name']}: repositório precisa ser https")
        if dep.get("patches") and not dep.get("commit"):
            raise LockError(f"{dep['name']}: patches exigem commit fixado")
        patch_paths(dep, path.resolve().parent)
    return lock


def patch_paths(dep: dict, root: Path = ROOT) -> list[Path]:
    """Declared patches of a dependency, checked against their recorded SHA-256."""
    paths = []
    for item in dep.get("patches", []):
        if not isinstance(item, dict) or not item.get("file") or not item.get("sha256"):
            raise LockError(f"{dep['name']}: patch sem arquivo ou hash")
        path = (root / item["file"]).resolve()
        if not path.is_relative_to(root.resolve()) or not path.is_file():
            raise LockError(f"{dep['name']}: patch ausente {item['file']}")
        if sha256(path) != item["sha256"]:
            raise LockError(f"{dep['name']}: patch com hash divergente {item['file']}")
        paths.append(path)
    return paths


def apply_alternatives(lock: dict, requested: list[str]) -> list[dict]:
    deps = [dict(d) for d in lock["dub_dependencies"]]
    alternatives = {(a["name"], a["version"]): a for a in lock.get("alternatives", [])}
    for item in requested:
        name, _, version = item.partition("=")
        if (name, version) not in alternatives:
            raise LockError(f"Alternativa não registrada no BASE.lock: {item}")
        replacement = dict(alternatives[(name, version)])
        replacement.pop("decision", None)
        for index, dep in enumerate(deps):
            if dep["name"] == name:
                merged = dict(dep)
                merged.update(replacement)
                deps[index] = merged
                break
        else:
            raise LockError(f"Alternativa para pacote inexistente: {name}")
    return deps


def selections_document(deps: list[dict], deps_dir: Path, selections_path: Path) -> str:
    base = selections_path.resolve().parent
    versions = {}
    for dep in sorted(deps, key=lambda d: d["name"]):
        if dep["role"] == "build_tool":
            continue
        target = (deps_dir / dep["name"]).resolve()
        try:
            relative = os.path.relpath(target, base)
        except ValueError:  # different Windows drives
            relative = str(target)
        versions[dep["name"]] = {"path": Path(relative).as_posix()}
    return json.dumps({"fileVersion": 1, "versions": versions}, indent="\t") + "\n"


def git(directory: Path, *args: str, check: bool = True, env: dict | None = None) -> str:
    result = subprocess.run(["git", *GIT_SAFE, "-C", str(directory), *args],
                            capture_output=True, text=True, errors="replace",
                            env=dict(os.environ, **env) if env else None)
    if check and result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} em {directory} falhou: {result.stderr.strip()[-2000:]}")
    return result.stdout.strip()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def remove_tree(path: Path) -> None:
    """rmtree that also removes read-only Git objects on Windows."""
    def make_writable(function, target, _info):
        os.chmod(target, 0o700)
        function(target)
    shutil.rmtree(path, onexc=make_writable)


def license_candidates(directory: Path) -> list[dict]:
    names = sorted(p for p in directory.iterdir() if p.is_file() and p.name.lower().split(".")[0]
                   in {"license", "licence", "copying", "license_1_0", "unlicense"})
    return [{"file": p.name, "sha256": sha256(p)} for p in names]


def reusable(dest: Path, dep: dict) -> bool:
    if not (dest / ".git").exists() or not dep.get("commit"):
        return False
    try:
        if git(dest, "rev-parse", "HEAD") != dep["commit"]:
            return False
        if git(dest, "status", "--porcelain", "--untracked-files=no", "--ignore-submodules=none"):
            return False
        if git(dest, "rev-parse", f"refs/tags/{dep['tag']}^{{commit}}") != dep["commit"]:
            return False
    except RuntimeError:
        return False
    return True


def _tree_with_index(dest: Path, index: Path, *steps: tuple[str, ...]) -> str:
    # Absolute: git runs with -C dest, so a relative GIT_INDEX_FILE would resolve inside dest again.
    index = index.resolve()
    env = {"GIT_INDEX_FILE": str(index)}
    try:
        git(dest, "read-tree", "HEAD", env=env)
        for step in steps:
            git(dest, *step, env=env)
        return git(dest, "write-tree", env=env)
    finally:
        index.unlink(missing_ok=True)


def expected_tree(dest: Path, dep: dict, root: Path = ROOT) -> str:
    """Tree of the pinned commit with the declared patches applied (computed, not checked out)."""
    steps = [("apply", "--cached", "--whitespace=nowarn", str(path)) for path in patch_paths(dep, root)]
    return _tree_with_index(dest, dest / ".git" / "ivt-expected.index", *steps)


def worktree_tree(dest: Path) -> str:
    """Tree of the tracked files as they are in the working directory."""
    return _tree_with_index(dest, dest / ".git" / "ivt-worktree.index", ("add", "-u"))


def checkout_matches(dest: Path, dep: dict, root: Path = ROOT) -> bool:
    """Pinned commit/tree, plus exactly the declared patches and nothing else in tracked files."""
    try:
        return (git(dest, "rev-parse", "HEAD") == dep["commit"]
                and git(dest, "rev-parse", "HEAD^{tree}") == dep["tree"]
                and worktree_tree(dest) == expected_tree(dest, dep, root))
    except RuntimeError:
        return False


def apply_patches(dest: Path, dep: dict, root: Path = ROOT) -> list[dict]:
    applied = []
    for item, path in zip(dep.get("patches", []), patch_paths(dep, root)):
        git(dest, "apply", "--whitespace=nowarn", str(path))
        applied.append({"file": item["file"], "sha256": item["sha256"]})
    if applied and not checkout_matches(dest, dep, root):
        detail = git(dest, "diff-tree", "-r", "--name-only", expected_tree(dest, dep, root), worktree_tree(dest), check=False)
        raise LockError(f"{dep['name']}: checkout não corresponde ao commit fixado com os patches declarados: {detail}")
    return applied


def fetch_one(dep: dict, dest: Path, allow_unpinned: bool, root: Path = ROOT) -> dict:
    entry = {"name": dep["name"], "version": dep["version"], "role": dep["role"],
             "expected_commit": dep.get("commit"), "expected_tree": dep.get("tree")}
    if not dep.get("commit") and not allow_unpinned:
        raise LockError(f"{dep['name']} sem commit fixado; use --allow-unpinned apenas para diagnóstico")
    if dep.get("patches") and (dest / ".git").exists() and checkout_matches(dest, dep, root):
        # Patched checkout from an earlier fetch: return it to the pristine commit, verify, re-apply.
        git(dest, "reset", "-q", "--hard", "HEAD")
    if reusable(dest, dep):
        entry["action"] = "reused"
    else:
        if dest.exists():
            remove_tree(dest)
        dest.mkdir(parents=True)
        git(dest, "init", "-q")
        git(dest, "config", "core.autocrlf", "false")
        git(dest, "config", "core.eol", "lf")
        git(dest, "config", "core.longpaths", "true")
        git(dest, "remote", "add", "origin", dep["repository"])
        tag_ref = f"+refs/tags/{dep['tag']}:refs/tags/{dep['tag']}"
        # The tag is fetched too: DUB and gitver derive versions from `git describe`.
        git(dest, "fetch", "-q", "--depth", "1", "--no-tags", "origin", tag_ref)
        if dep.get("commit") and subprocess.run(
                ["git", *GIT_SAFE, "-C", str(dest), "cat-file", "-e", f"{dep['commit']}^{{commit}}"],
                capture_output=True).returncode != 0:
            # Tag does not carry the pinned commit: fetch it explicitly (tag check fails below).
            git(dest, "fetch", "-q", "--depth", "1", "--no-tags", "origin", dep["commit"])
        target = dep.get("commit") or f"refs/tags/{dep['tag']}^{{commit}}"
        git(dest, "-c", "advice.detachedHead=false", "checkout", "-q", "--detach", target)
        entry["action"] = "fetched"
    commit = git(dest, "rev-parse", "HEAD")
    tree = git(dest, "rev-parse", "HEAD^{tree}")
    tag_commit = git(dest, "rev-parse", f"refs/tags/{dep['tag']}^{{commit}}")
    entry.update(actual_commit=commit, actual_tree=tree, tag_commit=tag_commit,
                 describe=git(dest, "describe", "--tags", check=False))
    if tag_commit != commit:
        raise LockError(f"{dep['name']}: tag {dep['tag']} aponta para {tag_commit}, não para {commit}")
    if dep.get("commit"):
        if commit != dep["commit"] or tree != dep["tree"]:
            raise LockError(f"{dep['name']}: revisão divergente {commit}/{tree}")
        entry["status"] = "verified"
    else:
        entry["status"] = "unpinned_resolved_from_tag"
    expected_subs = {s["path"]: s for s in dep.get("submodules", [])}
    if expected_subs:
        git(dest, "submodule", "update", "--init", "--recursive", "--depth", "1")
        listed = git(dest, "submodule", "status", "--recursive").splitlines()
        # Each line: optional status flag (space, +, -, U), SHA, path, (describe)
        actual_paths = {line.strip().lstrip("+-U").split()[1] for line in listed if line.strip()}
        if actual_paths != set(expected_subs):
            raise LockError(f"{dep['name']}: submódulos divergentes {sorted(actual_paths ^ set(expected_subs))}")
        entry["submodules"] = []
        for path, sub in sorted(expected_subs.items()):
            sub_dir = dest / path
            sub_commit = git(sub_dir, "rev-parse", "HEAD")
            sub_tree = git(sub_dir, "rev-parse", "HEAD^{tree}")
            if sub_commit != sub["commit"] or sub_tree != sub["tree"]:
                raise LockError(f"{dep['name']}/{path}: revisão divergente {sub_commit}/{sub_tree}")
            for lic in sub.get("license_files", []):
                if sha256(sub_dir / lic["file"]) != lic["sha256"]:
                    raise LockError(f"{dep['name']}/{path}: licença divergente {lic['file']}")
            entry["submodules"].append({"path": path, "commit": sub_commit, "status": "verified"})
    elif (dest / ".gitmodules").is_file() and git(dest, "config", "--file", ".gitmodules", "--list", check=False):
        entry["submodules_not_initialised"] = True
    for lic in dep.get("license_files", []):
        if sha256(dest / lic["file"]) != lic["sha256"]:
            raise LockError(f"{dep['name']}: licença divergente {lic['file']}")
    entry["license_files_verified"] = len(dep.get("license_files", []))
    if not dep.get("license_files"):
        entry["license_files_found"] = license_candidates(dest)
        for name in ("dub.sdl", "dub.json"):
            if (dest / name).is_file():
                entry["manifest_sha256"] = {name: sha256(dest / name)}
                break
    if dep.get("patches"):
        entry["patches"] = apply_patches(dest, dep, root)
        entry["patched_tree"] = worktree_tree(dest)
    return entry


def register_tools(deps: list[dict], deps_dir: Path, dub_home: Path) -> list[dict]:
    env = dict(os.environ, DUB_HOME=str(dub_home.resolve()))
    dub_home.mkdir(parents=True, exist_ok=True)
    registered = []
    for dep in deps:
        if dep["role"] != "build_tool":
            continue
        command = ["dub", "add-local", str((deps_dir / dep["name"]).resolve()), dep["version"]]
        result = subprocess.run(command, env=env, capture_output=True, text=True, errors="replace")
        if result.returncode != 0:
            raise RuntimeError(f"dub add-local {dep['name']} falhou: {result.stderr.strip()}")
        registered.append({"name": dep["name"], "version": dep["version"]})
    return registered


def clean_outputs(deps: list[dict], deps_dir: Path, source_root: Path, dub_home: Path | None) -> list[str]:
    """Return dependency checkouts to their pristine revision and remove build outputs."""
    removed = []
    for dep in deps:
        dest = deps_dir / dep["name"]
        if not (dest / ".git").exists():
            continue
        git(dest, "reset", "-q", "--hard", "HEAD")
        git(dest, "clean", "-q", "-xdff")
        if dep.get("submodules"):
            git(dest, "submodule", "foreach", "-q", "--recursive", "git reset -q --hard HEAD && git clean -q -xdff")
        removed.append(dep["name"])
    for path in [source_root / "out", source_root / ".dub"] + ([dub_home] if dub_home else []):
        if path.exists():
            remove_tree(path)
    return removed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("fetch", "selections", "clean"):
        p = sub.add_parser(name)
        p.add_argument("--lock", type=Path, default=ROOT / "BASE.lock")
        p.add_argument("--deps-dir", type=Path, default=ROOT / ".deps")
        p.add_argument("--selections", type=Path, default=ROOT / "dub.selections.json")
        p.add_argument("--alternative", action="append", default=[], metavar="NOME=VERSAO")
    fetch = sub.choices["fetch"]
    fetch.add_argument("--dub-home", type=Path, help="DUB_HOME isolado para ferramentas de build")
    fetch.add_argument("--report", type=Path, default=ROOT / "artifacts/deps-report.json")
    fetch.add_argument("--skip", action="append", default=[], metavar="NOME",
                       help="Diagnóstico: não obter este pacote (host inacessível); fica registrado")
    fetch.add_argument("--only", action="append", default=[], metavar="NOME",
                       help="Obter somente estes pacotes (pilotos isolados); não grava dub.selections.json")
    fetch.add_argument("--allow-unpinned", action="store_true",
                       help="Diagnóstico: resolver por tag pacotes ainda sem commit no lock")
    sub.choices["clean"].add_argument("--dub-home", type=Path, help="DUB_HOME isolado a remover")
    sub.choices["clean"].add_argument("--source-root", type=Path, default=ROOT)
    sub.choices["selections"].add_argument("--check", action="store_true",
                                           help="Falhar se o arquivo existente divergir do lock")
    args = parser.parse_args(argv)
    lock = load_lock(args.lock)
    deps = apply_alternatives(lock, args.alternative)
    document = selections_document(deps, args.deps_dir, args.selections)
    if args.command == "clean":
        cleaned = clean_outputs(deps, args.deps_dir, args.source_root, args.dub_home)
        print(json.dumps({"cleaned_checkouts": len(cleaned), "removed_dub_home": bool(args.dub_home)}))
        return 0
    if args.command == "selections":
        if args.check:
            current = args.selections.read_text(encoding="utf-8") if args.selections.is_file() else ""
            if current != document:
                print("dub.selections.json diverge do BASE.lock", file=sys.stderr)
                return 1
            print(json.dumps({"selections": "consistent", "packages": len(json.loads(document)["versions"])}))
            return 0
        args.selections.write_text(document, encoding="utf-8")
        return 0
    report = {"schema_version": 1, "lock_sha256": sha256(args.lock), "alternatives": args.alternative,
              "dub_registry_used": False, "packages": [], "build_approved": False}
    code = 0
    try:
        names = {d["name"] for d in deps}
        unknown = (set(args.skip) | set(args.only)) - names
        if unknown:
            raise LockError(f"--skip/--only com pacote inexistente: {sorted(unknown)}")
        if args.skip and args.only:
            raise LockError("--skip e --only são exclusivos")
        report["skipped"] = sorted(args.skip)
        if args.only:
            report["only"] = sorted(args.only)
        for dep in deps:
            if dep["name"] in args.skip or (args.only and dep["name"] not in args.only):
                continue
            report["packages"].append(fetch_one(dep, args.deps_dir / dep["name"], args.allow_unpinned))
        if not args.only:  # seleção parcial não pode substituir a do editor
            args.selections.write_text(document, encoding="utf-8")
            report["selections_sha256"] = sha256(args.selections)
        if args.dub_home and not args.only:
            report["registered_build_tools"] = register_tools(deps, args.deps_dir, args.dub_home)
    except (LockError, RuntimeError, OSError) as exc:
        report["error"] = str(exc)
        code = 1
    unpinned = [p for p in report["packages"] if p.get("status") == "unpinned_resolved_from_tag"]
    report["unpinned"] = [{"name": p["name"], "commit": p["actual_commit"], "tree": p["actual_tree"]} for p in unpinned]
    if code:
        report["result"] = "failed"
    elif report.get("skipped"):
        report["result"] = "incomplete_skipped"
    elif report.get("only"):
        report["result"] = "verified_subset_with_unpinned" if unpinned else "verified_subset"
    else:
        report["result"] = "verified_with_unpinned" if unpinned else "verified"
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        summary = {"result": report["result"], "packages": len(report["packages"]),
                   "unpinned": report["unpinned"], "skipped": report.get("skipped"),
                   "error": report.get("error")}
        print(f"::notice title=pinned_deps::{json.dumps(summary, ensure_ascii=False)}")
    print(json.dumps({"result": report["result"], "packages": len(report["packages"]),
                      "report": str(args.report)}, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
